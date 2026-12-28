"""Offline GB drawing checks. Only the DXF reader needs an external package."""

import sys


def configure_console():
    """Make redirected JSON/text UTF-8 on Windows, even with a legacy code page."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(
                encoding=stream.encoding if stream.isatty() else "utf-8", errors="backslashreplace"
            )
