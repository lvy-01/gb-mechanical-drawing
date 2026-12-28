# 跨平台 CAD 与 Blender 工作流

适用于机械模型检查、几何投影、标准工程图绘制和预览。按 [通用制图规则](../standards/CN/GB/common.md) 与 [机械制图规则](../standards/CN/GB/mechanical.md) 完成图纸设计和验收。软件能导出某种文件格式，不代表该格式保留全部设计语义。

## 1. 选择引擎与交付格式

| 输入或工作 | 推荐工具 | 能力及交付建议 |
|---|---|---|
| STEP/STP、FCStd、精确孔槽/曲面 | FreeCAD（Part、Part Design、TechDraw） | B-rep 几何、参数化模型、投影、剖视与原生关联尺寸。交 FCStd/STEP、DXF、PDF、SVG，按任务约定选择。STEP 不能普遍保留源特征树、材料和完整 PMI。 |
| 二维 DXF、已有加工底图补标 | LibreCAD 或 QCAD Community Edition | 可编辑二维几何、图层、尺寸和打印。导入后核对单位、曲线、文字、尺寸及块。 |
| BLEND、STL、OBJ、外观与装配预览 | Blender | 评价网格拓扑、世界坐标包围盒、外形/空间布局与渲染。圆弧、圆柱、精密配合、螺纹和公差需由真实几何或明确设计数据支持。 |
| 参数化脚本零件、布尔造型 | OpenSCAD | 执行已审查的 SCAD 源码并导出 STL、二维投影 DXF/SVG。保留 SCAD 参数源。网格及二维轮廓仍需补充加工尺寸和技术要求。 |
| 原生 DWG 读写、个人 DWG 图框或已有 DWG | 有授权且可重新打开成品的 DWG 引擎 | FreeCAD、LibreCAD、QCAD CE 的 DWG 兼容性因发行版、转换器和实体类型而异。QCAD Professional 的 DWG 扩展属于商业插件。若当前环境只验证了 DXF，明确说明并交用户同意的 DXF/FCStd 等格式。禁止把 DXF 或 SVG 改扩展名充作 DWG。 |

软件分别安装。安装器和校验器无需绑定某款商业 CAD。优先按用户已有工具链及交付要求选择。

| 平台 | FreeCAD 控制台 | Blender 后台 | 二维及脚本 CAD |
|---|---|---|---|
| macOS (Apple Silicon / Intel) | Homebrew 或官方应用包，PATH 中的 `FreeCADCmd`、`freecadcmd`，也可用 `/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd` | `/Applications/Blender.app/Contents/MacOS/Blender` 或 PATH 中的 `blender` | 从官方网站或包管理器安装 LibreCAD、QCAD CE、OpenSCAD |
| Linux | 发行版官方包或上游 AppImage/归档，常见命令 `freecadcmd` 或 `freecad --console` | `blender` | 同上，按发行版选择包 |
| Windows | `FreeCADCmd.exe`，通常位于 FreeCAD 安装目录的 `bin` | `blender.exe`，通常位于 Blender 安装目录 | 官方安装包，实际路径以安装结果为准 |

