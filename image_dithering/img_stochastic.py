#!/usr/bin/env python3

# Convert an image using stochastic (random, Gaussian, blue noise) dithering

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
Description: Apply stochastic dithering.

Usage:
  {name} [OPTIONS] --input IMAGE --output OUTPUT

Examples:
  python3 {name} --input photo.jpg --output photo.png
  python3 {name} --input photo.jpg --output photo.png --algorithm random --seed -1
  python3 {name} --input photo.jpg --output photo.png --algorithm gaussian --sigma 64
  python3 {name} --input photo.jpg --output photo.png --colorize

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE              Source image file                      (required)
  --output OUTPUT            .png/.jpg/.webp/.bmp output image      (required)
  --algorithm ALGO           random|gaussian|blue                   [default: blue]
  --seed N                   RNG seed; -1 picks a random seed       [default: 0]
  --sigma F                  Gaussian sigma; only used by gaussian  [default: 48.0]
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


def random_threshold(shape, seed):
    rng = np.random.default_rng(seed)
    # Cap slightly below 255 so pure white stays white
    return rng.uniform(0, 254.999, shape).astype(np.float32)


def gaussian_threshold(shape, sigma, seed):
    rng = np.random.default_rng(seed)
    noise = rng.normal(128.0, sigma, shape).astype(np.float32)
    return np.clip(noise, 0, 254.999)


def blue_noise(shape, seed):
    # Approximate blue noise: white noise high-passed via FFT. The linear
    # frequency weight kills low-frequency energy and boosts high frequencies,
    # giving a pattern that is visually much less objectionable than uniform noise.
    rng = np.random.default_rng(seed)
    white = rng.random(shape).astype(np.float64)
    F = np.fft.fft2(white)
    h, w = shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.fftfreq(w)[None, :]
    r = np.sqrt(fx ** 2 + fy ** 2)
    noise = np.real(np.fft.ifft2(F * r))
    noise = (noise - noise.min()) / (noise.max() - noise.min()) * 254.999
    return noise.astype(np.float32)


def make_threshold(algorithm, shape, seed, sigma):
    if algorithm == "random":
        return random_threshold(shape, seed)
    if algorithm == "gaussian":
        return gaussian_threshold(shape, sigma, seed)
    return blue_noise(shape, seed)


def apply_stochastic(img, algorithm, seed, sigma):
    arr = np.array(img, dtype=np.float32)
    if arr.ndim == 3:
        h, w, c = arr.shape
        out = np.zeros_like(arr, dtype=np.uint8)
        for ch in range(c):
            thresh = make_threshold(algorithm, (h, w), seed + ch, sigma)
            out[:, :, ch] = (arr[:, :, ch] > thresh).astype(np.uint8) * 255
        return Image.fromarray(out, mode="RGB")
    h, w = arr.shape
    thresh = make_threshold(algorithm, (h, w), seed, sigma)
    out = (arr > thresh).astype(np.uint8) * 255
    return Image.fromarray(out)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--algorithm", choices=["random", "gaussian", "blue"],
                        default="blue")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--sigma", type=float, default=48.0)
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

    if args.sigma <= 0:
        print("Error: --sigma must be positive")
        sys.exit(1)

    seed = args.seed if args.seed >= 0 else int(np.random.randint(0, 2**31))

    try:
        img = load_image(args.input, invert=args.invert)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    if not args.colorize:
        img = img.convert("L")

    result = apply_stochastic(img, args.algorithm, seed, args.sigma)

    try:
        result.save(args.output)
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
