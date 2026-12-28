# DXF 实物检查

适用于 CAD 导出的二维机械图 DXF。先阅读 [通用制图](../standards/CN/GB/common.md) 和 [机械制图](../standards/CN/GB/mechanical.md) 中与当前图样有关的规则。此处读取实体和元数据，辅助定位具体图纸中的问题，尤其适合 FreeCAD、LibreCAD、QCAD、AutoCAD 等引擎之间交接后复查。纯几何底图、电气简图以及炸开的 DXF 仍可提取部分证据，判断时应结合图样类别。

## 使用方法

从技能目录执行。脚本的 DXF 路径支持空格和 Unicode 文件名。可选依赖使用独立 Python 环境，以下以已安装的 Python 3.12 为例，也可使用 Python 3.11。

macOS / Linux

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install 'ezdxf>=1.4,<2'
.venv/bin/python scripts/gbcheck.py "/path/to/part.dxf" --json
.venv/bin/python scripts/gbcheck.py "/path/to/part.dxf" --personal --strict --json
```

Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install "ezdxf>=1.4,<2"
.\.venv\Scripts\python.exe scripts/gbcheck.py "D:\work\part.dxf" --json
```

已有环境且安装了 ezdxf 时直接用其 Python 即可。对于普通图样不加 `--personal`。只有确实采用个人机械图配置时才启用（指定长仿宋字体、0.25/0.50 mm 线宽、普通小数位及图框名）。脚本使用正常的 DXF 读取接口，不保存、不修复原文件，也不会加载 XREF 外部文件或执行宏。DWG 需由目标 CAD 引擎另存 DXF 后再检查，保留 DWG 原件并逐项比对导出前后实体。脚本按现有 DXF 证据检查，原格式的语义可能已在转换时丢失。

返回状态和证据字段见 [校验说明](validation.md)。返回 0 表示当前运行没有阻断级自动发现项（严格模式下警告也计入），仍需查看 `manual` 和结果中的证据。输入、格式或依赖读取失败返回 2。

## 读取哪些证据

| 输出字段或发现项 | 脚本测量及解释 |
|---|---|
| `facts.dxf.insunits`、`unit_name`、`DXF.UNIT` | 读取模型空间 `$INSUNITS`，4 表示 mm，1 表示英寸，6 表示 m，0 或未提供表示单位未定义。旧 DXF R12 没有这一字段。元数据不足以证明几何采用正确的单位，需用真实已知尺寸对照。 |
| `layouts` | 记录模型空间及纸空间实体数量、视口数量、已经存储的纸面与出图配置。打印驱动留边和图框边距含义不同，不能按设备的 margin 直接判断 GB/T 14689。 |
| `native_dimension_count`、`dimensions` | 列出实际原生尺寸实体，包括普通线性、对齐、半径、直径、角度、坐标尺寸等。保留实体位置路径和 handle，便于找到出错对象。统计直接图纸空间中的实体及可达图块中的独立定义，每个块定义只检查一次。普通的文字、线段及几何约束不计入原生标注。 |
| `measurement`、`measurement_unit`、`cached_measurement` | ezdxf 从实体定义点重算值，同时读取可选的 DXF 缓存测量值。长度仍以定义所在图形单位表示，角度给出定义点的夹角（角度单位为度），坐标尺寸给出向量。弧长尺寸、反身角、缺少可靠定义点或不支持的尺寸类型需要人工复核。对于 1:1 模型空间普通长度，缓存值与重算值不一致会提醒检查。 |
| `text_mode`、`text`、`geometry_texts` | 自动值、自动值附加字串（含 `<>`）、空白隐藏或固定文字分别记录。图形块中的原始字串可帮助识别缓存渲染与实际尺寸不一致。固定文字可能是正确的特殊表达，任何固定覆盖都需核查。对于模型空间中单位明确为 mm、无换算和特殊样式的简单纯数字覆盖，程序比较定义点测量与文字数字，普通自动标注也会比对单个纯数字图形块文字。 |
| `effective_style` | 合并尺寸样式和该原生标注的实体级覆盖。个人配置对模型空间普通自动长度标注核对 DIMDEC=1、DIMZIN=0、DIMDSEP=46（小数点）、DIMLFAC=1、DIMLUNIT=2（十进制）。角度、附加字串、公差、替代单位、块缩放及纸空间视口关系另行核查。 |
| `layers`、`lineweight_code_counts` | 图层名称、线型、线宽、打印开关、冻结、关闭状态和实际定义引用统计。非负线宽代码是百分之一 mm，如 25=0.25 mm、50=0.50 mm，-1/-2/-3 分别为 BYLAYER、BYBLOCK 和默认值。直接放置在模型或纸空间且图层可出图的直线、圆弧、圆、椭圆、样条曲线若采用 GB/T 常用公称线宽系列外的明确线宽，脚本提出 `DXF.LINEWEIGHT_SERIES` 警告。块内 0 图层、BYBLOCK、图层视口覆盖、CTB/STB 打印样式仍需结合原 CAD。 |
| `fonts`、`inline_fonts` | 记录已定义及引用的文字样式、声明的字体文件名和可选字体族，并提取 MTEXT 中可识别的内联字体覆盖。字体文件声明与渲染字形、发行版本、实际字高并无一一对应关系。字体使用次数也包含定义引用。 |
| `blocks`、`used_blocks`、`frame_references` | 图块单位、外部参照、实际引用名称（以小写记录）、个人 GB_A3/GB_TITLE 的插入位置及局部比例、旋转。存在两个块名只证明引用关系，需要测量图框边界、标题栏和纸面。 |

