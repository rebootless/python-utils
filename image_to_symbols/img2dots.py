#!/usr/bin/env python3

# Convert an image to a dotted image

# Requirements:
# sudo apt install python3-pil

import argparse
import os
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageOps
except ImportError:
    sys.exit("error: Pillow is required (apt install python3-pil)")

VERSION = "1.0.0"

HELP = """
Description: Convert an image to a dotted image.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.png
  python3 {name} --input photo.jpg --output photo.png --colorize
  python3 {name} --input photo.jpg --output photo.png --colorize --detail low --size 2:1

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                              (required)
  --output OUTPUT            .png/.jpg/.webp/.bmp dotted image              (required)
  --detail LEVEL             Grid width: low|medium|high|ultra|extreme|max  [default: medium]
  --size N:M                 Output size as a multiple of the source        [default: 1:1]
  --colorize                 Keep source colors
"""

DETAIL = { # grid width in columns; finer grid means more real resolution
    "low": 100,
    "medium": 200,
    "high": 400,
    "ultra": 800,
    "extreme": 1600,
    "max": 3200,
    "maximum": 3200,
}
THRESHOLD = 64   # a source pixel >= this luminance becomes a dot on
BLACK_POINT = 16 # darker cells stay empty to hide background noise
DOT_FILL = 0.85  # dot diameter as a fraction of the smallest sub-cell dimension
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# 2x4 dot positions inside each cell, in braille bit order:
# bit 0 = dot 1 (top-left), bit 1 = dot 2, bit 2 = dot 3,
# bit 3 = dot 4 (top-right), bit 4 = dot 5, bit 5 = dot 6,
# bit 6 = dot 7 (bottom-left), bit 7 = dot 8 (bottom-right)
DOT_POSITIONS = [
    (0, 0), (0, 1), (0, 2),
    (1, 0), (1, 1), (1, 2),
    (0, 3), (1, 3),
]


def parse_ratio(s):
    # Parse "N:M" into a scale factor (N/M), e.g. 1:1 -> 1.0, 2:1 -> 2.0, 1:2 -> 0.5
    if ":" not in s:
        raise argparse.ArgumentTypeError(f"invalid ratio {s!r}: expected N:M (e.g. 1:1, 1:2, 2:1)")
    try:
        n, d = s.split(":", 1)
        n, d = int(n), int(d)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid ratio {s!r}: expected integers in N:M")
    if n <= 0 or d <= 0:
        raise argparse.ArgumentTypeError(f"invalid ratio {s!r}: numbers must be positive")
    return n / d


def load_image(path):
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    background = Image.new("RGBA", img.size, "black")
    return Image.alpha_composite(background, img).convert("RGB")


def image_to_patterns(img, cols, rows, threshold):
    # Resize source to (cols*2, rows*4): one source pixel per dot sub-cell
    gray = img.convert("L").resize((cols * 2, rows * 4), Image.BOX).tobytes()
    width = cols * 2
    patterns = []
    for cy in range(rows):
        row = []
        for cx in range(cols):
            bits = 0
            for bit, (dx, dy) in enumerate(DOT_POSITIONS):
                px = cx * 2 + dx
                py = cy * 4 + dy
                if gray[py * width + px] >= threshold:
                    bits |= (1 << bit)
            row.append(bits)
        patterns.append(row)
    return patterns


def build_color_image(src, size):
    # A dot only inks a fraction of its sub-cell, and cells only turn on a subset of their dots, so a dot drawn at the source colour looks darker than the source.
    # Boost each pixel by 1/coverage so the cell averages back to the source colour; the uniform-scale trick (s = min(255, m*f)/m) keeps the hue when the boost would overflow.
    lum = list(src.convert("L").tobytes())
    rgb = list(src.tobytes())
    out = []
    for i, p in enumerate(lum):
        r, g, b = rgb[3 * i], rgb[3 * i + 1], rgb[3 * i + 2]
        coverage = max(0.02, (p - BLACK_POINT) / (255 - BLACK_POINT))
        f = 1.0 / coverage
        m = max(r, g, b)
        if m:
            s = min(255.0, m * f) / m
            r, g, b = (min(255, round(v * s)) for v in (r, g, b))
        out.append((r, g, b))
    boosted = Image.new("RGB", src.size)
    boosted.putdata(out)
    return boosted.resize(size, Image.LANCZOS)


