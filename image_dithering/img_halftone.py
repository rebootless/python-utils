#!/usr/bin/env python3

# Convert an image using halftoning (AM dots, FM dots, lines)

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
Description: Apply halftoning.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.png
  python3 {name} --input photo.jpg --output photo.png --algorithm fm
  python3 {name} --input photo.jpg --output photo.png --algorithm lines
  python3 {name} --input photo.jpg --output photo.png --colorize

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                      (required)
  --output OUTPUT            .png/.jpg/.webp/.bmp output            (required)
  --algorithm ALGO           am|fm|lines                            [default: am]
  --cell N                   Cell size (>= 2)                       [default: 8]
  --invert                   Invert the input before dithering
  --colorize                 Dither each RGB channel independently
                             NOTE: colour output is often noisy; monochrome usually gives a cleaner result
"""

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def load_image(path, invert=False):
    with Image.open(path) as src:
        img = ImageOps.exif_transpose(src).convert("RGBA")
    background = Image.new("RGBA", img.size, "black")
    composed = Image.alpha_composite(background, img).convert("RGB")
    if invert:
        arr = np.array(composed, dtype=np.uint8)
        composed = Image.fromarray(255 - arr, mode="RGB")
    return composed


def am_threshold(n):
    # Circular dot growing from the cell center
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    cy, cx = (n - 1) / 2.0, (n - 1) / 2.0
    dist = np.sqrt((x - cx) ** 2 + (y - cy) ** 2)
    return (dist / (dist.max() + 1e-6) * 0.999).astype(np.float32)


def lines_threshold(n):
    # Cosine wave along x; clipped so 0 and 255 stay pure
    y, x = np.mgrid[0:n, 0:n].astype(np.float32)
    t = 0.5 * (1.0 + np.cos(2.0 * np.pi * x / n))
    return np.clip(t, 0.001, 0.999).astype(np.float32)


def blue_noise(shape, seed):
    rng = np.random.default_rng(seed)
    white = rng.random(shape).astype(np.float64)
    F = np.fft.fft2(white)
    h, w = shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    r = np.sqrt(fx ** 2 + fy ** 2)
    noise = np.real(np.fft.ifft2(F * r))
    noise = (noise - noise.min()) / (noise.max() - noise.min())
    return noise.astype(np.float32)


def apply_tiled(img, matrix):
    arr = np.array(img, dtype=np.float32)
    h, w = arr.shape[:2]
    n = matrix.shape[0]
    ty = (h + n - 1) // n
    tx = (w + n - 1) // n
    thresh = np.tile(matrix, (ty, tx))[:h, :w] * 255.0
    if arr.ndim == 3:
        thresh = thresh[:, :, None]
    out = (arr > thresh).astype(np.uint8) * 255
    if arr.ndim == 3:
        return Image.fromarray(out, mode="RGB")
    return Image.fromarray(out)


def apply_fm(img):
    arr = np.array(img, dtype=np.float32)
    if arr.ndim == 3:
        h, w, c = arr.shape
        out = np.zeros_like(arr, dtype=np.uint8)
        for ch in range(c):
            thresh = blue_noise((h, w), seed=ch) * 254.999
            out[:, :, ch] = (arr[:, :, ch] > thresh).astype(np.uint8) * 255
        return Image.fromarray(out, mode="RGB")
    h, w = arr.shape
    thresh = blue_noise((h, w), seed=0) * 254.999
    out = (arr > thresh).astype(np.uint8) * 255
    return Image.fromarray(out)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--algorithm", choices=["am", "fm", "lines"], default="am")
    parser.add_argument("--cell", type=int, default=8)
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
    if args.cell < 2:
        print("Error: --cell must be at least 2")
        sys.exit(1)

    try:
        img = load_image(args.input, invert=args.invert)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    if not args.colorize:
        img = img.convert("L")

    if args.algorithm == "am":
        result = apply_tiled(img, am_threshold(args.cell))
    elif args.algorithm == "lines":
        result = apply_tiled(img, lines_threshold(args.cell))
    else:
        result = apply_fm(img)

    try:
        result.save(args.output)
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