注意块内尺寸数值为定义空间中的局部值，重复引用时可能有不同缩放。程序不做完整块实例变换和跨视口测量，不从模型范围直接推断图幅。若导出后的图中已无尺寸实体，而项目要求加工尺寸可编辑，应回到源 CAD 或重新建立原生尺寸。对于纯几何 DXF，`DXF.NO_DIMENSIONS` 属于人工待核项。

## 示例判读

### 尺寸覆盖

模型空间单位为 mm，原生水平尺寸的两个定义点相差 30 mm。自动文字 `<>` 的个人样式设置为 DIMDEC=1 且无零抑制，图形块通常会出现 `30.0`。

- 固定覆盖为 `40.0` 时，程序输出 `DXF.DIM_OVERRIDE` 及 `DXF.DIM_NUMERIC_OVERRIDE` 警告。确认加工意图、测点和比例，通常恢复自动值并修改实际几何或尺寸关联。
- 若自动尺寸的定义点已改为相差 40 mm，关联图形块仍保存旧字串 `30.0`，程序输出 `DXF.DIM_GRAPHICS_CACHE`。在目标 CAD 中重新生成图形后核对标注及重开的显示效果。
- 原值 30.04 mm 显示为 `30.0` 的固定覆盖在文字小数位允许的舍入范围内，只提出固定覆盖警告。设计公差和舍入是否可接受仍需核对。
- 在纸空间画视口外的标注、缩放后的块内尺寸、使用 DIMLFAC 的换算值、角度和直径符号等，不以简单数字阈值一概判错。

### 出图检查

如果图层声明 0.25/0.50 mm 且字体名符合个人配置，前往目标 CAD 确认轮廓和中心/尺寸/剖面线各自使用的图线和粗细。检查页面实际纸面尺寸、装订边、标题栏的位置和尺寸、第一角投影布局、可见/不可见轮廓、汉字实际字高、技术要求和缺字。按当前零件的制造参数核对孔、槽、倒角、螺纹与公差。输出实际大小 PDF 或原生打印预览后查看整图和局部。

对于启用 `--personal` 后的文字、线宽及格式警告，先确认用户当前图样的确采用这些约定。使用通用国标线宽系列的其他组合、合法字体替代和更高精度时，需要记录实际选择及依据。

## 依据和实现边界

- GB/T 4458.4-2003 机械制图的尺寸注法、GB/T 14689-2008 幅面格式、GB/T 14691-1993 字体、GB/T 17450-1998 通用图线、GB/T 4457.4-2002 机械图线，以及本项目个人配置的具体取值见对应本地参考。国标符合性最终应有图样本身和可读的出图证据。
- DXF 读取行为参考 ezdxf 官方文档 [单位](https://ezdxf.readthedocs.io/en/stable/concepts/units.html)、[Dimension 与实体级样式](https://ezdxf.readthedocs.io/en/stable/dxfentities/dimension.html)、[DIMSTYLE 表](https://ezdxf.readthedocs.io/en/stable/dxfinternals/tables/dimstyle_table.html)。实现已用 ezdxf 1.4.5 验证。
