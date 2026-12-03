#!/usr/bin/env python3

# Convert an image using ordered (Bayer matrix) dithering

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
Description: Apply ordered (Bayer matrix) dithering.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.png
  python3 {name} --input photo.jpg --output photo.png --matrix bayer8

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                           (required)
  --output OUTPUT            .png/.jpg/.webp/.bmp output image           (required)
  --matrix SIZE              Bayer matrix: bayer2|bayer4|bayer8|bayer16  [default: bayer4]
"""

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def bayer(n):
    # Recursive Bayer matrix, normalized to 0..1
    def raw(k):
        if k == 2:
            return np.array([[0, 2], [3, 1]], dtype=np.float64)
        m = raw(k // 2)
        return np.block([[4 * m, 4 * m + 2],
                         [4 * m + 3, 4 * m + 1]])
    return (raw(n) / (n * n)).astype(np.float32)


def load_image(path):
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    background = Image.new("RGBA", img.size, "black")
    return Image.alpha_composite(background, img).convert("L")


def apply_ordered(img, matrix):
    arr = np.array(img, dtype=np.float32)
    h, w = arr.shape
    n = matrix.shape[0]
    ty = (h + n - 1) // n
    tx = (w + n - 1) // n
    thresh = np.tile(matrix, (ty, tx))[:h, :w] * 255.0
    out = (arr > thresh).astype(np.uint8) * 255
    return Image.fromarray(out)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--matrix", choices=["bayer2", "bayer4", "bayer8", "bayer16"],
                        default="bayer4")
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

    n = int(args.matrix[5:])
    result = apply_ordered(img, bayer(n))

    try:
        result.save(args.output)
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
