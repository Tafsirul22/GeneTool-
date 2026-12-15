"""Draw GeneTool's pixel-art mark and write every icon size the app and
installer need.

The brand is a pixel-art DNA double helix with a leaf, so the artwork is
generated on an integer grid and scaled by whole numbers. That keeps the
edges crisp at every size, which a resampled bitmap cannot do.

Run after changing the palette or the grid:

    python packaging/generate_brand_assets.py
"""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parent.parent / "genetool" / "gui" / "assets"

# Sampled from the reference artwork.
STRAND_BACK = "#0B6B3A"     # the strand running behind
STRAND_FRONT = "#7ED321"    # the strand in front
STRAND_FRONT_HI = "#9BE63C"
RUNG = "#0E7C45"
LEAF_BODY = "#8CE02A"
LEAF_EDGE = "#2E9B1E"
# The leaf body is as pale as the front strand, so it darkens on white too.
LIGHT_LEAF_BODY = "#4C8F14"
LIGHT_LEAF_EDGE = "#24700F"
LEAF_VEIN = "#1F7A14"

# On a dark background the back strand needs lifting, or it disappears.
DARK_STRAND_BACK = "#15A05E"
# On a white background the bright front strand reaches only about 2:1, so the
# light mark darkens it. The hue is the same; only the value changes.
LIGHT_STRAND_FRONT = "#3F7A12"
DARK_RUNG = "#19B268"

GRID_W, GRID_H = 26, 34


def _helix_cells(dark: bool, *, grid_w: int = None, grid_h: int = None,
                 amplitude: float = 7.5, turns: float = 1.25,
                 thickness: int = 2, rung_half: int = 3,
                 rung_every: int = 3, top: int = 7) -> dict[tuple[int, int], str]:
    """Return {(x, y): colour} for the double helix on the grid.

    Two sine strands a half turn apart. Rungs are short bars centred between
    them, drawn only where the strands are far enough apart to leave a gap:
    filling the full span turns the helix into a ladder.
    """
    back = DARK_STRAND_BACK if dark else STRAND_BACK
    front = STRAND_FRONT if dark else LIGHT_STRAND_FRONT
    rung = DARK_RUNG if dark else RUNG
    cells: dict[tuple[int, int], str] = {}

    grid_w = GRID_W if grid_w is None else grid_w
    grid_h = GRID_H if grid_h is None else grid_h
    bottom = grid_h - 1
    centre = (grid_w - thickness) / 2.0

    prev_x: list[int | None] = [None, None]
    for y in range(top, bottom):
        phase = (y - top) / (bottom - top - 1) * turns * 2 * math.pi
        x1 = centre + amplitude * math.sin(phase)
        x2 = centre + amplitude * math.sin(phase + math.pi)
        first_in_front = math.cos(phase) > 0

        # Rungs first, so the strands always paint over them.
        if abs(x1 - x2) > amplitude * 1.2 and (y - top) % rung_every == 1:
            for x in range(int(centre) - rung_half + 1, int(centre) + rung_half + 1):
                cells[(x, y)] = rung

        for idx, (x, in_front) in enumerate(((x1, first_in_front), (x2, not first_in_front))):
            colour = front if in_front else back
            xi = int(round(x))
            # Where the curve is steep it skips columns between rows, which
            # breaks the strand into dots. Fill the gap back to the previous
            # row so the ribbon stays joined at every size.
            prev = prev_x[idx]
            lo, hi = (xi, xi) if prev is None else (min(prev, xi), max(prev, xi))
            for x_fill in range(lo, hi + 1):
                for dx in range(thickness):
                    cells[(x_fill + dx, y)] = colour
            prev_x[idx] = xi
    return cells


def _leaf_cells(dark: bool = True) -> dict[tuple[int, int], str]:
    """A leaf tucked into the top right, as in the reference."""
    cells: dict[tuple[int, int], str] = {}
    leaf_body = LEAF_BODY if dark else LIGHT_LEAF_BODY
    leaf_edge = LEAF_EDGE if dark else LIGHT_LEAF_EDGE
    ox, oy = 16, 0
    body = [
        "   ###  ",
        "  #####ب",
        " #######",
        "########",
        "########",
        "####### ",
        "#####   ",
        " ##     ",
    ]
    body = [row.replace("\u0628", "#") for row in body]
    for dy, row in enumerate(body):
        for dx, ch in enumerate(row):
            if ch == "#":
                cells[(ox + dx, oy + dy)] = leaf_body
    for (x, y) in list(cells):
        for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
            if (nx, ny) not in cells:
                cells.setdefault((nx, ny), leaf_edge)
    for i in range(5):
        cells[(ox + 1 + i, oy + 6 - i)] = LEAF_VEIN
    for i in range(3):
        cells[(ox + 1, oy + 7 + i)] = leaf_edge
    return cells


