#!/usr/bin/env python3

# Convert an image to ASCII text or an ASCII wallpaper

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
Description: Convert an image to ASCII text or an ASCII wallpaper.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.txt
  python3 {name} --input photo.jpg --output wallpaper.png --colorize
  python3 {name} --input photo.jpg --output wallpaper.png --colorize --shade value
  python3 {name} --input photo.jpg --output wallpaper.png --colorize --shade fill --size 2:1
  python3 {name} --input photo.jpg --output photo.txt --text out.txt --density high
  python3 {name} --input photo.jpg --output photo.png --text photo.txt --density high --detail max --size 2:1 --shade value --colorize

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                                    (required)
  --output OUTPUT            .txt for ASCII text; .png/.jpg/.webp/.bmp for image  (required)
  --density LEVEL            Character density: low|medium|high                   [default: medium]
  --detail LEVEL             Grid detail: low|medium|high|ultra|extreme|max       [default: medium]
  --size N:M                 Output size as a multiple of the source              [default: 1:1]
  --shade MODE               How colour is laid through glyphs:                   [default: ink] (colour output only)
                               ink   = coloured glyph on black
                               value = glyph by max channel
                               luma  = glyph by luma+max mix
                               light = glyph by HSL lightness
                               fit   = pre-compressed source, safe
                               fill  = coloured cell, dark glyph
  --colorize                 Keep source colors                                   (image output only)
  --text FILE.txt            Also save ASCII text to this file
