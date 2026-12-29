#!/usr/bin/env python3

# Check which sites are still alive: regular and .onion links
# Scheme://host[:port]

# Requirements:
# pip install "requests[socks]"
# sudo apt install tor (only for .onion links)

# Tor service:
# sudo systemctl start tor    (turn on)
# sudo systemctl stop tor     (turn off)
# sudo systemctl enable tor   (autostart on)
# sudo systemctl disable tor  (autostart off)
# systemctl status tor        (check)

import argparse
import codecs
import html
import os
import re
import socket
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlsplit

try:
    import requests
    import urllib3
except ImportError:
    sys.exit('error: requests is required (pip install "requests[socks]")')

VERSION = "1.1.0"

HELP = """
Description: Check whether sites are still reachable (regular and .onion).

Usage:
  {name} [OPTIONS] URL [URL...]
  {name} [OPTIONS] --input FILE [FILE...]

Examples:
  python3 {name} https://example.com http://example.org
  python3 {name} --input links.txt
  python3 {name} --input links.txt bookmarks.html
  python3 {name} --input links.txt --db links.db
  python3 {name} --input links.db --db links.db
  python3 {name} --input links.txt --db links.db --overwrite
  python3 {name} --input onions.txt --tor 127.0.0.1:9150 --timeout 60

Options:
  -h, --help                 Show this help message
  -v, --version              Show version information
  --input FILE [FILE...]     Read links from .txt, .html or .db/.sqlite/.sqlite3
  --db FILE                  Save to SQLite: .db/.sqlite/.sqlite3 (adds to an existing one)
  --overwrite                Clear the --db links before saving
  --tor HOST:PORT            Tor SOCKS proxy for .onion     [default: 127.0.0.1:9050]
  --timeout N                Timeout in seconds             [default: 30]
  --retries N                Extra attempts for dead links  [default: 1]
  --workers N                Parallel checks                [default: 10]

Status:
  UP                         The server answered (any HTTP code)
  DOWN                       No answer
  SKIP                       .onion link, but Tor is not available
"""

# Group 1 is scheme://host[:port]; the rest of the link is consumed and dropped, so links nested inside paths and queries are not picked up
URL_REGEX = re.compile(r"""(https?://[^\s<>"'`/?#\\(),;|]+)[^\s<>"'`]*""", re.IGNORECASE)

HEADERS = {"User-Agent": "Mozilla/5.0"}
DEFAULT_PORTS = {"http": 80, "https": 443}

TITLE_REGEX = re.compile(rb"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
CHARSET_REGEX = re.compile(rb"""<meta[^>]+charset=["']?([\w.:-]+)""", re.IGNORECASE)
MAX_TITLE_BYTES = 256 * 1024  # stop reading a page after this much
MAX_TITLE_LENGTH = 200
MAX_REDIRECTS = 5
DB_SUFFIXES = (".db", ".sqlite", ".sqlite3")


def parse_int(minimum):
    def parse(s):
        try:
            n = int(s)
        except ValueError:
            raise argparse.ArgumentTypeError(f"invalid value {s!r}: expected integer")
        if n < minimum:
            raise argparse.ArgumentTypeError(f"invalid value {s!r}: must be >= {minimum}")
        return n
    return parse


def parse_proxy(s):
    host, _, port = s.rpartition(":")
    if not host or not port.isdigit() or not 0 < int(port) < 65536:
        raise argparse.ArgumentTypeError(f"invalid proxy {s!r}: expected HOST:PORT")
    return host, int(port)


def normalize(url):
    # Canonical scheme://host[:port] used for deduplication, None if invalid
    url = url.rstrip(".:!*_")
    if url.endswith("]") and "[" not in url:
        url = url[:-1]
    try:
        parts = urlsplit(url)
        host, port = parts.hostname, parts.port
    except ValueError:
        return None
    if not host:
        return None
    host = host.rstrip(".")
    if ":" in host:  # IPv6
        host = f"[{host}]"
    if port and port != DEFAULT_PORTS[parts.scheme]:
        host += f":{port}"
    return f"{parts.scheme}://{host}"


def extract_links(text):
    links = (normalize(m) for m in URL_REGEX.findall(text))
    return [link for link in links if link]


class BookmarkParser(HTMLParser):
    # Takes only <a href>: a bookmarks export also holds favicon addresses in ICON_URI
    def __init__(self):
        super().__init__()
        self.links = []

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        match = URL_REGEX.match((dict(attrs).get("href") or "").strip())
        link = match and normalize(match.group(1))
        if link:
            self.links.append(link)


def read_db_links(path):
    # Read-only: rechecking the database without --db must not change it
    db = sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)
    try:
        rows = db.execute("SELECT url FROM links ORDER BY id").fetchall()
    finally:
        db.close()
    return extract_links("\n".join(url for url, in rows))


