"""Audio through pactl (PulseAudio and PipeWire's pulse server). No Qt here."""

import json
import subprocess

# Streams that follow the device when it is switched
STREAMS = {"sink": ("sink-inputs", "move-sink-input"),
           "source": ("source-outputs", "move-source-output")}


def run(*args):
    # Run pactl, return its output ("" on any failure)
    try:
        r = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return r.stdout if r.returncode == 0 else ""


def devices(kind):
    # Real devices of one kind ("sink" or "source"), monitors excluded
    try:
        found = json.loads(run("--format=json", "list", kind + "s") or "[]")
    except ValueError:
        return []
    return [d for d in found if not d["name"].endswith(".monitor")]


def percent(dev):
    # Volume of the first channel, in percent
    for channel in (dev.get("volume") or {}).values():
        return int(channel["value_percent"].rstrip("%"))
    return 0


def default(kind):
    return run(f"get-default-{kind}").strip()


def set_default(kind, name):
    # Make it the default device and move the running streams to it
    run(f"set-default-{kind}", name)
    listing, move = STREAMS[kind]
    for line in run("list", "short", listing).splitlines():
        run(move, line.split()[0], name)


def set_volume(kind, name, value):
    run(f"set-{kind}-volume", name, f"{value}%")
