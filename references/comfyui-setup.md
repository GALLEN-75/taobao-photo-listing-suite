# ComfyUI 本地生图配置说明

本地引擎不消耗 WorkBuddy 积分，速度与质量取决于你本机的显卡与模型。技能按「ComfyUI 优先 → 内置 ImageGen 回落」自动路由。

## 1. 安装与启动 ComfyUI

1. 安装：从 https://github.com/comfyanonymous/ComfyUI 获取（建议便携版或 `pip install comfyui` 均可）。
2. 启动（默认端口 8188）：
   ```
   python main.py --listen 127.0.0.1 --port 8188
   ```
   其他端口时设置环境变量：`set COMFYUI_URL=http://127.0.0.1:8188`（Windows）。
3. 模型：把图生图用的 checkpoint（SDXL / Flux / 国产生图模型均可）放入 `ComfyUI/models/checkpoints/`。
4. 验证：浏览器打开 `http://127.0.0.1:8188` 能正常加载界面。

## 2. 技能如何使用它

- 每次生成前，技能先运行 `scripts/comfy_check.py` 探测。输出 `reachable:true` 且 `checkpoints` 非空即走本地；否则自动回落内置 ImageGen（每张约 5–10 积分）。
- 提交用 `scripts/comfy_img2img.py`：上传实拍原图 → 用模板工作流做图生图 → 轮询完成后自动下载到 `output/`。

## 3. 默认模板 `assets/comfyui_workflow_img2img.json`

最小可用图生图链路：LoadImage → ImageScale(1024²) → VAE Encode → KSampler(denoise 0.55) → VAE Decode → SaveImage。占位符由脚本自动替换：

| 占位符 | 替换为 |
| --- | --- |
| `{{PROMPT}}` | 策划卡提示词（正向） |
| `{{NEGATIVE}}` | 「text, watermark, lowres, extra objects」或 `--negative` |
| `{{IMAGE}}` | 上传后的实拍原图文件名 |
| `-1` 的 width / height / seed | 命令行参数 |

**checkpoint 占位符**：模板里 `{{CHECKPOINT}}` 不会被脚本替换——首次使用前把它改成 `comfy_check.py` 列出的某个 ckpt 文件名（如 `"sd_xl_base_1.0.safetensors"`）。留空或找不到时任务会报错，此时按错误信息修改。

## 4. 使用你自己导出的工作流（推荐）

ComfyUI 界面里搭好图生图流程后，菜单 **Workflow → Export (API)** 导出 JSON，然后：

1. 把需要由技能控制的字段值改成占位符（正向提示词 `{{PROMPT}}`、LoadImage 的 image `{{IMAGE}}`、负向 `{{NEGATIVE}}`；width/height/seed 改 `-1`）。
2. 保存到任意路径，生成时 `--workflow` 指向它即可，覆盖默认模板。
3. 多张参考图的进阶玩法：复制 LoadImage 节点并各接一个 IPAdapter / ControlNet，技能只替换第一个 `{{IMAGE}}`，其余可预置固定文件名。

## 5. 参数建议（商品图）

- `denoise` 0.45–0.6：保持商品身份最强；文字图（02/03/04）中文渲染依赖模型能力，若本地模型中文文字出错率高，可让这几张回落 ImageGen（临时把模板换掉或手动指定引擎）。
- 分辨率 1024×1024，出图后技能按淘宝规范放大到 1920×1920 的流程不变。
- 步数 24–32、CFG 5–7、dpmpp_2m + karras 为通用稳妥组合。

## 6. 故障排查

| 现象 | 处理 |
| --- | --- |
| `reachable:false` | 确认 ComfyUI 已启动、端口正确、防火墙未拦截 |
| checkpoint 报错 | 用 `comfy_check.py` 核对 `checkpoints` 列表，改模板 `{{CHECKPOINT}}` |
| 长时间超时 | 加大 `--timeout`；Flux 等大模型在低端显卡上单张可能 >10 分钟 |
| 中文文字乱码 | 该张改用 ImageGen 回落；或本地换支持中文渲染的模型/加 LoRA |
