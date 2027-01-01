#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""自动发版脚本（维护者工具，不随技能包分发）。

每次改完技能内容后运行本脚本，自动完成：
  1. SKILL.md 版本号自动递增（patch / minor / major，默认 patch，禁止手改复用旧版本）
  2. README.md 「## 版本」记录自动插入新条目
  3. 同步技能文件到本地插件副本，并更新 .codebuddy-plugin/plugin.json 的 version
  4. 重新打包：taobao-photo-listing-suite-v<新版本>.zip（扁平结构，根目录 SKILL.md）
  5. 重新打包插件包：taobao-photo-listing-suite-plugin.zip
  6. 清理输出目录里旧的 v*.zip
  7. 校验新包内 SKILL.md 的 YAML frontmatter
  8. 可选 --push：git commit + tag + push，并创建 GitHub Release（gh）

用法：
  python scripts/release.py --note "本次变更说明"
  python scripts/release.py --note "新增功能" --level minor --push
  python scripts/release.py --note "试跑" --dry-run
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import zipfile

EXCLUDE_DIRS = {".git", "__pycache__", "docs"}
EXCLUDE_FILES = {"release.py"}
ZIP_SKIP_SUFFIX = ".pyc"


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def parse_version(skill_md_text):
    m = re.search(r"^version:\s*([0-9]+\.[0-9]+\.[0-9]+)\s*$", skill_md_text, re.M)
    if not m:
        raise SystemExit("未在 SKILL.md frontmatter 找到 version: x.y.z")
    return m.group(1)


def bump_version(ver, level):
    major, minor, patch = (int(x) for x in ver.split("."))
    if level == "major":
        return f"{major + 1}.0.0"
    if level == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def update_skill_md(root, new_version):
    path = os.path.join(root, "SKILL.md")
    text = read_text(path)
    new_text, n = re.subn(
        r"^version:\s*[0-9]+\.[0-9]+\.[0-9]+\s*$",
        f"version: {new_version}",
        text,
        count=1,
        flags=re.M,
    )
    if n != 1:
        raise SystemExit("SKILL.md 版本号替换失败")
    write_text(path, new_text)


def update_readme(root, new_version, note):
    path = os.path.join(root, "README.md")
    if not os.path.exists(path):
        return
    text = read_text(path)
    line = f"- **{new_version}**：{note}"
    # 若已有同版本条目则替换，否则插入到「## 版本」下首条之前
    same = re.search(r"^- \*\*" + re.escape(new_version) + r"\*\*：.*$", text, re.M)
    if same:
        text = text[: same.start()] + line + text[same.end():]
    else:
        m = re.search(r"(## 版本\s*\n\n)", text)
        if m:
            text = text[: m.end()] + line + "\n" + text[m.end():]
        else:
            text = text.rstrip("\n") + f"\n\n## 版本\n\n{line}\n"
    write_text(path, text)


def iter_skill_files(root, include_release_script=False):
    """遍历技能文件（排除 .git / __pycache__ / docs / 本发版脚本）。"""
    for cur, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
        for f in sorted(files):
            if f.endswith(ZIP_SKIP_SUFFIX):
                continue
            rel = os.path.relpath(os.path.join(cur, f), root).replace("\\", "/")
            if not include_release_script and rel in {f"scripts/{x}" for x in EXCLUDE_FILES}:
                continue
            yield f, rel, os.path.join(cur, f)


def sync_plugin_copy(root, plugin_root, new_version):
    """同步技能到插件副本并更新 plugin.json。返回 plugin.json 路径或 None。"""
    if not plugin_root or not os.path.isdir(plugin_root):
        return None
    m = re.search(r"^name:\s*(\S+)\s*$", read_text(os.path.join(root, "SKILL.md")), re.M)
    skill_name = m.group(1) if m else os.path.basename(os.path.normpath(root))
    dest = os.path.join(plugin_root, "skills", skill_name)
    # 清掉旧的技能副本再全量拷贝，避免残留
    if os.path.isdir(dest):
        shutil.rmtree(dest)
    os.makedirs(dest, exist_ok=True)
    for _, rel, full in iter_skill_files(root):
        dst = os.path.join(dest, rel.replace("/", os.sep))
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(full, dst)
    pj = os.path.join(plugin_root, ".codebuddy-plugin", "plugin.json")
    if os.path.exists(pj):
        data = json.loads(read_text(pj))
        data["version"] = new_version
        write_text(pj, json.dumps(data, ensure_ascii=False, indent=2) + "\n")
        return pj
    return None


def pack_skill_zip(root, out_dir, new_version):
    out = os.path.join(out_dir, f"taobao-photo-listing-suite-v{new_version}.zip")
    if os.path.exists(out):
        os.remove(out)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for _, rel, full in iter_skill_files(root):
            z.write(full, rel)
    return out


def pack_plugin_zip(plugin_root, out_dir):
    if not plugin_root or not os.path.isdir(plugin_root):
        return None
    out = os.path.join(out_dir, "taobao-photo-listing-suite-plugin.zip")
    if os.path.exists(out):
        os.remove(out)
    top = os.path.basename(os.path.normpath(plugin_root))
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for cur, dirs, files in os.walk(plugin_root):
            dirs[:] = sorted(d for d in dirs if d not in EXCLUDE_DIRS)
            for f in sorted(files):
                if f.endswith(ZIP_SKIP_SUFFIX):
                    continue
                full = os.path.join(cur, f)
                rel = os.path.join(top, os.path.relpath(full, plugin_root)).replace("\\", "/")
                z.write(full, rel)
    return out


