"""Small, stable reporting contract shared by all input formats."""


class Report:
    def __init__(self):
        self.findings = []
        self.facts = {}

    def _add(self, level, code, path, message, basis):
        self.findings.append({"level": level, "code": code, "path": path, "message": message, "basis": basis})

    def error(self, code, path, message, basis):
        self._add("error", code, path, message, basis)

    def warn(self, code, path, message, basis):
        self._add("warning", code, path, message, basis)

    def manual(self, code, path, message, basis):
        self._add("manual", code, path, message, basis)

    def result(self, strict=False):
        counts = {
            level: sum(f["level"] == level for f in self.findings) for level in ("error", "warning", "manual")
        }
        failed = counts["error"] > 0 or (strict and counts["warning"] > 0)
        return {
            "status": "issues" if failed else "checked",
            "exit_code": int(failed),
            "counts": counts,
            "facts": self.facts,
            "findings": self.findings,
        }
