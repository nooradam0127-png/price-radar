"""Per-store adapters: discovery + product fetch."""
import os
import re

from . import config, identity, offers, parse

GRAPHQL_PRODUCTS = """
query Products($q: String!, $n: Int!) {
  products(search: $q, pageSize: $n) {
    items {
      name
      sku
      url_key
      stock_status
      price_range {
        minimum_price {
          final_price { value currency }
          regular_price { value }
        }
      }
    }
  }
}
"""

STOCK_MAP = {
    "IN_STOCK": "in_stock",
    "OUT_OF_STOCK": "out_of_stock",
    "LOW_STOCK": "limited",
}


class StoreAdapter:
    slug = None

    def __init__(self, fetcher):
        self.fetcher = fetcher

    def discover(self, keyword=None, limit=20):
        raise NotImplementedError

    def fetch_record(self, url):
        raise NotImplementedError


class BtechStore(StoreAdapter):
    """B.TECH: product URLs come from the sitemap; PDPs carry JSON-LD."""
    slug = "btech"

    def discover(self, keyword=None, limit=20):
        url = config.STORES["btech"]["sitemap"]
        res = self.fetcher.get(url, ttl=config.SITEMAP_TTL, store=self.slug)
        if res.error or not res.text:
            raise RuntimeError("sitemap fetch failed: %s" % (res.error or "empty"))
        locs = re.findall(r"<loc>([^<]+)</loc>", res.text)
        products = [u for u in locs if "/ar/p/" in u]
        if keyword:
            tokens = [t for t in re.split(r"[\s\-_]+", keyword.lower()) if len(t) > 2]
            def score(u):
                s = u.lower()
                return sum(1 for t in tokens if t in s)
            scored = sorted(((score(u), u) for u in products), key=lambda x: -x[0])
            products = [u for s, u in scored if s > 0]
        return products[:limit]

    def fetch_record(self, url):
        res = self.fetcher.get(url, store=self.slug)
        if res.error or not res.text:
            return None
        rec = parse.parse_product_page(res.text, url, self.slug)
        if rec is None and parse.looks_not_found(res.text):
            raise RuntimeError("page not found: the sitemap entry is stale")
        return rec


class RayaStore(StoreAdapter):
    """Raya Shop: listing pages are client-rendered, so discovery is a seed list."""
    slug = "rayashop"

    def discover(self, keyword=None, limit=20):
        path = os.path.join(config.SEED_DIR, "rayashop.txt")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            urls = [ln.strip() for ln in fh if ln.strip() and not ln.startswith("#")]
        if keyword:
            tokens = [t for t in re.split(r"[\s\-_]+", keyword.lower()) if len(t) > 2]
            urls = [u for u in urls if any(t in u.lower() for t in tokens)]
        return urls[:limit]

    def fetch_record(self, url):
        res = self.fetcher.get(url, store=self.slug)
        if res.error or not res.text:
            return None
        return parse.parse_product_page(res.text, url, self.slug)