def cleanup_old_skill_zips(out_dir, keep_name):
    removed = []
    if not os.path.isdir(out_dir):
        return removed
    for name in os.listdir(out_dir):
        if re.match(r"^taobao-photo-listing-suite-v[0-9]+\.[0-9]+\.[0-9]+\.zip$", name) and name != keep_name:
            os.remove(os.path.join(out_dir, name))
            removed.append(name)
    return removed


def validate_zip_yaml(zip_path):
    with zipfile.ZipFile(zip_path) as z:
        names = z.namelist()
        if "SKILL.md" not in names:
            raise SystemExit("发布包根目录缺少 SKILL.md")
        text = z.read("SKILL.md").decode("utf-8")
        fm = text.split("---")[1] if text.startswith("---") else ""
        try:
            import yaml  # type: ignore

            data = yaml.safe_load(fm)
            if not isinstance(data, dict):
                raise SystemExit("frontmatter 解析结果不是字典")
            for k in ("name", "display_name", "display_name_en", "description", "description_zh", "description_en", "version"):
                if not data.get(k):
                    raise SystemExit(f"frontmatter 缺少字段：{k}")
            return data["version"], names
        except ImportError:
            if "version:" not in fm:
                raise SystemExit("frontmatter 缺少 version")
            return None, names


def run(cmd, cwd=None, check=True):
    print("  $", " ".join(cmd))
    r = subprocess.run(cmd, cwd=cwd)
    if check and r.returncode != 0:
        raise SystemExit(f"命令失败（exit {r.returncode}）：{' '.join(cmd)}")
    return r.returncode


def git_push(root, new_version, note, zip_path):
    run(["git", "add", "-A"], cwd=root)
    status = subprocess.run(["git", "status", "--porcelain"], cwd=root, capture_output=True, text=True)
    if status.stdout.strip():
        run(["git", "commit", "-m", f"release: v{new_version} — {note}"], cwd=root)
    else:
        print("  （无待提交改动）")
    run(["git", "tag", "-a", f"v{new_version}", "-m", f"v{new_version} {note}"], cwd=root, check=False)
    run(["git", "push", "origin", "HEAD"], cwd=root)
    run(["git", "push", "origin", f"v{new_version}"], cwd=root, check=False)
    # GitHub Release（gh CLI，失败不阻断本地结果）
    if shutil.which("gh") and zip_path:
        run(["gh", "release", "create", f"v{new_version}", os.path.basename(zip_path),
             "-t", f"v{new_version} {note}",
             "-n", f"## 更新\n- {note}", "--latest"], cwd=os.path.dirname(zip_path), check=False)


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    default_root = os.path.dirname(here)

    ap = argparse.ArgumentParser(description="taobao-photo-listing-suite 自动发版")
    ap.add_argument("--note", required=True, help="本次变更说明（写入 README 版本记录与 git/Release 说明）")
    ap.add_argument("--level", choices=["patch", "minor", "major"], default="patch", help="升级级别，默认 patch")
    ap.add_argument("--skill-root", default=default_root, help="技能根目录（默认脚本上级目录）")
    ap.add_argument("--plugin-root", default=os.path.join(os.path.expanduser("~"), ".workbuddy", "plugins",
                                                          "marketplaces", "workbuddy-plugins-local",
                                                          "taobao-photo-listing-suite"),
                    help="本地插件目录（默认 ~/.workbuddy/plugins/marketplaces/workbuddy-plugins-local/taobao-photo-listing-suite）")
    ap.add_argument("--out", default=os.getcwd(), help="发布包输出目录（默认当前目录）")
    ap.add_argument("--push", action="store_true", help="推送 git 与 GitHub Release")
    ap.add_argument("--dry-run", action="store_true", help="只打印计划，不写文件")
    args = ap.parse_args()

    root = os.path.abspath(args.skill_root)
    out_dir = os.path.abspath(args.out)
    plugin_root = os.path.abspath(args.plugin_root) if args.plugin_root and os.path.isdir(args.plugin_root) else None
    skill_md = os.path.join(root, "SKILL.md")
    if not os.path.exists(skill_md):
        raise SystemExit(f"找不到 {skill_md}")

    old_ver = parse_version(read_text(skill_md))
    new_ver = bump_version(old_ver, args.level)
    print(f"技能根目录: {root}")
    print(f"版本升级: {old_ver} -> {new_ver}（{args.level}）")

    if args.dry_run:
        print("dry-run：不写任何文件。")
        return

    # 1) SKILL.md
    update_skill_md(root, new_ver)
    # 2) README.md
    update_readme(root, new_ver, args.note)
    # 3) 插件副本
    pj = sync_plugin_copy(root, plugin_root, new_ver)
    print(f"插件副本同步: {os.path.join(plugin_root, 'skills', os.path.basename(root)) if plugin_root else '无'}")
    print(f"plugin.json 更新: {pj or '无'}")
    # 4) 打包
    os.makedirs(out_dir, exist_ok=True)
    zip_path = pack_skill_zip(root, out_dir, new_ver)
    plugin_zip = pack_plugin_zip(plugin_root, out_dir)
    # 5) 校验
    checked_ver, names = validate_zip_yaml(zip_path)
    # 6) 清理旧包
    removed = cleanup_old_skill_zips(out_dir, os.path.basename(zip_path))

    print(f"技能包: {zip_path} ({os.path.getsize(zip_path)} bytes, {len(names)} 文件, YAML 校验通过 v={checked_ver})")
    if plugin_zip:
        with zipfile.ZipFile(plugin_zip) as z:
            print(f"插件包: {plugin_zip} ({os.path.getsize(plugin_zip)} bytes, {len(z.namelist())} 文件)")
    if removed:
        print("清理旧包:", ", ".join(removed))

    if args.push:
        git_push(root, new_ver, args.note, zip_path)
        print(f"已推送 git 与 Release v{new_ver}")


if __name__ == "__main__":
    main()
