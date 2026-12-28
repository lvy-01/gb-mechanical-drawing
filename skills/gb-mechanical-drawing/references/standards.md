# 标准体系、题录与参考原件

先看图纸的标题栏、合同、技术条件和设计基准。为每个交付物锁定体系、编号、版次、适用日期和修改单。项目可能同时采用多套标准。例如安装板按中国机械图出图，采购件保持供应商 ASME 尺寸与公差定义，设备接线文件按 IEC 编制。记录各自范围和冲突。若同一特征存在互斥要求，指出尺寸、投影、基准或符号差异，确认采用哪一项后再改图。

## 现有覆盖

| 体系 | 本地内容 | 适用范围 |
|---|---|---|
| [CN/GB](../standards/CN/GB/catalog.json) | 中国国家标准的官方题录快照、[通用](../standards/CN/GB/common.md)、[机械](../standards/CN/GB/mechanical.md)、[电气](../standards/CN/GB/electrical.md)指南、数值及辅助脚本 | 仅针对指南与脚本明确支持的场景 |
| [INT/ISO](../standards/INT/ISO/catalog.json) | 比例、正投影、图线、尺寸与公差表达 | 官方版次入口 |
| [INT/IEC](../standards/INT/IEC/catalog.json) | 电气文件、标识和参照代号 | 官方版次入口 |
| [DE/DIN](../standards/DE/DIN/catalog.json) | 德国采用的图线规则示例 | 官方版次入口 |
| [JP/JIS](../standards/JP/JIS/catalog.json) | 日本机械制图示例 | 官方版次入口 |
| [US/ASME](../standards/US/ASME/catalog.json) | 美国尺寸与公差规范示例 | 官方版次入口 |

`CN/GB` 以外收录的是选定题录，标题为简要中文释义，未做逐条规则展开或自动合规判定。新项目不能仅凭国家、语言、字体、文件扩展名或软件默认值猜测版次、投影法、精度或公差含义。

中国标准的采标标记 `adopted` 只表示公开目录标示采标。要核对具体采用的国际版次、等同/修改/非等效关系及国家差异。国际修订不自动修改国内文本。GB/T 5094.1-2018 与 2026 版同时收录是为了查过渡期，2026 版的实施日为 2027-05-01。GB/T 7159-1987 已废止，用于识别旧图。所有状态以题录 `checked` 日期为准，判断新图适用性前注意版本变更。

## 离线定位

从技能目录执行。无需网络即可看规则、搜题录、定位本机 PDF、核对指纹。

```sh
python3 scripts/standards.py show 14689 --system CN/GB
python3 scripts/standards.py show "GB/T 4026-2025" --json
python3 scripts/standards.py list 端子 --json
python3 scripts/standards.py list --system INT/IEC
python3 scripts/standards.py list --local
python3 scripts/standards.py verify
```

`show` 直接打印对应版次的本地规则段落、表值和例子，JSON 放在 `records[].guidance`。多条命中时先用 `list` 选择完整标准号，避免混淆版本。若体系仅有题录会明确标出。按号或名称筛选时同时显示官方入口和本地指南。JSON 额外提供发布日期、实施日期等可得字段。历史记录可能缺少日期，保留空值。安装包自带全部题录与工作规则。实体原件按 `standards/<地区>/<组织>/local/<编号和版次>/document.pdf` 存放，`source.json` 记录获取时间、来源、长度及 SHA-256。只在本机保留，不进版本控制，不参与安装打包。

多份安装共享已下载文件时，把环境变量 `GB_DRAWING_STANDARDS_HOME` 设为含 `CN` 等子目录的仓库 `standards` 绝对路径。它只影响 PDF 的读写位置，规则和来源索引仍读取当前技能版本。

## 参考副本的获取与维护

