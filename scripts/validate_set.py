#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""只读机械验收：检查淘宝套图的文件、尺寸/比例、白底与策划卡门禁。

不生成、不修改、不合成任何图像像素。仅输出 JSON 报告到 stdout 与 work/机械验收.json。
用法：python validate_set.py <job_dir>
"""

import json
import os
import sys
from pathlib import Path

DEFAULT_SLOTS = [
    ("01_干净主图.png", "clean_main"),
    ("02_场景图.png", "scene"),
    ("03_细节图.png", "detail"),
    ("04_卖点尺寸图.png", "benefit_or_size"),
    ("05_纯白底多角度图.png", "clean_white"),
]

MIN_SIDE = 800
WHITE_THRESHOLD = 245
WHITE_RATIO_MIN = 0.95


def read_text(path):
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ""


def check_white_border(img):
    """采样外边框 2% 环带，返回近白像素比例。"""
    try:
        from PIL import Image
    except ImportError:
        return None
    rgb = img.convert("RGB")
    w, h = rgb.size
    band = max(2, int(min(w, h) * 0.02))
    px = rgb.load()
    total = 0
    white = 0
    for y in range(h):
        for x in range(w):
            if x < band or x >= w - band or y < band or y >= h - band:
                total += 1
                r, g, b = px[x, y]
                if r >= WHITE_THRESHOLD and g >= WHITE_THRESHOLD and b >= WHITE_THRESHOLD:
                    white += 1
    return round(white / total, 4) if total else 0.0


def find_slot_file(out_dir, filename):
    """按逻辑名在 png/jpg/jpeg 中查找实际图位文件。"""
    stem = Path(filename).stem
    for ext in (".png", ".jpg", ".jpeg"):
        p = out_dir / (stem + ext)
        if p.exists():
            return p
    return None


def main():
    if len(sys.argv) < 2:
        print(json.dumps({"error": "usage: python validate_set.py <job_dir>"}, ensure_ascii=False))
        return 2
    job = Path(sys.argv[1]).resolve()
    out_dir = job / "output"
    work_dir = job / "work"
    report = {"job_dir": str(job), "blockers": [], "warnings": [], "slots": [], "policy": {}}

    try:
        from PIL import Image
        has_pil = True
    except ImportError:
        has_pil = False
        report["warnings"].append("Pillow 未安装：跳过尺寸/白底像素检查，仅执行文件与文本门禁检查。")

    for filename, role in DEFAULT_SLOTS:
        p = find_slot_file(out_dir, filename)
        item = {"slot": filename, "role": role, "exists": p is not None}
        if p is None:
            report["blockers"].append(f"缺少图位：{filename}")
            report["slots"].append(item)
            continue
        item["bytes"] = p.stat().st_size
        if has_pil:
            try:
                with Image.open(p) as img:
                    w, h = img.size
                    item["size"] = [w, h]
                    item["format"] = img.format
                    if min(w, h) < MIN_SIDE:
                        report["blockers"].append(f"{filename} 最短边 {min(w,h)} < {MIN_SIDE}")
                    if abs(w - h) / max(w, h) > 0.02:
                        report["blockers"].append(f"{filename} 非 1:1 比例：{w}x{h}")
                    if role in ("clean_main", "clean_white"):
                        ratio = check_white_border(img)
                        item["white_border_ratio"] = ratio
                        if ratio is not None and ratio < WHITE_RATIO_MIN:
                            report["blockers"].append(
                                f"{filename} 白底边框近白比例 {ratio} < {WHITE_RATIO_MIN}，请核对是否纯白底"
                            )
            except Exception as exc:
                report["blockers"].append(f"{filename} 无法解析图像：{exc}")
        report["slots"].append(item)

    fact = read_text(work_dir / "商品事实卡.md")
    if "policy_status：VERIFIED_CURRENT" in fact:
        report["policy"]["status"] = "VERIFIED_CURRENT"
    else:
        report["policy"]["status"] = "UNVERIFIED"
        report["blockers"].append("政策核验状态不是 VERIFIED_CURRENT：仅可标为设计预览，禁止直接发布")

    plan = read_text(work_dir / "逐图策划卡.md")
    for token in ("PLACEHOLDER", "BLOCKED", "TODO"):
        if token in fact or token in plan:
            report["warnings"].append(f"事实卡或策划卡中出现 {token}，请确认未进入客户可见内容")

    for slot_key, label in (("01_干净主图", "01_干净主图"), ("05_纯白底多角度图", "05_纯白底多角度图")):
        idx = plan.find(label)
        if idx >= 0:
            block = plan[idx:idx + 900]
            if "T:NONE" not in block or "组件:NONE" not in block:
                report["blockers"].append(f"{label} 策划卡未声明 T:NONE / 组件:NONE")
        elif plan:
            report["warnings"].append(f"策划卡中未找到 {label} 块，请人工核对干净主图无文字与组件")

    report["publishable"] = len(report["blockers"]) == 0
    report["conclusion"] = "验收通过（仍需人工视觉复核）" if report["publishable"] else "设计预览，禁止直接发布 / 失败待返工"

    work_dir.mkdir(parents=True, exist_ok=True)
    (work_dir / "机械验收.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["publishable"] else 1


if __name__ == "__main__":
    sys.exit(main())