def render(patterns, size, color_src, colorize):
    cols = len(patterns[0])
    rows = len(patterns)
    cell_w = size[0] // cols
    cell_h = size[1] // rows
    if cell_w < 4 or cell_h < 8:
        sys.exit("error: cells too small at this --detail/--size (need >= 4x8 px per cell)")
    left = (size[0] - cols * cell_w) // 2
    top = (size[1] - rows * cell_h) // 2

    canvas = Image.new("RGB" if colorize else "L", size, "black")
    draw = ImageDraw.Draw(canvas)

    sub_w = cell_w / 2
    sub_h = cell_h / 4
    dot_size = max(1, int(min(sub_w, sub_h) * DOT_FILL))
    cell_area = cell_w * cell_h

    for cy, row in enumerate(patterns):
        for cx, bits in enumerate(row):
            if bits == 0:
                continue
            # Cell coverage: total dot area over cell area.
            # Dots in a cell share the cell's coverage so colour stays smooth.
            n_on = bin(bits).count("1")
            coverage = (dot_size * dot_size * n_on) / cell_area
            boost = 1.0 / max(coverage, 0.02)

            for bit, (dx, dy) in enumerate(DOT_POSITIONS):
                if not (bits & (1 << bit)):
                    continue
                cx_d = left + int(cx * cell_w + (dx + 0.5) * sub_w)
                cy_d = top + int(cy * cell_h + (dy + 0.5) * sub_h)
                x0 = cx_d - dot_size // 2
                y0 = cy_d - dot_size // 2
                x1 = x0 + dot_size
                y1 = y0 + dot_size

                if colorize:
                    if 0 <= cx_d < size[0] and 0 <= cy_d < size[1]:
                        r, g, b = color_src.getpixel((cx_d, cy_d))
                        # Boost with hue preservation; clip only when a channel overflows
                        m = max(r, g, b)
                        if m:
                            s = min(255.0, m * boost) / m
                            r = min(255, round(r * s))
                            g = min(255, round(g * s))
                            b = min(255, round(b * s))
                        color = (r, g, b)
                    else:
                        color = (0, 0, 0)
                else:
                    color = 255

                draw.ellipse([x0, y0, x1, y1], fill=color)

    return canvas


def main():
    parser = argparse.ArgumentParser(add_help=False)

    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--detail", choices=DETAIL, default="medium")
    parser.add_argument("--size", type=parse_ratio, default=1.0, metavar="N:M")
    parser.add_argument("--colorize", action="store_true")

    args = parser.parse_args()

    if len(sys.argv) == 1 or args.help:
        print(HELP.format(name=os.path.basename(sys.argv[0])))
        sys.exit(0)

    if args.version:
        print(VERSION)
        sys.exit(0)

    if not args.input:
        print("Error: --input is required")
        sys.exit(1)
    if not args.output:
        print("Error: --output is required")
        sys.exit(1)

    ext = args.output.suffix.lower()
    if ext not in IMAGE_EXTS:
        print(f"Error: unsupported output extension: {ext or '(none)'}")
        sys.exit(1)

    try:
        img = load_image(args.input)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    width, height = img.size
    target_cols = DETAIL[args.detail]

    # Cell width comes from source width and --detail; height is twice the width so each dot sub-cell is roughly square (2 cols x 4 rows per cell)
    cell_w = max(4, round(width / target_cols))
    cell_h = cell_w * 2
    cols = width // cell_w
    rows = height // cell_h
    if not cols or not rows:
        sys.exit("error: input image is too small")

    # Crop to the grid's exact aspect ratio so the picture is not stretched
    fitted = ImageOps.fit(img, (cols * cell_w, rows * cell_h))
    patterns = image_to_patterns(fitted, cols, rows, THRESHOLD)

    try:
        scale = args.size
        canvas_size = (max(1, round(width * scale)), max(1, round(height * scale)))
        color_src = fitted.resize(canvas_size, Image.LANCZOS) if args.colorize else None
        canvas = render(patterns, canvas_size, color_src, args.colorize)
        canvas.save(args.output)
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
