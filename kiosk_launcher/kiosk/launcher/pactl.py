"""Audio through pactl (PulseAudio and PipeWire's pulse server). No Qt here."""

import json
import os
import subprocess

# Streams that follow the device when it is switched
STREAMS = {"sink": ("sink-inputs", "move-sink-input"),
           "source": ("source-outputs", "move-source-output")}


def environment():
    # Talk to the session's own sound server. Without a server address pactl can start a private
    # PulseAudio that only knows a dummy device.
    env = dict(os.environ)
    runtime = env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    sock = os.path.join(runtime, "pulse", "native")
    if "PULSE_SERVER" not in env and os.path.exists(sock):
        env["PULSE_SERVER"] = "unix:" + sock
    return env


def run(*args):
    # Run pactl, return its output ("" on any failure)
    try:
        r = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=5, env=environment())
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


def choices(kind):
    # What the picker offers: one entry per usable port (headphones, speakers, HDMI, microphone...),
    # or one per device when it has no ports. Unplugged ports are left out.
    # Each entry is a dict: device, port, label, active
    default_name = default(kind)
    out = []
    for d in devices(kind):
        desc = d.get("description") or d["name"]
        ports = [p for p in d.get("ports") or [] if p.get("availability") != "not available"]
        if not ports:
            out.append({"device": d["name"], "port": None, "label": desc, "dev": d,
                        "active": d["name"] == default_name})
            continue
        for p in ports:
            label = desc if len(ports) == 1 else f"{p.get('description') or p['name']} \u2013 {desc}"
            out.append({"device": d["name"], "port": p["name"], "label": label, "dev": d,
                        "active": d["name"] == default_name and p["name"] == d.get("active_port")})
    return out


def percent(dev):
    # Volume of the first channel, in percent
    for channel in (dev.get("volume") or {}).values():
        return int(channel["value_percent"].rstrip("%"))
    return 0


def default(kind):
    return run(f"get-default-{kind}").strip()


def set_default(kind, name, port=None):
    # Make it the default device (on the given port) and move the running streams to it
    run(f"set-default-{kind}", name)
    if port:
        run(f"set-{kind}-port", name, port)
    listing, move = STREAMS[kind]
    for line in run("list", "short", listing).splitlines():
        run(move, line.split()[0], name)


def set_volume(kind, name, value):
    run(f"set-{kind}-volume", name, f"{value}%")