[参考副本清单](../standards/CN/GB/sources.json) 中记录了公开教学、技术资料和政府附件的地址、页数、指纹与局限。校核版次和主要内容后仍需以获授权的正式文本及适用修改单作最终依据。扫描件可能没有独立封面或文本层。GB/T 4208-2017 存的是基本版，另有第 1 号修改单。清单中的文件不代表全部题录都有全文。

```sh
# 仅在需要本地原件且有查阅权限时执行。只取已登记来源
python3 scripts/standards.py fetch "GB/T 1804-2000" --system CN/GB
python3 scripts/standards.py fetch --system CN/GB --all
# 导入另行获准取得的本地副本，先核对编号、版次、修改单及文件可读性
python3 scripts/standards.py import-pdf "GB/T 18135-2008" --system CN/GB --file "/path/to/standard.pdf" --source "本项目获授权的标准库"
```

- 只有 `fetch` 发出网络请求。它按清单顺序取 HTTPS 文件，校对 PDF 头尾及登记的 SHA-256。已保存的文件仅校验。内容变化、网页验证、登录或传输失败会报错，保持原件。重新执行可接续已完成项。它不自动解验证码、登录、购买或解密文件。
- `import-pdf` 由提供者核实文件身份。工具只检查文件外形、大小和登记完整性，不自动识别封面。导入来源不能含密钥或个人登录信息。每一版保留一份本地副本。更换副本前另行归档旧目录并保留来源说明。
- `verify` 检查全部题录、来源指纹格式、现有文件与登记。未下载的可选文件不算校验失败。输出同时列出可获取数和实际本地数。0 表示指定检查通过，1 表示至少一项获取或文件校验失败，2 表示参数、目录或选择范围有误。
- 公开下载、在线阅读、复制与公开再分发的授权范围可能不同。依据[国家标准管理办法第十条](https://www.samr.gov.cn/zw/zfxxgk/fdzdgknr/fgs/art/2023/art_49eccc4e3ee4480a970d239500fae513.html)和[标准出版管理办法第七条](https://www.samr.gov.cn/zw/zfxxgk/zc/xzgfxwj/art/2023/art_90ed8d36366f4183b32167dde8feef39.html)，本项目公开分发原创指南、题录及来源信息。没有再分发授权的正文留在本地。不要把工作区连同 `local/` 上传或打包。

## 后续扩展

1. 目录采用 `standards/<地区>/<组织>/`。地区用两位国家或地区代码，国际组织用 `INT`。组织是该地区下的标准体系标识，比如 GB、JIS、ISO。同一地区可以有多个组织。
2. 在 `catalog.json` 写 `schema: 1`、`system`、`name`、核对日 `checked` 和 `records`。每条记录至少包含带版次的 `code`、`title`、`status`、官方 HTTPS `official`。采用“体系 + 完整标准号和版次”定位，同一标准换版新增记录，按历史项目需要保留旧版。资料齐备后加相对本目录的 `guides`。在对应 Markdown 二至四级标题下一行写 `<!-- standards GB/T 1804-2000 -->`，多个完整编号用 ` | ` 分隔，供 `show` 提取。原件来源独立放在 `sources.json`。
3. 只新增经核实的规则。数值需写清适用范围、单位、分段端点、空值、例外和来源。将新体系的可执行规则放入 `scripts/gbdraw/` 的独立子包，显式接入 CLI。尚未实现的体系不得回退到 CN/GB。配套正反例应包含至少一例不同体系可能得出不同结论的图纸。
4. 在 `resources.json` 登记新增可安装文件并更新技能路由。不要登记 `local/`。运行题录校验、单元测试和安装到临时目录的验证，确认旧版文件、原件和用户现有技能未被覆盖。

中国目录由指南中的官方链接选定版次。维护者在仓库根目录运行 `python3 tools/refresh_cn_catalog.py --cache work/本轮题录 --out work/candidate.json`，按次使用新的缓存目录及输出文件。脚本按公开目录核对已选标准，不自动升级采用版次。中断可沿用同一缓存继续。比较新旧 JSON，核实替代关系和新增修改单，更新相应的离线表与测试后再合并。
