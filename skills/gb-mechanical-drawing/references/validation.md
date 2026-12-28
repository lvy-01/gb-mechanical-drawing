# 辅助校验与证据

从技能目录运行。核心脚本只用 Python 3.9+ 标准库。Windows 可将 `python3` 换为 `py -3`。原始文件只读。清单示例用于说明字段，应替换为本件真实数据，不能把示例的设计值当作核验证据。

## 按输入选择

| 已有资料 | 执行 | 能验证的范围 |
|---|---|---|
| 机械数据 | `python3 scripts/gbcheck.py examples/mechanical.json --personal --strict` | 图幅、字高、线宽、投影位置、标称与显示、公差分段、孔深信息 |
| DXF | `python3 scripts/gbcheck.py part.dxf --json` | 原生实体、覆盖、测量点、样式、图层和图块。先按 [DXF 检查](dxf.md) 安装可选 ezdxf |
| 电气数据 | `python3 scripts/gbcheck.py examples/electrical.json --json` | 图页、设备、端子、线号、同一端点的网络、跨页引用、已声明的颜色冲突 |
| KiCad XML | `python3 scripts/gbcheck.py examples/netlist.xml --json` | 已导出的器件、引脚及网络连接的一致性 |
| 电气清单与网表 | `python3 scripts/gbcheck.py examples/electrical.json --netlist examples/netlist.xml --strict --json` | 清单声明的每个线端是否在同版网表的同名网络上 |
| STEP、FCStd、BLEND、STL、OBJ | 先用 [FreeCAD 或 Blender 脚本](cad.md) | 实体或网格状况、单位与几何预览。生成的 report.json 是模型报告，不能直接当图纸清单 |
| DWG、图片、PDF | 在相应引擎检查，能导出 DXF 时检查副本。按确定的证据制作 JSON | 无原生尺寸信息时保留人工项。不得改扩展名代替真实格式转换 |

默认规则体系为 `CN/GB`。JSON 清单也必须显式声明相同体系。脚本遇到未实现的 `--system` 会拒绝套用中国规则。普通机械图不加 `--personal`。传入该开关才会检查个人模板、长仿宋、1:1 等对应偏好。

## 读报告

`--json` 输出 `status`、`exit_code`、`counts`、`facts` 与 `findings`。如需在同一报告中直接查看出处，加 `--explain`。脚本按错误与警告中明确引用的标准号和版次附上离线指南段落，JSON 中为 `guidance`。同一版次只列一次。纯数据矛盾和个人偏好不会补作国标条文。每个发现项有 `level`、`code`、`path`、`message`、`basis`。记录原文件版本、命令、依据、实际观察及没有检查到的内容。JSON 路径的数组下标从 0 开始。

| 返回码 | 含义 |
|---|---|
| 0 | 自动检查在当前策略下无阻断项。`manual` 需人工复核，普通模式还可有 `warning` |
| 1 | 有 `error`，或在 `--strict` 模式下出现 `warning` |
| 2 | 输入结构、格式、参数、依赖或文件读取失败。修复后重查。运行时输入错误的 JSON 状态为 `input_error` |

`error` 也可能表示数据内部矛盾。例如端点不存在说明当前清单无法闭合，不能仅凭该结果宣布实物违规。无论返回码多少都需逐项查看 `manual`。脚本不批准发图、投产、通电或安全认证。

## 编制图纸清单

使用 UTF-8 JSON。空白 ID、重复键、未定义字段、非有限数、把布尔值当数值等会造成输入错误。数据缺失应保留为缺项或在说明中记录，不能虚构证据来获得返回码 0。无法建立完整清单时改用原生文件检查并列出范围。

### 共同字段

- `version` 固定为整数 1，代表清单格式版本。`system` 取 `CN/GB`。`kind` 取 `mechanical` 或 `electrical`。
- `title` 含 `name`、`number`、`revision` 三个字符串。图号和版次从真实标题栏取，检查器验证填报与清单一致性，不能核实签审真伪。
- `sheet` 填 A0～A4 基本幅面的标称值。字段是 `size`、纸面 `width_mm`、`height_mm`、布尔 `binding`（左装订）、`margins_mm` 四边 `left/top/right/bottom`。检查按横竖方向取宽高。图框线至纸边的数值与打印机不可打印区域分开。不同幅面的图页分组核对。
- 可选 `han_height_mm` 表示普通汉字的纸面标称字高。应采用测量值或样式换算结果。CAD 字号、SVG em 方框不一定等于可见字高。

设计时可用 `python3 scripts/frame.py A4 --portrait --binding` 查应有纸面规格。审图时必须输入实际图框值，避免用计算出的目标值替代观察。加 `--svg new.svg` 生成 180 × 56 mm 简式项目标题栏，默认投影栏可编辑。明确选用投影法时加 `--projection first` 或 `--projection third` 生成符号。字形、栏格内容、分区和项目签审要求仍需调整。脚本拒绝覆盖旧 SVG。

### 机械

以 [mechanical.json](../examples/mechanical.json) 为起点。

