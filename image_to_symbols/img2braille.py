#!/usr/bin/env python3

# Convert an image to braille text or a braille wallpaper

# Requirements:
# pip install Pillow
# sudo apt install fontconfig fonts-dejavu-core

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageFont, ImageOps
except ImportError:
    sys.exit("error: Pillow is required (pip install Pillow)")

VERSION = "1.0.0"

HELP = """
Description: Convert an image to braille text or a braille wallpaper.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.txt
  python3 {name} --input photo.jpg --output wallpaper.png --colorize
  python3 {name} --input photo.jpg --output photo.txt --detail low

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                                  (required)
  --output OUTPUT            .txt for braille text; .png/.jpg/.webp/.bmp image  (required)
  --detail LEVEL             Grid width: low|medium|high|ultra|extreme|max      [default: medium]
  --size N:M                 Output size as a multiple of the source            [default: 1:1]
  --colorize                 Keep source colors                                 (image output only)
  --text FILE.txt            Also save braille text to this file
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
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# 2x4 dot positions in braille bit order:
# bit 0 = dot 1 (top-left), bit 1 = dot 2, bit 2 = dot 3,
# bit 3 = dot 4 (top-right), bit 4 = dot 5, bit 5 = dot 6,
# bit 6 = dot 7 (bottom-left), bit 7 = dot 8 (bottom-right)
DOT_POSITIONS = [
    (0, 0), (0, 1), (0, 2),
    (1, 0), (1, 1), (1, 2),
    (0, 3), (1, 3),
]
BRAILLE_BASE = 0x2800
BRAILLE_BLANK = chr(BRAILLE_BASE) # U+2800: empty braille cell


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


def has_braille(name, size):
    # Real braille fonts draw different patterns for different dot counts.
    # Fonts without braille draw tofu boxes (hollow rectangles) that are identical for every missing codepoint, so the one-dot and eight-dot masks would match. Probe at a fixed size so a single dot is visible.
    probe_size = max(size, 24)
    try:
        font = ImageFont.truetype(name, probe_size)
    except OSError:
        return False
    box = (probe_size * 3, probe_size * 4)

    def mask(bits):
        img = Image.new("L", box, 0)
        ImageDraw.Draw(img).text((0, 0), chr(BRAILLE_BASE + bits), fill=255, font=font)
        return img.tobytes()

    one = mask(0x01)  # U+2801: single dot
    full = mask(0xFF) # U+28FF: all eight dots
    if not any(one) or not any(full):
        return False  # no ink: font treats braille as blank
    if one == full:
        return False  # identical masks: both are tofu boxes
    return True


def load_font(size):
    # Braille needs a font with the U+28xx block. fc-match with a charset filter finds one directly; verification is still done with has_braille so we fail loudly (instead of rendering tofu) if the font lacks glyphs.
    candidates = []
    if shutil.which("fc-match"):
        for query in ("monospace:charset=2800", ":charset=2800", "monospace"):
            found = subprocess.run(
                ["fc-match", "-f", "%{file}", query],
                capture_output=True, text=True,
            ).stdout.strip()
            if found and found not in candidates:
                candidates.append(found)
    candidates.extend([
        "DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "FreeMono.ttf",
        "NotoSansMono-Regular.ttf",
    ])

    for name in candidates:
        if has_braille(name, size):
            try:
                return ImageFont.truetype(name, size)
            except OSError:
                continue
    sys.exit("error: no font with braille glyphs (apt install fonts-dejavu-core)")


def load_image(path):
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    background = Image.new("RGBA", img.size, "black")
    return Image.alpha_composite(background, img).convert("RGB")


def image_to_patterns(img, cols, rows, threshold):
    # Resize source to (cols*2, rows*4): one source pixel per braille dot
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


def patterns_to_text(patterns):
    # Braille blank (U+2800) for empty cells keeps the grid visually square
    lines = []
    for row in patterns:
        lines.append(''.join(chr(BRAILLE_BASE + bits) for bits in row))
    return lines


def build_color_image(src, size):
    # A braille cell only inks a fraction of its area (small dots), so a cell drawn at the source colour looks darker than the source.
    # Boost each pixel by 1/coverage so the cell averages back to the source colour; the uniform-scale trick (s = min(255, m*f)/m) keeps the hue when the boost overflows.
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


def render(lines, size, font, cell_w, cell_h, color_img=None):
    left = max(0, (size[0] - len(lines[0]) * cell_w) // 2)
    top = max(0, (size[1] - len(lines) * cell_h) // 2)

    # Draw every braille glyph into a single full-canvas mask (dots in white)
    mask = Image.new("L", size, 0)
    mdraw = ImageDraw.Draw(mask)
    for y, line in enumerate(lines):
        # per-character placement keeps the grid exact (no advance rounding drift)
        for x, char in enumerate(line):
            if char == BRAILLE_BLANK:
                continue
            mdraw.text((left + x * cell_w, top + y * cell_h), char, fill=255, font=font)

    if color_img is None:
        return mask # monochrome: the mask itself is the braille picture

    # Colour: the mask becomes a window onto smoothly-varying boosted colours
    canvas = Image.new("RGB", size, "black")
    canvas.paste(color_img, (0, 0), mask)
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
    parser.add_argument("--text", type=Path, metavar="FILE.txt")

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
    if ext != ".txt" and ext not in IMAGE_EXTS:
        print(f"Error: unsupported output extension: {ext or '(none)'}")
        sys.exit(1)
    if args.text:
        if args.text.suffix.lower() != ".txt":
            print("Error: --text file must have a .txt extension")
            sys.exit(1)
        if args.text.resolve() == args.output.resolve():
            print("Error: --text and --output must be different files")
            sys.exit(1)
    if args.colorize and ext == ".txt":
        print("Error: --colorize requires image output, not .txt")
        sys.exit(1)

    try:
        img = load_image(args.input)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    width, height = img.size
    columns = DETAIL[args.detail]

    # Base grid: derived from source width and --detail. Cell metrics come from the font, so each cell has exactly one real braille glyph with 2x4 dots
    base_size = max(6, round(width / columns / 0.6))
    base_font = load_font(base_size)
    base_cell_w = max(1, round(base_font.getlength("M")))
    base_cell_h = max(1, sum(base_font.getmetrics()))
    cols, rows = width // base_cell_w, height // base_cell_h
    if not cols or not rows:
        sys.exit("error: input image is too small")

    # Crop to the grid's exact aspect ratio so the picture is not stretched
    fitted = ImageOps.fit(img, (cols * base_cell_w, rows * base_cell_h))
    patterns = image_to_patterns(fitted, cols, rows, THRESHOLD)
    text_lines = patterns_to_text(patterns)
    text = "\n".join(text_lines) + "\n"

    try:
        if ext == ".txt":
            args.output.write_text(text, encoding="utf-8")
        else:
            scale = args.size
            if scale == 1.0:
                render_font, cell_w, cell_h = base_font, base_cell_w, base_cell_h
            else:
                render_font = load_font(max(6, round(base_size * scale)))
                cell_w = max(1, round(base_cell_w * scale))
                cell_h = max(1, round(base_cell_h * scale))
            canvas_size = (max(1, round(width * scale)), max(1, round(height * scale)))
            color_img = build_color_image(fitted, canvas_size) if args.colorize else None
            canvas = render(text_lines, canvas_size, render_font, cell_w, cell_h, color_img)
            canvas.save(args.output)

        if args.text:
            args.text.write_text(text, encoding="utf-8")
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
