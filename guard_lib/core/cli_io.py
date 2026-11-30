# -*- coding: utf-8 -*-
"""Shared CLI text output helper."""

import os


def write_or_print(text: str, out_path: str = "", label: str = "已写入") -> None:
    """Write text to out_path (creating parent dirs) or print to stdout."""
    if out_path:
        abs_out = os.path.abspath(out_path)
        parent = os.path.dirname(abs_out)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(abs_out, "w", encoding="utf-8") as fp:
            fp.write(text.rstrip() + "\n")
        print(f"✅ {label}: {abs_out}")
    else:
        print(text)
