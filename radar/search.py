"""Keyword discovery: turn a product name into candidate product listings.

Each store is reached the way that store itself exposes search, and every
request goes through the polite fetcher (robots.txt, one request per host per
second, on-disk cache). A store that refuses the client is reported, not worked
around.

  btech     sitemap-derived index: product URLs straight from the sitemap, plus
            the category pages the sitemap lists, whose embedded product JSON
            gives name, price and stock without a per-product request.
  rayashop  the GraphQL endpoint Raya's own front end calls. It throttles hard,
            so we send one query at a time and stop on 429.
  elaraby   Magento GraphQL products(search:), which matches Arabic terms.
"""
import json
import os
import re
import time
import urllib.parse

from . import config, identity, text

RAYA_QUERY = """
query Products($q: String!, $n: Int!) {
  products(search: $q, pageSize: $n) {
    items {
      name
      sku
      url_key
      stock_status
      price_range { minimum_price { final_price { value currency } regular_price { value } } }
    }
  }
}
"""

ELARABY_QUERY = """
query Products($q: String!, $n: Int!) {
  products(search: $q, pageSize: $n) {
    items {
      name
      sku
      url_key
      stock_status
      price_range { minimum_price { final_price { value currency } regular_price { value } } }
    }
  }
}
"""

STOCK_MAP = {"IN_STOCK": "in_stock", "OUT_OF_STOCK": "out_of_stock", "LOW_STOCK": "limited"}

# A host that throttles or challenges us is dropped for the rest of the run:
# the reason is kept here so later calls make no request at all.
_STOPPED = {}


def load_glossary():
    path = os.path.join(config.SEED_DIR, "terms.json")
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except Exception:
        return {"ar_to_en": {}, "synonyms": {}}
    return {"ar_to_en": data.get("ar_to_en") or {}, "synonyms": data.get("synonyms") or {}}


def expand(query, glossary=None, limit=None):
    """Ordered, de-duplicated search strings for one user query.

    The query itself comes first, then the glossary translation, then synonym
    swaps, then the bare tokens. Nothing here guesses a product: it only widens
    what the store is asked for.
    """
    glossary = glossary or load_glossary()
    terms = []

    def add(value):
        value = (value or "").strip()
        if value and value.lower() not in [t.lower() for t in terms]:
            terms.append(value)

    add(query)
    words = [w.strip("،,.؟!") for w in (query or "").split() if w.strip("،,.؟!")]
    translated = [glossary["ar_to_en"][w] for w in words if w in glossary["ar_to_en"]]
    if translated:
        add(" ".join(translated))
        add(" ".join(glossary["ar_to_en"][w] if w in glossary["ar_to_en"] else w for w in words))
    for term in list(terms):
        low = term.lower()
        for key, values in glossary["synonyms"].items():
            if key in low:
                for value in values:
                    add(low.replace(key, value))
    for word in words:
        add(word)
    return terms[:limit or config.SEARCH_TERMS]


def _candidate(store, url, name=None, price=None, availability=None, source=None):
    model = None
    if name:
        ident = identity.identity({"name": name, "store": store, "url": url})
        model = ident.get("model_raw")
    return {"store": store, "url": url, "name": name, "price": price,
            "availability": availability, "model_raw": model, "source": source}


def url_tail(url):
    """Last path segment of a product URL: a hint, never treated as a published model."""
    tail = (url or "").rstrip("/").split("/")[-1]
    return tail if tail and not re.fullmatch(r"[0-9a-f-]{36}", tail) else ""


def _seed_matches(store, query, limit):
    """Seed URLs that already look like this query, so no search request is needed."""
    path = os.path.join(config.SEED_DIR, "%s.txt" % store)
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        urls = [line.strip() for line in fh if line.strip() and not line.startswith("#")]
    needles = []
    for term in expand(query):
        for token in text.tokens(term):
            if token not in needles:
                needles.append(token)
    if not needles:
        return []
    needed = 2 if len(needles) > 1 else 1
    hits = [u for u in urls
            if text.score(needles, u.replace("-", " ").replace("/", " ")) >= needed]
    return [_candidate(store, url, source="seed list") for url in hits[:limit]]


