# -*- coding: utf-8 -*-
"""
实拍图批量去水印（自体纹理泊松克隆）
适用于右下角半透明白字水印（如「豆包AI生成」）的电商实拍图。

用法:
  python poisson_erase.py --src <图片文件夹> [--out <输出文件夹>] [--rename]
      --src     输入图片文件夹（必需）
      --out     输出文件夹，默认 <src>/去水印
      --rename  按原文件排序以 1.png/2.png/... 重命名，并生成 重命名对照表.csv
      --margin  字形掩膜额外膨胀余量，默认 7（通常无需修改）

核心算法:
  1. 在图像右下角按亮度阈值自动检测白色文字字形，生成掩膜
  2. 从水印正上方取同尺寸干净纹理块（水平纹理图垂直平移后一致）
  3. cv2.seamlessClone(NORMAL_CLONE) 泊松融合克隆进字形区

注意（踩过的坑）:
  - cv2.seamlessClone 会就地篡改传入的 mask 数组，循环复用必须每次传 mask.copy()！
  - 中文路径必须用 np.fromfile/imdecode 读、imencode(...)[1].tofile 写
  - 结果必须写盘后从磁盘回读验证，不能只信内存对象
"""
import argparse
import csv
import os
import sys

import cv2
import numpy as np

IMG_EXTS = {'.png', '.jpg', '.jpeg', '.webp', '.bmp'}


def imread_cn(path):
    """支持中文路径读图"""
    return cv2.imdecode(np.fromfile(path, dtype=np.uint8), cv2.IMREAD_COLOR)


def imwrite_cn(path, img):
    """支持中文路径写图"""
    ext = os.path.splitext(path)[1] or '.png'
    ok, buf = cv2.imencode(ext, img)
    if not ok:
        raise IOError(f'encode failed: {path}')
    buf.tofile(path)


def detect_glyph_median(imgs, win_w=0.45, win_h=0.20, r_th=0.25):
    """多图中位数提亮率检测。

    同批图水印位置/强度相同而背景各异: 逐图计算相对自身模糊背景的提亮率
    r=(gray-blur)/(255-blur), 跨图取中位数——水印笔画提亮恒定→中位数高;
    亮色装饰物/纹理只出现在个别图→被中位数淘汰。

    返回 (glyph_mask全图坐标, bbox(x0,y0,x1,y1))；检测失败返回 (None, None)
    """
    h, w = imgs[0].shape[:2]
    x_s = int(w * (1 - win_w))
    y_s = int(h * (1 - win_h))
    rh, rw = h - y_s, w - x_s
    stack = []
    for img in imgs:
        g = cv2.cvtColor(img[y_s:, x_s:], cv2.COLOR_BGR2GRAY).astype(np.float32)
        bg = cv2.GaussianBlur(g, (0, 0), 15)
        stack.append(np.clip((g - bg) / np.maximum(255 - bg, 25), 0, 1))
    R = np.median(np.stack(stack), axis=0)

    glyph = (R > r_th).astype(np.uint8) * 255
    n, lab, stats, _ = cv2.connectedComponentsWithStats(glyph)
    clean = np.zeros_like(glyph)
    for k in range(1, n):
        if stats[k][4] >= 40:
            clean[lab == k] = 255
    glyph = clean
    if (glyph > 0).sum() < 400:
        return None, None

    ys, xs = np.where(glyph > 0)
    pad = 6
    x0 = max(x_s + int(xs.min()) - pad, 0)
    y0 = max(y_s + int(ys.min()) - pad, 0)
    x1 = min(x_s + int(xs.max()) + pad, w - 1)
    y1 = min(y_s + int(ys.max()) + pad, h - 1)
    if (x1 - x0) > w * 0.45 or (y1 - y0) > h * 0.15:
        return None, None

    glyph_full = np.zeros(imgs[0].shape[:2], np.uint8)
    glyph_full[y_s:, x_s:] = glyph
    return glyph_full, (x0, y0, x1, y1)