"""

RAMPS = {
    "low": " .+#@",
    "medium": " .:-=+*#%@",
    "high": " .'`^\",:;!|/\\()[]{}<>_-+=~abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789@#%&$",
}
DETAIL = { # grid width in columns; finer grid means more real resolution
    "low": 100,
    "medium": 200,
    "high": 400,
    "ultra": 800,
    "extreme": 1600,
    "max": 3200,
    "maximum": 3200,
}
SHADES = ("ink", "value", "luma", "light", "fit", "fill")
BLACK_POINT = 16  # darker cells stay empty to hide background noise
DARK_CUTOFF = 48  # dark pixels render as spaces (flat black areas)
FILL_DARKEN = 0.3 # fill mode: how much darker the glyph is than the coloured cell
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


def to_ascii(img, cols, rows, table, dark_cutoff=0):
    # Plain text: always luminance, always by-gray cutoff
    pixels = img.convert("L").resize((cols, rows), Image.BOX).tobytes()
    if dark_cutoff:
        chars = "".join(" " if p < dark_cutoff else table[p] for p in pixels)
    else:
        chars = "".join(table[p] for p in pixels)
    return [chars[i:i + cols] for i in range(0, len(chars), cols)]


def get_level(r, g, b, mode):
    # Effective 0..255 level used for char selection and coverage lookup
    v = max(r, g, b)
    if mode == "value":
        return v
    lum = (299 * r + 587 * g + 114 * b) // 1000
    if mode == "luma":
        return (lum + v) // 2
    if mode == "light":
        return (v + min(r, g, b)) // 2
    # ink, fit: plain luminance
    return lum


def to_ascii_color(img, cols, rows, table, dark_cutoff=0, mode="ink"):
    # Like to_ascii but tests the max channel, so bright saturated colours on black backgrounds (e.g. pure blue, L≈29 but max=255) survive the cutoff
    small = img.resize((cols, rows), Image.BOX)
    rgb = small.tobytes()
    chars = []
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if max(r, g, b) < dark_cutoff:
            chars.append(" ")
        else:
            chars.append(table[get_level(r, g, b, mode)])
    return [''.join(chars[i:i + cols]) for i in range(0, len(chars), cols)]


def to_ascii_fill(img, cols, rows, table, dark_cutoff=0):
    # Fill mode inverts the mapping: dense glyphs for dark source, sparse for bright, so the coloured background shows through where the source is light
    small = img.resize((cols, rows), Image.BOX)
    rgb = small.tobytes()
    lum = small.convert("L").tobytes()
    chars = []
    for i, p in enumerate(lum):
        r, g, b = rgb[3 * i], rgb[3 * i + 1], rgb[3 * i + 2]
        if max(r, g, b) < dark_cutoff:
            chars.append(" ")
        else:
            chars.append(table[255 - p])
    return [''.join(chars[i:i + cols]) for i in range(0, len(chars), cols)]


def build_color_image(src, size, mode, table, ink, cell_w, cell_h):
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
        ch = table[get_level(r, g, b, mode)]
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


def build_fill_images(src, size):
    # Background = source colour (full), foreground = same colour darkened
    rgb = src.tobytes()
    bg = bytearray(len(rgb))
    fg = bytearray(len(rgb))
    for i in range(0, len(rgb), 3):
        r, g, b = rgb[i], rgb[i + 1], rgb[i + 2]
        if max(r, g, b) < DARK_CUTOFF:
            continue  # both stay black
        bg[i], bg[i + 1], bg[i + 2] = r, g, b
        fg[i] = round(r * FILL_DARKEN)
        fg[i + 1] = round(g * FILL_DARKEN)
        fg[i + 2] = round(b * FILL_DARKEN)
    bg_img = Image.frombytes("RGB", src.size, bytes(bg))
    fg_img = Image.frombytes("RGB", src.size, bytes(fg))
    return bg_img.resize(size, Image.LANCZOS), fg_img.resize(size, Image.LANCZOS)


def compress_source(img, factor):
    # Uniform per-channel compression, so any later boost cannot overflow
    if factor >= 1.0:
        return img
    rgb = img.tobytes()
    data = bytes(min(255, round(v * factor)) for v in rgb)
    return Image.frombytes("RGB", img.size, data)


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
        return mask # monochrome: the mask itself is the ASCII picture

    # Colour: the mask becomes a window onto smoothly-varying boosted colours
    canvas = Image.new("RGB", size, "black")
    canvas.paste(color_img, (0, 0), mask)
    return canvas


def render_fill(lines, size, font, cell_w, cell_h, bg_img, fg_img):
    # Colour background, then the glyph mask shows a darkened version on top
    canvas = bg_img.copy()
    mask = Image.new("L", size, 0)
    mdraw = ImageDraw.Draw(mask)
    left = max(0, (size[0] - len(lines[0]) * cell_w) // 2)
    top = max(0, (size[1] - len(lines) * cell_h) // 2)
    for y, line in enumerate(lines):
        for x, char in enumerate(line):
            if char == " ":
                continue
            mdraw.text((left + x * cell_w, top + y * cell_h), char, fill=255, font=font)
    canvas.paste(fg_img, (0, 0), mask)
    return canvas


def main():
    parser = argparse.ArgumentParser(add_help=False)

    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--density", choices=RAMPS, default="medium")
    parser.add_argument("--detail", choices=DETAIL, default="medium")
    parser.add_argument("--size", type=parse_ratio, default=1.0, metavar="N:M")
    parser.add_argument("--shade", choices=SHADES, default="ink")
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
    if args.shade != "ink" and not args.colorize:
        print(f"Error: --shade {args.shade} requires --colorize")
        sys.exit(1)

    try:
        img = load_image(args.input)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    width, height = img.size
    columns = DETAIL[args.detail]

    # Base grid: derived from source width and the --detail level.
    # This fixes how many characters the ASCII picture has (i.e. real detail)
    base_size = max(6, round(width / columns / 0.6))
    base_font = load_font(base_size)
    base_cell_w = max(1, round(base_font.getlength("M")))
    base_cell_h = max(1, sum(base_font.getmetrics()))
    cols, rows = width // base_cell_w, height // base_cell_h
    if not cols or not rows:
        sys.exit("error: input image is too small")

    # crop to the grid's exact aspect ratio so the picture is not stretched
    fitted = ImageOps.fit(img, (cols * base_cell_w, rows * base_cell_h))
    table, ink = brightness_table(RAMPS[args.density], base_font, base_cell_w, base_cell_h)

    # Text always uses luminance and drops dark cells; it never has colour
    text_lines = to_ascii(fitted, cols, rows, table, DARK_CUTOFF)

    text = "\n".join(text_lines) + "\n"
    try:
        if ext == ".txt":
            args.output.write_text(text, encoding="ascii")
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
            elif args.shade == "fill":
                # Coloured cells, darkened glyph mask over them (inverted mapping)
                lines = to_ascii_fill(fitted, cols, rows, table, DARK_CUTOFF)
                bg_img, fg_img = build_fill_images(fitted, canvas_size)
                canvas = render_fill(lines, canvas_size, render_font, cell_w, cell_h, bg_img, fg_img)
            elif args.shade == "fit":
                # Pre-compress the source to the densest glyph's coverage, then boost by max channel; no channel can overflow, hue stays exact
                peak = max(ink.values())
                c_max = peak / (255 * base_cell_w * base_cell_h)
                color_src = compress_source(fitted, c_max)
                lines = to_ascii_color(color_src, cols, rows, table, DARK_CUTOFF, "value")
                color_img = build_color_image(color_src, canvas_size, "value",
                                              table, ink, base_cell_w, base_cell_h)
                canvas = render(lines, canvas_size, render_font, cell_w, cell_h, color_img)
            else:
                # ink / value / luma / light: coloured glyph on black, boosted
                lines = to_ascii_color(fitted, cols, rows, table, DARK_CUTOFF, args.shade)
                color_img = build_color_image(fitted, canvas_size, args.shade,
                                              table, ink, base_cell_w, base_cell_h)
                canvas = render(lines, canvas_size, render_font, cell_w, cell_h, color_img)

            canvas.save(args.output)

        if args.text:
            args.text.write_text(text, encoding="ascii")
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
