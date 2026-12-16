# GPX 轨迹贴纸与照片合成

从 GPX 轨迹文件中提取真实路线、距离、累计爬升和用时，生成透明轨迹信息贴纸（或纯路线 PNG），并叠加到素材照片中。适用于徒步、跑步、骑行的轨迹分享、运动海报、改色和布局调整。

![示例成品](examples/poster.png)

> 示例使用凤凰径 GPX（4 个轨迹段、6410 个点），数据取自文件汇总：**71.67 km** · **2986 m** · **23h 23m 39s**。

## 特性

- 读取 `.gpx` / `.gpx+xml`，按原始点序分段绘制，北朝上
- 输出可独立使用的透明贴纸 `sticker.png`、纯路线图 `route.png` 和记录统计来源的 `stats.json`
- 传入照片时自动合成 `poster.png`，保留照片的显示方向（EXIF）与分辨率
- 默认根据文字对比度与背景纹理自动选位，也可手动指定中心与最大占幅
- 支持四种数据布局（上 / 下 / 左 / 右）、横排数据、路线颜色、线宽、文字颜色、底部短标题、柔和投影和局部压暗
- 可将已有透明贴纸合成到另一张照片

## 效果示例

四向布局与改色：

![四向布局与改色](examples/layouts-and-colors.png)

横排数据（`--layout bottom --row`）：

![横排数据](examples/poster-row.png)

| 透明贴纸 `sticker.png` | 纯路线 `route.png` |
| --- | --- |
| ![透明贴纸](examples/sticker.png) | ![纯路线](examples/route.png) |

## 环境与安装

需要 Python 3.10+。

```sh
python -m pip install -r requirements.txt
```

依赖为 Pillow 和 defusedxml。数字字体 Unbounded 随包附带（`assets/Unbounded.ttf`，SIL OFL 1.1，见 `assets/OFL.txt`）；中文默认使用本机字体，也可用 `--font` 指定中文字体路径。

## 快速开始

```sh
# 1. 只有 GPX：生成透明贴纸、纯路线和统计信息
python scripts/render.py --gpx "轨迹.gpx+xml" --out "轨迹成品"

# 2. GPX + 照片：生成贴纸、路线、统计和合成海报
python scripts/render.py --gpx "轨迹.gpx+xml" --photo "素材.jpg" --out "轨迹成品"

# 3. 复用已有透明贴纸：合成到另一张照片
python scripts/render.py --overlay "sticker.png" --photo "素材.jpg" --out "合成成品"
```

Windows 下若 `python` 不在 PATH 中，请替换为完整的解释器路径；路径含空格时用双引号包裹。

## 参数

| 参数 | 说明 |
| --- | --- |
| `--gpx PATH` | GPX 文件，支持 `.gpx+xml` |
| `--overlay PATH` | 复用已有透明 PNG，需同时传入 `--photo` |
| `--photo PATH` | 要合成的照片 |
| `--out DIR` | 输出目录（必填） |
| `--layout top\|bottom\|left\|right` | 运动数据在轨迹的哪一侧，默认 `top` |
| `--row` | 上 / 下布局时把三项数据排成一行 |
| `--color COLOR` | 轨迹颜色，默认 `#EC5D29` |
| `--text-color COLOR` | 文字颜色，默认 `#FFFFFF` |
| `--weight FLOAT` | 线宽，范围 0.5–8，默认 3.3 |
| `--font PATH` | 指定中文字体路径 |
| `--title TEXT` | 贴纸下方的短标题，默认留空 |
| `--no-shadow` | 关闭贴纸的柔和投影 |
| `--shade FLOAT` | 局部压暗背景的强度，0–1，默认 0 |
| `--center X Y` | 贴纸中心占原图宽、高的比例（0–1），默认自动选位 |
| `--fit W H` | 贴纸最大宽、高占比，保持比例缩放且不裁切 |
| `--from-points` | 忽略文件汇总，只从轨迹点计算统计量 |

`--center`、`--fit` 均按照片比例计，原点在左上角。未指定位置时省略 `--center` 和 `--fit`，由脚本自动选位；整张贴纸位于左侧且限制占幅的写法示例：`--center 0.24 0.60 --fit 0.42 0.68`。

## 输出文件

| 文件 | 产生条件 | 内容 |
| --- | --- | --- |
| `sticker.png` | 传入 `--gpx` | 透明背景的信息贴纸 |
| `route.png` | 传入 `--gpx` | 透明背景的纯路线图 |
| `stats.json` | 传入 `--gpx` | 统计值、数据来源、按点重算结果、显示文本、颜色与布局 |
| `poster.png` | 传入 `--photo` | 合成后的海报图 |
| `placement.json` | 仅 `--overlay` | 贴纸放置位置记录 |

`stats.json` 中的 `selected` 为最终采用的统计值，`source` 标明来源字段，`from_points` 为逐点重算结果，`display` 为图上显示的文本。

## 统计口径

- 优先使用 GPX 文件汇总（`extensions` 中的 `Distance`、`ElevationGain`、`TimeUsed`；`TimeUsed` 按毫秒解析）。
- 加 `--from-points` 时逐点计算：段内球面距离、相邻海拔正差总和、各段末点与首点的时间差之和；不同轨迹段之间不连接。
- 逐点累计爬升未做滤噪；分段用时之和不等于移动时间。
- 遇到合并活动、暂停或多日数据时，请对照 `stats.json` 的 `selected`、`source` 与 `from_points` 核对单位与异常；数据不足时省略相应指标。
- 分享图片不写入原始经纬度或个人资料。

## 构图建议

先看照片，避开人物、地标和高反差边缘，优先选择天空、水面等有留白的区域。自动选位无法识别人脸和地标，必要时用 `--center` / `--fit` 手动调整，或用 `--shade` 在贴纸下柔和压暗照片。按原图大小检查成品中的小字与主体遮挡。

## 作为 Agent Skill 使用

本仓库同时是一份 Agent Skill：`SKILL.md` 描述触发场景、构图原则与交付要求，`agents/openai.yaml` 提供界面配置。可在支持 Agent Skills 的工具中直接加载使用。

## 目录结构

```text
gpx-photo-overlay/
├── SKILL.md              # Skill 说明与使用约定
├── agents/openai.yaml    # Agent 界面配置
├── assets/
│   ├── OFL.txt           # Unbounded 字体许可（SIL OFL 1.1）
│   └── Unbounded.ttf     # 随包数字字体
├── examples/             # 凤凰径示例成品与 stats.json
├── requirements.txt
└── scripts/
    ├── render.py         # 命令行入口
    ├── track.py          # GPX 解析、投影与统计
    └── art.py            # 贴纸绘制与照片合成
```

## 致谢与许可

- 随包字体 Unbounded 以 SIL Open Font License 1.1 分发，见 `assets/OFL.txt`。
- `examples/` 中的图片仅用于展示生成效果。
