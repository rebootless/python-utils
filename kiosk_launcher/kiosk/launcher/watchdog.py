"""The kill list: programs that are terminated as soon as they start."""

import os
import signal
import time
from pathlib import Path


class Watchdog:
    # Terminates the user's own processes from the kill list: SIGTERM first, SIGKILL after 3 seconds
    def __init__(self, names, keep=()):
        self.names = {n.lower() for n in names} - {k.lower() for k in keep}
        self.pending = {}

    @staticmethod
    def name_of(pid):
        try:
            comm = Path(f"/proc/{pid}/comm").read_text().strip().lower()
            argv0 = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")[0].decode(errors="replace")
        except OSError:
            return set()
        return {comm, Path(argv0).name.lower()}

    def listed(self, names):
        # comm is cut at 15 characters, so longer names are compared by their first 15
        return any(n in self.names or any(len(k) > 15 and k[:15] == n for k in self.names) for n in names)

    def scan(self):
        me, now = os.getpid(), time.monotonic()
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit() or int(entry.name) == me:
                continue
            pid = int(entry.name)
            try:
                if entry.stat().st_uid != os.getuid():
                    continue
            except OSError:
                continue
            names = self.name_of(pid)
            if not self.listed(names):
                continue
            if pid not in self.pending:
                self.pending[pid] = now
                print(f"kill: terminated {sorted(names)[0]} (pid {pid})", flush=True)
                self.signal(pid, signal.SIGTERM)
            elif now - self.pending[pid] > 3:
                self.signal(pid, signal.SIGKILL)
        self.pending = {p: t for p, t in self.pending.items() if Path(f"/proc/{p}").exists()}

    @staticmethod
    def signal(pid, sig):
        try:
            os.kill(pid, sig)
        except OSError:
            pass
