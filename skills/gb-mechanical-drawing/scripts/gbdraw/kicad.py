"""Read-only checks on KiCad's 'sch export netlist --format kicadxml' output."""

from xml.etree import ElementTree as ET

BASIS = "KiCad 网表一致性"


def _attr(element, name, path):
    value = element.get(name)
    if not value or not value.strip():
        raise ValueError(f"{path} 缺少有效属性 {name}")
    return value


def _pin_numbers(node, path):
    return {_attr(pin, "num", path) for pin in node.findall(path)}


def inspect_netlist(path, report):
    xml = path.read_text(encoding="utf-8-sig")
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml or "\x00" in xml:
        raise ValueError("仅接受普通 UTF-8 KiCad XML 网表，不处理 DTD 或外部实体")
    try:
        root = ET.fromstring(xml)
    except ET.ParseError as exc:
        raise ValueError(f"无法读取 KiCad XML 网表，{exc}") from exc
    components, nets = root.findall("components/comp"), root.findall("nets/net")
    if root.tag != "export" or not components or not nets:
        raise ValueError("需要包含元件与网络的 KiCad XML 网表，使用 sch export netlist --format kicadxml")
    libraries = {
        (part.get("lib"), part.get("part")): _pin_numbers(part, "pins/pin")
        for part in root.findall("libparts/libpart")
    }
    devices = {}
    for i, comp in enumerate(components):
        loc = f"components[{i}]"
        ref = _attr(comp, "ref", loc)
        if ref in devices:
            report.error("XML.DEVICE", loc, f"重复物件编号 {ref}", BASIS)
        if ref.endswith("?"):
            report.warn("XML.ANNOTATE", loc, f"{ref} 尚未完成编号", BASIS)
        source = comp.find("libsource")
        pins = _pin_numbers(comp, "units/unit/pins/pin")
        if not pins and source is not None:
            pins = libraries.get((source.get("lib"), source.get("part")), set())
        devices[ref] = pins
    endpoints, names, codes = {}, set(), set()
    for i, net in enumerate(nets):
        loc = f"nets[{i}]"
        code, name = _attr(net, "code", loc), _attr(net, "name", loc)
        if code in codes or name in names:
            report.error("XML.NET", loc, f"网络编号 {code} 或名称 {name} 重复", BASIS)
        codes.add(code)
        names.add(name)
        nodes = net.findall("node")
        if not nodes:
            report.error("XML.EMPTY", loc, f"网络 {name} 无端点", BASIS)
        contacts = set()
        for j, node in enumerate(nodes):
            position = f"{loc}.node[{j}]"
            ref, pin = _attr(node, "ref", position), _attr(node, "pin", position)
            if (ref, pin) in contacts:
                report.warn(
                    "XML.REPEATED", position, f"{ref}:{pin} 在同一网络重复出现，核实共用焊盘或重复节点", BASIS
                )
            contacts.add((ref, pin))
            if ref not in devices or (devices[ref] and pin not in devices[ref]):
                report.error("XML.TERMINAL", position, f"{name} 引用了未定义端点 {ref}:{pin}", BASIS)
            if endpoints.setdefault((ref, pin), name) != name:
                report.error("XML.CONFLICT", position, f"{ref}:{pin} 同时属于多个网络", BASIS)
        if len(contacts) == 1 and not any(
            "no_connect" in node.get("pintype", "").split("+") for node in nodes
        ):
            report.warn("XML.SINGLE", loc, f"网络 {name} 仅有一个端点，核实引出、未接或遗漏连接", BASIS)
    missing = sorted(ref for ref, pins in devices.items() if not pins)
    if missing:
        report.manual(
            "XML.PINS",
            "components",
            "部分物件没有引脚定义，仅核实物件存在。见 facts.netlist.no_pin_list",
            BASIS,
        )
    report.facts["netlist"] = {
        "tool": root.findtext("design/tool"),
        "components": len(components),
        "networks": len(nets),
        "endpoints": len(endpoints),
        "no_pin_list": missing,
    }
    report.manual(
        "XML.ERC",
        "nets",
        "网表不含完整图形与接线数据。另看 ERC、符号、交叉、页间引用和实物接线",
        "GB/T 6988.1-2024",
    )
    return endpoints
