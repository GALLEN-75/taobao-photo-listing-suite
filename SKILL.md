---
name: taobao-photo-listing-suite
display_name: 淘宝实拍图到上架套图
display_name_en: Taobao Photo Listing Suite
description: 本技能用于把自主拍摄的商品照片按淘宝/天猫规范转化为可上架的整套商品视觉与上架资料——内置实拍图批量去水印（泊松纹理克隆），生成干净主图、纯白底图、场景图、细节图、卖点/尺寸图、详情长图、标题卖点与 CSV 数据包交接，生图优先走本地 ComfyUI（零积分）自动回落内置生图；当用户发来实拍商品照并提到淘宝主图、白底图、场景图、细节图、电商套图、去水印、上架淘宝或商品发布时使用，实际向店铺提交须经用户明确确认。
description_zh: 把自主拍摄的商品照片按淘宝/天猫规范转化为可上架的整套商品视觉与上架资料：批量去水印、生成主图/白底图/场景图/细节图/卖点图、只读验收、上架 CSV 数据包交接；生图优先本地 ComfyUI 零积分，自动回落内置生图。当用户发来实拍商品照并提到淘宝主图、电商套图、去水印或上架淘宝时使用。
description_en: Turn self-shot product photos into a Taobao/Tmall-compliant listing image set and publishing materials: batch watermark removal, hero/white-bg/scene/detail/selling-point images, read-only QA checks, and listing CSV handoff. Prefers local ComfyUI (zero credits) with automatic fallback to built-in image generation. Triggers when the user sends product photos and mentions Taobao hero images, e-commerce image sets, watermark removal, or listing on Taobao.
agent_created: true
version: 1.2.1
allowed-tools: Read, Write, Edit, Bash, ViewImage, ToolSearch, DeferExecuteTool
---

# 淘宝实拍图 → 上架套图（主图 / 白底图 / 场景图 / 细节图 / 上架交接）

把实拍商品照变成一套按购买决策顺序推进、商品身份稳定、可核对可上架的淘宝图片组，并生成上架资料包。核心不是"照片加标题"，而是**事实准确 + 平台合规 + 三秒可读**。

## 适用与边界

- 输入：一张或多张自主拍摄的真实商品照片；可选 SKU 参数、包装清单、品牌规范、目标风格。
- 输出：默认 5 张 1:1 主图位（干净主图、场景图、细节图、卖点/尺寸图、纯白底多角度图）+ 按需 750px 宽详情长图 + 标题/卖点/描述 + 上架 CSV 数据包与检查清单。
- 图片生成按引擎优先级执行：① **本地 ComfyUI 优先**（不耗 WorkBuddy 积分）：先用 `scripts/comfy_check.py` 探测 `COMFYUI_URL`（默认 `http://127.0.0.1:8188`），可达则用 `scripts/comfy_img2img.py` + `assets/comfyui_workflow_img2img.json` 提交图生图（配置见 `references/comfyui-setup.md`）；② 探测失败或提交连续 2 次失败时，**回落内置 ImageGen**（传实拍原图作参考，约每张 5–10 积分）；③ 用户另有火山方舟 ARK_API_KEY 时按其配置。实际使用的引擎须记入 `work/验收报告.md`。**不强绑定任何第三方付费 API**。
- 本技能**只做上架资料交接**，不自动登录、不自动提交店铺；用户明确要求发布且本机已安装上传技能（如 `publish2026`，需 ego lite 浏览器）时交接执行；未安装时输出数据包与检查清单，由用户自行上传。
- 禁止脚本排版、HTML/Canvas 绘图、程序化尺寸线、后期叠字、像素拼贴；文字与画面元素须由图像模型在同一完整画面中生成，或用图像模型对整图编辑。只读校验脚本允许存在。

## 强制流程（按顺序执行，不跳过确认节点）

### 1. 收图、建 job 目录与商品事实卡

1. 为本次任务建立独立目录：`<商品名>_淘宝套图/`（含 `refs/`、`output/`、`work/`）。
2. 实际查看每一张原图（ViewImage），记录轮廓、材质观感、色号、Logo、包装印刷文字、随附部件与拍摄角度。
3. **去水印预处理**（并入自 poisson-watermark-erase）：发现实拍图带右下角半透明文字水印（如「豆包AI生成」）时，先跑 `python scripts/poisson_erase.py --src "<图片文件夹>" --rename` 本地去除（零积分、不改原图），目检无残留后再把干净图作为 `refs/` 源；细节见 `references/watermark-preprocess.md`。带水印残影的图不得作为图生图参考。
4. 按 `assets/fact-card-template.md` 填写三层事实：**可见外观 / 已确认属性 / 未知项**，并建立"声明与证据四态台账"（`CONFIRMED / CONDITIONAL / PLACEHOLDER / BLOCKED`）。
5. 不重复询问从清晰照片可可靠识别的信息；尺寸、材质、性能、认证、销量、包装数量一律不猜测，缺失即标 `BLOCKED` 或询问用户。

### 2. 首轮确认与政策核验

第一轮一次性给出 2～3 个选项并标注推荐项，请用户逐项确认（用户明确回复"全部按推荐"亦可）：

1. 目标平台：淘宝 / 天猫 / 两者，及具体类目。
2. 图片语言与单位体系（默认简体中文 + cm/kg/ml 等国内常用单位）。
3. 视觉风格（自然实拍 / 简约棚拍 / 生活方式场景）。