class ElarabyStore(StoreAdapter):
    """Elaraby Group: Magento GraphQL is the readable path; PDP HTML is blocked."""
    slug = "elaraby"

    def _gql(self, query, limit):
        payload = {"query": GRAPHQL_PRODUCTS, "variables": {"q": query, "n": limit}}
        res = self.fetcher.post_json(config.STORES["elaraby"]["graphql"], payload, store=self.slug)
        if res.error:
            raise RuntimeError("graphql failed: %s" % res.error)
        import json
        data = json.loads(res.text)
        if "errors" in data:
            raise RuntimeError("graphql errors: %s" % str(data["errors"])[:300])
        return data["data"]["products"]["items"]

    def discover(self, keyword=None, limit=20):
        if not keyword:
            return []
        items = self._gql(keyword, limit)
        return [self._url(item["url_key"]) for item in items]

    def _url(self, url_key):
        return "%s/ar/%s" % (config.STORES["elaraby"]["base"], url_key)

    def record_from_item(self, item):
        price_range = (item.get("price_range") or {}).get("minimum_price") or {}
        final = (price_range.get("final_price") or {}).get("value")
        regular = (price_range.get("regular_price") or {}).get("value")
        url = self._url(item["url_key"])
        rec = {
            "store": self.slug,
            "url": url,
            "name": item.get("name"),
            "brand": None,
            "sku": item.get("sku"),
            "price": float(final) if final is not None else None,
            "list_price": float(regular) if regular is not None and final is not None and regular > final else None,
            "currency": (price_range.get("final_price") or {}).get("currency", "EGP"),
            "availability": STOCK_MAP.get(item.get("stock_status"), (item.get("stock_status") or "").lower() or None),
            "providers": [],
            "plans": [],
            "installment_notes": ["PDP HTML not readable by this client (404/challenge); "
                                  "installment blocks require a browser session"],
            "installment_status": "not_readable",
            "offer": offers.from_elaraby(item),
        }
        rec.update(identity.identity(rec))
        return rec

    @staticmethod
    def _search_terms(url_key):
        """Elaraby's GraphQL search matches model tokens, not url_key filters."""
        parts = url_key.split("-")
        tail = []
        for tok in reversed(parts):
            if re.search(r"\d", tok) or (len(tok) <= 3 and tok.isalpha()):
                tail.append(tok)
                if len(tail) >= 4:
                    break
            else:
                break
        terms = []
        if tail:
            terms.append("-".join(reversed(tail)).upper())
        terms.append(" ".join(parts[:6]))
        return terms

    def fetch_record(self, url):
        url_key = url.rstrip("/").split("/")[-1]
        target = parse.model_key(None, url_key)
        for term in self._search_terms(url_key):
            try:
                items = self._gql(term, 20)
            except Exception:
                continue
            for item in items:
                if item.get("url_key") == url_key:
                    return self.record_from_item(item)
            for item in items:
                if parse.model_key(item.get("name"), item.get("sku")) == target:
                    return self.record_from_item(item)
        raise RuntimeError("Elaraby's product page is unreadable to this client and its GraphQL"
                           " search did not return this listing")


ADAPTERS = {"btech": BtechStore, "rayashop": RayaStore, "elaraby": ElarabyStore}


class GenericStore(StoreAdapter):
    """A store read with the same JSON-LD-first parser, seeded with product URLs.

    No catalogue walk: the tracked listings come from seeds/tracked.csv. If the
    store answers a bot with 403/429/503, that is raised so the crawl records a
    failure instead of silently storing nothing.
    """

    def __init__(self, fetcher, slug):
        StoreAdapter.__init__(self, fetcher)
        self.slug = slug

    def discover(self, keyword=None, limit=20):
        raise NotImplementedError("no catalogue walk for %s: add product URLs to"
                                  " seeds/tracked.csv" % self.slug)

    def fetch_record(self, url):
        res = self.fetcher.get(url, store=self.slug)
        if res.error:
            raise RuntimeError("fetch failed: %s" % res.error)
        if res.status and res.status >= 400:
            raise RuntimeError("store answered HTTP %s" % res.status)
        if not res.text:
            raise RuntimeError("empty response")
        rec = parse.parse_product_page(res.text, url, self.slug)
        if not rec:
            raise RuntimeError("page not readable by this client")
        rec["store"] = self.slug
        return rec


HOSTS = {
    "jumia.com.eg": "jumia", "vodafone.com.eg": "vodafone", "orange.eg": "orange",
    "etisalat.eg": "etisalat", "eand.com.eg": "etisalat", "te.eg": "we",
    "amazon.eg": "amazon", "noon.com": "noon", "2b.com.eg": "2b",
    "dubaiphone.net": "dubaiphone", "compume.com.eg": "compume",
}


def adapter_for(url_or_slug, fetcher):
    if url_or_slug in ADAPTERS:
        return ADAPTERS[url_or_slug](fetcher)
    host = re.sub(r"^https?://", "", url_or_slug).split("/")[0].lower()
    if "btech" in host:
        return BtechStore(fetcher)
    if "rayashop" in host:
        return RayaStore(fetcher)
    if "elaraby" in host:
        return ElarabyStore(fetcher)
    for suffix, slug in HOSTS.items():
        if host == suffix or host.endswith("." + suffix) or suffix in host:
            return GenericStore(fetcher, slug)
    raise ValueError("unknown store for %s" % url_or_slug)
