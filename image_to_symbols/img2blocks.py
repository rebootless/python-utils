#!/usr/bin/env python3

# Convert an image to block text or a block wallpaper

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
Description: Convert an image to block text or a block wallpaper.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.txt
  python3 {name} --input photo.jpg --output wallpaper.png --colorize
  python3 {name} --input photo.jpg --output wallpaper.png --colorize --size 2:1

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                                (required)
  --output OUTPUT            .txt for block text; .png/.jpg/.webp/.bmp image  (required)
  --detail LEVEL             Grid width: low|medium|high|ultra|extreme|max    [default: medium]
  --size N:M                 Output size as a multiple of the source          [default: 1:1]
  --colorize                 Keep source colors                               (image output only)
  --text FILE.txt            Also save block text to this file
"""

# Shade ramp: from empty to fully filled. All four are the same base glyph density family, so the ramp is smooth and predictable across the whole image
RAMP = " ░▒▓█"
DETAIL = { # grid width in columns; finer grid means more real resolution
    "low": 100,
    "medium": 200,
    "high": 400,
    "ultra": 800,
    "extreme": 1600,
    "max": 3200,
    "maximum": 3200,
}
BLACK_POINT = 16 # darker cells stay empty to hide background noise
DARK_CUTOFF = 48 # dark pixels render as spaces (flat black areas)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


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


def load_font(size):
    name = "DejaVuSansMono.ttf"
    if shutil.which("fc-match"):
        found = subprocess.run(
            ["fc-match", "-f", "%{file}", "monospace"],
            capture_output=True, text=True,
        ).stdout.strip()
        name = found or name
    try:
        return ImageFont.truetype(name, size)
    except OSError:
        sys.exit("error: monospace font not found (apt install fonts-dejavu-core)")


def load_image(path):
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    background = Image.new("RGBA", img.size, "black")
    return Image.alpha_composite(background, img).convert("RGB")


def brightness_table(ramp, font, cell_w, cell_h):
    # Map each gray level to the character with the closest ink coverage
    def coverage(char):
        glyph = Image.new("L", (cell_w, cell_h), 0)
        ImageDraw.Draw(glyph).text((0, 0), char, fill=255, font=font)
        return sum(glyph.tobytes())

    ink = {char: coverage(char) for char in ramp}
    peak = max(ink.values())
    table = []
    for level in range(256):
        target = max(0, level - BLACK_POINT) / (255 - BLACK_POINT) * peak
        table.append(min(ink, key=lambda char: abs(ink[char] - target)))
    return table, ink


def to_blocks(img, cols, rows, table, dark_cutoff=0):
    # Plain text: always luminance, always by-gray cutoff
    pixels = img.convert("L").resize((cols, rows), Image.BOX).tobytes()
    if dark_cutoff:
        chars = "".join(" " if p < dark_cutoff else table[p] for p in pixels)
    else:
        chars = "".join(table[p] for p in pixels)
    return [chars[i:i + cols] for i in range(0, len(chars), cols)]


def to_blocks_color(img, cols, rows, table, dark_cutoff=0):
    # Like to_blocks but tests the max channel, so bright saturated colours on black backgrounds (e.g. pure blue, L≈29 but max=255) survive the cutoff
    small = img.resize((cols, rows), Image.BOX)
    lum = small.convert("L").tobytes()
    rgb = small.tobytes()
    chars = []
    for i, p in enumerate(lum):
        if max(rgb[3 * i], rgb[3 * i + 1], rgb[3 * i + 2]) < dark_cutoff:
            chars.append(" ")
        else:
            chars.append(table[p])
    return [''.join(chars[i:i + cols]) for i in range(0, len(chars), cols)]


def build_color_image(src, size, table, ink, cell_w, cell_h):
    # A glyph only inks a fraction of its cell, so a cell drawn at the source colour looks darker than the source.
    # Boost each pixel by 1/coverage so the cell averages back to the source colour; the uniform-scale trick (s = min(255, m*f)/m) keeps the hue when the boost would overflow.
    rgb = src.tobytes()
    full = 255 * cell_w * cell_h
    out = bytearray(len(rgb))
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if max(r, g, b) < DARK_CUTOFF:
            out[i], out[i + 1], out[i + 2] = r, g, b
            continue
        lum = (299 * r + 587 * g + 114 * b) // 1000
        ch = table[lum]
        coverage = ink[ch] / full
        if coverage < 0.02:
            coverage = 0.02
        f = 1.0 / coverage
        m = max(r, g, b)
        if m:
            s = min(255.0, m * f) / m
            out[i] = min(255, round(r * s))
            out[i + 1] = min(255, round(g * s))
            out[i + 2] = min(255, round(b * s))
        else:
            out[i], out[i + 1], out[i + 2] = r, g, b
    boosted = Image.frombytes("RGB", src.size, bytes(out))
    return boosted.resize(size, Image.LANCZOS)


def render(lines, size, font, cell_w, cell_h, color_img=None):
    left = max(0, (size[0] - len(lines[0]) * cell_w) // 2)
    top = max(0, (size[1] - len(lines) * cell_h) // 2)

    # Draw every glyph into a single full-canvas mask (glyphs in white)
    mask = Image.new("L", size, 0)
    mdraw = ImageDraw.Draw(mask)
    for y, line in enumerate(lines):
        # per-character placement keeps the grid exact (no advance rounding drift)
        for x, char in enumerate(line):
            if char == " ":
                continue
            mdraw.text((left + x * cell_w, top + y * cell_h), char, fill=255, font=font)

    if color_img is None:
        return mask # monochrome: the mask itself is the block picture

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

    # Base grid: derived from source width and the --detail level.
    # This fixes how many characters the block picture has (i.e. real detail)
    base_size = max(6, round(width / columns / 0.6))
    base_font = load_font(base_size)
    base_cell_w = max(1, round(base_font.getlength("M")))
    base_cell_h = max(1, sum(base_font.getmetrics()))
    cols, rows = width // base_cell_w, height // base_cell_h
    if not cols or not rows:
        sys.exit("error: input image is too small")

    # crop to the grid's exact aspect ratio so the picture is not stretched
    fitted = ImageOps.fit(img, (cols * base_cell_w, rows * base_cell_h))
    table, ink = brightness_table(RAMP, base_font, base_cell_w, base_cell_h)

    # Text always uses luminance and drops dark cells; it never has colour
    text_lines = to_blocks(fitted, cols, rows, table, DARK_CUTOFF)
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

            if not args.colorize:
                # Monochrome image: same grid as the text, rendered as a mask
                canvas = render(text_lines, canvas_size, render_font, cell_w, cell_h)
            else:
                # Colour image: chars by max channel, colours boosted + clipped
                lines = to_blocks_color(fitted, cols, rows, table, DARK_CUTOFF)
                color_img = build_color_image(fitted, canvas_size, table, ink,
                                              base_cell_w, base_cell_h)
                canvas = render(lines, canvas_size, render_font, cell_w, cell_h, color_img)

            canvas.save(args.output)

        if args.text:
            args.text.write_text(text, encoding="utf-8")
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
