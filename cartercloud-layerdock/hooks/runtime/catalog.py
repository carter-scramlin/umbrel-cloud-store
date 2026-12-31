"""Read only public HTML links. No provider APIs, cookies or challenge workarounds."""

from html.parser import HTMLParser
from urllib.parse import urlsplit, urljoin, unquote
from urllib.robotparser import RobotFileParser
import time, threading, socket, ipaddress
import httpx
from engine import need, LIMIT, Invalid

SITES = ("www.printables.com", "printables.com", "makerworld.com", "www.makerworld.com")
CDN = (
    "files.printables.com",
    "media.printables.com",
    "makerworld.bblmw.com",
    "makerworld.bblmw.cn",
    "makerworld-public.bblmw.com",
)
cache = {}
lock = threading.Lock()


def check(url, root=False):
    p = urlsplit(url)
    need(
        p.scheme == "https"
        and p.netloc in (SITES if root else SITES + CDN)
        and "\\" not in url
        and len(url) < 1600,
        "Use a public HTTPS Printables or MakerWorld URL",
    )
    return p


def allow(url):
    p = check(url)
    try:
        hosts = socket.getaddrinfo(p.netloc, 443, type=socket.SOCK_STREAM)
        need(
            hosts and all(ipaddress.ip_address(x[4][0]).is_global for x in hosts),
            "Private destination blocked",
        )
    except OSError:
        raise Invalid("Provider unavailable. Use local import.")
    return p


class Page(HTMLParser):
    def __init__(self, url):
        super().__init__()
        self.url = url
        self.links = {}

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        href = urljoin(self.url, dict(attrs).get("href") or "")
        try:
            p = check(href)
        except (Invalid, ValueError):
            return
        name = unquote(p.path.split("/")[-1])
        if name.lower().endswith((".obj", ".3mf", ".stl")) and len(self.links) < 60:
            self.links[href] = name


def download(url, cap, robots=False):
    p = allow(url)
    if not robots:
        rules = remember("rules:" + p.netloc, lambda: policies(p.netloc), 3600)
        need(
            rules.can_fetch("Layerdock", url),
            "Provider disallows automatic import. Use local upload.",
        )
    with httpx.stream(
        "GET",
        url,
        headers={"User-Agent": "Layerdock/0.3 (+local model importer)"},
        timeout=9,
        trust_env=False,
    ) as r:
        if robots and r.status_code == 404:
            return b""
        need(
            r.status_code == 200,
            "Provider restricted this request. Open the source and import a local file.",
        )
        out = bytearray()
        start = time.monotonic()
        for chunk in r.iter_bytes(65536):
            out.extend(chunk)
            need(
                len(out) <= cap and time.monotonic() - start < 30,
                "Download too large or slow",
            )
        return bytes(out)


def policies(host):
    r = RobotFileParser()
    r.parse(
        download("https://" + host + "/robots.txt", 512000, True)
        .decode(errors="replace")
        .splitlines()
    )
    return r


def remember(k, fetch, ttl):
    t, val = cache.get(k, (0, None))
    if t > time.monotonic():
        return val
    if len(cache) > 200:
        cache.clear()
    val = fetch()
    cache[k] = (time.monotonic() + ttl, val)
    return val


def links(url):
    check(url, True)

    def parse():
        doc = Page(url)
        doc.feed(download(url, 3000000).decode(errors="replace"))
        return doc.links

    with lock:
        return remember(url, parse, 1800)


def read(url):
    with lock:
        return download(url, LIMIT)
