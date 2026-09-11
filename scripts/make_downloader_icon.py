"""Generate assets/report_downloader.ico — the executable's icon.

A document sheet with a download arrow. Drawn rather than sourced: an icon is
generic, so generating one is fine, whereas Contoso's logo is theirs and is
never fabricated.

Multiple sizes in one .ico on purpose. Windows picks a size per context — 16px
in the title bar, 32px in the taskbar, 256px in Explorer's large-icon view —
and a single-size icon gets scaled by the OS, which looks visibly rough at the
small end where it is seen most.

Colours come from report_downloader.branding.palette rather than being
retyped here, so the exe icon and the app header can never drift apart.

Run: python scripts/make_downloader_icon.py
"""
from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from report_downloader.branding import palette  # noqa: E402  (after sys.path setup)

TARGET = ROOT / "assets" / "report_downloader.ico"

# Drawn at 1024 and downsampled, so the small sizes come from a supersampled
# source rather than from redrawing thin strokes that would alias badly.
CANVAS = 1024
SIZES = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def _rgba(css_hex: str, alpha: int = 255) -> tuple[int, int, int, int]:
    """Pillow wants an RGBA tuple; the palette speaks CSS hex."""
    value = css_hex.lstrip("#")
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16), alpha)


def _blend_over_white(css_hex: str, ratio: float) -> tuple[int, int, int, int]:
    """Bake css_hex at `ratio` opacity over opaque white into an OPAQUE tuple.

    ImageDraw does not alpha-composite what it draws onto what is already on
    the canvas — it writes the pixel value as given. A genuinely translucent
    fill (alpha < 255) therefore does not visually lighten the sheet beneath
    it; it replaces those pixels with a partly-see-through hole, which on a
    dark taskbar or dark-mode Explorer shows the desktop through the icon
    instead of a pale line. Blending here and shipping alpha=255 avoids that.
    """
    r, g, b, _ = _rgba(css_hex)
    blended = tuple(round(channel * ratio + 255 * (1 - ratio)) for channel in (r, g, b))
    return (*blended, 255)


# Contoso's palette, so the exe icon and the app header agree.
SHEET = _rgba(palette.PAPER)                   # #ffffff  paper
EDGE = _rgba(palette.BRAND)                    # #51639e  brand
ARROW = _rgba(palette.BRAND_DEEP)              # #3f4f82  brand deep
LINES = _blend_over_white(palette.BRAND, 0.5)  # brand at 50% over white, baked opaque


def draw_icon(size: int = CANVAS) -> Image.Image:
    image = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)

    # The sheet: a portrait page with a folded corner, inset enough that the
    # rounded rectangle's stroke is not clipped at the smallest sizes.
    pad = size * 0.14
    fold = size * 0.20
    edge_width = max(1, int(size * 0.035))
    right = size - pad
    bottom = size - pad * 0.72

    draw.polygon(
        [(pad, pad), (right - fold, pad), (right, pad + fold),
         (right, bottom), (pad, bottom)],
        fill=SHEET, outline=EDGE, width=edge_width,
    )
    # The fold itself, so the shape reads as paper rather than a plain box.
    draw.line([(right - fold, pad), (right - fold, pad + fold), (right, pad + fold)],
              fill=EDGE, width=edge_width)

    # Two text rules, hinting at a report without becoming noise at 16px.
    rule_width = max(1, int(size * 0.028))
    for offset in (0.40, 0.50):
        y = pad + (bottom - pad) * offset
        draw.line([(pad + size * 0.10, y), (right - size * 0.10, y)],
                  fill=LINES, width=rule_width)

    # The download arrow: the one element that must survive downsampling to
    # 16px, so it is heavy and centred low on the sheet. shaft_width and head
    # were widened from an initial 0.075/0.105 after inspecting the actual
    # 16x16 frame's pixels showed a glyph under 4px tall — a dark notch
    # rather than a recognisable arrow. shaft_top stays at the original 0.56
    # rather than moving higher: a higher shaft, combined with the widened
    # stroke, bled dark ink into the second text rule's downsampled row.
    centre = size / 2
    shaft_top = pad + (bottom - pad) * 0.56
    shaft_bottom = bottom - (bottom - pad) * 0.22
    shaft_width = max(2, int(size * 0.10))
    draw.line([(centre, shaft_top), (centre, shaft_bottom)],
              fill=ARROW, width=shaft_width)
    head = size * 0.16
    draw.polygon(
        [(centre - head, shaft_bottom - head * 0.35),
         (centre + head, shaft_bottom - head * 0.35),
         (centre, shaft_bottom + head * 0.75)],
        fill=ARROW,
    )
    return image


def main() -> int:
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    master = draw_icon()
    master.save(TARGET, format="ICO", sizes=SIZES)
    print(f"wrote {TARGET} ({TARGET.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