def _dedupe(candidates):
    seen, out = set(), []
    for cand in candidates:
        key = (cand["store"], cand["url"])
        if key in seen:
            continue
        seen.add(key)
        out.append(cand)
    return out


class BtechSearch:
    slug = "btech"

    def __init__(self, fetcher):
        self.fetcher = fetcher
        self.notes = []

    def _index(self):
        res = self.fetcher.get(config.STORES["btech"]["sitemap"],
                               ttl=config.SITEMAP_TTL, store=self.slug)
        if res.error or not res.text:
            raise RuntimeError("sitemap fetch failed: %s" % (res.error or "empty"))
        locs = re.findall(r"<loc>([^<]+)</loc>", res.text)
        return ([u for u in locs if "/ar/p/" in u], [u for u in locs if "/ar/c/" in u])

    def _category_products(self, url, needles, cap):
        res = self.fetcher.get(url, store=self.slug)
        if res.error or not res.text:
            self.notes.append("category fetch failed: %s (%s)" % (url, res.error or "empty"))
            return []
        flat = res.text.replace('\\"', '"')
        out = []
        pattern = re.compile(
            r'"variant_id":"([0-9a-f-]{36})","product_id":"[0-9a-f-]{36}","offer_id":"[0-9a-f-]{36}",'
            r'"sku":"([^"]*)","name":"([^"]*)"')
        for match in pattern.finditer(flat):
            chunk = flat[match.start():match.start() + 1400]
            if needles and not text.score(needles, match.group(3)):
                continue
            price = re.search(r'"final_price":([\d.]+)', chunk)
            stock = re.search(r'"is_in_stock":(true|false)', chunk)
            out.append(_candidate(
                self.slug, "https://btech.com/ar/p/" + match.group(1), name=match.group(3),
                price=float(price.group(1)) if price else None,
                availability="in_stock" if stock and stock.group(1) == "true" else "out_of_stock",
                source="category %s" % url.rsplit("/c/", 1)[-1]))
            if len(out) >= cap:
                break
        if not out:
            self.notes.append("category %s listed no product matching the query" % url)
        return out

    def search(self, query, limit=10):
        glossary = load_glossary()
        terms = expand(query, glossary)
        needles = []
        for term in terms:
            for token in text.tokens(term):
                if token not in needles:
                    needles.append(token)
        products, categories = self._index()
        hits = [u for u in products if text.score(needles, u.replace("-", " "))]
        hits.sort(key=lambda u: -text.score(needles, u.replace("-", " ")))
        found = [_candidate(self.slug, u, source="sitemap") for u in hits[:limit]]
        if not found:
            self.notes.append(
                "no product URL in the sitemap matches these terms; B.TECH marketplace listings"
                " published only under /en/p/<id> are not in the sitemap, and its search page is"
                " disallowed by robots.txt")
        if len(found) < limit:
            cat_scores = [(text.score(needles, c.replace("-", " ")), c) for c in categories]
            cat_scores = sorted([pair for pair in cat_scores if pair[0] >= 2], key=lambda p: -p[0])
            for _, cat in cat_scores[:2]:
                found.extend(self._category_products(cat, needles, limit))
                if len(found) >= limit:
                    break
        return _dedupe(found)[:limit]


