# 国标机械与电气制图

`$gb-mechanical-drawing` 用于机械加工图、装配图、电气原理图、接线图和安装布置图的制作与校审。沿用原技能名与个人 DWG 工作流。规则、示例和常用数值表随技能安装，日常查用可离线完成。按完整标准号可直接展开相关步骤、常用表值和校验方法。

[技能入口](skills/gb-mechanical-drawing/SKILL.md) · [通用制图](skills/gb-mechanical-drawing/standards/CN/GB/common.md) · [机械与公差](skills/gb-mechanical-drawing/standards/CN/GB/mechanical.md) · [电气与接线](skills/gb-mechanical-drawing/standards/CN/GB/electrical.md) · [校验脚本](skills/gb-mechanical-drawing/references/validation.md) · [跨设备指令](另一台设备复用指令.md)

## 安装或直接使用

已打开本项目时可直接指定 [SKILL.md](skills/gb-mechanical-drawing/SKILL.md)。需要在其他项目调用时，从仓库根目录安装。核心脚本使用 Python 3.9+ 标准库，建议 3.11 或 3.12。安装不会下载 CAD、字体、标准文件或 Python 包。

**macOS / Linux**

```sh
sh install.sh --check-only
sh install.sh
```

**Windows PowerShell**

```powershell
.\install.ps1 -CheckOnly
.\install.ps1
```

PowerShell 安装及旧版注册表检查无需 Python。也可跨平台使用 `python3 install.py`（Windows 用 `py -3 install.py`）。安装器读取 `CODEX_HOME`，默认将技能装入用户主目录的 `.codex/skills/gb-mechanical-drawing`。新会话中输入 `$gb-mechanical-drawing`。

| 选项 | macOS / Linux 和 Python | PowerShell |
|---|---|---|
| 只查资源、引擎位置和安装冲突 | `--check-only` | `-CheckOnly` |
| 省略原个人图框与样图 | `--portable` | `-Portable` |
| 自定义 skills 父目录 | `--skills-root "/path/to/skills"` | `-SkillsRoot 'D:\workspace\skills'` |

无个人素材授权时选精简安装，例 `sh install.sh --portable`。两种安装方式都只复制 [资源清单](skills/gb-mechanical-drawing/resources.json) 中的文件。同名技能相同则直接复用，有差异时列出并保留原目录。升级时可先安装到独立临时目录，比对后备份旧版再替换。不要直接上传含本地 PDF 的工作区。

## 可直接运行的例子

在仓库根目录执行下面的命令。它们不需要联网或 CAD。最后一条新建 SVG，文件已存在时拒绝覆盖。

```sh
cd skills/gb-mechanical-drawing
python3 scripts/check.py --json
python3 scripts/standards.py show 1804 --system CN/GB
python3 scripts/tolerance.py linear m 30
python3 scripts/gbcheck.py examples/mechanical.json --personal --strict
python3 scripts/gbcheck.py examples/electrical.json --netlist examples/netlist.xml --strict
python3 scripts/frame.py A3 --binding --projection first --svg new-frame.svg
```

`linear m 30` 取 ±0.2 mm。30.1 mm 同级已进入 ±0.3 mm 的下一段。只有设计明确采用相应一般公差且尺寸适用时才查该表。校验器返回 0 表示自动项无阻断，1 表示发现问题，2 表示输入或依赖错误。`--strict` 将警告也计入失败，人工复核项始终单列。加 `--explain` 会随错误和警告列出明确引用的国标对应章节。

## 工具与交付

| 输入或需求 | 可用路径 |
|---|---|
| STEP、FCStd 实体 | [FreeCAD](skills/gb-mechanical-drawing/references/cad.md) 读取保存的几何、包围盒及体积，输出第一角 SVG 三视图，可选 DXF 几何底图。工程图继续用 TechDraw 建立尺寸和页面 |
| BLEND、STL、OBJ | [Blender](skills/gb-mechanical-drawing/references/cad.md) 后台核对网格、拓扑和世界坐标，生成正交线框预览。网格缺少的螺纹、精度等回到设计依据确认 |
| 二维图与脚本模型 | LibreCAD、QCAD CE 编辑 DXF，OpenSCAD 生成投影。可用 [ezdxf 检查](skills/gb-mechanical-drawing/references/dxf.md) 原生尺寸、覆盖、图层和样式 |
| 电气图 | KiCad 原生 ERC、XML 网表和端点比对。QElectroTech 项目可用设备、端子、接线和跨页清单辅助复核 |
| 原个人 DWG | [个人配置](skills/gb-mechanical-drawing/references/制图与验收.md) 配合[图框副本](skills/gb-mechanical-drawing/assets/图框模板.dwg)、[原排版参考](skills/gb-mechanical-drawing/assets/散热器排版参考.png)、已授权汉仪长仿宋和兼容 DWG 引擎，先确认 PNG，再交可编辑 DWG 并复查原生打印 |

脚本只对声明数据和可读取的实体提供证据。图面可读性、适用条文、设计批准和电气安全等仍需对应的设计与验证记录。

## 国标文件和其他国家标准

[标准体系与资料维护](skills/gb-mechanical-drawing/references/standards.md) 说明如何查询、获取和更新。2026-12-28 快照包含 **75 条中国国标题录**（73 现行、1 即将实施、1 历史废止）及 11 条 ISO、IEC、DIN、JIS、ASME 题录。现有可执行国标规则为 `CN/GB`，其他体系提供版次及官方入口，不混用中国规则。

[参考副本来源](skills/gb-mechanical-drawing/standards/CN/GB/sources.json) 登记了 12 份公开可访问的资料及 SHA-256。已获准本地查阅时可在技能目录运行以下命令。无需为使用技能而下载所有原件。

```sh
python3 scripts/standards.py fetch --system CN/GB --all
python3 scripts/standards.py verify
python3 scripts/standards.py list --local
```

PDF 在 `standards/CN/GB/local/`，与公开源码分开，不进入 Git 和安装包。已安装技能可将 `GB_DRAWING_STANDARDS_HOME` 指向工作区的 `skills/gb-mechanical-drawing/standards` 绝对路径，共享同一份资料。采标版权、验证或授权限制导致部分文件只有题录。GB/T 4208-2017 的副本为基本版，未合并第 1 号修改单。

## 维护与许可

需要独立技能压缩包时，在仓库根目录执行 `python3 tools/package_skill.py outputs/gb-mechanical-drawing-portable.zip`。仅包含精简安装清单中的技能目录，可解压到空的 skills 目录，已有版本先比对。脚本拒绝覆盖同名文件。

在仓库根目录运行 `python3 -m unittest discover -s tests -v`。CAD 实测按本机可用引擎启用，可选测试环境见 [CAD 工作流](skills/gb-mechanical-drawing/references/cad.md)。确认跳过的项目后再判断实际验证范围。

本次原创程序、规则说明、示例与生成的简式图框采用 [MIT](LICENSE)。基线个人素材、第三方程序、字体和标准正文各有权利边界，详见 [NOTICE](skills/gb-mechanical-drawing/NOTICE.md)。
