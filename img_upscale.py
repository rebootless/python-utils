#!/usr/bin/env python3

# Enlarge a PNG image by an integer factor using pixel replication

# Requirements:
# sudo apt install python3-pil

import argparse
import os
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    sys.exit("error: Pillow is required (apt install python3-pil)")

VERSION = "1.0.0"

HELP = """
Description: Enlarge a PNG image by an integer factor using pixel replication
(nearest neighbor). Each source pixel becomes an NxN block of identical pixels.

Usage:
  {name} [OPTIONS] --input IMAGE.png --output OUTPUT.png

Examples:
  python3 {name} --input photo.png --output photo_x2.png
  python3 {name} --input photo.png --output photo_x4.png --scale 4

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input IMAGE.png          Source PNG image                    (required)
  --output OUTPUT.png        Output PNG image                     (required)
  --scale N                  Integer pixel replication factor     [default: 2]
"""


def parse_scale(s):
    # Parse a positive integer scale factor
    try:
        n = int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid scale {s!r}: expected integer")
    if n <= 0:
        raise argparse.ArgumentTypeError(f"invalid scale {s!r}: must be positive")
    return n


def load_image(path):
    # Keep the full RGBA channel so transparency survives the resize
    with Image.open(path) as src:
        return src.convert("RGBA")


def main():
    parser = argparse.ArgumentParser(add_help=False)

    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--scale", type=parse_scale, default=2)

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

    # PNG only: pixel replication makes sense for lossless formats
    if args.input.suffix.lower() != ".png":
        print(f"Error: --input must be a .png file (got {args.input.suffix or '(none)'})")
        sys.exit(1)
    if args.output.suffix.lower() != ".png":
        print(f"Error: --output must be a .png file (got {args.output.suffix or '(none)'})")
        sys.exit(1)
    if args.input.resolve() == args.output.resolve():
        print("Error: --input and --output must be different files")
        sys.exit(1)

    try:
        img = load_image(args.input)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    w, h = img.size
    n = args.scale

    # NEAREST upscaling by an integer factor is exact pixel replication: every source pixel becomes an NxN block of identical colour
    out = img.resize((w * n, h * n), Image.NEAREST)

    try:
        out.save(args.output, format="PNG")
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")


if __name__ == "__main__":
    main()
