#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""向本地 ComfyUI 提交图生图任务并下载结果。零 WorkBuddy 积分。

用法：
  python comfy_img2img.py --workflow <模板.json> --image <实拍原图> \
      --prompt "<正向提示词>" [--negative "text, watermark"] \
      [--width 1024] [--height 1024] [--seed 1] \
      [--out <输出目录>] [--name <文件名>] [--timeout 600]

模板 JSON 为 ComfyUI「API 格式」工作流（UI 里 Workflow > Export (API) 导出），
支持占位符：字符串 {{PROMPT}} / {{NEGATIVE}} / {{IMAGE}}，
数值 -1 的 width / height / seed 字段会被参数替换。
仅依赖 Python 标准库。
"""

import argparse
import json
import os
import random
import sys
import time
import urllib.request
import urllib.error
import uuid


def http_json(url, payload=None, timeout=30):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def upload_image(base, path):
    boundary = uuid.uuid4().hex
    fname = os.path.basename(path)
    with open(path, "rb") as f:
        content = f.read()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="image"; filename="{fname}"\r\n'
        f"Content-Type: application/octet-stream\r\n\r\n"
    ).encode("utf-8") + content + f"\r\n--{boundary}--\r\n".encode("utf-8")
    req = urllib.request.Request(
        base + "/upload/image", data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        r = json.loads(resp.read().decode("utf-8", "replace"))
    sub = r.get("subfolder", "")
    return f"{sub}/{r['name']}" if sub else r["name"]


def patch_workflow(wf, args, uploaded_name):
    for node in wf.values():
        inputs = node.get("inputs", {})
        for k, v in list(inputs.items()):
            if v == "{{PROMPT}}":
                inputs[k] = args.prompt
            elif v == "{{NEGATIVE}}":
                inputs[k] = args.negative
            elif v == "{{IMAGE}}":
                inputs[k] = uploaded_name
            elif v == -1 and k == "width":
                inputs[k] = args.width
            elif v == -1 and k == "height":
                inputs[k] = args.height
            elif v == -1 and k == "seed":
                inputs[k] = args.seed
    return wf


def find_save_image_nodes(wf):
    return [nid for nid, node in wf.items()
            if node.get("class_type", "").lower().startswith("saveimage")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workflow", required=True)
    ap.add_argument("--image", required=True)
    ap.add_argument("--prompt", required=True)
    ap.add_argument("--negative", default="text, watermark, lowres, extra objects")
    ap.add_argument("--width", type=int, default=1024)
    ap.add_argument("--height", type=int, default=1024)
    ap.add_argument("--seed", type=int, default=-1)
    ap.add_argument("--out", default=".")
    ap.add_argument("--name", default=None)
    ap.add_argument("--timeout", type=int, default=600)
    ap.add_argument("--url", default=None)
    args = ap.parse_args()

    base = (args.url or os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")).rstrip("/")
    seed = args.seed if args.seed >= 0 else random.randint(1, 2**31)

    with open(args.workflow, encoding="utf-8") as f:
        wf = json.load(f)
    if not find_save_image_nodes(wf):
        print(json.dumps({"error": "模板中没有 SaveImage 节点"}, ensure_ascii=False))
        return 2

    uploaded = upload_image(base, args.image)
    wf = patch_workflow(wf, args, uploaded)
    res = http_json(base + "/prompt", {"prompt": wf, "client_id": uuid.uuid4().hex})
    prompt_id = res.get("prompt_id")
    if not prompt_id:
        print(json.dumps({"error": f"/prompt 未返回 prompt_id: {res}"}, ensure_ascii=False))
        return 2

    deadline = time.time() + args.timeout
    history = {}
    while time.time() < deadline:
        history = http_json(f"{base}/history/{prompt_id}", timeout=30)
        if prompt_id in history:
            entry = history[prompt_id]
            status = entry.get("status", {})
            if status.get("status_str") == "error":
                print(json.dumps({"error": "工作流执行出错", "messages": status.get("messages", [])[-3:]}, ensure_ascii=False))
                return 3
            outputs = entry.get("outputs", {})
            imgs = []
            for node_out in outputs.values():
                imgs.extend(node_out.get("images", []))
            if imgs:
                os.makedirs(args.out, exist_ok=True)
                ext = os.path.splitext(imgs[0].get("filename", ""))[1] or ".png"
                out_name = (args.name or os.path.splitext(os.path.basename(args.image))[0]) + ext
                out_path = os.path.join(args.out, out_name)
                sub = imgs[0].get("subfolder", "")
                typ = imgs[0].get("type", "output")
                view = f"{base}/view?filename={urllib.request.quote(imgs[0]['filename'])}&subfolder={urllib.request.quote(sub)}&type={typ}"
                with urllib.request.urlopen(view, timeout=120) as resp, open(out_path, "wb") as f:
                    f.write(resp.read())
                print(json.dumps({
                    "ok": True, "engine": "comfyui", "seed": seed,
                    "output": os.path.abspath(out_path),
                    "size": os.path.getsize(out_path),
                }, ensure_ascii=False))
                return 0
        time.sleep(2)

    print(json.dumps({"error": f"超时 {args.timeout}s，prompt_id={prompt_id}"}, ensure_ascii=False))
    return 4


if __name__ == "__main__":
    sys.exit(main())
