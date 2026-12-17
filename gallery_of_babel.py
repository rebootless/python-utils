#!/usr/bin/env python3

# Gallery of Babel - offline script compatible with https://www.galleryofbabel.com
# Every exhibit ID from the site opens here and vice versa.
# An exhibit ID is the image run through a Feistel network keyed by BLAKE3
# (derive_key mode, XOF output); decode(ID) -> image, encode(image) -> ID.

# Requirements:
# pip install numpy Pillow blake3
# optional (--gui):
#   sudo apt install python3-tk python3-pil.imagetk

import argparse
import math
import os
import re
import sys
from pathlib import Path

try:
    import numpy as np
    from PIL import Image
except ImportError:
    sys.exit("error: numpy and Pillow are required (pip install numpy Pillow)")

try:
    import blake3
except ImportError:
    sys.exit("error: blake3 is required (pip install blake3)")

VERSION = "3.0.0"

# Hex IDs of the high-res gallery are 1.5M characters long.
if hasattr(sys, "set_int_max_str_digits"):
    sys.set_int_max_str_digits(0)

# Image spaces, identical to the ones on galleryofbabel.com
SPACES = {
    "high": {
        "w": 512, "h": 512, "c": 3, "bits": 8, "enc": "hex", "rounds": 4,
        "context": "gallery-of-babel main v2 exhibit",
    },
    "grayscale": {
        "w": 168, "h": 168, "c": 1, "bits": 8, "enc": "base64", "rounds": 8,
        "context": "gallery-of-babel grey v2 exhibit",
    },
    "low": {
        "w": 156, "h": 156, "c": 3, "bits": 3, "enc": "base64", "rounds": 8,
        "context": "gallery-of-babel small v3 exhibit",
    },
}

# The site's base64 variant: alphabet in ASCII order, no padding.
B64 = "-0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ_abcdefghijklmnopqrstuvwxyz"
_B64_ENC = np.frombuffer(B64.encode(), dtype=np.uint8)
_B64_DEC = np.full(256, -1, dtype=np.int16)
_B64_DEC[_B64_ENC] = np.arange(64)

SLIDER_MAX = 1_000_000
SLIDER_CONTEXT = "gallery-of-babel slider fill"


def _n_values(space):
    return space["w"] * space["h"] * space["c"]


def _total_bits(space):
    return _n_values(space) * space["bits"]


def max_index(mode):
    return (1 << _total_bits(SPACES[mode])) - 1


def id_length(mode):
    space = SPACES[mode]
    bits = _total_bits(space)
    return bits // 4 if space["enc"] == "hex" else -(-bits // 6)


# Feistel network (same construction as the site)
def _round_fn(context, rnd, data, out_len):
    h = blake3.blake3(bytes([rnd]) + data, derive_key_context=context)
    return h.digest(length=out_len)


def _xor(a, b):
    return (int.from_bytes(a, "big") ^ int.from_bytes(b, "big")).to_bytes(len(a), "big")


def _feistel(block, context, rounds, inverse):
    half = len(block) // 2
    left, right = block[:half], block[half:]
    if inverse:
        for r in range(rounds - 1, -1, -1):
            left, right = right, left
            left = _xor(left, _round_fn(context, r, right, half))
    else:
        for r in range(rounds):
            left = _xor(left, _round_fn(context, r, right, half))
            left, right = right, left
    return left + right


def _unpack_values(block, bits, count):
    if bits == 8:
        return np.frombuffer(block, dtype=np.uint8)[:count]
    b = np.unpackbits(np.frombuffer(block, dtype=np.uint8))[:count * bits]
    weights = 1 << np.arange(bits - 1, -1, -1, dtype=np.uint8)
    return (b.reshape(-1, bits) * weights).sum(axis=1, dtype=np.uint8)


def _pack_values(values, bits):
    flat = np.ascontiguousarray(values, dtype=np.uint8).reshape(-1)
    if bits == 8:
        return flat.tobytes()
    b = np.unpackbits(flat[:, None], axis=1)[:, 8 - bits:].reshape(-1)
    return np.packbits(b).tobytes()