def build_mark(scale: int = 16, dark: bool = False) -> Image.Image:
    cells = _helix_cells(dark)
    cells.update(_leaf_cells(dark))
    img = Image.new("RGBA", (GRID_W * scale, GRID_H * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for (x, y), colour in cells.items():
        if 0 <= x < GRID_W and 0 <= y < GRID_H:
            d.rectangle([x * scale, y * scale, (x + 1) * scale - 1, (y + 1) * scale - 1], fill=colour)
    return img


def build_small_mark(scale: int = 1, dark: bool = False) -> Image.Image:
    """The mark at 16x16, for taskbar and tray sizes.

    Same geometry as the full mark, but a shallower, tighter helix: at this
    size the wide version loses its twist and reads as stacked bars.
    """
    cells = _helix_cells(dark, grid_w=16, grid_h=16, amplitude=4.0, turns=1.5,
                         thickness=1, rung_half=2, rung_every=4, top=1)
    # A three-pixel leaf is all that fits beside the helix here.
    for pos in ((12, 0), (13, 0), (12, 1)):
        cells[pos] = LEAF_BODY
    cells[(14, 0)] = LEAF_EDGE
    cells[(13, 1)] = LEAF_EDGE

    img = Image.new("RGBA", (16 * scale, 16 * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for (x, y), colour in cells.items():
        if 0 <= x < 16 and 0 <= y < 16:
            d.rectangle([x * scale, y * scale, (x + 1) * scale - 1, (y + 1) * scale - 1], fill=colour)
    return img



# A 5x7 pixel alphabet, just the letters "GeneTool" needs. The wordmark is
# drawn rather than set in a font so it stays pixel art at any size, and so
# the app does not have to ship a font file.
GLYPHS_5x7 = {
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".###."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "e": [".....", ".....", ".###.", "#...#", "#####", "#....", ".###."],
    "n": [".....", ".....", "#.##.", "##..#", "#...#", "#...#", "#...#"],
    "o": [".....", ".....", ".###.", "#...#", "#...#", "#...#", ".###."],
    "l": ["##...", "##...", "##...", "##...", "##...", "##...", "##..."],
}
for _g, _rows in GLYPHS_5x7.items():
    assert len(_rows) == 7 and all(len(r) == 5 for r in _rows), _g


def build_wordmark(scale: int = 12, dark: bool = True) -> Image.Image:
    """"GeneTool": "Gene" in the text colour, "Tool" in the bright green."""
    gene_colour = "#E6F7EC" if dark else "#0B3D2A"
    # On white the bright strand green only reaches 2.0:1, below the 3:1 a
    # large heading needs, so the light wordmark uses a deeper green.
    tool_colour = STRAND_FRONT if dark else "#3F7A12"
    word = [("G", gene_colour), ("e", gene_colour), ("n", gene_colour), ("e", gene_colour),
            ("T", tool_colour), ("o", tool_colour), ("o", tool_colour), ("l", tool_colour)]
    gap = 1
    width = sum(5 + gap for _ in word) - gap
    img = Image.new("RGBA", (width * scale, 7 * scale), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    ox = 0
    for ch, colour in word:
        for y, row in enumerate(GLYPHS_5x7[ch]):
            for x, px in enumerate(row):
                if px == "#":
                    d.rectangle([(ox + x) * scale, y * scale,
                                 (ox + x + 1) * scale - 1, (y + 1) * scale - 1], fill=colour)
        ox += 5 + gap
    return img


def render_icon(size: int) -> Image.Image:
    """Draw the mark at exactly `size` px, on its own pixel grid.

    Resizing finished pixel art gives pixels of uneven width. Choosing a
    whole-number scale and drawing at that scale keeps every pixel square.
    """
    # The simple glyph is 16 px square, so it scales into 32, 48 and 64
    # exactly. The detailed mark is 26x34 and only lands on whole scales
    # at 128 and above, which is also where its detail starts to read.
    use_small = size < 96
    grid_h = 16 if use_small else GRID_H
    scale = max(1, size // grid_h)
    art = build_small_mark(scale=scale) if use_small else build_mark(scale=scale)
    art = art.crop(art.getbbox())
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.paste(art, ((size - art.width) // 2, (size - art.height) // 2), art)
    return canvas


def main() -> int:
    ASSETS.mkdir(parents=True, exist_ok=True)
    master = build_mark(scale=24)
    master_dark = build_mark(scale=24, dark=True)

    master.save(ASSETS / "brand_mark.png")
    master_dark.save(ASSETS / "brand_mark_dark.png")
    build_small_mark(scale=16).save(ASSETS / "brand_glyph.png")
    build_small_mark(scale=16, dark=True).save(ASSETS / "brand_glyph_dark.png")
    build_wordmark(scale=12, dark=True).save(ASSETS / "wordmark_dark.png")
    build_wordmark(scale=12, dark=False).save(ASSETS / "wordmark_light.png")

    sizes = [16, 24, 32, 48, 64, 128, 256, 512]
    for s in sizes:
        render_icon(s).save(ASSETS / f"icon_{s}.png")
    render_icon(256).save(ASSETS / "icon.png")
    # Windows picks the nearest size out of the .ico, so build it from the
    # files just written rather than resampling one big image.
    ico_sizes = [16, 24, 32, 48, 64, 128, 256]
    frames = [Image.open(ASSETS / f"icon_{s}.png").convert("RGBA") for s in ico_sizes]
    frames[-1].save(ASSETS / "icon.ico", format="ICO",
                    sizes=[(s, s) for s in ico_sizes],
                    append_images=frames[:-1])
    print(f"wrote mark and {len(sizes)} icon sizes to {ASSETS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
