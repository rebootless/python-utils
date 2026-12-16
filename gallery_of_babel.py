#!/usr/bin/env python3

# Generate random images (Gallery of Babel analog).
# Modes: color (random RGB), gray (random grayscale), binary (random B/W).
# Optional search: pick the most "visually interesting" of N candidates using symmetry, region coherence, and periodicity heuristics.

# Requirements:
# sudo apt install python3-numpy python3-pil
# optional (--gui):
#   sudo apt install python3-tk python3-pil.imagetk

import argparse
import os
import sys
from pathlib import Path

try:
    import numpy as np
    from PIL import Image
except ImportError:
    sys.exit("error: numpy and Pillow are required (apt install python3-numpy python3-pil)")

VERSION = "1.0.0"

DEFAULT_RES = (256, 256)
MAX_PIXELS = 100_000_000  # 100M pixels cap per image

HELP = """
Description: Generate random images (Gallery of Babel analog).

Modes:
  color    Random RGB pixels
  gray     Random grayscale pixels
  binary   Random black/white pixels

Search:
  --search N generates N candidates and keeps the one with the highest heuristic score (symmetry + region coherence + periodicity). The chosen seed is printed so the image can be reproduced.

Usage:
  {name} [OPTIONS] --save OUT.png
  {name} --gui

Examples:
  python3 {name} --mode color --seed 42 --resolution 256x256 --save babel.png
  python3 {name} --mode binary --resolution 64x64 --search 1000 --save best.png
  python3 {name} --mode gray --seed 0 --resolution 128x128 --save gray.png
  python3 {name} --mode binary --resolution 16x16 --search 5000 --save tiny.png
  python3 {name} --gui

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --mode MODE                color|gray|binary                 [default: color]
  --seed N                   RNG seed; -1 picks a random seed  [default: 0]
  --resolution WxH           Image size in pixels              [default: 256x256]
  --save FILE.png            Save the image as PNG
  --search N                 Search best of N candidates       [default: none]
  --gui                      Launch graphical interface
"""


def parse_resolution(s):
    try:
        if "x" in s.lower():
            w_str, h_str = s.lower().split("x", 1)
            w, h = int(w_str), int(h_str)
        else:
            w = h = int(s)
    except ValueError:
        raise argparse.ArgumentTypeError(f"invalid resolution {s!r}: use WxH or N")
    if w <= 0 or h <= 0:
        raise argparse.ArgumentTypeError(f"invalid resolution {s!r}: must be positive")
    if w * h > MAX_PIXELS:
        raise argparse.ArgumentTypeError(
            f"resolution too large: {w}x{h} ({w * h} pixels > {MAX_PIXELS})")
    return (w, h)


def generate(mode, width, height, rng):
    if mode == "color":
        return rng.integers(0, 256, size=(height, width, 3), dtype=np.uint8)
    if mode == "gray":
        return rng.integers(0, 256, size=(height, width), dtype=np.uint8)
    # binary
    return rng.integers(0, 2, size=(height, width), dtype=np.uint8) * 255


def to_image(arr, mode):
    if mode == "color":
        return Image.fromarray(arr, mode="RGB")
    return Image.fromarray(arr, mode="L")


