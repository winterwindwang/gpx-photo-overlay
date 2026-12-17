# GPX 轨迹贴纸与照片合成

从 GPX 轨迹文件中提取真实路线、距离、累计爬升和用时，生成透明轨迹信息贴纸（或纯路线 PNG），并叠加到素材照片中。适用于徒步、跑步、骑行的轨迹分享、运动海报、改色和布局调整。

![示例成品](examples/poster.png)

> 示例使用凤凰径 GPX（4 个轨迹段、6410 个点），数据取自文件汇总：**71.67 km** · **2986 m** · **23h 23m 39s**。

## 特性

- 读取 `.gpx` / `.gpx+xml`，按原始点序分段绘制，北朝上
- 输出可独立使用的透明贴纸 `sticker.png`、纯路线图 `route.png` 和记录统计来源的 `stats.json`
- 传入照片时自动合成 `poster.png`，保留照片的显示方向（EXIF）与分辨率
- 默认上方横排宽路线的数据，比较多种排版和位置。整张贴纸目标高度约为照片高度的 38%，自动尺寸不超过 50%
- 支持四种数据布局（上 / 下 / 左 / 右）、横排数据、路线颜色、线宽、文字颜色、底部短标题、柔和投影和局部压暗
- 可将已有透明贴纸合成到另一张照片

## 效果示例

四向布局与改色：

![四向布局与改色](examples/layouts-and-colors.png)

下方横排示例（`--layout bottom --row`）：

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
| `--layout top\|bottom\|left\|right` | 默认按形状推荐并在合成时比较候选。显式指定方向会锁定布局 |
| `--row` | 上 / 下布局时把数据排成一行，显式传入 top 或 bottom 后需另加此参数启用横排 |
| `--color COLOR` | 轨迹颜色，默认 `#EC5D29` |
| `--text-color COLOR` | 文字颜色，默认 `#FFFFFF` |
| `--weight FLOAT` | 线宽，范围 0.5–8，默认 3.3 |
| `--font PATH` | 指定中文字体路径 |
| `--title TEXT` | 贴纸下方的短标题，默认留空 |
| `--no-shadow` | 关闭贴纸的柔和投影 |
| `--shade FLOAT` | 局部压暗的强度，0–1，默认按亮度估算，0 关闭 |
| `--center X Y` | 贴纸中心占原图宽、高的比例（0–1），默认自动选位 |
| `--fit W H` | 贴纸最大宽、高占比，等比缩放。显式指定会覆盖自动尺寸范围 |
| `--avoid-regions PATH` | 归一化的保护框 JSON，需同时提供照片 |
| `--from-points` | 忽略文件汇总，只从轨迹点计算统计量 |

`--center`、`--fit` 均按照片比例计，原点在左上角。未指定位置时省略 `--center` 和 `--fit`，由脚本自动选位；整张贴纸位于左侧且限制占幅的写法示例：`--center 0.33 0.55 --fit 0.60 0.38`。

## 输出文件

| 文件 | 产生条件 | 内容 |
| --- | --- | --- |
| `sticker.png` | 传入 `--gpx` | 透明背景的信息贴纸 |
| `route.png` | 传入 `--gpx` | 透明背景的纯路线图 |
| `stats.json` | 传入 `--gpx` | 统计值、数据来源、按点重算结果、显示文本、颜色与布局 |
| `poster.png` | 有照片和可用位置 | 合成后的海报图 |
| `placement.json` | 仅 `--overlay` | 贴纸放置位置记录 |

`stats.json` 中的 `selected` 为最终采用的统计值，`source` 标明来源字段，`from_points` 为逐点重算结果，`display` 为图上显示的文本。

## 统计口径

- 优先使用 GPX 文件汇总（`extensions` 中的 `Distance`、`ElevationGain`、`TimeUsed`，结合分段用时或时间戳推断 `TimeUsed` 的秒或毫秒单位）。
- 对汇总进行逐项检查。距离偏离分段距离超过四倍、爬升同时高于原始累计值五倍和 300 米等明显异常时，回退相应字段。在 `summary` 中保留原值，查看 `warnings` 了解原因。缺少分段对照时需人工核实单位。
- 加 `--from-points` 时逐点计算：段内球面距离、相邻海拔正差总和、各段末点与首点的时间差之和；不同轨迹段之间不连接。
- 逐点累计爬升未做滤噪；分段用时之和不等于移动时间。
- 遇到合并活动、暂停或多日数据时，请对照 `stats.json` 的 `selected`、`source` 与 `from_points` 核对单位与异常；数据不足时省略相应指标。
- 分享图片不写入原始经纬度或个人资料。

## 构图建议

宽高比使用投影后的路线外接框计算。宽高比 ≥ 1.3 优先上方横排，高宽比 ≥ 1.3 优先左排，其余优先上方竖排。合成时脚本比较另一侧，竖幅照片还可使用紧凑竖排。对文字区亮度差、纹理和位置评分，自动排除面积不足画面 25% 的角落位置。选位会考虑完整贴纸外框高度占比，通常为 35%–40%。受限于宽度或避让框时可以更小。

`composition` 记录实际 `width_ratio`、`height_ratio`、`area_ratio`、字号高度、亮度差估算和告警。亮度差仅用作提示。没有保护框时 `protected_overlap` 为 null。程序不自动识别人或地标。请按照片显示方向将保护框写为 JSON 数组，每个框使用 [左, 上, 右, 下] 四个 0–1 坐标，例如 `[[0.35,0.20,0.75,0.98]]`。用 `--avoid-regions "避让.json"` 使贴纸外框避开所有框，同时保护框内照片像素不受压暗影响。无可用位置时返回 `placement=no_space`，跳过合成图。每次使用新输出目录。直接合成可使用字框评分，复用透明 PNG 时只根据可见内容估算。如果需要完全复刻之前的位置，请用原图和记录的 `overlay_xywh` 换算中心与宽高，显式传入 `--center`、`--fit` 和 `--shade`，并沿用原保护框。

封面由快速开始的第二条命令使用凤凰径 GPX 与原始海湾素材生成，未额外指定构图参数。复现上方横排的位置可用 `--layout top --row --center 0.327 0.557 --fit 0.603 0.381 --shade 0.25`。不同本机字体可能导致位置略有变化。

## 回归测试

在仓库根目录运行 `python -B -m unittest discover -s tests -v`。集成测试需要可用的中文字体。测试使用临时图片与合成轨迹，无需真实位置数据。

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
├── tests/                # 回归测试
└── scripts/
    ├── render.py         # 命令行入口
    ├── track.py          # GPX 解析、投影与统计
    ├── layout.py         # 候选评分、避让与实际占幅校验
    └── art.py            # 贴纸绘制与照片合成
```

## 致谢与许可

- 随包字体 Unbounded 以 SIL Open Font License 1.1 分发，见 `assets/OFL.txt`。
- `examples/` 中的图片仅用于展示生成效果。
