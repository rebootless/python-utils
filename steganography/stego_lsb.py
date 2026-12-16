#!/usr/bin/env python3

# Hide any file inside a PNG image by replacing the least significant bits of its colour channels.
# The image looks unchanged; capacity is about 3 * BITS bits per pixel.
# Payload can be extracted with --extract.

# Requirements:
# sudo apt install python3-pil python3-numpy

import argparse
import os
import struct
import sys
from pathlib import Path

try:
    import numpy as np
    from PIL import Image
except ImportError:
    sys.exit("error: numpy and Pillow are required (apt install python3-numpy python3-pil)")

VERSION = "1.0.0"

# Null-anchored marker that lets extraction tell "no payload" from garbage. Mismatching --bits or --magic on extract also ends up here.
DEFAULT_MAGIC = b"\x00LSB\x00"
DEFAULT_BITS = 1

HELP = """
Description: Hide a file inside a PNG image using least significant bit (LSB) steganography.

Usage:
  {name} [OPTIONS] --cover COVER.png --payload PAYLOAD --output OUTPUT.png
  {name} [OPTIONS] --input INPUT.png --output OUTPUT --extract

Examples:

  Hide:
    python3 {name} --cover photo.png --payload secret.zip --output stego.png
    python3 {name} --cover photo.png --payload document.pdf --output stego.png --bits 2

  Extract:
    python3 {name} --input stego.png --output recovered.zip --extract
    python3 {name} --input stego.png --output recovered.pdf --extract --bits 2

  Custom magic:
    Add --magic 0011223344556677 to either command.

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --cover IMAGE.png          Visible image                              (hide mode)
  --payload FILE             File to hide inside the image              (hide mode)
  --input IMAGE.png          Image to extract from                      (extract mode)
  --extract                  Extract mode (use --input and --output)
  --output FILE              Output file (stego PNG or extracted file)  (required)
  --bits N                   Low bits used per colour channel, 1..4     [default: 1]
                             NOTE: more bits = more capacity but visible noise; extraction needs the same value
  --magic HEX                Magic marker in hex (>= 4 bytes)           [default: 004c534200]
"""


def parse_bits(s):
    # Parse the number of low bits used per channel
    try:
        n = int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid bits {s!r}: expected integer")
    if not 1 <= n <= 4:
        raise argparse.ArgumentTypeError(f"invalid bits {s!r}: must be between 1 and 4")
    return n


