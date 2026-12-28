---
name: gb-mechanical-drawing
description: 按中国 GB/GB/T 绘制或审核机械零件图、装配图、电气原理图、接线图、端子图和柜体布置图。支持查本地标准版次与公差、FreeCAD/Blender 三视图、DXF 与 KiCad 网表辅助校验、个人图框可编辑 DWG 交付。适用于 STEP、FCStd、BLEND、STL、OBJ、DXF、DWG、KiCad 或明确尺寸和接线资料。
license: MIT (original contributions only, see NOTICE.md)
---

# 国标机械与电气制图

按本文件所在目录解析命令及链接。先确定用户要制图、审图、查表还是转换，明确图种、适用标准和交付格式。查表直接给出条件、版次、计算结果和边界，审图优先保留原件、给出位置及修正意见。

## 按任务读取

| 任务 | 本地依据与工具 |
|---|---|
| 中国图纸格式 | [通用规则](standards/CN/GB/common.md) 第 2～7 节，图框、比例、字体、线宽、投影、标题栏。用 `python3 scripts/frame.py A3 --binding --svg new.svg` 新建 TechDraw 图框 |
| 机械零件、装配与加工 | [机械规则](standards/CN/GB/mechanical.md) 第 2～4 节选视图、剖切、尺寸及螺纹，第 5～8 节查公差、配合和基准，第 9～10 节看表面、焊缝、装配。例 `python3 scripts/tolerance.py linear m 30` |
| 原个人图框或沿用散热器风格 | 叠加 [个人机械图与验收](references/制图与验收.md)。保留原生尺寸、先发 PNG 及确认后交 DWG 的流程 |
| 电气原理、接线、端子、安装 | [电气规则](standards/CN/GB/electrical.md) 第 2 节选符号，第 3～4 节组织图页、代号和连接，第 5～6 节查柜体布置、接线实例及验收。安装板加工另按机械规则 |
| 开源 CAD 与模型 | [引擎工作流](references/cad.md) 第 2 节 FreeCAD 实体和三视图，第 3 节 Blender 网格，第 4～5 节 LibreCAD、QCAD CE 和 OpenSCAD |
| 辅助校验 | [清单与 KiCad](references/validation.md)、[DXF 实体检查](references/dxf.md)。直接运行 `python3 scripts/gbcheck.py 文件 --json --explain` |
| 核对标准或多国项目 | [体系与文件管理](references/standards.md)。用 `python3 scripts/standards.py show 1804` 直接展开适用章节。多版次先用 `list 5094 --system CN/GB` 选版，用 `--local` 只看已有 PDF |

本地规则的题录核对日为 2026-12-28。通常直接使用本地表、示例和脚本。按图纸或合同锁定版次，区分已实施、待实施和历史版。仅在指定版次不同、需要未覆盖的正式条款或核对变更时再查授权原件或官方来源。未指定其他体系的国标任务采用 `CN/GB`。跨国项目按图页或部件记录采用的体系及差异，国外题录仅供定位，不能自动转用中国规则。

## 执行与交付

1. 在独立工作目录处理副本。需要 CAD 时先运行 `python3 scripts/check.py`，Windows 也可用 `scripts/check.ps1`。工具路径只表示可发现。只有图片时采用有来源的数值，不从像素或网格猜测加工参数。
2. 机械图把源特征、真形视图、测量点、尺寸实体逐项对应。电气图把对象、物理端子、网络、实体导线和跨页引用分别记录。对照本次资料核实设计数据。冲突只追问会改变结果的缺项。
3. 选择可保留原生语义的引擎。用户指定的模板、格式和版次优先，个人字号、材料、公差等级和字体不自动扩展到其他项目。没有个人资源时可生成简式 SVG 图框，明确与指定 DWG 的差异。
4. 对实际 DXF、网表和有依据的清单分别检查。优先修正错误，核实警告和人工项。报告输入文件及修订、适用标准、实体位置、已查结果和未覆盖事项。不得将辅助检查通过表述为全面合规或电气安全验收。
5. 按要求提供预览及可编辑源文件。另存后在目标 CAD 重开，复核原生对象、文字、打印和导出效果。引擎缺失时说明已完成的步骤及仍需验证的格式。