def decode(index, mode):
    # Address (integer) -> image array (h, w[, c]) of raw values 0..2^bits-1.
    space = SPACES[mode]
    total_bits = _total_bits(space)
    block = (index & ((1 << total_bits) - 1)).to_bytes(total_bits // 8, "big")
    block = _feistel(block, space["context"], space["rounds"], inverse=True)
    arr = _unpack_values(block, space["bits"], _n_values(space))
    shape = (space["h"], space["w"], space["c"]) if space["c"] > 1 else (space["h"], space["w"])
    return arr.reshape(shape)


def encode(arr, mode):
    # Image array of raw values -> address (integer).
    space = SPACES[mode]
    block = _pack_values(arr, space["bits"])
    block = _feistel(block, space["context"], space["rounds"], inverse=False)
    return int.from_bytes(block, "big")


def to_image(arr, mode):
    space = SPACES[mode]
    if space["bits"] < 8:
        arr = arr << (8 - space["bits"])  # same scaling as the site
    if space["c"] == 3:
        return Image.fromarray(arr, mode="RGB")
    return Image.fromarray(arr, mode="L")


# Exhibit IDs
def index_to_id(index, mode):
    space = SPACES[mode]
    total_bits = _total_bits(space)
    raw = (index & ((1 << total_bits) - 1)).to_bytes(total_bits // 8, "big")
    if space["enc"] == "hex":
        return raw.hex()
    bits = np.unpackbits(np.frombuffer(raw, dtype=np.uint8))
    bits = np.pad(bits, (0, (-len(bits)) % 6)).reshape(-1, 6)
    vals = bits @ np.array([32, 16, 8, 4, 2, 1], dtype=np.uint16)
    return _B64_ENC[vals].tobytes().decode()


def id_to_index(text, mode):
    space = SPACES[mode]
    total_bits = _total_bits(space)
    if len(text) != id_length(mode):
        raise ValueError(f"'{mode}' exhibit ID must be {id_length(mode)} characters, "
                         f"got {len(text)}")
    if space["enc"] == "hex":
        if not re.fullmatch(r"[0-9a-fA-F]+", text):
            raise ValueError("hex exhibit ID contains non-hex characters")
        return int(text, 16)
    try:
        vals = _B64_DEC[np.frombuffer(text.encode("ascii"), dtype=np.uint8)]
    except UnicodeEncodeError:
        raise ValueError("exhibit ID contains invalid characters") from None
    if (vals < 0).any():
        raise ValueError("exhibit ID contains invalid characters")
    bits = np.unpackbits(vals.astype(np.uint8)[:, None], axis=1)[:, 2:].reshape(-1)
    return int.from_bytes(np.packbits(bits[:total_bits]).tobytes(), "big")


def parse_index(text, mode):
    # Exhibit ID (or a galleryofbabel.com link), decimal number or 0x hex.
    s = "".join(text.split())
    if not s:
        raise ValueError("empty address")
    if "/" in s:
        s = s.rstrip("/").rsplit("/", 1)[-1]
    if len(s) == id_length(mode):
        return id_to_index(s, mode)
    if s.lower().startswith("0x"):
        v = int(s, 16)
    elif s.isdigit():
        v = int(s, 10)
    else:
        raise ValueError(f"'{mode}' exhibit ID must be {id_length(mode)} characters, "
                         f"got {len(s)}")
    if v > max_index(mode):
        raise ValueError(f"address is outside the '{mode}' image space")
    return v


def detect_mode(text):
    # The three galleries have different ID lengths, so the mode can be guessed.
    s = "".join(text.split())
    if "/" in s:
        s = s.rstrip("/").rsplit("/", 1)[-1]
    return next((m for m in SPACES if len(s) == id_length(m)), None)


def short_id(index, mode):
    s = index_to_id(index, mode)
    return f"#{s[:5]}...{s[-5:]}"


# Slider: position 0..SLIDER_MAX over the whole address space
def _slider_digits(space):
    return 52 // space["bits"]


def slider_to_index(pos, mode):
    space = SPACES[mode]
    bits = space["bits"]
    total_bits = _total_bits(space)
    pos = int(pos)
    if pos <= 0:
        return 0
    if pos >= SLIDER_MAX:
        return (1 << total_bits) - 1
    head = _slider_digits(space)
    top = int(math.floor(pos / SLIDER_MAX * float(2 ** (bits * head))))
    rest_n = _n_values(space) - head
    nbytes = -(-rest_n * bits // 8)
    xof = blake3.blake3(f"{space['context']}|{pos}".encode(),
                        derive_key_context=SLIDER_CONTEXT).digest(length=nbytes)
    rest = int.from_bytes(xof, "big") >> (nbytes * 8 - rest_n * bits)
    return (top << (rest_n * bits)) | rest


def index_to_slider(index, mode):
    space = SPACES[mode]
    bits = space["bits"]
    head = _slider_digits(space)
    top = index >> (_total_bits(space) - head * bits)
    return int(math.floor(top / float(2 ** (bits * head)) * SLIDER_MAX + 0.5))


# GUI
THUMB = 64  # gallery tile size in pixels
BTN_W = 8   # width of the toolbar buttons (characters)


def run_gui(initial_mode="grayscale", initial_index=0):
    try:
        import tkinter as tk
        from tkinter import ttk, filedialog, messagebox
    except ImportError:
        sys.exit("error: Tkinter is required for --gui (sudo apt install python3-tk)")
    try:
        from PIL import ImageTk
    except ImportError:
        sys.exit("error: Pillow ImageTk is required for --gui "
                 "(sudo apt install python3-pil.imagetk)")

    resample_nearest = getattr(Image, "Resampling", Image).NEAREST

    class GalleryApp:
        def __init__(self, root):
            self.root = root
            root.title("Gallery of Babel")
            root.geometry("1200x750")

            self.mode = initial_mode
            self.index = initial_index
            self.space = SPACES[initial_mode]
            self._updating_slider = False
            self._slider_after_id = None
            self._resize_after_id = None
            self._gallery_page = None
            self._cell = None  # (w, h) of one gallery tile, measured lazily

            # --- Top panel ---
            self.top = top = ttk.Frame(root, padding=8)
            top.pack(side="top", fill="x")

            ttk.Label(top, text="Mode:").pack(side="left")
            self.mode_var = tk.StringVar(value=initial_mode)
            self.mode_combo = ttk.Combobox(
                top, textvariable=self.mode_var,
                values=list(SPACES.keys()), state="readonly", width=12)
            self.mode_combo.pack(side="left", padx=(2, 10))
            self.mode_combo.bind("<<ComboboxSelected>>", self._on_mode_change)

            ttk.Label(top, text="Exhibit ID:").pack(side="left")
            self.index_var = tk.StringVar(value=index_to_id(initial_index, initial_mode))
            self.index_entry = ttk.Entry(top, textvariable=self.index_var, width=10)
            self.index_entry.pack(side="left", fill="x", expand=True, padx=(2, 4))
            self.index_entry.bind("<Return>", self._on_index_entry)

            for text, cmd in (("Clear", self._clear_entry),
                              ("Paste ID", self._paste_id),
                              ("Copy ID", self._copy_id),
                              ("◀ Prev", self._prev),
                              ("Next ▶", self._next),
                              ("Gallery", self._toggle_gallery),
                              ("Save PNG", self._save)):
                ttk.Button(top, text=text, width=BTN_W, command=cmd).pack(side="left", padx=2)

            # --- Status (packed before the main area so it is never squeezed out) ---
            self.status = ttk.Label(root, text="", anchor="w")
            self.status.pack(side="bottom", fill="x", padx=8, pady=(0, 8))

            # --- Slider: offset inside the current block (single-image mode only) ---
            self.slider_frame = ttk.Frame(root, padding=(8, 0))
            self.slider_frame.pack(side="top", fill="x")
            self.slider = ttk.Scale(
                self.slider_frame, from_=0, to=SLIDER_MAX,
                orient="horizontal")
            self.slider.pack(fill="x", expand=True)
            # Bind the callback AFTER construction so initial value setup does not fire it.
            self.slider.configure(command=self._on_slider)
            self.slider_label = ttk.Label(self.slider_frame, text="")
            self.slider_label.pack(side="bottom", anchor="w")

            # --- Main area ---
            self.content = ttk.Frame(root, padding=8)
            self.content.pack(expand=True, fill="both")
            self.content.bind("<Configure>", self._on_content_resize)

            self.image_label = ttk.Label(self.content, text="Press Go", anchor="center")
            self.image_label.pack(expand=True, fill="both")

            self.gallery_frame = None
            self.gallery_buttons = []

            # Force layout so winfo_width() returns real sizes before first render.
            root.update_idletasks()
            self._show_current()

        # --- Slider helpers ---
        def _set_slider_silent(self, value):
            # ttk.Scale.set() triggers the command callback; guard prevents re-entering _on_slider -> _show_current -> slider.set -> ...
            self._updating_slider = True
            try:
                self.slider.set(value)
            finally:
                self._updating_slider = False

        def _cancel_slider_debounce(self):
            if self._slider_after_id is not None:
                try:
                    self.root.after_cancel(self._slider_after_id)
                except tk.TclError:
                    pass
                self._slider_after_id = None

        def _on_slider(self, val):
            if self._updating_slider:
                return
            # the slider spans the whole address space of the current gallery
            self.index = slider_to_index(round(float(val)), self.mode)
            # throttle instead of debounce: redraw while dragging, not only after a pause
            if self._slider_after_id is None:
                self._slider_after_id = self.root.after(30, self._commit_slider)

        def _commit_slider(self):
            self._slider_after_id = None
            self._show_current()

        # --- Gallery geometry ---
        def _measure_cell(self):
            # Size of one tile = a button holding a THUMB x THUMB image + grid padding.
            if self._cell is None:
                photo = ImageTk.PhotoImage(Image.new("L", (THUMB, THUMB)))
                probe = ttk.Button(self.root, image=photo)
                self.root.update_idletasks()
                self._cell = (probe.winfo_reqwidth() + 2, probe.winfo_reqheight() + 2)
                probe.destroy()
            return self._cell

        def _gallery_dims(self):
            cw, ch = self._measure_cell()
            w = self.content.winfo_width() - 16   # content padding
            h = self.content.winfo_height() - 16
            return max(1, w // cw), max(1, h // ch)

        def _gallery_step(self):
            cols, rows = self._gallery_dims()
            return cols * rows

        def _on_content_resize(self, event=None):
            if self._resize_after_id is not None:
                try:
                    self.root.after_cancel(self._resize_after_id)
                except tk.TclError:
                    pass
            self._resize_after_id = self.root.after(150, self._after_resize)

        def _after_resize(self):
            self._resize_after_id = None
            if self.gallery_frame is not None:
                self._show_gallery()
            else:
                self._render_single()

        # --- Navigation ---
        def _on_index_entry(self, event=None):
            text = self.index_var.get()
            mode = detect_mode(text) or self.mode  # switch gallery if the ID belongs to another one
            try:
                v = parse_index(text, mode)
            except ValueError as e:
                self.status.config(text=f"Error: {e}")
                return
            if mode != self.mode:
                self.mode = mode
                self.mode_var.set(mode)
                self.space = SPACES[mode]
                self._gallery_page = None
            self.index = v
            self._cancel_slider_debounce()
            self._show_current()

        def _clear_entry(self):
            self.index_var.set("")
            self.index_entry.focus_set()

        def _paste_id(self):
            try:
                text = self.root.clipboard_get()
            except tk.TclError:
                self.status.config(text="Error: clipboard is empty")
                return
            self.index_var.set(text.strip())
            self._on_index_entry()

        def _copy_id(self):
            self.root.clipboard_clear()
            self.root.clipboard_append(index_to_id(self.index, self.mode))
            self.status.config(text=f"Copied ID {short_id(self.index, self.mode)}")

        def _on_mode_change(self, event=None):
            self.mode = self.mode_var.get()
            self.space = SPACES[self.mode]
            self.index = 0
            self._gallery_page = None
            self._cancel_slider_debounce()
            self._show_current()

        def _move(self, delta):
            # wraps around at both ends, like the site
            self.index = (self.index + delta) % (max_index(self.mode) + 1)
            self._cancel_slider_debounce()
            self._show_current()

        def _step(self):
            # single image: one at a time; gallery: a whole screen of tiles
            return self._gallery_step() if self.gallery_frame is not None else 1

        def _prev(self):
            self._move(-self._step())

        def _next(self):
            self._move(self._step())

        # --- Rendering ---
        def _show_current(self):
            self._cancel_slider_debounce()
            self.index_var.set(index_to_id(self.index, self.mode))
            # neighbouring exhibits differ only at the end of the ID, so show the end
            self.index_entry.xview_moveto(1.0)

            if self.gallery_frame is not None:
                self._show_gallery()
                what = "gallery from"
            else:
                what = "exhibit"
                pos = index_to_slider(self.index, self.mode)
                self._set_slider_silent(pos)
                self.slider_label.config(text=f"position in gallery: {pos / SLIDER_MAX:.4%}")
                self._render_single()

            self.status.config(
                text=f"{self.mode}  {what} {short_id(self.index, self.mode)}")

        def _render_single(self):
            arr = decode(self.index, self.mode)
            img = to_image(arr, self.mode)
            lw = max(self.image_label.winfo_width(), 64)
            lh = max(self.image_label.winfo_height(), 64)
            iw, ih = img.size
            scale = min(lw / iw, lh / ih)
            nw, nh = max(1, int(iw * scale)), max(1, int(ih * scale))
            img = img.resize((nw, nh), resample_nearest)
            self._photo = ImageTk.PhotoImage(img)
            self.image_label.config(image=self._photo, text="")

        def _enter_gallery(self):
            self.slider_frame.pack_forget()
            self.image_label.pack_forget()
            self.gallery_frame = ttk.Frame(self.content)
            self.gallery_frame.pack(expand=True)
            self._gallery_page = None  # force regenerate

        def _leave_gallery(self):
            self.gallery_frame.destroy()
            self.gallery_frame = None
            self.gallery_buttons.clear()
            self._gallery_page = None
            self.slider_frame.pack(side="top", fill="x", before=self.content)
            self.image_label.pack(expand=True, fill="both")

        def _toggle_gallery(self):
            if self.gallery_frame is not None:
                self._leave_gallery()
            else:
                self._enter_gallery()
            self._show_current()

        def _show_gallery(self):
            # Tiles fill the whole free area; the page starts at the current index.
            cols, rows = self._gallery_dims()
            page_key = (self.mode, self.index, cols, rows)
            if self._gallery_page == page_key:
                return  # this page already rendered

            self._gallery_page = page_key
            for b in self.gallery_buttons:
                b.destroy()
            self.gallery_buttons.clear()

            space_size = max_index(self.mode) + 1
            for r in range(rows):
                for c in range(cols):
                    idx = (self.index + r * cols + c) % space_size
                    arr = decode(idx, self.mode)
                    img = to_image(arr, self.mode)
                    thumb = img.resize((THUMB, THUMB), resample_nearest)
                    photo = ImageTk.PhotoImage(thumb)
                    btn = ttk.Button(
                        self.gallery_frame, image=photo,
                        command=lambda i=idx: self._open_from_gallery(i))
                    btn.image = photo
                    btn.grid(row=r, column=c, padx=1, pady=1)
                    self.gallery_buttons.append(btn)

        def _open_from_gallery(self, idx):
            self.index = idx
            self._leave_gallery()
            self._cancel_slider_debounce()
            self._show_current()

        def _save(self):
            arr = decode(self.index, self.mode)
            img = to_image(arr, self.mode)
            tag = index_to_id(self.index, self.mode)[:8]
            path = filedialog.asksaveasfilename(
                defaultextension=".png", filetypes=[("PNG", "*.png")],
                initialfile=f"babel_{self.mode}_{tag}.png")
            if not path:
                return
            try:
                img.save(path, format="PNG")
            except OSError as e:
                messagebox.showerror("Error", str(e))
                return
            self.status.config(text=f"Saved {path}")

    try:
        root = tk.Tk()
    except tk.TclError as e:
        sys.exit(f"error: cannot open display: {e}")
    GalleryApp(root)
    root.mainloop()



# CLI
def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--gui", action="store_true")
    parser.add_argument("--cli", action="store_true")
    parser.add_argument("--mode", choices=list(SPACES.keys()), default="grayscale")
    parser.add_argument("--index", default="0")
    parser.add_argument("--save", type=Path)
    args = parser.parse_args()

    if len(sys.argv) == 1 or args.help:
        print(HELP.format(name=os.path.basename(sys.argv[0])))
        sys.exit(0)
    if args.version:
        print(VERSION)
        sys.exit(0)

    if args.gui and args.cli:
        print("Error: --gui and --cli are mutually exclusive")
        sys.exit(1)
    if not args.gui and not args.cli:
        print(HELP.format(name=os.path.basename(sys.argv[0])))
        sys.exit(0)

    text = args.index
    if text.startswith("@"):  # read the ID from a file (IDs can be huge)
        try:
            text = Path(text[1:]).read_text()
        except OSError as e:
            sys.exit(f"error: cannot read {text[1:]}: {e}")
    try:
        index = parse_index(text, args.mode)
    except ValueError as e:
        sys.exit(f"error: --index: {e}")

    if args.gui:
        run_gui(args.mode, index)
        return

    if not args.save:
        print("Error: --save is required in CLI mode")
        sys.exit(1)
    if args.save.suffix.lower() != ".png":
        print(f"Error: --save must be a .png file (got {args.save.suffix or '(none)'})")
        sys.exit(1)

    arr = decode(index, args.mode)
    img = to_image(arr, args.mode)
    try:
        img.save(args.save, format="PNG")
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")
    print(f"Decoded {args.mode} index {short_id(index, args.mode)} -> {args.save}")


HELP = """
Description: Gallery of Babel - offline script compatible with galleryofbabel.com.

Spaces (same as the site):
  high       512x512 RGB8        hex exhibit ID, 4-round Feistel
  grayscale  168x168 grayscale8  base64 exhibit ID, 8-round Feistel
  low        156x156 RGB3        base64 exhibit ID, 8-round Feistel

Addressing:
  Each image has a unique exhibit ID, the same one the site shows.
  decode(ID) -> image; encode(image) -> ID (bijection over the image space).

Usage:
  {name} --gui [--mode MODE] [--index ID]
  {name} --cli --save FILE.png [--mode MODE] [--index ID]

Examples:
  python3 {name} --gui
  python3 {name} --gui --mode low
  python3 {name} --cli --mode grayscale --index @id.txt --save einstein.png
  python3 {name} --cli --mode low --index 42 --save low.png

General options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --mode MODE                high|grayscale|low         [default: grayscale]
  --index ID                 Exhibit ID, link, number or @FILE  [default: 0]

GUI options:
  --gui                      Launch graphical interface
                             (paste an ID into the Exhibit ID field)

CLI options:
  --cli                      Launch command-line interface
  --save FILE.png            Save decoded image  (required)
"""

if __name__ == "__main__":
    main()
