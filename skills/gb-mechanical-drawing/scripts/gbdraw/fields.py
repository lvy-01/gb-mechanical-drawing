"""Strict JSON fields shared by discipline and regional drawing checks."""

import json
import math


def _unique(pairs):
    data = {}
    for key, value in pairs:
        if key in data:
            raise ValueError(f"JSON 重复键 {key!r}，请合并后重试")
        data[key] = value
    return data


def _reject_number(value):
    raise ValueError(f"JSON 不允许 {value!r}")


def obj(value, path, required, optional=()):
    if type(value) is not dict:
        raise ValueError(f"{path} 应为 JSON 对象")
    missing = set(required) - value.keys()
    if missing:
        raise ValueError(f"{path} 缺少 {', '.join(sorted(missing))}")
    extra = value.keys() - set(required) - set(optional)
    if extra:
        raise ValueError(f"{path} 有未知字段 {', '.join(sorted(extra))}，参见 references/validation.md")
    return value


def items(value, path, *, empty=False):
    if not isinstance(value, list) or (not empty and not value):
        raise ValueError(f"{path} 应为{'非空' if not empty else ''}数组")
    return value


def label(value, path):
    if not isinstance(value, str) or not value.strip() or value.strip() != value:
        raise ValueError(f"{path} 应为首尾无空白的非空字符串")
    return value


def flag(value, path):
    if type(value) is not bool:
        raise ValueError(f"{path} 应为 true 或 false")
    return value


def number(value, path, *, positive=True):
    if type(value) not in (int, float) or not math.isfinite(value) or (positive and value <= 0):
        raise ValueError(f"{path} 应为有限{'正' if positive else ''}数值")
    return value


def records(data, key, required, optional, report, *, empty=False):
    """Iterate over validated rows without hiding repeated IDs behind dict assignment."""
    used = set()
    for i, row in enumerate(items(data[key], key, empty=empty)):
        path = f"{key}[{i}]"
        obj(row, path, ("id", *required), optional)
        name = label(row["id"], path + ".id")
        if name in used:
            report.error("ID.DUPLICATE", path + ".id", f"重复标识 {name}", "清单一致性")
        used.add(name)
        yield path, row


def load_json(path):
    return json.loads(
        path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique, parse_constant=_reject_number
    )