def read_links(path):
    if path.suffix.lower() in DB_SUFFIXES:
        return read_db_links(path)
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    if path.suffix.lower() not in (".html", ".htm"):
        return extract_links(text)
    parser = BookmarkParser()
    parser.feed(text)
    parser.close()
    return parser.links


def is_onion(url):
    return urlsplit(url).hostname.endswith(".onion")


def tor_available(proxy):
    try:
        import socks  # noqa: F401  (PySocks, used by requests)
    except ImportError:
        print('Warning: PySocks is missing (pip install "requests[socks]")', file=sys.stderr)
        return False
    try:
        with socket.create_connection(proxy, timeout=5):
            return True
    except OSError:
        print(f"Warning: no Tor SOCKS proxy at {proxy[0]}:{proxy[1]}", file=sys.stderr)
        return False


def fetch(url, proxy, via_tor, timeout):
    proxies = None
    if via_tor or is_onion(url):
        address = f"socks5h://{proxy[0]}:{proxy[1]}"  # socks5h: Tor resolves the name
        proxies = {"http": address, "https": address}
    # A bad certificate still means the site exists, so it is not verified
    return requests.get(url, headers=HEADERS, proxies=proxies, timeout=timeout,
                        stream=True, allow_redirects=False, verify=False)


def read_title(response):
    # Only a successful HTML page: "404 Not Found" is not the name of a site
    if not response.ok or "html" not in response.headers.get("Content-Type", "").lower():
        return None

    data = b""
    for chunk in response.iter_content(8192):
        data += chunk
        if TITLE_REGEX.search(data) or len(data) >= MAX_TITLE_BYTES:
            break
    match = TITLE_REGEX.search(data)
    if not match:
        return None

    # Charset: HTTP header, then <meta>, then UTF-8
    encoding = "utf-8"
    meta = CHARSET_REGEX.search(data)
    if "charset=" in response.headers["Content-Type"].lower():
        encoding = response.encoding
    elif meta:
        encoding = meta.group(1).decode("ascii")
    try:
        codecs.lookup(encoding)
    except LookupError:
        encoding = "utf-8"

    title = html.unescape(match.group(1).decode(encoding, errors="replace"))
    title = " ".join(title.split())  # collapse newlines and runs of spaces
    return title[:MAX_TITLE_LENGTH] or None


def follow(url, response, proxy, timeout):
    # Follow redirects for the final address and the title: a broken target does not change the status.
    # A chain that starts at an .onion site stays inside Tor.
    via_tor = is_onion(url)
    redirect = None
    try:
        for _ in range(MAX_REDIRECTS):
            location = response.headers.get("Location")
            if not response.is_redirect or not location:
                return read_title(response), redirect
            url = redirect = urljoin(url, location)
            response.close()
            response = fetch(url, proxy, via_tor, timeout)
        return None, redirect
    except Exception:
        return None, redirect
    finally:
        response.close()


def probe(url, proxy, timeout, retries):
    # Returns (status, http_code, detail, title, redirect)
    detail = ""
    for _ in range(retries + 1):
        try:
            response = fetch(url, proxy, False, timeout)
        except requests.Timeout:
            detail = "timeout"
        except requests.ConnectionError:
            detail = "connection failed"
        except Exception as e:  # malformed host names raise all sorts of errors
            detail = type(e).__name__
        else:
            title, redirect = follow(url, response, proxy, timeout)
            detail = f"-> {redirect}" if redirect else ""
            return "UP", response.status_code, detail, title, redirect
    return "DOWN", None, detail, None, None


def open_db(path, overwrite=False):
    db = sqlite3.connect(path)
    if overwrite:
        db.execute("DROP TABLE IF EXISTS links")
    db.execute("""
        CREATE TABLE IF NOT EXISTS links (
            id           INTEGER PRIMARY KEY,
            url          TEXT NOT NULL UNIQUE,
            title        TEXT,
            code         INTEGER,
            redirect     TEXT,
            last_checked TEXT NOT NULL,
            last_up      TEXT,
            up           BOOLEAN NOT NULL
        )
    """)
    # Databases created before these columns existed
    columns = {row[1] for row in db.execute("PRAGMA table_info(links)")}
    for name, kind in (("code", "INTEGER"), ("redirect", "TEXT")):
        if name not in columns:
            db.execute(f"ALTER TABLE links ADD COLUMN {name} {kind}")
    db.commit()
    return db