安装包与许可参见官方入口 [FreeCAD](https://www.freecad.org/downloads.php)、[Blender](https://www.blender.org/download/)、[LibreCAD](https://librecad.org/)、[QCAD](https://qcad.org/en/)、[OpenSCAD](https://openscad.org/downloads.html)。以上工具的外部组件、插件和字体仍按各自许可使用。QCAD CE 以 GPLv3 加例外发布，LibreCAD 以 GPLv2 发布，FreeCAD 的核心采用 LGPL 系许可，Blender 总体以 GPL 系许可发布，公开的 bpy 脚本应采用 GPL 兼容许可。详见 [FreeCAD 版权说明](https://www.freecad.org/dev/code/copyright/)、[Blender 许可](https://www.blender.org/about/license/)、[LibreCAD 许可](https://docs.librecad.org/en/latest/appx/licenses.html)、[QCAD 许可](https://qcad.org/en/license/)。

## 2. FreeCAD 精确几何审查与三视图底稿

### 2.1 无 GUI 检查

以下脚本路径相对技能目录。也可在独立工作目录用脚本的绝对路径执行，输入和输出均指向本次工作目录。FreeCAD 需要内置 Part 和 TechDraw 模块，系统 Python 只负责启动其控制台，无需从 pip 安装 FreeCAD。已用 macOS FreeCAD 26.3 和 Debian 的 FreeCAD 1.0.0 验证。部分版本的投影在后台计算，脚本会在导出 DXF 前处理 Qt 完成事件，拒绝写出无可见边的视图。

```sh
# macOS/Linux。输出父目录存在，以下输出目录第一次运行时不可存在。
python3 scripts/cad/freecad_inspect.py "part.step" --output-dir "./part-inspect" --hidden --dxf

# 找不到控制台时指定真实路径，亦可使用 FreeCAD AppImage 的实际可执行路径。
python3 scripts/cad/freecad_inspect.py "part.step" --freecad "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd" --output-dir "./part-inspect-2"
```

Windows PowerShell 示例，按实际安装版本修改路径。

```powershell
py -3 scripts/cad/freecad_inspect.py 'part.step' --freecad 'C:\Program Files\FreeCAD 1.0\bin\FreeCADCmd.exe' --output-dir 'part-inspect' --dxf
```

FCStd 文件可能同时保留草图、历史 Pad、Pocket、最终 Body、参考实体及装配体。先列举包含已保存 Shape 的对象，再用内部 Name 明确选择最终物理实体。不要把所有有 Shape 的历史对象叠加为成品。

```sh
python3 scripts/cad/freecad_inspect.py "part.FCStd" --list-objects --output-dir "./part-objects"
python3 scripts/cad/freecad_inspect.py "part.FCStd" --object "Body" --output-dir "./part-inspect" --dxf
```

多个独立最终实体可重复 `--object`。嵌套 App::Part 中实体会计算容器坐标。带链接/外部依赖的复杂装配优先由 FreeCAD 本身确认位置与构型后导出选定装配的 STEP，再检查。脚本仅检查存档形体，不为了检查触发 FCStd 重新计算或重新保存。对来源不明的 FCStd，需要先检查来源和依赖或请用户导出 STEP。安全模式和临时配置不构成沙箱。

控制台无法启动时，可指定 `--freecad` 和适当的 `--timeout 300`。FreeCAD 控制台不能显示图形化打印预览。该脚本使用 Part 读取精确几何和 TechDraw 投影，没有尝试启动打印界面。

### 2.2 成品证据

| 文件 | 读取内容 |
|---|---|
| `report.json` | OCC `isValid()`、实体/壳/面/边/顶点计数、各形体和整体包围盒 `bbox.min / max / size`（mm）、闭合实体体积（mm³）、投影参数、issues 和 limitations。多实体体积为各实体之和，不计算重叠体积。 |
| `first-angle.svg` | FreeCAD TechDraw 可见线投影，`--hidden` 时同时输出隐藏线。SVG 宽高和坐标使用 mm，比例 1:1，图纸无国标图框、题栏及尺寸。曲线的 SVG 输出可能含近似路径，不能据此反求加工精度。 |
| `first-angle.dxf` | 使用 `--dxf` 生成的 TechDraw 三视图二维几何，模型空间按毫米布局，输出单位应为 DXF `$INSUNITS=4`。检查 `FrontView`、`TopView`、`LeftView` 等视图层，仍需根据目标图纸调整线型/线宽、识别和处理重合线，并添加尺寸。启用隐藏线时原生导出可能包含与可见边重合的实体，必须逐视图复查。 |

退出码 0 表示列举成功或本次几何预检未发现已覆盖的问题，1 表示报告有待审项（例如无闭合实体、几何失效或投影失败），2 表示参数、输入或执行失败。报告覆盖几何前置检查，正式工程图需继续完成制图与验收。若没有成功生成投影，`views=null` 表示当前没有可用投影文件。

生成 DXF 后，按 [DXF 规则](dxf.md) 调用辅助校验器并检查实际几何。

```sh
python3 scripts/gbcheck.py ./part-inspect/first-angle.dxf --json
```

坐标约定为模型全局 X/Y/Z，主视从 -Y 向模型看，俯视从 +Z 看，左视从 -X 看。三视图纸面方向如下。

| 视图 | 纸面向右 | 纸面向上 | 图面相对主视 |
|---|---|---|---|
| 主视 | +X | +Z | 基准 |
| 俯视 | +X | +Y | 下方，与主视水平尺寸对齐 |
| 左视 | -Y | +Z | 右方，与主视高度对齐 |

例如输入长 60、深 40、高 15 mm 的实体，主视尺寸框应为 60×15、俯视 60×40、左视 40×15。主视方向由零件功能、加工和装配需要确定。如果原模型轴向与实际主视不一致，先在 CAD 中确定正确轴向并另存检查副本，再运行脚本。避免仅看对称零件验证方向。应使用偏置孔、缺口或标记等非对称特征核对镜像及方向。

测试实例中，60×40×15 mm 方块含从 +Z/−Z 贯通的直径 10 mm 圆孔，孔中心 X=20、Y=10。SVG 俯视的圆心（未平移的几何坐标）为 (20,10)，半径 5。DXF 重读时检查对应视图层的真实几何长宽和孔圆半径及相对位置。

### 2.3 使用 FreeCAD TechDraw 制作正式加工图

1. 打开尺寸与来源已核实的原始模型，选最终实体或构型。使用 Part 的几何检查，关注错误、实体数量和实际外形尺寸。能使用参数化源模型时保留其草图约束、孔特征、装配关系和设计依据。
2. 切换 TechDraw，添加绘图页及符合本次项目幅面与标题栏的 SVG 模板。可运行 `python3 scripts/frame.py A3 --binding --projection first --svg new-frame.svg` 生成 A3 装订型项目图框，然后在 TechDraw 选择该模板。图框、装订边、标题栏字段和比例按本次任务确定。
3. 通过插入投影组（Projection Group）选择第一角投影。设置主视 Direction、XDirection 及比例，显示所需正交视图。视图需表达真实形状及位置。隐藏线仅在必要时开启，密集复杂特征优先安排剖视、局部放大和辅助视图。
4. 根据真实几何添加可编辑 TechDraw 尺寸，测量源几何并检查引用稳定性。标记孔径、深度、数量、螺纹、粗糙度、形位公差、基准和技术要求。视图几何的 1:1 投影及关联尺寸优于从预览像素量测。已有几何引用变化时重新校对尺寸。
5. 完成文字、箭头、线型、线宽、图框、签审信息及打印预览，按本技能公共/机械规则和对应校验脚本验收。用实际目标字体检查中文、直径及公差字符。
6. 保存新 FCStd 作为可编辑工程图源，原生页面导出 PDF/SVG。需 DXF 时使用 TechDraw 页面 DXF 导出并重开检查。转换后原生关联尺寸、标题栏字段和线型可能发生改变，FCStd 与 DXF 的可编辑能力需分别验证。

官方依据与维护入口 [FreeCAD 启动与控制台](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/Start_up_and_Configuration.md)、[TechDraw 入门](https://www.freecad.org/news/tutorial-getting-started-with-techdraw/)、[投影组](https://github.com/FreeCAD/FreeCAD-documentation/blob/main/wiki/TechDraw_ProjectionGroup.md)、[TechDraw Python API 源码](https://github.com/FreeCAD/FreeCAD/blob/main/src/Mod/TechDraw/App/AppTechDrawPy.cpp)。

## 3. Blender 网格审查与正交线框预览

建议用 Blender 4.5 LTS 或兼容版本。Linux 4.4.3 与 macOS 4.5.3 已通过本项目网格用例。脚本读取 Blender 网格修改器及实例经依赖图求值后的世界坐标，对实际网格统计边界边、悬空边、连接多于两个面的边、非流形顶点、孤立顶点、绕序不一致的边及零面积面。镜像和奇异矩阵列为待审。如此可发现常见模型破面、错缩放和加工外形尺寸不符的风险。物体级网格拓扑正常也不保证自交或不同物体相互穿插已排除。

```sh
# Linux 或已将 Blender 加入 PATH 的 macOS
blender --background --factory-startup --disable-autoexec --python-exit-code 2 --python scripts/cad/blender_inspect.py -- "assembly.blend" --output-dir "./mesh-inspect"

# macOS 应用包
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --disable-autoexec --python-exit-code 2 --python scripts/cad/blender_inspect.py -- "part.stl" --mm-per-unit 1 --output-dir "./stl-inspect"
```

Windows PowerShell 示例。

```powershell
& 'C:\Program Files\Blender Foundation\Blender 4.5\blender.exe' --background --factory-startup --disable-autoexec --python-exit-code 2 --python scripts/cad/blender_inspect.py -- 'part.obj' --mm-per-unit 1 --output-dir 'obj-inspect'
```

具备对应版本的独立 `bpy` Python 环境时，也支持直接运行，无需桌面渲染或 GPU。环境单独建立，不向全局 Python 或 CAD 内置环境随意安装依赖。

```sh
# macOS/Linux 示例，uv 环境与适配 4.5.3 的 Python 3.11。
uv venv --python 3.11 /tmp/gbcad-bpy
uv pip install --python /tmp/gbcad-bpy/bin/python "bpy==4.5.3"
/tmp/gbcad-bpy/bin/python scripts/cad/blender_inspect.py "part.blend" --output-dir "./mesh-inspect"
```

Windows 的 venv Python 一般位于 `Scripts\python.exe`。如平台缺少兼容 bpy wheel，使用已安装的 Blender 原生调用方式。

参数与判读如下。

- BLEND 文件选择当前场景，依赖图中的求值网格对象含对象变换和可见的网格实例。报告列出未纳入的非网格几何对象，依实际需要另行转换或审查。
- 有明确 Metric/Imperial 场景单位时按 `scene.unit_settings.scale_length × 1000` 计算每 Blender 单位对应 mm。创建毫米模型时可采用 Metric、Unit Scale=0.001，使 1 BU 对应约 1 mm。为避免浮点精度误导，测量误差界限按产品需求制定。
- STL、OBJ 本身通常缺少可靠物理单位。只有依据来源图纸、CAD 导出设置或用户明确数据时才传入 `--mm-per-unit 1`、`1000` 等真实转换因子。未知单位时报告 `bbox_mm=null`，继续提供原 Blender 单位包围盒和预览，状态为 review。
- STL 导入默认源前向 Y、上向 Z。OBJ 导入默认前向 NEGATIVE_Z、上向 Y（Blender 常见导出约定）。来源采用其他轴向时，必须依据源导出设置传入配套的 `--forward-axis Y --up-axis Z` 或实际轴向。报告记录 `import_axes`，复查非对称特征。
- 默认边数上限为 100000。超过上限依然检查几何和拓扑，省略预览并记录原因，可按需增大 `--max-edges`。不截断数据后假称完整预览。
- 脚本使用独立场景加载输入，不执行 .blend 内嵌 Python 脚本。外部文件与驱动依赖仍可能影响模型，使用可信来源，保留原文件。STL/OBJ 导入器可能重组网格或合并位置重合的顶点，报告针对实际导入后的网格。
- `report.json` 给出世界坐标矩阵、`bbox`（BU）、`bbox_mm`、单位来源、网格计数和问题，`mesh-preview.svg` 给出第一角布局的全边线框。SVG 按屏幕范围缩放，包含遮挡处边线，无隐藏线消除和真实打印比例。不得作为正式加工图。
- 退出码 0 为预检未发现已覆盖的问题，1 为发现待审项，2 为错误。根据 `report.status/issues` 判读，保留输出路径。

Blender 可用于用户要求的外观渲染、装配关系展示和 3D 打印外形设计。做工程加工图时先保存可核实的模型和坐标资料，精确尺寸、公差、材料、螺纹语义与制造意图仍必须有设计依据。只有网格时，给出按网格测量所得的外形估计、分辨率及缺失信息，圆孔直径、配合和内螺纹等加工参数不能仅从网格拟合猜定。需要精密 CAD 时，基于明确尺寸重建 B-rep 模型或索取 STEP/FCStd，再由 FreeCAD 生成投影和尺寸。

相关 API 与命令 [Blender CLI](https://docs.blender.org/manual/en/4.5/advanced/command_line/arguments.html)、[依赖图与求值网格](https://docs.blender.org/api/current/bpy.types.Depsgraph.html)、[单位设置](https://docs.blender.org/api/current/bpy.types.UnitSettings.html)、[导入操作](https://docs.blender.org/api/current/bpy.ops.wm.html)。

## 4. LibreCAD / QCAD CE 二维工作流

打开可信 DXF 文件，或读取上方 FreeCAD 的 DXF 几何底稿。

1. 核对模型空间单位为 mm，并用已知的 60 mm、5 mm 等真值实测一段线和一个半径。DXF `$INSUNITS` 缺失或为 0 时，不能仅设置显示单位后认为模型已正确缩放。
2. 建立可见轮廓、隐藏轮廓、中心线、剖面线、尺寸、文字及图框层，应用通用/机械规范。FreeCAD 底稿的层名以视图组织，重新按线型分类时检查每条实体用途。避免把隐线改成可见轮廓。
3. 采用二维原生尺寸（DIMENSION 或 CAD 自身关联尺寸功能），重新核实测量值、比例、覆盖文字、箭头、尺寸界线和文字方向。外部 DXF 若只有 LINE/TEXT 等分解的尺寸，需要说明关联性丢失并按需重建。
4. 在当前图纸设置中核对图幅、边距、单位。将图框作为独立块组织。按实际比例打印预览，检查每一页的线宽、裁切、中文字体、直径符号和小数尾零。导出 PDF 后核实实际页面尺寸。保存新的 DXF，再用目标 CAD 引擎重新打开测量。
5. 如用户明确要求 DWG，通过可用且有许可的 DWG 引擎完成另存和原生重开验收。不要将转换器未经验证的输出宣称为可编辑原生 DWG。

操作参考 [LibreCAD 图纸完成与打印](https://docs.librecad.org/en/latest/guides/completion.html) 及 [QCAD 社区版与专业版许可](https://qcad.org/en/license/)。

## 5. OpenSCAD 参数源与投影

OpenSCAD 适用于尺寸明确且可用 CSG 参数定义的零件。脚本数字通常以设计约定的毫米解释，STL 不记录可靠物理单位。以下独立示例定义 60×40×15 的块和直径 10 的贯通孔。

```scad
module part() {
    difference() {
        cube([60, 40, 15]);
        translate([20, 10, -1])
            cylinder(h=17, d=10, $fn=128);
    }
}
part();
```

保存为 `part.scad`。以下命令把可信源码导出到新文件。macOS 应用包和 Windows 可以使用 OpenSCAD 实际可执行文件的完整路径。

```sh
openscad -o part.stl part.scad
```

需要顶视轮廓时创建另一份 `top.scad`，内容为上面的模块定义，将最后的 `part();` 替换为 `projection(cut=false) part();`。剖切中部可用 `projection(cut=true) translate([0,0,-7.5]) part();`。

```sh
openscad -o top.dxf top.scad
openscad -o top.svg top.scad
```

`projection(cut=false)` 是沿 Z 向 XY 平面的投影，`cut=true` 仅取 z=0 截面。其投影没有自动生成国标三视图、隐线、剖切符号、粗糙度或尺寸。$fn 等细分参数也会影响圆形轮廓。用已知 SCAD 参数核对模型并据正式工程图需求补充可编辑尺寸、剖视、形位和技术要求。

操作依据 [OpenSCAD 语言投影](https://files.openscad.org/documentation/manual/The_OpenSCAD_Language.html)、[命令行导出](https://files.openscad.org/documentation/manual/Using_OpenSCAD_in_a_command_line_environment.html)。

## 6. 验证与维护

安装相应 CAD 引擎后，在仓库根目录运行以下测试。

```sh
python3 -m unittest discover -s tests -p 'test_cad*.py' -v
# 也可 GB_DRAWING_FREECAD=/path/to/freecadcmd 或 GB_DRAWING_BLENDER=/path/to/blender
# 独立 bpy 环境可设置 GB_DRAWING_BPY_PYTHON=/path/to/python
```

测试自动跳过缺少对应 CAD 引擎的场景。若测试 Python 已安装 ezdxf，会进一步重读 DXF 并检验毫米单位、视图实体包围盒和偏置圆孔坐标。其余用例核对 FreeCAD STEP/FCStd、容器变换、失败与不覆盖、Blender 求值后修改器、单位、轴向、开口网格和大网格预览控制。首次在新设备出正式图，仍需真实检测原生打印预览、字体、DXF/DWG 互操作及目标 CAD 版本。

本轮 macOS Apple Silicon 已实测 FreeCAD 26.3 控制台、Blender 4.5.3 LTS 原生后台命令和独立 bpy 模块。两种 Blender 调用方式分别配合 FreeCAD 运行六项集成测试，均通过，包括 ezdxf 1.4.5 对实际 DXF 实体的复核。Linux 和 Windows 原生引擎调用及 GUI 打印需在目标平台验证。版本和软件文档维护入口核对日期为 2026-12-28。
