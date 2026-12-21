"""Admin panel password: a salted PBKDF2 hash in a file that only the kiosk user can read."""

import hashlib
import hmac
import os
import secrets

from kiosk.paths import PASSWORD_FILE

ROUNDS = 600_000


def hash_password(password, salt=None, rounds=ROUNDS):
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), rounds).hex()
    return f"pbkdf2_sha256${rounds}${salt}${digest}"


def is_set():
    return PASSWORD_FILE.exists()


def verify(password):
    # True when no password is set or the password matches
    try:
        stored = PASSWORD_FILE.read_text().strip()
        _, rounds, salt, _ = stored.split("$")
        return hmac.compare_digest(hash_password(password, salt, int(rounds)), stored)
    except FileNotFoundError:
        return True
    except (OSError, ValueError):
        return False


def save(password):
    PASSWORD_FILE.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(PASSWORD_FILE, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(hash_password(password) + "\n")


def remove():
    PASSWORD_FILE.unlink(missing_ok=True)
