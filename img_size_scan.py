#!/usr/bin/env python3

# Find images smaller than the specified minimum dimensions.

# Requirements:
# pip install Pillow

import argparse
import logging
import sys
from pathlib import Path

try:
    from PIL import Image
except ImportError:
    sys.exit("error: Pillow is required (pip install Pillow)")

VERSION = "1.0.0"
HELP = """
Description:
    Scan a directory tree for images whose width or height is below the
    specified minimums.

Usage:
    {name} [OPTIONS] [ROOT]

Examples:
    python3 {name}
    python3 {name} --root /path/to/images --min-width 1920 --min-height 1080

Options:
    -h, --help                  Show this help message
    -v, --version               Show version information
    --root DIR                  Root directory to scan            [default: .]
    --min-width N               Minimum allowed width in pixels   [default: 1920]
    --min-height N              Minimum allowed height in pixels  [default: 1080]
"""

_LOG = logging.getLogger(__name__)


def parse_positive_int(value: str) -> int:
    """Parse a positive integer argument."""
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"invalid value {value!r}: expected integer"
        )
    if number < 1:
        raise argparse.ArgumentTypeError(
            f"invalid value {value!r}: must be >= 1"
        )
    return number


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Find images smaller than the specified minimum dimensions.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "root",
        nargs="?",
        default=".",
        help="Root directory to scan (default: current directory)",
    )
    parser.add_argument(
        "--min-width",
        type=parse_positive_int,
        default=1920,
        help="Minimum allowed width in pixels (default: 1920)",
    )
    parser.add_argument(
        "--min-height",
        type=parse_positive_int,
        default=1080,
        help="Minimum allowed height in pixels (default: 1080)",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"%(prog)s {VERSION}",
    )
    return parser.parse_args()


def find_small_images(root: Path, min_width: int, min_height: int) -> None:
    """Walk the directory tree and log images below the minimum size."""
    for path in root.rglob("*"):
        if not path.is_file():
            continue

        try:
            with Image.open(path) as image:
                width, height = image.size

                if width < min_width or height < min_height:
                    _LOG.info("%sx%s\t%s", width, height, path)

        except (OSError, ValueError):
            # Not an image or the file could not be read.
            continue


def main() -> None:
    """Entry point."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s: %(message)s",
    )

    args = parse_args()
    root = Path(args.root).resolve()

    if not root.is_dir():
        sys.exit(f"error: {root} is not a directory")

    find_small_images(root, args.min_width, args.min_height)


if __name__ == "__main__":
    main()
