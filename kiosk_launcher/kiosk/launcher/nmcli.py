"""Wi-Fi through NetworkManager's nmcli. Only Wi-Fi: no other kind of connection is touched."""

import shutil
import subprocess


def available():
    return shutil.which("nmcli") is not None


def run(*args, timeout=8):
    # Run nmcli, return its output ("" on any failure)
    try:
        r = subprocess.run(["nmcli", *args], capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout if r.returncode == 0 else ""


def split(line):
    # One line of `nmcli -t` output: fields separated by ":", with a backslash escaping a colon or a backslash
    fields, cur, i = [], "", 0
    while i < len(line):
        c = line[i]
        if c == "\\" and i + 1 < len(line):
            cur += line[i + 1]
            i += 1
        elif c == ":":
            fields.append(cur)
            cur = ""
        else:
            cur += c
        i += 1
    return fields + [cur]


def has_adapter():
    return any(split(l)[0] == "wifi" for l in run("-t", "-f", "TYPE,STATE", "device").splitlines())


def enabled():
    return run("radio", "wifi").strip() == "enabled"


def set_enabled(on):
    run("radio", "wifi", "on" if on else "off")


def rescan():
    # Ask for a fresh scan without waiting for it
    try:
        subprocess.Popen(["nmcli", "device", "wifi", "rescan"], stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL)
    except OSError:
        pass


def saved():
    # SSIDs that already have a connection profile (no password needed to join them)
    names = set()
    for line in run("-t", "-f", "NAME,TYPE", "connection", "show").splitlines():
        f = split(line)
        if len(f) >= 2 and f[1] == "802-11-wireless":
            names.add(f[0])
    return names


def networks():
    # Visible networks, strongest first, one entry per SSID: dicts ssid, signal, secure, active
    best = {}
    for line in run("-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan", "no").splitlines():
        f = split(line)
        if len(f) < 4 or not f[1]:
            continue
        net = {"ssid": f[1], "signal": int(f[2] or 0), "secure": f[3] not in ("", "--"), "active": f[0] == "*"}
        old = best.get(net["ssid"])
        if old is None or net["active"] or (not old["active"] and net["signal"] > old["signal"]):
            best[net["ssid"]] = net
    return sorted(best.values(), key=lambda n: (not n["active"], -n["signal"]))


def level(signal):
    # 0-100 % to 1-3 arcs
    return 1 if signal < 34 else 2 if signal < 67 else 3
