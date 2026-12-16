#!/usr/bin/env python3

# File entropy visualizer: Shannon entropy per block shown as a heatmap

# Requirements:
# sudo apt install python3-numpy python3-matplotlib python3-tk

import argparse
import math
import os
import sys
from pathlib import Path

try:
    import numpy as np
    import matplotlib
    from matplotlib.ticker import FuncFormatter, MaxNLocator
except ImportError:
    sys.exit("error: numpy and matplotlib are required (apt install python3-numpy python3-matplotlib)")

VERSION = "1.0.0"

HELP = """
Description: Visualize file entropy by blocks as a heatmap.

Usage:
  {name} [OPTIONS] --input FILE

Examples:
  python3 {name} --input firmware.bin
  python3 {name} --input disk.img --block 4096
  python3 {name} --input firmware.bin --output entropy.png

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input FILE               File to analyze              (required)
  --block N                  Block size in bytes (>= 16)  [default: auto]
  --width N                  Blocks per row               [default: auto]
  --output FILE.png          Save the heatmap instead of opening a window
"""

MIN_BLOCK = 16
AUTO_MIN_BLOCK = 256
AUTO_CELLS = 65536  # auto block size keeps the map within this many cells
MAX_CELLS = 4_000_000
MAX_AUTO_WIDTH = 256
READ_SIZE = 1 << 20


def parse_int(minimum):
    def parse(s):
        try:
            n = int(s)
        except ValueError:
            raise argparse.ArgumentTypeError(f"invalid value {s!r}: expected integer")
        if n < minimum:
            raise argparse.ArgumentTypeError(f"invalid value {s!r}: must be >= {minimum}")
        return n
    return parse


def auto_block(size):
    # Smallest power of two that fits the file into AUTO_CELLS blocks
    block = AUTO_MIN_BLOCK
    while block * AUTO_CELLS < size:
        block *= 2
    return block


def entropy(data):
    counts = np.bincount(np.frombuffer(data, dtype=np.uint8), minlength=256)
    p = counts[counts > 0] / len(data)
    return float(-(p * np.log2(p)).sum()) + 0.0  # +0.0 turns -0.0 into 0.0


def analyze(path, block):
    # Read in chunks of whole blocks so large files are not loaded into memory
    chunk_size = block * max(1, READ_SIZE // block)
    values = []
    total = 0
    with path.open("rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            view = memoryview(chunk)
            for i in range(0, len(chunk), block):
                values.append(entropy(view[i:i + block]))
            total += len(chunk)
    return np.array(values), total


def build_figure(plt, values, size, block, width, name):
    rows = math.ceil(len(values) / width)
    grid = np.full(rows * width, np.nan)
    grid[:len(values)] = values
    grid = grid.reshape(rows, width)

    cmap = matplotlib.colormaps["hot"].copy()
    cmap.set_bad("#808080")  # cells past the end of the file

    fig, ax = plt.subplots(figsize=(8, 7), layout="constrained")
    im = ax.imshow(grid, cmap=cmap, vmin=0, vmax=8,
                   interpolation="nearest", aspect="auto")
    fig.colorbar(im, ax=ax, label="bits per byte")

    ax.set_title(f"Entropy: {name}\n{size} bytes, block {block}, "
                 f"mean {values.mean():.2f}", parse_math=False)
    ax.set_xticks([])
    ax.set_ylabel("offset")
    ax.yaxis.set_major_locator(MaxNLocator(nbins=12, integer=True))
    ax.yaxis.set_major_formatter(FuncFormatter(
        lambda y, _: f"0x{int(y) * width * block:x}" if 0 <= y < rows else ""))

    def describe(x, y):
        col, row = int(x + 0.5), int(y + 0.5)
        i = row * width + col
        if not (0 <= col < width and 0 <= i < len(values)):
            return ""
        return f"offset 0x{i * block:08x}  entropy {values[i]:.2f}"

    ax.format_coord = describe
    im.format_cursor_data = lambda _: ""
    return fig


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path)
    parser.add_argument("--block", type=parse_int(MIN_BLOCK))
    parser.add_argument("--width", type=parse_int(1))
    parser.add_argument("--output", type=Path)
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
    if not args.input.is_file():
        print(f"Error: input file not found: {args.input}")
        sys.exit(1)
    if args.output:
        if args.output.suffix.lower() != ".png":
            print("Error: --output must be a .png file")
            sys.exit(1)
        if args.input.resolve() == args.output.resolve():
            print("Error: --input and --output must be different files")
            sys.exit(1)
        matplotlib.use("Agg")  # no display needed

    import matplotlib.pyplot as plt

    if not args.output and plt.get_backend().lower() == "agg":
        sys.exit("error: no GUI available (apt install python3-tk) or use --output")

    try:
        size = args.input.stat().st_size
        if not size:
            sys.exit("error: input file is empty")
        block = args.block or auto_block(size)
        if math.ceil(size / block) > MAX_CELLS:
            sys.exit(f"error: too many blocks, use --block {math.ceil(size / MAX_CELLS)} or larger")
        values, size = analyze(args.input, block)
    except OSError as e:
        sys.exit(f"error: cannot read input: {e}")

    # Roughly square map by default
    width = args.width or min(MAX_AUTO_WIDTH, math.ceil(math.sqrt(len(values))))
    fig = build_figure(plt, values, size, block, width, args.input.name)

    if args.output:
        try:
            fig.savefig(args.output, dpi=150)
        except OSError as e:
            sys.exit(f"error: cannot write output: {e}")
    else:
        fig.canvas.manager.set_window_title(f"Entropy: {args.input.name}")
        plt.show()


if __name__ == "__main__":
    main()
