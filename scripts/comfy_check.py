#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""探测本地 ComfyUI 是否可用。只读探测，不提交任何任务。

用法：python comfy_check.py [url]
环境变量 COMFYUI_URL 可覆盖默认 http://127.0.0.1:8188。
输出 JSON：reachable、version、checkpoints 等。
"""

import json
import os
import sys
import urllib.request


def get(url, timeout=5):
    with urllib.request.urlopen(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def main():
    base = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("COMFYUI_URL", "http://127.0.0.1:8188")).rstrip("/")
    report = {"url": base, "reachable": False}
    try:
        stats = get(base + "/system_stats")
        report["reachable"] = True
        report["version"] = stats.get("system", {}).get("comfyui_version", "unknown")
        report["python"] = stats.get("system", {}).get("python_version", "")
        try:
            info = get(base + "/object_info", timeout=15)
            ckpts = info.get("CheckpointLoaderSimple", {}).get("input", {}).get("required", {}).get("ckpt_name", [[]])[0]
            report["checkpoints"] = ckpts
            report["samplers"] = info.get("KSampler", {}).get("input", {}).get("required", {}).get("sampler_name", [[]])[0]
        except Exception as exc:
            report["checkpoints"] = []
            report["warning"] = f"object_info 读取失败：{exc}"
    except Exception as exc:
        report["error"] = str(exc)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["reachable"] else 1


if __name__ == "__main__":
    sys.exit(main())