class _GraphQLSearch:
    """Shared Magento-style products(search:) client with 429 backoff."""

    slug = None
    query_doc = None

    def __init__(self, fetcher):
        self.fetcher = fetcher
        self.notes = []
        self.extra_headers = {}
        self.backoffs = 0

    def _post(self, payload):
        url = config.STORES[self.slug]["graphql"]
        host = urllib.parse.urlsplit(url).netloc
        if host in _STOPPED:
            self.notes.append("%s not contacted again this run: %s" % (host, _STOPPED[host]))
            return []
        for attempt in (1, 2):
            res = self.fetcher.post_json(url, payload, store=self.slug, headers=self.extra_headers)
            if res.error == "HTTP 429" and attempt == 1 and self.backoffs < 1:
                self.backoffs += 1
                self.notes.append("search API answered 429; one retry after a %ds wait"
                                  % config.SEARCH_BACKOFF)
                time.sleep(config.SEARCH_BACKOFF)
                continue
            if res.error == "HTTP 429":
                _STOPPED[host] = "answered 429 again after the retry; stopped for this run"
                self.notes.append("SEARCH STOPPED: %s. No further requests to it this run."
                                  % _STOPPED[host])
                return []
            if res.error in ("HTTP 403", "HTTP 503"):
                _STOPPED[host] = "answered %s (blocked or challenged); stopped for this run" % res.error
                self.notes.append("SEARCH STOPPED: %s. No further requests to it this run."
                                  % _STOPPED[host])
                return []
            if res.error:
                self.notes.append("search API error: %s" % res.error)
                return []
            try:
                data = json.loads(res.text or "{}")
            except ValueError:
                self.notes.append("search API returned a non-JSON body")
                return []
            if data.get("errors"):
                self.notes.append("search API rejected the query: %s"
                                  % str(data["errors"])[:160])
                return []
            return ((data.get("data") or {}).get("products") or {}).get("items") or []
        return []

    def _items(self, term, limit):
        return self._post({"query": self.query_doc, "variables": {"q": term, "n": limit}})

    def search(self, query, limit=10):
        """Merge the first two search terms, so a vague name and its translation both count."""
        found, tried = [], []
        for term in expand(query)[:2]:
            tried.append(term)
            items = self._items(term, limit)
            for item in items:
                price_range = (item.get("price_range") or {}).get("minimum_price") or {}
                final = (price_range.get("final_price") or {}).get("value")
                found.append(_candidate(
                    self.slug, self.url_for(item), name=item.get("name"),
                    price=float(final) if final is not None else None,
                    availability=STOCK_MAP.get(item.get("stock_status"),
                                                (item.get("stock_status") or "").lower() or None),
                    source="search %r" % term))
        if not found:
            self.notes.append("search returned no items for: %s" % ", ".join(tried))
        return _dedupe(found)[:limit]

    def url_for(self, item):
        raise NotImplementedError


class RayaSearch(_GraphQLSearch):
    slug = "rayashop"
    query_doc = RAYA_QUERY

    def __init__(self, fetcher):
        super().__init__(fetcher)
        # Raya's front end always sends these; without them the edge answers 429.
        self.extra_headers = {"Origin": config.STORES["rayashop"]["base"],
                              "Referer": config.STORES["rayashop"]["base"] + "/"}

    def url_for(self, item):
        return "%s/en/%s" % (config.STORES["rayashop"]["base"], item.get("url_key"))

    def search(self, query, limit=10):
        """A known seed URL is preferred over the endpoint: fewer requests, no throttling."""
        seeded = _seed_matches(self.slug, query, limit)
        if seeded:
            self.notes.append("answered from the seed list (%d url(s)); the search endpoint was"
                              " not contacted" % len(seeded))
            return seeded
        return super().search(query, limit=limit)


class ElarabySearch(_GraphQLSearch):
    slug = "elaraby"
    query_doc = ELARABY_QUERY

    def url_for(self, item):
        return "%s/ar/%s" % (config.STORES["elaraby"]["base"], item.get("url_key"))


SEARCHERS = {"btech": BtechSearch, "rayashop": RayaSearch, "elaraby": ElarabySearch}


def discover(store, query, fetcher, limit=10):
    """Return (candidates, notes) for one store. Never raises on a store problem."""
    searcher = SEARCHERS[store](fetcher)
    try:
        candidates = searcher.search(query, limit=limit)
    except Exception as exc:
        return [], ["%s search failed: %s" % (store, exc)]
    return candidates, searcher.notes
