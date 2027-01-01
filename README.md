# 淘宝实拍图到上架套图（taobao-photo-listing-suite）

<p align="center"><img src="docs/banner.jpg" alt="淘宝实拍图到上架套图" width="100%"></p>

把自主拍摄的电商商品照片，按淘宝/天猫规范转化为**可上架的整套商品视觉与上架资料**——内置实拍图批量去水印，生图优先走本地 ComfyUI（零积分），并补齐 CSV 上架数据包交接。核心不是"照片加标题"，而是**事实准确 + 平台合规 + 三秒可读**。

## 功能一览

| 能力 | 说明 |
| --- | --- |
| 🧹 批量去水印 | 自体纹理泊松克隆（OpenCV seamlessClone）去除右下角半透明文字水印（如「豆包AI生成」），保留木纹/织物等原纹理，无鬼影无糊斑，全程本地、不改原图 |
| 🖼 规范套图 | 默认 5 张 1:1 图位：干净主图、场景图、细节图、卖点/尺寸图、纯白底多角度图 + 独立白底图副本，可按需出 750px 详情长图 |
| 🧠 事实卡门禁 | 三层事实（可见外观/已确认/未知）+ 声明证据四态台账（CONFIRMED/CONDITIONAL/PLACEHOLDER/BLOCKED），尺寸、材质、认证不猜测 |
| 🎨 双引擎生图 | 本地 ComfyUI 优先（零积分）→ 自动回落内置图生图 → 可选火山方舟 ARK_API_KEY，不强绑任何付费 API |
| ✅ 只读验收 | `validate_set.py` 检查图位齐全性、尺寸/比例、白底 RGB、策划卡文字门禁，不触碰图像像素 |
| 📦 上架交接 | 标题/卖点/描述文案 + UTF-16 Tab 双表头 CSV 数据包 + 描述图文件夹，衔接本地上传工具；**不自动提交店铺，上传前必须用户明确确认** |

## 安装

### 方式一：WorkBuddy 用户级技能（推荐）

把整个 `taobao-photo-listing-suite/` 文件夹放入用户技能目录，重启对话即可被识别：

```
Windows:  C:\Users\<你>\.workbuddy\skills\taobao-photo-listing-suite\
macOS:    ~/.workbuddy/skills/taobao-photo-listing-suite/
```

或直接把 `taobao-photo-listing-suite.zip` 拖入 WorkBuddy 对话，说「安装这个技能」。

### 方式二：项目级技能

放入某个项目的 `.workbuddy/skills/` 目录，仅该项目可用：

```
<项目根>/.workbuddy/skills/taobao-photo-listing-suite/
```

### 依赖

- Python 3.10+，`Pillow`（验收脚本用，未装则退化为文件级检查）
- 去水印功能需 `opencv-python` 与 `numpy`：`pip install opencv-python numpy`
- 生图引擎二选一（可都配，自动路由）：
  - 本地 [ComfyUI](https://github.com/comfyanonymous/ComfyUI)（零积分，配置见 `references/comfyui-setup.md`）
  - 无 ComfyUI 时自动回落当前助手的内置图生图能力（按平台计费）

## 使用

### 触发方式

- **自动**：发实拍商品照，说「按淘宝规范做主图、白底图、场景图、细节图并准备上架资料」
- **斜杠**：输入 `/taobao-photo-listing-suite`
- 带水印的实拍图直接发也没关系，流程会先自动去水印再进套图

### 示例 1：完整套图

> 用户：@实拍照片 9 张，按淘宝规范做一套主图、场景图、细节图、白底图，准备上架资料

流程：建任务目录 → 去水印（如有）→ 商品事实卡 → 首轮确认（主打款/出售单位/材质写法/风格）→ 逐图策划卡 → 逐张图生图 → 只读验收 → 打包交付。

产出目录结构：

```
<商品名>_淘宝套图/
├── refs/                  # 去水印后的干净实拍参考
├── output/                # 01_干净主图 … 05_纯白底多角度图 + 白底图.png
├── work/                  # 商品事实卡、逐图策划卡、验收报告、机械验收.json
├── 上架文案.md             # 标题候选、卖点、描述、关键词（含禁写提示）
├── 上架数据包.csv          # UTF-16 Tab 双表头，picture 用 名:1:序号|; 格式
├── 上架数据包/             # 主图位图片
├── 上架数据包_描述图/       # 详情图引用
└── 预览.html              # 本地只读汇总预览
```

### 示例 2：只去水印

> 用户：这个文件夹的图都带豆包水印，帮我去掉并按 1 开始重命名

```bash
python scripts/poisson_erase.py --src "D:/照片/实拍图" --rename
```

输出 `去水印/1.png ~ N.png` + `重命名对照表.csv`，附每张图的 bbox 与磁盘回读校验结果。

### 示例 3：接入本地 ComfyUI（零积分生图）

```bash
# 1. 启动 ComfyUI 后探测（列出可用 checkpoint）
python scripts/comfy_check.py

# 2. 把 assets/comfyui_workflow_img2img.json 里的 {{CHECKPOINT}} 改成上一步列出的模型名
# 3. 之后正常跑套图，生成环节自动走本地引擎
python scripts/comfy_img2img.py --workflow assets/comfyui_workflow_img2img.json \
  --image refs/原图.jpg --prompt "<策划卡提示词>" --width 1024 --height 1024 \
  --out output --name 01_干净主图
```

## 红线（内置强制，不可绕过）

- 干净主图/白底图出现营销文字、促销角标、水印、拼贴或非实物道具即不合格
- 不编造尺寸、材质、认证、销量、功效；未核验类目时只交付「设计预览」
- 禁止脚本叠字、程序化绘图、像素合成替代模型生成
- 绝不自动上传店铺；读取/外传账号凭证一律拒绝

## 许可

个人学习研究与**个人店铺自用免费**；代做套图、代运营等服务性商业用途须取得授权——见 [LICENSE](LICENSE) 与 [COMMERCIAL.md](COMMERCIAL.md)。

## 版本

- **1.2.2**：修正 `SKILL.md` frontmatter 描述字段的引号与冒号写法，修复开放平台 YAML 解析失败；同步插件清单版本并重新打包
- **1.2.1**：frontmatter 补齐 `display_name_en` / `description_zh` / `description_en` 开放平台必需字段；移除硬编码本机路径，publish2026 引用改为条件化降级
- **1.2.0**：新增定制许可 LICENSE（个人/店铺自用免费，商用授权）与 COMMERCIAL.md 商业合作说明
- **1.1.0**：并入泊松去水印预处理；生图升级为 ComfyUI 优先双引擎；描述与打包同步
- **1.0.0**：首版——5 图位流程、事实卡门禁、只读验收、上架 CSV 交接

## 致谢

能力框架综合自 GitHub 开源项目 [`diaoyudao100/generate-cn-ecommerce-images`](https://github.com/diaoyudao100/generate-cn-ecommerce-images)、[`jidouqie/picvero`](https://github.com/jidouqie/picvero)、[`KrisWuli006/ecommerce-product-image-skill`](https://github.com/KrisWuli006/ecommerce-product-image-skill)，并做本地化改造（生图引擎解耦、去水印内置、上架 CSV 交接）。