def parse_magic(s):
    # Parse a hex string into the magic marker bytes.
    # At least 4 bytes: shorter markers give false positives on images without a payload.
    try:
        b = bytes.fromhex(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid hex: {s!r}")
    if len(b) < 4:
        raise argparse.ArgumentTypeError(
            f"magic marker too short ({len(b)} bytes); use at least 4"
        )
    return b


def load_image(path):
    # Only R, G, B carry data; alpha is kept as is so transparency survives.
    # Palette and grayscale images are expanded to RGB so every pixel has three channels.
    with Image.open(path) as src:
        has_alpha = src.mode in ("RGBA", "LA", "PA") or "transparency" in src.info
        return src.convert("RGBA" if has_alpha else "RGB")


def hide(img, payload, magic, bits):
    # Bitstream: magic + size(8 LE) + payload, written MSB first into the low bits of every R, G, B value in scan order
    arr = np.array(img, dtype=np.uint8)
    flat = arr[..., :3].reshape(-1).copy()

    header_len = len(magic) + 8
    capacity = flat.size * bits // 8 - header_len
    if len(payload) > capacity:
        raise ValueError(
            f"payload too large: {len(payload)} bytes, image holds {max(capacity, 0)} "
            f"at --bits {bits} (use a larger image or more --bits)"
        )

    data = magic + struct.pack("<Q", len(payload)) + payload
    stream = np.unpackbits(np.frombuffer(data, dtype=np.uint8))

    n = -(-stream.size // bits)
    stream = np.pad(stream, (0, n * bits - stream.size))
    shifts = np.arange(bits - 1, -1, -1, dtype=np.uint8)
    values = (stream.reshape(-1, bits) << shifts).sum(axis=1, dtype=np.uint8)

    keep = np.uint8(0xFF ^ ((1 << bits) - 1))
    flat[:n] = (flat[:n] & keep) | values

    arr[..., :3] = flat.reshape(arr[..., :3].shape)
    return Image.fromarray(arr, mode=img.mode)


def read_stream(flat, nbits, bits):
    # First nbits of the embedded bitstream: low `bits` bits of each value, MSB first
    n = -(-nbits // bits)
    shifts = np.arange(bits - 1, -1, -1, dtype=np.uint8)
    stream = ((flat[:n, None] >> shifts) & 1).reshape(-1)
    return np.packbits(stream[:nbits]).tobytes()


def extract(img, magic, bits):
    # Read the header first, then exactly as many bits as the size field announces.
    # Returns None when the magic doesn't match or the size can't fit in the image.
    flat = np.array(img, dtype=np.uint8)[..., :3].reshape(-1)
    available = flat.size * bits

    header_len = len(magic) + 8
    if header_len * 8 > available:
        return None
    header = read_stream(flat, header_len * 8, bits)
    if header[:len(magic)] != magic:
        return None

    size = struct.unpack("<Q", header[len(magic):])[0]
    if (header_len + size) * 8 > available:
        return None
    return read_stream(flat, (header_len + size) * 8, bits)[header_len:]


def main():
    parser = argparse.ArgumentParser(add_help=False)

    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--cover", type=Path)
    parser.add_argument("--payload", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--extract", action="store_true")
    parser.add_argument("--bits", type=parse_bits, default=DEFAULT_BITS)
    parser.add_argument("--magic", type=parse_magic, default=DEFAULT_MAGIC)

    args = parser.parse_args()

    if len(sys.argv) == 1 or args.help:
        print(HELP.format(name=os.path.basename(sys.argv[0])))
        sys.exit(0)

    if args.version:
        print(VERSION)
        sys.exit(0)

    if not args.output:
        print("Error: --output is required")
        sys.exit(1)

    if args.extract:
        if not args.input:
            print("Error: --input is required for extract mode")
            sys.exit(1)
        if not args.input.is_file():
            print(f"Error: input file not found: {args.input}")
            sys.exit(1)
        if args.input.suffix.lower() != ".png":
            print(f"Error: --input must be a .png file (got {args.input.suffix or '(none)'})")
            sys.exit(1)
        if args.input.resolve() == args.output.resolve():
            print("Error: --input and --output must be different files")
            sys.exit(1)
        try:
            img = load_image(args.input)
        except OSError as e:
            sys.exit(f"error: cannot read input: {e}")
        payload = extract(img, args.magic, args.bits)
        if payload is None:
            print(f"Error: no hidden payload found in {args.input} "
                  f"(magic not matched; check --bits and --magic)")
            sys.exit(1)
        try:
            args.output.write_bytes(payload)
        except OSError as e:
            sys.exit(f"error: cannot write output: {e}")
        print(f"Extracted {len(payload)} bytes to {args.output}")
    else:
        if not args.cover:
            print("Error: --cover is required for hide mode")
            sys.exit(1)
        if not args.payload:
            print("Error: --payload is required for hide mode")
            sys.exit(1)
        if not args.cover.is_file():
            print(f"Error: cover file not found: {args.cover}")
            sys.exit(1)
        if not args.payload.is_file():
            print(f"Error: payload file not found: {args.payload}")
            sys.exit(1)

        # PNG only: lossy formats such as JPEG would destroy the low bits
        if args.cover.suffix.lower() != ".png":
            print(f"Error: --cover must be a .png file (got {args.cover.suffix or '(none)'})")
            sys.exit(1)
        if args.output.suffix.lower() != ".png":
            print(f"Error: --output must be a .png file (got {args.output.suffix or '(none)'})")
            sys.exit(1)
        if args.cover.resolve() == args.output.resolve():
            print("Error: --cover and --output must be different files")
            sys.exit(1)
        if args.payload.resolve() == args.output.resolve():
            print("Error: --payload and --output must be different files")
            sys.exit(1)

        try:
            img = load_image(args.cover)
            data = args.payload.read_bytes()
        except OSError as e:
            sys.exit(f"error: cannot read input: {e}")
        try:
            out = hide(img, data, args.magic, args.bits)
        except ValueError as e:
            print(f"Error: {e}")
            sys.exit(1)
        try:
            out.save(args.output, format="PNG")
        except OSError as e:
            sys.exit(f"error: cannot write output: {e}")

        extra = ""
        if args.bits != DEFAULT_BITS:
            extra += f" --bits {args.bits}"
        if args.magic != DEFAULT_MAGIC:
            extra += f" --magic {args.magic.hex()}"
        print(f"Hidden {len(data)} bytes from {args.payload} inside {args.output}")
        print(f"To extract: {os.path.basename(sys.argv[0])} "
              f"--input {args.output} --output <recovered> --extract{extra}")


if __name__ == "__main__":
    main()
