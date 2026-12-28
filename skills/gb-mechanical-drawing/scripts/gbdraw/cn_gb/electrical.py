"""Connectivity checks for a declared set of pages, physical objects and wires."""

from ..fields import items, label, records

DRAWING = "工程一致性 · GB/T 6988.1-2024"
TERMINAL = "端点一致性 · GB/T 18656-2025"


def _names(values, path, report):
    names = set()
    for i, name in enumerate(items(values, path)):
        label(name, f"{path}[{i}]")
        if name in names:
            report.error("ID.DUPLICATE", f"{path}[{i}]", f"重复标识 {name}", "清单一致性")
        names.add(name)
    return names


def _check_color(wire, path, report):
    if "role" in wire:
        label(wire["role"], path + ".role")
    if "insulation_color" not in wire:
        return
    role = wire.get("role", "")
    color = label(wire["insulation_color"], path + ".insulation_color")
    basis = "GB/T 4026-2025 · 常规绝缘颜色识别，例外需核实"
    expected = {"PE": "GNYE", "N": "BU"}
    if role in expected and color != expected[role]:
        report.warn(
            "WIRE.COLOR", path, f"{role} 常规识别色为 {expected[role]}，请核实实际标记及适用例外", basis
        )
    elif role in ("LINE", "DC", "SIGNAL", "FE") and color == "GNYE":
        report.warn("WIRE.PROTECTIVE_COLOR", path, "普通非保护导体使用了黄绿双色，请核实角色及标记", basis)
    elif role not in ("PE", "N", "LINE", "DC", "SIGNAL", "FE"):
        report.manual("WIRE.COLOR", path, "角色缺失、复合或属特殊用途，请按导体实际功能和标记方式核实", basis)


def _check_ports(data, pages, networks, report):
    ports = {}
    for path, port in records(data, "ports", ("page", "peer", "net"), (), report, empty=True):
        for key in ("page", "peer", "net"):
            label(port[key], path + "." + key)
        if port["page"] not in pages:
            report.error("PORT.PAGE", path, f"未定义图页 {port['page']}", DRAWING)
        if port["net"] not in networks:
            report.error("PORT.NET", path, f"接线清单无网络 {port['net']}", DRAWING)
        ports[port["id"]] = (path, port)
    for path, port in ports.values():
        ref = port["peer"]
        if ref not in ports:
            report.error("PORT.MISSING", path, f"未定义对端 {ref}", DRAWING)
            continue
        peer = ports[ref][1]
        if peer["peer"] != port["id"] or peer["page"] == port["page"] or peer["net"] != port["net"]:
            report.error("PORT.PAIR", path, f"核对与 {ref} 的双向引用、不同页号及同一网络", DRAWING)


def check_electrical(data, report):
    pages = set()
    for path, page in records(data, "pages", (), ("total", "revision"), report):
        pages.add(page["id"])
        if "total" in page:
            if type(page["total"]) is not int:
                raise ValueError(path + ".total 应为整数")
            if page["total"] != len(data["pages"]):
                report.error("PAGE.TOTAL", path, "总页数与清单长度不同", DRAWING)
        if "revision" in page:
            rev = label(page["revision"], path + ".revision")
            if rev != data["title"]["revision"]:
                report.error("PAGE.REVISION", path, "页版次与本图册版次不一致", "清单约定 · 单一版次")

    defined = set()
    for path, device in records(data, "devices", ("terminals", "pages"), (), report):
        for page in sorted(_names(device["pages"], path + ".pages", report) - pages):
            report.error("DEVICE.PAGE", path, f"未定义图页 {page}", DRAWING)
        for pin in _names(device["terminals"], path + ".terminals", report):
            defined.add((device["id"], pin))

    used = {}
    networks = set()
    for path, wire in records(data, "wires", ("from", "to", "net"), ("role", "insulation_color"), report):
        net = label(wire["net"], path + ".net")
        networks.add(net)
        for side in ("from", "to"):
            loc = path + "." + side
            pair = items(wire[side], loc)
            if len(pair) != 2:
                raise ValueError(loc + " 应为 [设备标识, 端子标识]")
            endpoint = (label(pair[0], loc), label(pair[1], loc))
            name = ":".join(endpoint)
            if endpoint not in defined:
                report.error("WIRE.TERMINAL", loc, f"未定义端点 {name}", TERMINAL)
            elif used.setdefault(endpoint, net) != net:
                report.error("WIRE.NET", loc, f"{name} 同时属于 {used[endpoint]} 和 {net}", TERMINAL)
        if wire["from"] == wire["to"]:
            report.error("WIRE.SELF", path, "起点与终点是同一物理端点", "清单一致性")
        _check_color(wire, path, report)

    if "ports" in data:
        _check_ports(data, pages, networks, report)
    elif len(pages) > 1:
        report.manual("PORT.COVERAGE", "ports", "未提供跨页引用，确认各页连接及有效作用域", DRAWING)
    report.facts["electrical"] = {
        "pages": len(pages),
        "devices": len(data["devices"]),
        "terminals": len(defined),
        "wires": len(data["wires"]),
        "networks": len(networks),
        "unused_terminals": [list(x) for x in sorted(defined - used.keys())],
    }
    report.manual(
        "ELEC.SYMBOL", "devices", "按图核对功能符号、常态、端子资料、备用端及跨页标识", "GB/T 4728 系列"
    )
    report.manual(
        "ELEC.SAFETY", "wires", "另核实际配线、保护、额定、安装条件及适用安全要求", "需设计与现场证据"
    )


def compare_netlist(data, endpoints, report):
    """Only manifest wires are in scope. Do not turn other schematic nets into missing wires."""
    for i, wire in enumerate(data["wires"]):
        for side in ("from", "to"):
            pair = tuple(wire[side])
            actual = endpoints.get(pair)
            if actual != wire["net"]:
                report.error(
                    "NETLIST.MISMATCH",
                    f"wires[{i}].{side}",
                    f"{':'.join(pair)} 预期 {wire['net']}，网表为 {actual or '未找到'}。检查作用域和版次",
                    "清单与 KiCad 网表逐端点比对",
                )
