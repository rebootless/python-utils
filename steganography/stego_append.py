#!/usr/bin/env python3

# Hide any file inside an image, video, audio or other file by appending it after the cover's data.
# The cover still opens normally.
# Payload can be extracted with --extract.

import argparse
import os
import struct
import sys
from pathlib import Path

VERSION = "1.0.0"

# Null-anchored, unlikely in real media payloads. Chosen so extraction scans are both quick and immune to accidental matches in the cover data.
DEFAULT_MAGIC = b"\x00HIDDEN\x00"

HELP = """
# Hide any file inside an image, video, audio or other file by appending it after the cover's data.
# The cover still opens normally.
# Payload can be extracted with --extract.

Usage:
  {name} [OPTIONS] --cover COVER --payload PAYLOAD --output OUTPUT
  {name} [OPTIONS] --input INPUT --output OUTPUT --extract

Examples:

  Embed:
    python3 {name} --cover photo.jpg --payload secret.zip --output stego.jpg
    python3 {name} --cover video.mp4 --payload data.bin --output stego.mp4
    python3 {name} --cover song.wav --payload document.pdf --output stego.wav

  Extract:
    python3 {name} --input stego.jpg --output recovered.zip --extract
    python3 {name} --input stego.mp4 --output recovered.bin --extract
    python3 {name} --input stego.wav --output recovered.pdf --extract

  Custom magic:
    Add --magic 0011223344556677 to either command.

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --cover FILE               Visible file (image, video, audio)       (hide mode)
  --payload FILE             File to hide inside the cover            (hide mode)
  --input FILE               File to extract from                     (extract mode)
  --extract                  Extract mode (use --input and --output)
  --output FILE              Output file (concealed or extracted)     (required)
  --magic HEX                Magic marker in hex (>= 4 bytes)         [default: 0048494444454e00]
"""


def parse_magic(s):
    # Parse a hex string into the magic marker bytes.
    # At least 4 bytes: shorter markers risk accidental matches in cover data.
    try:
        b = bytes.fromhex(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid hex: {s!r}")
    if len(b) < 4:
        raise argparse.ArgumentTypeError(
            f"magic marker too short ({len(b)} bytes); use at least 4"
        )
    return b


def hide(cover, payload, output, magic):
    # Build the concealed file: cover + magic + size(8 LE) + payload.
    # Writing through a temp file keeps in-place updates safe: if the write fails, the original cover is left untouched.
    cover_data = cover.read_bytes()
    payload_data = payload.read_bytes()

    if magic in cover_data:
        print("Warning: magic marker appears in cover data;"
              "extraction still works (payload-end verification rejects false matches)"
              "but consider --magic with a different value.")

    header = magic + struct.pack("<Q", len(payload_data))

    tmp = output.with_name(output.name + ".tmp")
    try:
        with tmp.open("wb") as f:
            f.write(cover_data)
            f.write(header)
            f.write(payload_data)
        tmp.replace(output)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise
    return len(payload_data)


def extract(input_path, magic):
    # Find magic markers and accept the one whose payload ends exactly at EOF.
    # This rejects accidental marker matches in the cover or payload: only the intended header has a size field that lines up with file length.
    data = input_path.read_bytes()
    total = len(data)
    magic_len = len(magic)
    header_len = magic_len + 8

    search_from = 0
    while True:
        idx = data.find(magic, search_from)
        if idx < 0:
            return None
        if idx + header_len <= total:
            size = struct.unpack("<Q", data[idx + magic_len:idx + header_len])[0]
            payload_start = idx + header_len
            payload_end = payload_start + size
            if payload_end == total:
                return data[payload_start:payload_end]
        search_from = idx + 1


def main():
    parser = argparse.ArgumentParser(add_help=False)

    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--cover", type=Path)
    parser.add_argument("--payload", type=Path)
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--extract", action="store_true")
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
        try:
            payload = extract(args.input, args.magic)
        except OSError as e:
            sys.exit(f"error: cannot read input: {e}")
        if payload is None:
            print(f"Error: no hidden payload found in {args.input} "
                  f"(magic not matched, or size field doesn't line up with EOF)")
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
        if args.payload.resolve() == args.output.resolve():
            print("Error: --payload and --output must be different files")
            sys.exit(1)
        try:
            size = hide(args.cover, args.payload, args.output, args.magic)
        except OSError as e:
            sys.exit(f"error: cannot read/write files: {e}")
        print(f"Hidden {size} bytes from {args.payload} inside {args.output}")
        print(f"To extract: {os.path.basename(sys.argv[0])} "
              f"--input {args.output} --output <recovered> --extract")


if __name__ == "__main__":
    main()
