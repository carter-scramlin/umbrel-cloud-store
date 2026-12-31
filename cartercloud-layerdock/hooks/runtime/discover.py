"""Search locally. Download only verified source blobs from pinned upstream commits."""

import gzip, hashlib, json, re, threading, time
from pathlib import Path
from urllib.parse import quote
import httpx
from engine import need

records = {}
lock = threading.Lock()
featured = [
    "basic_cup_2x1x2",
    "Apollo 11 - Landing Site",
    "knight",
    "Asteroid 101955 Bennu",
    "socket_holder_metric",
    "Hubble 25th medallion",
    "glue_stick_cup",
    "Galileo probe",
]
for collection, repo, license, rev, path, sha, size in json.loads(
    gzip.decompress(Path(__file__).with_name("directory.gz").read_bytes())
):
    if sha in records:
        continue
    name = Path(path).stem
    url = f"{repo}/blob/{rev}/{quote(path)}"
    records[sha] = dict(
        id=sha,
        name=name.replace("_", " ")[:95],
        collection=collection,
        license=license,
        source="https://github.com/" + url,
        bytes=size,
        path=path,
        rank=featured.index(name) if name in featured else 100,
    )
directory = sorted(records.values(), key=lambda x: x["rank"])


def search(q="", start=0):
    words = re.findall(r"\w+", q.lower().replace("_", " "))[:8]
    hits = [
        r
        for r in directory
        if all(word in (r["collection"] + " " + r["path"]).lower() for word in words)
    ]
    return {"total": len(hits), "items": hits[start : start + 12]}


def entry(id):
    need(id in records, "Unknown directory entry")
    return records[id]


def download(id):
    record = entry(id)
    url = (
        record["source"]
        .replace("https://github.com/", "https://raw.githubusercontent.com/")
        .replace("/blob/", "/", 1)
    )
    data = bytearray()
    with lock, httpx.stream("GET", url, timeout=15, follow_redirects=False) as response:
        need(response.status_code == 200, "Model unavailable at its pinned source")
        deadline = time.monotonic() + 45
        for chunk in response.iter_bytes(65536):
            data.extend(chunk)
            need(
                len(data) <= record["bytes"] and time.monotonic() < deadline,
                "Download limit exceeded",
            )
    checksum = hashlib.sha1(f"blob {len(data)}\0".encode(), usedforsecurity=False)
    checksum.update(data)
    need(
        len(data) == record["bytes"] and checksum.hexdigest() == id,
        "Source integrity check failed",
    )
    return data
