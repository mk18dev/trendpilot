"""Render the PWA icons without Pillow: a radar sweep, written as PNG bytes.

Run once after changing the palette: python scripts/make_icons.py
The PNGs are committed, so the package never needs a build step.
"""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "trendpilot" / "api" / "web" / "icons"

BG = (238, 242, 241)  # --bg, day theme
GREEN = (14, 124, 107)  # --accent, jade: the radar ink
ORANGE = (58, 75, 208)  # --accent-2, indigo blip (was the old vermilion accent)
BLUE = (58, 92, 110)
INK = (12, 22, 20)  # --ink


def _rgba(color: tuple[int, int, int], alpha: float) -> tuple[float, float, float, float]:
    a = max(0.0, min(1.0, alpha))
    return (color[0] / 255.0 * a, color[1] / 255.0 * a, color[2] / 255.0 * a, a)


def _mix(
    below: tuple[float, float, float, float], top: tuple[float, float, float, float]
) -> tuple[float, float, float, float]:
    """Source-over composite of two premultiplied RGBA samples."""
    a = top[3] + below[3] * (1.0 - top[3])
    if a <= 0:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        top[0] + below[0] * (1.0 - top[3]),
        top[1] + below[1] * (1.0 - top[3]),
        top[2] + below[2] * (1.0 - top[3]),
        a,
    )


def _rounded_cover(x: float, y: float, radius: float) -> bool:
    """Is (x, y) inside a square with rounded corners? Coordinates are 0..1."""
    cx = min(max(x, radius), 1.0 - radius)
    cy = min(max(y, radius), 1.0 - radius)
    dx = x - cx
    dy = y - cy
    return dx * dx + dy * dy <= radius * radius


def _sample(x: float, y: float, bleed: bool) -> tuple[float, float, float, float]:
    """One pixel of the icon in 0..1 space, premultiplied RGBA."""
    px = x * 2.0 - 1.0
    py = y * 2.0 - 1.0
    if not bleed and not _rounded_cover(x, y, 0.22):
        return (0.0, 0.0, 0.0, 0.0)

    out = _rgba(BG, 1.0)

    # Radar rings, brightest at the centre.
    distance = (px * px + py * py) ** 0.5
    for radius, alpha in ((0.32, 0.62), (0.56, 0.40), (0.80, 0.22)):
        width = 0.045 if radius < 0.5 else 0.032
        if abs(distance - radius) <= width / 2:
            out = _mix(out, _rgba(GREEN, alpha))

    # Crosshair hairlines.
    if (abs(px) <= 0.006 or abs(py) <= 0.006) and distance <= 0.82:
        out = _mix(out, _rgba(GREEN, 0.26))

    # Sweep wedge from -155deg to -95deg, fading with distance.
    import math

    angle = math.degrees(math.atan2(-py, px))  # 0 = east, 90 = north
    if -155.0 <= angle <= -95.0 and 0.06 <= distance <= 0.82:
        edge = abs(angle + 95.0) / 60.0  # 0 at the leading edge
        strength = (1.0 - distance / 0.82) * (0.52 - 0.30 * edge)
        out = _mix(out, _rgba(GREEN, strength))

    # Blips.
    for bx, by, br, colour, alpha in (
        (0.34, -0.42, 0.085, ORANGE, 0.95),
        (-0.46, 0.22, 0.062, GREEN, 0.85),
        (0.12, 0.51, 0.050, BLUE, 0.75),
    ):
        d = ((px - bx) ** 2 + (py - by) ** 2) ** 0.5
        if d <= br:
            falloff = 1.0 - (d / br) ** 1.6
            out = _mix(out, _rgba(colour, alpha * falloff))
        elif d <= br + 0.02:
            out = _mix(out, _rgba(colour, alpha * 0.25))

    # Hub.
    if distance <= 0.06:
        out = _mix(out, _rgba(INK, 0.95))
    return out


def render(size: int, bleed: bool = False) -> bytes:
    super_sample = 3 if size <= 256 else 2
    rows = bytearray()
    step = 1.0 / (size * super_sample)
    for row in range(size):
        rows.append(0)  # PNG filter type: none
        for col in range(size):
            r = g = b = a = 0.0
            for sy in range(super_sample):
                y = (row * super_sample + sy + 0.5) * step
                for sx in range(super_sample):
                    x = (col * super_sample + sx + 0.5) * step
                    sr, sg, sb, sa = _sample(x, y, bleed)
                    r += sr
                    g += sg
                    b += sb
                    a += sa
            count = super_sample * super_sample
            alpha = a / count
            if alpha <= 0:
                rows.extend((0, 0, 0, 0))
                continue
            # un-premultiply so the PNG stores straight alpha
            rows.extend(
                (
                    int(round(min(255.0, r / count / alpha * 255.0))),
                    int(round(min(255.0, g / count / alpha * 255.0))),
                    int(round(min(255.0, b / count / alpha * 255.0))),
                    int(round(min(255.0, alpha * 255.0))),
                )
            )
    return bytes(rows)


def write_png(path: Path, size: int, bleed: bool = False) -> None:
    raw = render(size, bleed)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(raw, 9))
        + chunk(b"IEND", b"")
    )


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    for name, size, bleed in (
        ("icon-192.png", 192, False),
        ("icon-512.png", 512, False),
        ("maskable-512.png", 512, True),
        ("apple-touch-icon.png", 180, True),
    ):
        write_png(OUT / name, size, bleed)
        print(f"{name}: {(OUT / name).stat().st_size // 1024} KiB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
