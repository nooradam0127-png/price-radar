"""Polite HTTP layer: robots.txt, per-host rate limit, on-disk cache, request log."""
import gzip
import hashlib
import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from urllib.robotparser import RobotFileParser

from . import config


class FetchResult:
    __slots__ = ("url", "status", "text", "body", "from_cache", "nbytes", "error")

    def __init__(self, url, status=None, text="", body=b"", from_cache=False, error=None):
        self.url = url
        self.status = status
        self.text = text
        self.body = body
        self.from_cache = from_cache
        self.nbytes = len(body or b"")
        self.error = error

    def __repr__(self):
        return "<FetchResult %s status=%s bytes=%s cache=%s err=%s>" % (
            self.url, self.status, self.nbytes, self.from_cache, self.error)


class PoliteFetcher:
    def __init__(self, cache_dir=None, min_interval=None, cache_ttl=None, log=None):
        self.cache_dir = cache_dir or config.CACHE_DIR
        os.makedirs(self.cache_dir, exist_ok=True)
        self.min_interval = config.MIN_INTERVAL if min_interval is None else min_interval
        self.cache_ttl = config.CACHE_TTL if cache_ttl is None else cache_ttl
        self.log = log or (lambda **kw: None)
        self._last_hit = {}
        self._robots = {}
        self.requests = 0

    # ---------- robots ----------
    def _robots_path(self, host):
        return os.path.join(self.cache_dir, "robots_%s.txt" % host.replace(":", "_"))

    def robots(self, url):
        parsed = urllib.parse.urlsplit(url)
        host = parsed.netloc
        if host in self._robots:
            return self._robots[host]
        rp = RobotFileParser()
        path = self._robots_path(host)
        fresh = os.path.exists(path) and (time.time() - os.path.getmtime(path) < config.ROBOTS_TTL)
        if fresh:
            with open(path, encoding="utf-8", errors="replace") as fh:
                rp.parse(fh.read().splitlines())
        else:
            robots_url = "%s://%s/robots.txt" % (parsed.scheme, host)
            res = self._raw_get(robots_url, cache=False)
            if res.status and res.status < 400:
                with open(path, "w", encoding="utf-8") as fh:
                    fh.write(res.text)
                rp.parse(res.text.splitlines())
            else:
                rp.parse([])          # unreachable robots.txt: treat as allow
        self._robots[host] = rp
        return rp

    def can_fetch(self, url):
        try:
            return self.robots(url).can_fetch(config.USER_AGENT, url)
        except Exception:
            return True

    # ---------- rate limit ----------
    def _wait(self, url):
        host = urllib.parse.urlsplit(url).netloc
        last = self._last_hit.get(host)
        if last is not None:
            gap = self.min_interval - (time.time() - last)
            if gap > 0:
                time.sleep(gap)
        self._last_hit[host] = time.time()

    # ---------- cache ----------
    def _cache_path(self, url, suffix=""):
        key = hashlib.sha1(url.encode("utf-8")).hexdigest()
        return os.path.join(self.cache_dir, key + suffix)

    # ---------- fetching ----------
    def _raw_get(self, url, cache=True, ttl=None, store=None, headers=None):
        """Single GET with rate limit + cache. No robots check (caller decides)."""
        path = self._cache_path(url)
        ttl = self.cache_ttl if ttl is None else ttl
        if cache and os.path.exists(path) and (time.time() - os.path.getmtime(path) < ttl):
            with open(path, "rb") as fh:
                body = fh.read()
            return FetchResult(url, status=200, text=body.decode("utf-8", "replace"),
                               body=body, from_cache=True)

        self._wait(url)
        send = {
            "User-Agent": config.USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8",
            "Accept-Language": "ar,en;q=0.8",
            "Accept-Encoding": "gzip",
        }
        if headers:
            send.update(headers)
        req = urllib.request.Request(url, headers=send)
        self.requests += 1
        try:
            with urllib.request.urlopen(req, timeout=config.TIMEOUT) as resp:
                raw = resp.read(config.MAX_BYTES)
                status = resp.status
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
        except urllib.error.HTTPError as exc:
            body = b""
            try:
                body = exc.read(config.MAX_BYTES)
            except Exception:
                pass
            self.log(store=store, url=url, status=exc.code, nbytes=len(body),
                     robots_ok=1, note="http_error")
            return FetchResult(url, status=exc.code, body=body,
                               text=body.decode("utf-8", "replace"), error="HTTP %s" % exc.code)
        except Exception as exc:
            self.log(store=store, url=url, status=None, nbytes=0, robots_ok=1,
                     note="error: %s" % type(exc).__name__)
            return FetchResult(url, error="%s: %s" % (type(exc).__name__, exc))

        if cache and status == 200 and len(raw) > 512:
            with open(path, "wb") as fh:
                fh.write(raw)
        self.log(store=store, url=url, status=status, nbytes=len(raw), robots_ok=1, note="ok")
        return FetchResult(url, status=status, text=raw.decode("utf-8", "replace"), body=raw)

    def get(self, url, cache=True, ttl=None, store=None, headers=None):
        if not self.can_fetch(url):
            self.log(store=store, url=url, status=None, nbytes=0, robots_ok=0, note="robots_disallow")
            return FetchResult(url, error="blocked_by_robots")
        return self._raw_get(url, cache=cache, ttl=ttl, store=store, headers=headers)

    def post_json(self, url, payload, cache=True, ttl=None, store=None, headers=None):
        if not self.can_fetch(url):
            self.log(store=store, url=url, status=None, nbytes=0, robots_ok=0, note="robots_disallow")
            return FetchResult(url, error="blocked_by_robots")
        body = json.dumps(payload).encode("utf-8")
        path = self._cache_path(url + "|" + hashlib.sha1(body).hexdigest())
        ttl = self.cache_ttl if ttl is None else ttl
        if cache and os.path.exists(path) and (time.time() - os.path.getmtime(path) < ttl):
            with open(path, "rb") as fh:
                raw = fh.read()
            return FetchResult(url, status=200, text=raw.decode("utf-8", "replace"),
                               body=raw, from_cache=True)
        self._wait(url)
        send = {
            "User-Agent": config.USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Accept-Encoding": "gzip",
        }
        if headers:
            send.update(headers)
        req = urllib.request.Request(url, data=body, headers=send, method="POST")
        self.requests += 1
        try:
            with urllib.request.urlopen(req, timeout=config.TIMEOUT) as resp:
                raw = resp.read(config.MAX_BYTES)
                status = resp.status
                if resp.headers.get("Content-Encoding") == "gzip":
                    raw = gzip.decompress(raw)
        except urllib.error.HTTPError as exc:
            raw = b""
            try:
                raw = exc.read(config.MAX_BYTES)
            except Exception:
                pass
            self.log(store=store, url=url, status=exc.code, nbytes=len(raw), robots_ok=1,
                     note="http_error")
            return FetchResult(url, status=exc.code, body=raw,
                               text=raw.decode("utf-8", "replace"), error="HTTP %s" % exc.code)
        except Exception as exc:
            self.log(store=store, url=url, status=None, nbytes=0, robots_ok=1,
                     note="error: %s" % type(exc).__name__)
            return FetchResult(url, error="%s: %s" % (type(exc).__name__, exc))
        if cache and status == 200 and len(raw) > 64:
            with open(path, "wb") as fh:
                fh.write(raw)
        self.log(store=store, url=url, status=status, nbytes=len(raw), robots_ok=1, note="ok")
        return FetchResult(url, status=status, text=raw.decode("utf-8", "replace"), body=raw)