def save_result(db, url, status, code, title, redirect):
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    up = status == "UP"
    # title, redirect and last_up survive later failed checks; code is always the latest
    db.execute("""
        INSERT INTO links (url, title, code, redirect, last_checked, last_up, up)
        VALUES (?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(url) DO UPDATE SET
            title = COALESCE(excluded.title, links.title),
            code = excluded.code,
            redirect = CASE WHEN excluded.up THEN excluded.redirect ELSE links.redirect END,
            last_checked = excluded.last_checked,
            last_up = COALESCE(excluded.last_up, links.last_up),
            up = excluded.up
    """, (url, title, code, redirect, now, now if up else None, up))
    db.commit()


def report(url, status, code, detail, title=None):
    # The title and redirect come from a remote server: keep control characters out of the terminal
    detail, name = ("".join(c for c in s or "" if c.isprintable()) for s in (detail, title))
    name = f'"{name}"' if name else ""
    print(" ".join(filter(None, [f"{status:<4} {code or '-':<3}", url, detail, name])), flush=True)


def main():
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("urls", nargs="*")
    parser.add_argument("-h", "--help", action="store_true")
    parser.add_argument("-v", "--version", action="store_true")
    parser.add_argument("--input", type=Path, nargs="+", action="extend", default=[])
    parser.add_argument("--db", type=Path)
    parser.add_argument("--overwrite", action="store_true")
    parser.add_argument("--tor", type=parse_proxy, default=("127.0.0.1", 9050))
    parser.add_argument("--timeout", type=parse_int(1), default=30)
    parser.add_argument("--retries", type=parse_int(0), default=1)
    parser.add_argument("--workers", type=parse_int(1), default=10)
    args = parser.parse_args()

    if len(sys.argv) == 1 or args.help:
        print(HELP.format(name=os.path.basename(sys.argv[0])))
        sys.exit(0)
    if args.version:
        print(VERSION)
        sys.exit(0)

    if not args.urls and not args.input:
        print("Error: no input provided (URL or --input required)")
        sys.exit(1)

    if args.overwrite and not args.db:
        print("Error: --overwrite requires --db")
        sys.exit(1)

    links = []
    for url in args.urls:
        found = extract_links(url)
        if not found:
            print(f"Warning: not an http(s) link: {url}", file=sys.stderr)
        links += found

    if args.db and args.db.suffix.lower() not in DB_SUFFIXES:
        print(f"Error: --db must be a .db, .sqlite or .sqlite3 file (got {args.db.suffix or '(none)'})")
        sys.exit(1)

    for path in args.input:
        if not path.is_file():
            print(f"Error: input file not found: {path}")
            sys.exit(1)
        try:
            links += read_links(path)
        except (OSError, sqlite3.Error) as e:
            sys.exit(f"error: cannot read input {path}: {e}")

    total = len(links)
    links = list(dict.fromkeys(links))
    if not links:
        print("Error: no links found")
        sys.exit(1)

    db = None
    if args.db:
        try:
            db = open_db(args.db, args.overwrite)
        except sqlite3.Error as e:
            sys.exit(f"error: cannot open database: {e}")

    print(f"Links: {len(links)} (duplicates removed: {total - len(links)})", file=sys.stderr)
    urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    counts = {"UP": 0, "DOWN": 0, "SKIP": 0}

    # Without Tor an onion link is unknown, not dead: it is never written to the database
    if any(is_onion(u) for u in links) and not tor_available(args.tor):
        for url in filter(is_onion, links):
            report(url, "SKIP", None, "")
            counts["SKIP"] += 1
        links = [u for u in links if not is_onion(u)]

    pool = ThreadPoolExecutor(max_workers=args.workers)
    try:
        futures = {pool.submit(probe, u, args.tor, args.timeout, args.retries): u
                   for u in links}
        for future in as_completed(futures):
            url = futures[future]
            status, code, detail, title, redirect = future.result()
            counts[status] += 1
            report(url, status, code, detail, title)
            if db:
                save_result(db, url, status, code, title, redirect)
    except KeyboardInterrupt:
        sys.exit("error: interrupted")
    except sqlite3.Error as e:
        sys.exit(f"error: cannot write database: {e}")
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
        if db:
            db.close()

    print(f"UP: {counts['UP']}  DOWN: {counts['DOWN']}  SKIP: {counts['SKIP']}", file=sys.stderr)


if __name__ == "__main__":
    main()