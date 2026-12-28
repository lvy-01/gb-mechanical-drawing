"""Numerical facts for the explicitly supported cases. See standards/CN/GB/."""

from bisect import bisect_left
from math import inf, isfinite

# GB/T 14689-2008, nominal basic sheets in mm. Short edge, long edge, c, e.
PAPER = {
    "A0": (841, 1189, 10, 20),
    "A1": (594, 841, 10, 20),
    "A2": (420, 594, 10, 10),
    "A3": (297, 420, 5, 10),
    "A4": (210, 297, 5, 10),
}
LINE_WIDTHS = (0.13, 0.18, 0.25, 0.35, 0.5, 0.7, 1, 1.4, 2)
LETTER_HEIGHTS = (1.8, 2.5, 3.5, 5, 7, 10, 14, 20)


def sheet_spec(size, portrait=False, binding=False):
    """Nominal physical dimensions, never the plotter's printable area."""
    short, long, c, e = PAPER[size]
    w, h = (short, long) if portrait else (long, short)
    margin = c if binding else e
    return {
        "size": size,
        "width_mm": w,
        "height_mm": h,
        "binding": binding,
        "margins_mm": {"left": 25 if binding else e, "top": margin, "right": margin, "bottom": margin},
    }


# GB/T 1804-2000. Each bin includes its upper endpoint. None means no value.
_LINEAR = {
    "f": (0.05, 0.05, 0.1, 0.15, 0.2, 0.3, 0.5, None),
    "m": (0.1, 0.1, 0.2, 0.3, 0.5, 0.8, 1.2, 2),
    "c": (0.2, 0.3, 0.5, 0.8, 1.2, 2, 3, 4),
    "v": (None, 0.5, 1, 1.5, 2.5, 4, 6, 8),
}
_EDGE = dict.fromkeys("fm", (0.2, 0.5, 1, 2))
_EDGE.update(dict.fromkeys("cv", (0.4, 1, 2, 4)))
_ANGLE = dict.fromkeys("fm", (60, 30, 20, 10, 5))
_ANGLE.update(c=(90, 60, 30, 15, 10), v=(180, 120, 60, 30, 20))
TABLES = {
    "linear": ((3, 6, 30, 120, 400, 1000, 2000, 4000), _LINEAR),
    "edge": ((3, 6, 30, inf), _EDGE),
    "angle": ((10, 50, 120, 400, inf), _ANGLE),
    # GB/T 1184-1996, values are total zone widths, not bilateral deviations.
    "straightness": (
        (10, 30, 100, 300, 1000, 3000),
        {
            "H": (0.02, 0.05, 0.1, 0.2, 0.3, 0.4),
            "K": (0.05, 0.1, 0.2, 0.4, 0.6, 0.8),
            "L": (0.1, 0.2, 0.4, 0.8, 1.2, 1.6),
        },
    ),
    "perpendicularity": (
        (100, 300, 1000, 3000),
        {
            "H": (0.2, 0.3, 0.4, 0.5),
            "K": (0.4, 0.6, 0.8, 1),
            "L": (0.6, 1, 1.5, 2),
        },
    ),
    "symmetry": (
        (100, 300, 1000, 3000),
        {
            "H": (0.5, 0.5, 0.5, 0.5),
            "K": (0.6, 0.6, 0.8, 1),
            "L": (0.6, 1, 1.5, 2),
        },
    ),
}
TABLES["flatness"] = TABLES["straightness"]


def tolerance(kind, grade, length):
    """Return a supported general tolerance, refusing extrapolation or unspecified cells."""
    limits, grades = TABLES[kind]
    if grade not in grades:
        raise ValueError(f"{kind} 支持等级 {', '.join(grades)}")
    if not (isfinite(length) and 0 < length <= limits[-1]) or (kind in ("linear", "edge") and length < 0.5):
        raise ValueError("分段长度超出支持范围，请查明单独要求")
    value = grades[grade][bisect_left(limits, length)]
    if value is None:
        raise ValueError("该等级和尺寸分段没有表值，需单独规定")
    if grade in ("H", "K", "L"):
        return {"basis": "GB/T 1184-1996", "zone_mm": value}
    key = "plus_minus_arcmin" if kind == "angle" else "plus_minus_mm"
    return {"basis": "GB/T 1804-2000", key: value}