def erase(img, mask, bbox, margin=7):
    """泊松克隆去水印: 用上方干净纹理填充字形区"""
    x0, y0, x1, y1 = bbox
    h, w = y1 - y0 + 1, x1 - x0 + 1
    # 字形掩膜裁剪到 bbox 并膨胀, 覆盖抗锯齿边缘
    gm = np.zeros((h, w), np.uint8)
    gm[mask[y0:y1 + 1, x0:x1 + 1] > 0] = 255
    gm = cv2.dilate(gm, cv2.getStructuringElement(
        cv2.MORPH_ELLIPSE, (margin * 2 + 1, margin * 2 + 1)), iterations=2)

    # 源纹理块: 从 bbox 正上方取; 若高度不足则从下方取
    dy = h + 10
    if y0 - dy >= 0:
        src = img[y0 - dy:y1 - dy + 1, x0:x1 + 1].copy()
    else:
        src = img[y1 + 4:y1 + 4 + h, x0:x1 + 1].copy()
        if src.shape[0] < h:
            raise RuntimeError('水印贴近图像边缘，上下均无足够纹理可克隆')

    center = ((x0 + x1) // 2, (y0 + y1) // 2)
    # 关键: seamlessClone 会篡改 mask, 必须传副本
    out = cv2.seamlessClone(src, img, gm.copy(), center, cv2.NORMAL_CLONE)
    return out


def process_folder(src_dir, out_dir, rename=False, margin=7):
    files = sorted(f for f in os.listdir(src_dir)
                   if os.path.splitext(f)[1].lower() in IMG_EXTS
                   and not f.startswith(('_', '.')))
    if not files:
        print('未找到图片文件');  sys.exit(1)
    os.makedirs(out_dir, exist_ok=True)

    # 1) 预读全部图片
    imgs = {}
    for fname in files:
        img = imread_cn(os.path.join(src_dir, fname))
        if img is None:
            print(f'读取失败: {fname}'); sys.exit(2)
        imgs[fname] = img

    # 2) 多图中位数检测水印(同批图水印位置相同), 掩膜复用到全部
    mask, bbox = detect_glyph_median(list(imgs.values()))
    if mask is None:
        print('水印检测失败。请人工确认水印位置，或调整 detect_glyph_median 的窗口参数。')
        sys.exit(3)
    print(f'bbox={bbox}  glyph_px={(mask>0).sum()}')

    mapping, bad = [], []
    for idx, fname in enumerate(files, 1):
        img = imgs[fname]
        try:
            out = erase(img, mask, bbox, margin)
        except RuntimeError as e:
            bad.append((fname, str(e))); continue

        new_name = f'{idx}.png' if rename else fname
        dst = os.path.join(out_dir, new_name)
        imwrite_cn(dst, out)

        # 磁盘回读验证: 写盘一致性 + bbox 区域与原图必须明显不同(确保克隆生效)
        back = imread_cn(dst)
        d_rw = float(np.abs(back.astype(np.float32) - out.astype(np.float32)).mean())
        bx0, by0, bx1, by1 = bbox
        d_org = float(np.abs(back[by0:by1 + 1, bx0:bx1 + 1].astype(np.float32)
                             - img[by0:by1 + 1, bx0:bx1 + 1].astype(np.float32)).mean())
        if d_rw > 1.0:
            bad.append((fname, 'write/read mismatch'))
        if d_org < 3.0:
            bad.append((fname, f'clone weak (diff={d_org:.1f})'))
        mapping.append((fname, new_name))
        print(f'[{idx}/{len(files)}] {fname} -> {new_name}  d_bbox={d_org:.1f}')

    if rename:
        csv_path = os.path.join(out_dir, '重命名对照表.csv')
        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
            wtr = csv.writer(f)
            wtr.writerow(['原文件名', '新文件名'])
            wtr.writerows(mapping)
        print(f'对照表: {csv_path}')

    if bad:
        print('失败/异常:', bad)
        sys.exit(2)
    print(f'全部 {len(mapping)} 张处理完成并验证通过')


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--src', required=True)
    ap.add_argument('--out', default=None)
    ap.add_argument('--rename', action='store_true')
    ap.add_argument('--margin', type=int, default=7)
    a = ap.parse_args()
    out = a.out or os.path.join(a.src, '去水印')
    process_folder(a.src, out, a.rename, a.margin)
