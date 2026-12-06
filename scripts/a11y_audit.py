"""WCAG contrast audit for both themes, read straight from style.css.

The palette lives in two CSS blocks; nothing in the build notices when a colour
is edited into an unreadable pair. This script parses the shipped variables and
checks the pairs the interface actually uses, so a regression fails a test
instead of reaching a phone in sunlight.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

CSS = Path(__file__).resolve().parent.parent / "trendpilot" / "api" / "web" / "style.css"

# Foreground / background pairs that carry real copy. Large text may pass at 3:1,
# but these are all normal-weight labels, so the audit demands AA (4.5:1).
PAIRS: list[tuple[str, str, str, float]] = [
    ("ink", "bg", "body copy", 4.5),
    ("ink-2", "bg", "secondary copy", 4.5),
    ("muted", "bg", "meta lines", 4.5),
    ("faint", "bg", "kickers", 4.5),
    ("accent", "bg", "accent labels", 4.5),
    ("accent-ink", "accent", "accent button text", 4.5),
    ("ok", "bg", "healthy status", 4.5),
    ("warn", "bg", "stale warning", 4.5),
]

HEX = re.compile(r"^#([0-9a-fA-F]{3}|[0-9a-fA-F]{6})$")


def _block(css: str, selector: str) -> str:
    match = re.search(rf"{re.escape(selector)}\s*\{{(.*?)\}}", css, re.S)
    return match.group(1) if match else ""


def _vars(block: str) -> dict[str, str]:
    found: dict[str, str] = {}
    for name, value in re.findall(r"(--[a-z0-9-]+)\s*:\s*([^;]+);", block):
        found[name[2:]] = value.strip()
    return found


def _rgb(value: str) -> tuple[float, float, float] | None:
    value = value.strip()
    if not HEX.match(value):
        return None
    digits = value[1:]
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    return tuple(int(digits[i : i + 2], 16) / 255.0 for i in (0, 2, 4))  # type: ignore[return-value]


def _luminance(rgb: tuple[float, float, float]) -> float:
    def channel(c: float) -> float:
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(c) for c in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(fg: tuple[float, float, float], bg: tuple[float, float, float]) -> float:
    high = max(_luminance(fg), _luminance(bg))
    low = min(_luminance(fg), _luminance(bg))
    return round((high + 0.05) / (low + 0.05), 2)


def audit(path: Path = CSS) -> list[dict]:
    css = path.read_text(encoding="utf-8")
    themes = {
        "day": _vars(_block(css, ":root")),
        "night": _vars(_block(css, '[data-theme="night"]')),
    }
    rows: list[dict] = []
    for theme, values in themes.items():
        for fg, bg, label, minimum in PAIRS:
            fg_value = values.get(fg, "")
            bg_value = values.get(bg, "")
            fg_rgb = _rgb(fg_value)
            bg_rgb = _rgb(bg_value)
            if not fg_rgb or not bg_rgb:
                rows.append(
                    {
                        "theme": theme,
                        "pair": f"{fg}/{bg}",
                        "label": label,
                        "ok": False,
                        "reason": "not a hex pair",
                    }
                )
                continue
            ratio = contrast(fg_rgb, bg_rgb)
            rows.append(
                {
                    "theme": theme,
                    "pair": f"{fg}/{bg}",
                    "label": label,
                    "ratio": ratio,
                    "minimum": minimum,
                    "ok": ratio >= minimum,
                }
            )
    return rows


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="contrast audit for the shipped palette")
    parser.add_argument("--css", default=str(CSS))
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)

    rows = audit(Path(args.css))
    failures = [row for row in rows if not row["ok"]]
    if args.json:
        print(json.dumps({"rows": rows, "failures": len(failures)}, ensure_ascii=False))
    else:
        for row in rows:
            mark = "PASS" if row["ok"] else "FAIL"
            ratio = row.get("ratio", row.get("reason", ""))
            print(f"{mark} {row['theme']:<5} {row['pair']:<16} {ratio}  ({row['label']})")
    if failures:
        print(f"{len(failures)} pair(s) below AA", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