确认后回显一行摘要，并读取 `references/taobao-image-rules.md`，在事实卡中登记 `platform_taobao_category`、`policy_source`、`policy_checked_at`、`policy_status`；未核验或类目不明时只可交付"设计预览，禁止直接发布"，不得标记为发布候选。官方核验入口：`https://rule.taobao.com/`、`https://sell.taobao.com/`、`https://rulesale.tmall.com/`。

### 3. 图位规划与逐图策划卡

读取 `references/shot-plan.md`，按默认 5 图位（或用户指定数量与顺序）输出有序镜头表，每张图明确：

- 唯一主决策任务（一个购买问题）与 `claim_id` 证据来源；
- 商品位置/占比/视角、文字区、证据区、留白与视觉重心；
- 干净主图与纯白底图的 `T:NONE / E:NONE / 组件:NONE`（原生包装印刷文字除外）；
- 短文案逐字稿（营销图主标题 4～10 汉字、副标题 6～14 汉字，移动端 180～240px 缩略图下可读）与 `allowed_text_exact` 白名单。

把镜头表展示给用户确认后再进入生成。文案放不下时先压缩语义或重构版式，不得等比缩小全部文字。

### 4. 逐张图生图（双引擎）

1. **引擎探测**：每次任务开始先跑 `python scripts/comfy_check.py`；输出 `reachable:true` 即走本地 ComfyUI（零积分），否则回落内置 ImageGen 并在验收报告标注引擎。
2. ComfyUI 路径：逐张调用 `python scripts/comfy_img2img.py --workflow assets/comfyui_workflow_img2img.json --image <实拍原图> --prompt "<策划卡提示词>" --width 1024 --height 1024 --out <output 目录> --name <图位名>`；提示词照用策划卡文案（正向提示词），负面提示词默认「text, watermark, lowres, extra objects」。用户导出了更复杂的工作流模板时以 `--workflow` 指定。单张失败重试 1 次，连续 2 次失败即回落 ImageGen 并记录原因。
3. ImageGen 回落路径：逐张调用内置图生图；每次一张，以实拍原图作身份参考，保持结构、色号、Logo、数量、包装一致。
4. 生成后用 ViewImage 实际查看成图，对照原图核查商品身份、文字逐字正确性、数量与道具是否被误认作随附物。
5. 每个图位默认生成一次；无重大问题直接交付，不因细微纹理或轻微光色差反复重做。错字/乱码/数字错误只能通过图像模型重新生成或整图编辑修正；连续无法逐字准确时，标记"设计预览，不具备发布资格"，禁止脚本补字。
6. 详情长图：各信息模块由图像模型整图生成，按淘宝约 750px 宽度纵向拼接；不把模块拼接当作像素合成或后期叠字。

### 5. 只读机械验收

运行 `python scripts/validate_set.py <job_dir>`（仅检查文件存在、尺寸/比例、白底 RGB、命名与策划卡门禁，不生成或修改图像像素；依赖 Pillow 时可用，未安装则退化为文件与元数据检查）。结合人工视觉复核，输出每张图的通过项与问题项。

### 6. 打包交付

在 `<商品名>_淘宝套图/` 输出：

- `output/01_干净主图.png`、`02_场景图.png`、`03_细节图.png`、`04_卖点尺寸图.png`、`05_纯白底多角度图.png`（及独立 `白底图.png` 副本）；
- `output/详情长图.png`（按需）与 `预览.html`（本地图片引用，只读展示）；
- `work/商品事实卡.md`、`work/逐图策划卡.md`、`work/验收报告.md`；
- `上架文案.md`（标题、卖点、描述、关键词）与 `上架数据包.csv`（按 `references/listing-handoff.md` 生成，字段以本机已安装的上传技能模板为准（未安装时按通用淘宝助理 CSV 格式））。

### 7. 上架交接门禁

1. 上架前检查：政策核验状态、干净主图文字/组件计数为 0、SKU 与包装一致、无 `PLACEHOLDER`/`BLOCKED` 声明、无平台徽章/销量/伪认证/绝对化用语。任一项未通过 → 标为"设计预览，禁止直接发布"。
2. 明确告知用户交付内容并询问是否执行上传；**只有用户明确确认后**，且本机已安装上传技能（如 `publish2026`）时，按 `references/listing-handoff.md` 交接执行；未安装则提供数据包与手动上传指引。绝不静默提交、不代填店铺账号密码、不读取凭证文件。

## 红线（任一命中即不得标为发布候选）

- 干净主图/白底图出现营销文字、促销角标、水印、边框、色块、尺寸线、拼贴或不属于实物的道具与赠品。
- 编造尺寸、材质、认证、销量、好评、排名、医疗/健康/绝对安全功效，或仿造竞品与平台徽章。
- 用脚本叠字、程序化绘图或像素合成替代图像模型生成；用"设计预览"冒充"可发布"。
- 未经用户确认自动上传店铺，或为绕过校验读取/外传账号凭证。

## 来源与适配说明

本技能的能力框架综合自 GitHub 开源项目：`diaoyudao100/generate-cn-ecommerce-images`（中国电商套图与淘宝规则分支）、`jidouqie/picvero`（实拍照片自动按款归类与整套交付）、`KrisWuli006/ecommerce-product-image-skill`（分镜与事实边界），并衔接可选的本机上传能力（如 `publish2026`，未安装时降级为数据包交接）。相对原项目做了两处本地化改造：生图引擎解耦为当前会话可用的图生图能力（不强绑火山方舟 API），以及补齐淘宝上架 CSV 与 SKU 图交接检查。
