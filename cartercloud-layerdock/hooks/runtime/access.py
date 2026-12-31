"""One-use phone pairing and dashboard credentials. Single-process server."""

import base64, hashlib, io, ipaddress, os, re, secrets, threading, time
from collections import deque
from urllib.parse import urlsplit, urlencode
import qrcode
from fastapi import HTTPException
from engine import need


def origin(raw):
    try:
        p = urlsplit(raw)
        host = p.hostname or ""
        port = p.port
        suffix = f":{port}" if port else ""
        need(
            host
            and re.fullmatch(r"[a-z0-9.-]+", host)
            and raw.rstrip("/") == f"{p.scheme}://{host}{suffix}"
            and len(raw) < 220,
            "Enter a server origin without paths or credentials",
        )
        if p.scheme == "https":
            return raw.rstrip("/")
        if p.scheme == "http" and ipaddress.ip_address(host) in ipaddress.ip_network(
            "100.64.0.0/10"
        ):
            return raw.rstrip("/")
    except ValueError:
        pass
    raise HTTPException(
        422, "Use HTTPS or a Tailscale HTTP address such as http://100.80.10.20:8400"
    )


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def derive(password, salt):
    return hashlib.scrypt(
        password.encode(),
        salt=bytes.fromhex(salt),
        n=2**15,
        r=8,
        p=1,
        maxmem=64 * 1024**2,
    ).hex()


class Access:
    def __init__(self, key, get, put):
        self.lock = threading.RLock()
        self.key = key
        self.get = get
        self.put = put
        self.ticket = None
        self.sessions = {}
        self.attempts = deque(maxlen=12)

    def account(self):
        return self.get("access", "account", {})

    def verify(self, password):
        t = time.monotonic()
        if len(self.attempts) == 12 and t - self.attempts[0] < 60:
            raise HTTPException(429, "Wait a minute before trying again")
        account = self.account()
        if "salt" in account:
            valid = secrets.compare_digest(
                derive(password, account["salt"]), account["hash"]
            )
        else:
            default = os.environ.get("LAYERDOCK_PASSWORD", self.key.decode())
            valid = default and secrets.compare_digest(
                default.encode(), password.encode()
            )
        if not valid:
            self.attempts.append(t)
            raise HTTPException(403, "Check the current Layerdock password")
        self.attempts.clear()

    def login(self, password):
        with self.lock:
            self.verify(password)
            token = secrets.token_urlsafe(24)
            if len(self.sessions) >= 32:
                self.sessions.pop(next(iter(self.sessions)))
            self.sessions[digest(token)] = time.monotonic() + 12 * 3600
            return {"key": token}

    def accepts(self, token, web=False):
        with self.lock:
            if not re.fullmatch(r"[A-Za-z0-9_-]{32}", token):
                return False
            if self.sessions.get(digest(token), 0) > time.monotonic():
                return True
            account = self.account()
            legacy = not account.get("hash") and secrets.compare_digest(
                token.encode(), self.key
            )
            return legacy or (not web and digest(token) in account.get("phones", []))

    def change(self, current, password):
        with self.lock:
            self.verify(current)
            need(
                12 <= len(password) <= 128
                and password.strip() == password
                and current != password,
                "Choose a different password of 12–128 characters without surrounding spaces",
            )
            salt = secrets.token_hex(16)
            self.put("access", "account", dict(salt=salt, hash=derive(password, salt)))
            self.sessions.clear()
            self.ticket = None
            return {}

    def issue(self, url, token):
        with self.lock:
            need(self.accepts(token, True), "Sign in again")
            code = secrets.token_urlsafe(24)
            url = origin(url)
            value = "layerdock://pair?" + urlencode(dict(origin=url, code=code))
            img = io.BytesIO()
            qrcode.make(value, box_size=6, border=4).save(img, format="PNG")
            self.ticket = (digest(code), time.monotonic() + 120)
            return {
                "image": "data:image/png;base64,"
                + base64.b64encode(img.getvalue()).decode()
            }

    def claim(self, code):
        with self.lock:
            if (
                not self.ticket
                or self.ticket[1] < time.monotonic()
                or not secrets.compare_digest(self.ticket[0], digest(code))
            ):
                raise HTTPException(403, "Expired or invalid QR. Create a new one.")
            self.ticket = None
            token = secrets.token_urlsafe(24)
            account = self.account()
            account["phones"] = (account.get("phones", []) + [digest(token)])[-8:]
            self.put("access", "account", account)
            return {"key": token}
