#!/usr/bin/env python3

# Convert an image using error diffusion dithering

# Requirements:
# sudo apt install python3-pil python3-numpy

import argparse
import os
import sys
from pathlib import Path

try:
    import numpy as np
    from PIL import Image, ImageOps
except ImportError:
    sys.exit("error: numpy and Pillow are required (apt install python3-numpy python3-pil)")

VERSION = "1.0.0"

HELP = """
Description: Apply error diffusion dithering.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.png
  python3 {name} --input photo.jpg --output photo.png --algorithm atkinson
  python3 {name} --input photo.jpg --output photo.png --algorithm jjn --serpentine
  python3 {name} --input photo.jpg --output photo.png --colorize

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                                    (required)
  --output OUTPUT            .png/.jpg/.webp/.bmp output image                    (required)
  --algorithm ALGO           floyd|atkinson|jjn|stucki|burkes|sierra|sierra_lite  [default: floyd]
  --serpentine               Alternate scan direction on every row; reduces
                             worm artifacts typical of plain row-by-row scans
  --invert                   Invert the input before dithering
  --colorize                 Dither each RGB channel independently
                             NOTE: colour output is often noisy; monochrome
                             usually gives a cleaner result
"""

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# Kernels: (dx, dy, weight). Coordinates are relative to the current pixel;
# dy must be >= 0 and (dx, dy) must point to a pixel that is not yet visited.
KERNELS = {
    "floyd": [
        (1, 0, 7 / 16), (-1, 1, 3 / 16), (0, 1, 5 / 16), (1, 1, 1 / 16),
    ],
    "atkinson": [
        (1, 0, 1 / 8), (2, 0, 1 / 8),
        (-1, 1, 1 / 8), (0, 1, 1 / 8), (1, 1, 1 / 8),
        (0, 2, 1 / 8),
    ],
    "jjn": [
        (1, 0, 7 / 48), (2, 0, 5 / 48),
        (-2, 1, 3 / 48), (-1, 1, 5 / 48), (0, 1, 7 / 48), (1, 1, 5 / 48), (2, 1, 3 / 48),
        (-2, 2, 1 / 48), (-1, 2, 3 / 48), (0, 2, 5 / 48), (1, 2, 3 / 48), (2, 2, 1 / 48),
    ],
    "stucki": [
        (1, 0, 8 / 42), (2, 0, 4 / 42),
        (-2, 1, 2 / 42), (-1, 1, 4 / 42), (0, 1, 8 / 42), (1, 1, 4 / 42), (2, 1, 2 / 42),
        (-2, 2, 1 / 42), (-1, 2, 2 / 42), (0, 2, 4 / 42), (1, 2, 2 / 42), (2, 2, 1 / 42),
    ],
    "burkes": [
        (1, 0, 8 / 32), (2, 0, 4 / 32),
        (-2, 1, 2 / 32), (-1, 1, 4 / 32), (0, 1, 8 / 32), (1, 1, 4 / 32), (2, 1, 2 / 32),
    ],
    "sierra": [
        (1, 0, 5 / 32), (2, 0, 3 / 32),
        (-2, 1, 2 / 32), (-1, 1, 4 / 32), (0, 1, 5 / 32), (1, 1, 4 / 32), (2, 1, 2 / 32),
        (-1, 2, 2 / 32), (0, 2, 3 / 32), (1, 2, 2 / 32),
    ],
    "sierra_lite": [
        (1, 0, 2 / 4), (-1, 1, 1 / 4), (0, 1, 1 / 4),
    ],
}


def load_image(path, invert=False):
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    background = Image.new("RGBA", img.size, "black")
    composed = Image.alpha_composite(background, img).convert("RGB")
    if invert:
        arr = np.array(composed, dtype=np.uint8)
        composed = Image.fromarray(255 - arr, mode="RGB")
    return composed


def _diffuse_channel(channel, kernel, serpentine):
    # In-place error diffusion on a single 2D float array. The array ends up
    # holding 0.0 / 255.0 in every pixel; the returned array is just for
    # convenience.
    h, w = channel.shape
    for y in range(h):
        rev = serpentine and (y & 1)
        xs = range(w - 1, -1, -1) if rev else range(w)
        dx_sign = -1 if rev else 1
        for x in xs:
            old = channel[y, x]
            new = 255.0 if old >= 127.5 else 0.0
            channel[y, x] = new
            err = old - new
            if err == 0.0:
                continue
            for dx, dy, weight in kernel:
                nx = x + dx * dx_sign
                ny = y + dy
                if 0 <= nx < w and 0 <= ny < h:
                    channel[ny, nx] += err * weight
    return channel


def apply_diffuse(img, kernel, serpentine=False):
    arr = np.array(img, dtype=np.float32)
    if arr.ndim == 3:
        for ch in range(arr.shape[2]):
            _diffuse_channel(arr[:, :, ch], kernel, serpentine)
        out = (arr >= 127.5).astype(np.uint8) * 255
        return Image.fromarray(out, mode="RGB")
    _diffuse_channel(arr, kernel, serpentine)
    out = (arr >= 127.5).astype(np.uint8) * 255
    return Image.fromarray(out)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--algorithm",
                        choices=["floyd", "atkinson", "jjn", "stucki",
                                 "burkes", "sierra", "sierra_lite"],
                        default="floyd")
    parser.add_argument("--serpentine", action="store_true")
    parser.add_argument("--invert", action="store_true")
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
        img = load_image(args.input, invert=args.invert)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    if not args.colorize:
        img = img.convert("L")

    result = apply_diffuse(img, KERNELS[args.algorithm], serpentine=args.serpentine)

    try:
        result.save(args.output)
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()