| 字段 | 语义 |
|---|---|
| `scale`、`projection` | 表示主比例的字符串如 `1:2`，另填 `first` 或 `third`。额外局部比例单独复核 |
| `line_widths_mm` | 普通机械图的 `thick`、`thin` 纸面公称宽度。检查常用系列及约 2:1 的粗细组合。程序用 4% 相对容差兼容 0.25/0.13 等系列取整，此阈值是工具约定 |
| `font` | 可选的真实字体族名。个人配置检查 HYSWLongFangSong，实际字形仍看打印 |
| `views` | 可选基本视图组。每项 `id` 为 front/top/bottom/left/right，至少有 front。填中心 `x_mm`、`y_mm`，纸面原点在左下、向右向上为正。SVG 的 y 要先用纸高减去。检查中心是否在内框和投影相对侧别，未检查视图整体范围及重叠。移位、旋转、局部、剖面等不按此字段判定 |
| `dimensions` | 非空普通标称长度数组。用 `id` 定位，`value_mm` 必填。可选 `measured_mm` 表示同单位、同基准的模型或定义点实长，`shown` 是去除前缀、单位及偏差后的主数值字符串，例如 `"30.0"`，`native` 为布尔值 |
| `dimensions[].general` | 只在设计确实采用 GB/T 1804 且该尺寸适用时填。字段为 `kind`（linear 普通长度或 edge 倒圆半径和倒角高度）、`grade`（f/m/c/v）以及 `plus_minus_mm`（声明的单侧偏差绝对值）。特注、配合、参考尺寸、理论正确尺寸不可套用 |
| `holes` | 可选孔组，填 `id`、正整数 `count`、`source`、布尔 `through`，以及 `diameter_mm` 或 `thread`。盲孔填同端面起算的 `depth_mm`，盲螺孔再填 `thread_depth_mm`。孔位、钻尖、牙型和加工余量需另核 |

标称与回读的差异按 0.000001 mm 数值误差处理，此阈值用于找几何或单位不一致，与制造公差无关。实测工件验收另有检验依据。若 D1 的 `shown` 被改为 `"31.0"`，会报 `DIM.DISPLAY`。将 30 的 m 级一般偏差填成 0.3 会报 `DIM.TOLERANCE`。只把尾零删掉则是个人配置警告。

### 电气

以 [electrical.json](../examples/electrical.json) 和[电气实例](../standards/CN/GB/electrical.md)为起点。按一个图号、统一版次建一份清单。保留前导零，实体 ID 应包括必要的层级与位置。这里的字段名与颜色标记为工具输入约定。

| 字段 | 语义 |
|---|---|
| `pages` | 非空数组，填唯一页 `id`。可填整数 `total` 及 `revision` 与图册核对 |
| `devices` | 每个实体只有一条记录，含唯一 `id`、物理端子字符串数组 `terminals` 和出现页号数组 `pages`。多单元芯片、分画的继电器线圈和触点归同一实体 |
| `wires` | 每根物理导线有记录键 `id`、`from` 和 `to` 两端、网络 `net`。端点写为二元数组如 `["-K1", "A1"]`。同一电位可有多条导线，不同物理端点不能只凭相同显示名合并。未使用端口在 `facts.electrical.unused_terminals` 汇总 |
| `role` 和 `insulation_color` | 线记录中的可选属性。仅在实际采用绝缘颜色识别时输入。PE 常规为 GNYE（黄绿），N 常规为 BU（蓝）。LINE、DC、SIGNAL、FE 使用黄绿会提醒复核。复合或其他角色转人工。图层颜色不能当绝缘颜色 |
| `ports` | 可选成对跨页引用数组，每项有唯一 `id`、`page`、`net`、`peer`（对端 ID）。需异页、同一网络、互相指向。多分支按成对引用逐一记录。未提供时人工核实跨页关系 |

将 W001 的终点改为 `["-K1","A3"]`，脚本会指出 `WIRE.TERMINAL`。若接到存在但网络不同的 A2，网络归属和外部 XML 对比也会提示。未列在清单的额外 KiCad 网络不会自动判成漏线。

## KiCad 与 QElectroTech

在新工作目录用原理图副本执行。以下按 [KiCad CLI 10 官方手册](https://docs.kicad.org/10.0/en/cli/cli.html) 的 `sch` 命令编写。macOS 可使用 `/Applications/KiCad/KiCad.app/Contents/MacOS/kicad-cli`，其他版本先核对 `sch erc --help` 和 `sch export netlist --help`。

```sh
kicad-cli sch erc --format json --exit-code-violations -o erc.json board.kicad_sch
kicad-cli sch export netlist --format kicadxml -o board.xml board.kicad_sch
python3 scripts/gbcheck.py board.xml --json
python3 scripts/gbcheck.py connections.json --netlist board.xml --json
```

ERC 是独立报告。逐条审阅，包括排除项，不能把 erc.json 传给清单接口。网表模式检查元件引用、引脚编号定义（如已导出）、同一物理端点跨网、网络重名、单端网络及未完成编号。无引脚定义时仅核实器件存在。未导出的对象和网络不可由 XML 证明。保留 KiCad 完整网络名称与层级前缀，别名须先显式对齐。双端同名也不能证明物理布线顺序或跨页图符正确。

[netlist.xml](../examples/netlist.xml) 是与接线示例对应的人工构造最小样本。QElectroTech 使用原生工程管理图页、元件、端子和连接，保留可编辑项目。将核实过的端点和线号按上述结构记录后检查，图形节点、触点关联与实际打印在原生工程中复核。此工具未实现 QET 原生解析。