def score_image(arr):
    # Heuristic "interestingness" score, roughly in [0, 1].
    # Combines symmetry, region coherence, and periodicity.
    if arr.ndim == 3:
        gray = (arr[..., 0].astype(np.float32) * 0.299 +
                arr[..., 1].astype(np.float32) * 0.587 +
                arr[..., 2].astype(np.float32) * 0.114)
    else:
        gray = arr.astype(np.float32)

    if gray.size < 16:
        return 0.0

    # 1. Symmetry: |correlation with horizontal/vertical flip|
    sym_scores = []
    for axis in (0, 1):
        if gray.shape[axis] < 2:
            continue
        a = gray - gray.mean()
        b = np.flip(a, axis=axis)
        denom = float(np.sqrt((a * a).sum() * (b * b).sum())) + 1e-9
        sym_scores.append(abs(float((a * b).sum() / denom)))
    symmetry = max(sym_scores) if sym_scores else 0.0

    # 2. Region coherence: blocks are internally uniform but differ between each other
    region = 0.0
    block = max(2, min(gray.shape) // 8)
    bh, bw = gray.shape[0] // block, gray.shape[1] // block
    if bh >= 2 and bw >= 2:
        blocks = gray[:bh * block, :bw * block].reshape(
            bh, block, bw, block).transpose(0, 2, 1, 3)
        internal_std = float(blocks.std(axis=(2, 3)).mean())
        block_means = blocks.mean(axis=(2, 3))
        external_std = float(block_means.std())
        # Normalize by std of uniform[0,255] ≈ 73.9
        internal = 1.0 - min(internal_std / 73.9, 1.0)
        external = min(external_std / 73.9, 1.0)
        region = internal * external

    # 3. Periodicity: strong off-center peaks in the FFT magnitude
    periodicity = 0.0
    if gray.shape[0] >= 8 and gray.shape[1] >= 8:
        F = np.abs(np.fft.fft2(gray - gray.mean()))
        h, w = gray.shape
        fy = np.fft.fftfreq(h)[:, None]
        fx = np.fft.fftfreq(w)[None, :]
        freq = np.sqrt(fx * fx + fy * fy)
        mask = freq > 0.1  # ignore DC and very low frequencies
        if mask.any():
            F_off = F[mask]
            top = np.sort(F_off)[-min(5, F_off.size):]
            total = float(F.sum()) + 1e-9
            periodicity = min(float(top.mean()) / total, 1.0)

    return float(0.4 * symmetry + 0.3 * region + 0.3 * periodicity)


def search_best(mode, width, height, count, base_seed):
    # Deterministic per-candidate seeds derived from base_seed
    master = np.random.default_rng(base_seed)
    seeds = master.integers(0, 2**31, size=count, dtype=np.int64)

    best_arr = None
    best_score = -1.0
    best_seed = int(seeds[0])
    for s in seeds:
        rng = np.random.default_rng(int(s))
        arr = generate(mode, width, height, rng)
        sc = score_image(arr)
        if sc > best_score:
            best_score = sc
            best_arr = arr
            best_seed = int(s)
    return best_arr, best_score, best_seed


def run_gui(initial_mode="color", initial_seed=0, initial_res=DEFAULT_RES):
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

    class MainWindow:
        def __init__(self, root):
            self.root = root
            root.title("Gallery of Babel")
            root.geometry("960x720")

            self.current_arr = None
            self.current_mode = initial_mode
            self.current_seed = initial_seed
            self._photo = None          # keep reference or Tkinter GCs the image
            self._resize_after_id = None

            controls = ttk.Frame(root, padding=8)
            controls.pack(side="top", fill="x")

            ttk.Label(controls, text="Mode:").pack(side="left")
            self.mode_var = tk.StringVar(value=initial_mode)
            self.mode_combo = ttk.Combobox(
                controls, textvariable=self.mode_var,
                values=["color", "gray", "binary"], state="readonly", width=8)
            self.mode_combo.pack(side="left", padx=(2, 10))

            ttk.Label(controls, text="Seed:").pack(side="left")
            self.seed_var = tk.IntVar(value=initial_seed)
            self.seed_spin = ttk.Spinbox(
                controls, from_=-1, to=2**31 - 1,
                textvariable=self.seed_var, width=12)
            self.seed_spin.pack(side="left", padx=(2, 10))

            ttk.Label(controls, text="W:").pack(side="left")
            self.w_var = tk.IntVar(value=initial_res[0])
            self.w_spin = ttk.Spinbox(
                controls, from_=1, to=4096, textvariable=self.w_var, width=6)
            self.w_spin.pack(side="left", padx=(2, 10))

            ttk.Label(controls, text="H:").pack(side="left")
            self.h_var = tk.IntVar(value=initial_res[1])
            self.h_spin = ttk.Spinbox(
                controls, from_=1, to=4096, textvariable=self.h_var, width=6)
            self.h_spin.pack(side="left", padx=(2, 10))

            ttk.Label(controls, text="Candidates:").pack(side="left")
            self.count_var = tk.IntVar(value=1)
            self.count_spin = ttk.Spinbox(
                controls, from_=1, to=100000, textvariable=self.count_var, width=8)
            self.count_spin.pack(side="left", padx=(2, 10))

            self.gen_btn = ttk.Button(
                controls, text="Generate", command=self.do_generate)
            self.gen_btn.pack(side="left", padx=(10, 4))

            self.save_btn = ttk.Button(
                controls, text="Save…", command=self.do_save, state="disabled")
            self.save_btn.pack(side="left")

            # Frame with fixed minimum keeps the canvas from collapsing before
            # any image is shown; pack_propagate(False) stops children from
            # dictating the frame size.
            self.image_frame = ttk.Frame(root, width=640, height=480)
            self.image_frame.pack(expand=True, fill="both", padx=8, pady=8)
            self.image_frame.pack_propagate(False)

            self.image_label = ttk.Label(
                self.image_frame, text="Press Generate", anchor="center")
            self.image_label.pack(expand=True, fill="both")
            self.image_label.bind("<Configure>", self._on_resize)

            self.status = ttk.Label(root, text="", anchor="w")
            self.status.pack(side="bottom", fill="x", padx=8, pady=(0, 8))

        def _set_wait(self, on):
            self.root.config(cursor="watch" if on else "")
            if on:
                self.root.update()

        def do_generate(self):
            try:
                mode = self.mode_var.get()
                seed_val = int(self.seed_var.get())
                w = int(self.w_var.get())
                h = int(self.h_var.get())
                count = int(self.count_var.get())
            except (tk.TclError, ValueError):
                self.status.config(text="Error: invalid input")
                return
            if w < 1 or h < 1:
                self.status.config(text="Error: resolution must be positive")
                return
            if count < 1:
                self.status.config(text="Error: candidates must be >= 1")
                return

            seed = int(np.random.randint(0, 2**31)) if seed_val < 0 else seed_val

            self._set_wait(True)
            try:
                if count > 1:
                    arr, score, used_seed = search_best(mode, w, h, count, seed)
                    info = f"best of {count} — score {score:.3f}, seed {used_seed}"
                else:
                    rng = np.random.default_rng(seed)
                    arr = generate(mode, w, h, rng)
                    used_seed = seed
                    info = f"score {score_image(arr):.3f}, seed {used_seed}"
            except MemoryError:
                self._set_wait(False)
                self.status.config(text="Error: out of memory")
                return
            self._set_wait(False)

            self.current_arr = arr
            self.current_mode = mode
            self.current_seed = used_seed
            self._display(arr, mode)
            self.status.config(text=f"{mode} {w}x{h} — {info}")
            self.save_btn.config(state="normal")

        def _display(self, arr, mode):
            if arr is None:
                return
            img = to_image(arr, mode)
            # Label size can be 1 before the window is realized; clamp to a
            # sane floor so the first frame isn't tiny.
            lw = max(self.image_label.winfo_width(), 64)
            lh = max(self.image_label.winfo_height(), 64)
            iw, ih = img.size
            scale = min(lw / iw, lh / ih)
            nw = max(1, int(iw * scale))
            nh = max(1, int(ih * scale))
            resample = getattr(Image, "Resampling", Image).NEAREST
            img = img.resize((nw, nh), resample)
            self._photo = ImageTk.PhotoImage(img)
            self.image_label.config(image=self._photo, text="")

        def _on_resize(self, event):
            if self.current_arr is None:
                return
            if self._resize_after_id is not None:
                self.root.after_cancel(self._resize_after_id)
            self._resize_after_id = self.root.after(50, self._redisplay_current)

        def _redisplay_current(self):
            self._resize_after_id = None
            if self.current_arr is not None:
                self._display(self.current_arr, self.current_mode)

        def do_save(self):
            if self.current_arr is None:
                return
            path = filedialog.asksaveasfilename(
                defaultextension=".png",
                filetypes=[("PNG", "*.png")],
                initialfile=f"babel_{self.current_mode}_{self.current_seed}.png",
            )
            if not path:
                return
            if not path.lower().endswith(".png"):
                path += ".png"
            img = to_image(self.current_arr, self.current_mode)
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
    MainWindow(root)
    root.mainloop()


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--mode", choices=["color", "gray", "binary"], default="color")
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("--resolution", type=parse_resolution, default=DEFAULT_RES)
    parser.add_argument("--save", type=Path)
    parser.add_argument("--search", type=int, default=None, metavar="N")
    parser.add_argument("--gui", action="store_true")
    args = parser.parse_args()

    if len(sys.argv) == 1 or args.help:
        print(HELP.format(name=os.path.basename(sys.argv[0])))
        sys.exit(0)
    if args.version:
        print(VERSION)
        sys.exit(0)

    if args.gui:
        run_gui(args.mode, args.seed, args.resolution)
        return

    if not args.save:
        print("Error: --save is required (or use --gui)")
        sys.exit(1)
    if args.save.suffix.lower() != ".png":
        print(f"Error: --save must be a .png file (got {args.save.suffix or '(none)'})")
        sys.exit(1)
    if args.search is not None and args.search < 1:
        print("Error: --search must be >= 1")
        sys.exit(1)

    width, height = args.resolution
    seed = int(np.random.randint(0, 2**31)) if args.seed < 0 else args.seed

    try:
        if args.search is not None:
            arr, score, used_seed = search_best(
                args.mode, width, height, args.search, seed)
            print(f"Best of {args.search}: score {score:.3f}, seed {used_seed}")
        else:
            rng = np.random.default_rng(seed)
            arr = generate(args.mode, width, height, rng)
            print(f"seed {seed}, score {score_image(arr):.3f}")
    except MemoryError:
        sys.exit("error: out of memory")

    img = to_image(arr, args.mode)
    try:
        img.save(args.save, format="PNG")
    except OSError as e:
        sys.exit(f"error: cannot write output: {e}")
    print(f"Saved {args.mode} {width}x{height} to {args.save}")


if __name__ == "__main__":
    main()