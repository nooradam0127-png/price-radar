"""Product page parsing: JSON-LD first, then visible-text signals."""
import re
from html import unescape

try:                                    # optional: the stdlib path below is equivalent
    from bs4 import BeautifulSoup
except Exception:                       # a clean machine may not have bs4 installed
    BeautifulSoup = None

from . import identity, installments, jsonld, offers, selectors

MODEL_TOKEN = re.compile(r"[A-Z0-9][A-Z0-9\-\(\)/\.\+]{3,}")


def normalize_key(text):
    if not text:
        return ""
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def extract_model(name, sku):
    """Pull the manufacturer model out of the product name, else fall back to sku."""
    if name:
        for sep in (" - ", " – ", " — "):
            if sep in name:
                tail = name.rsplit(sep, 1)[1].strip()
                if len(normalize_key(tail)) >= 4:
                    return tail
    if name:
        tokens = MODEL_TOKEN.findall(name.upper())
        scored = []
        for tok in tokens:
            digits = sum(ch.isdigit() for ch in tok)
            letters = sum(ch.isalpha() for ch in tok)
            if digits >= 2 and letters >= 2 and len(tok) >= 5:
                scored.append(tok)
        if scored:
            return scored[-1]
    return sku


def model_key(name, sku, brand=None):
    model = extract_model(name, sku)
    key = normalize_key(model)
    if len(key) < 4:
        key = normalize_key(sku) or normalize_key(name)[:40]
    return key


def _text_only(html):
    """Visible text plus alt/title/aria-label values, without a third-party parser."""
    body = re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1\s*>", " ", html)
    extra = []
    for pattern in (r'(?is)<[a-z][^>]*?\b(?:alt|title|aria-label)\s*=\s*"([^"]{1,119})"',
                    r"(?is)<[a-z][^>]*?\b(?:alt|title|aria-label)\s*=\s*'([^']{1,119})'"):
        extra.extend(m.group(1) for m in re.finditer(pattern, body))
    text = unescape(re.sub(r"(?s)<[^>]+>", " ", body))
    return re.sub(r"\s+", " ", text + " " + " ".join(extra)).strip()


def visible_text(html):
    """Page text plus alt/title/aria-label values (provider logos carry the name there)."""
    if BeautifulSoup is None:
        return _text_only(html)
    soup = BeautifulSoup(html, "lxml")
    for tag in soup(["script", "style", "noscript", "svg"]):
        tag.decompose()
    extra = []
    for tag in soup.find_all(True):
        for attr in ("alt", "title", "aria-label"):
            val = tag.get(attr)
            if val and len(val) < 120:
                extra.append(val)
    return re.sub(r"\s+", " ", soup.get_text(" ", strip=True) + " " + " ".join(extra))


def _struck_price_text(html):
    """Best-effort struck-through / was-price, without a third-party parser."""
    patterns = (
        r"(?is)<(?:del|s|strike)\b[^>]*>(.*?)</(?:del|s|strike)\s*>",
        r'(?is)<[a-z][^>]*class="[^"]*(?:line-through|old-price|was-price|price-old|strike)[^"]*"[^>]*>(.*?)</[a-z]+\s*>',
        r'(?is)<[a-z][^>]*style="[^"]*line-through[^"]*"[^>]*>(.*?)</[a-z]+\s*>',
    )
    for pattern in patterns:
        for m in re.finditer(pattern, html):
            nums = re.findall(r"(\d[\d,\.]{2,})", re.sub(r"(?s)<[^>]+>", " ", m.group(1)))
            if nums:
                try:
                    return float(nums[0].replace(",", ""))
                except ValueError:
                    pass
    m = re.search(r'property=["\']product:price:standard_amount["\'][^>]*content=["\']([\d\.,]+)', html)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            pass
    return None


def struck_price(html):
    """Best-effort struck-through / was-price from the page itself."""
    if BeautifulSoup is None:
        return _struck_price_text(html)
    soup = BeautifulSoup(html, "lxml")
    for tag in soup.find_all(["del", "s", "strike"]):
        nums = re.findall(r"(\d[\d,\.]{2,})", tag.get_text(" ", strip=True))
        if nums:
            try:
                return float(nums[0].replace(",", ""))
            except Exception:
                pass
    for tag in soup.find_all(True, class_=True):
        cls = " ".join(tag.get("class") or [])
        if re.search(r"line-through|old-price|was-price|price-old|strike", cls, re.I):
            nums = re.findall(r"(\d[\d,\.]{2,})", tag.get_text(" ", strip=True))
            if nums:
                try:
                    return float(nums[0].replace(",", ""))
                except Exception:
                    pass
    for tag in soup.find_all(style=True):
        style = tag.get("style") or ""
        if "line-through" in style:
            nums = re.findall(r"(\d[\d,\.]{2,})", tag.get_text(" ", strip=True))
            if nums:
                try:
                    return float(nums[0].replace(",", ""))
                except Exception:
                    pass
    m = re.search(r'property=["\']product:price:standard_amount["\'][^>]*content=["\']([\d\.,]+)', html)
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except Exception:
            pass
    return None


def looks_not_found(html):
    """A soft 404: the store answers 200 with its generic shell page."""
    head = html[:400000]
    return ("page not found" in head.lower()) or ("الصفحة غير موجودة" in head)


def _title_shell(html, url):
    """A listing whose page shows no usable price, identified from its own title.

    Used only so that a duplicate or dead listing is recorded as "exists, no
    price" instead of disappearing. The model comes from the title tail, so the
    record says exactly where it came from.
    """
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    if not title:
        return None
    name = unescape(re.sub(r"\s+", " ", title.group(1))).strip()
    model = extract_model(name, None)
    if not model or len(normalize_key(model)) < 4:
        return None
    return {"name": name, "brand": None, "sku": None, "mpn": None, "gtin": None,
            "price": None, "currency": "EGP", "availability": "no_price",
            "list_price": None, "url": url, "image": None, "description": None,
            "no_price_note": "page published no usable price; identified from the page title"}


def parse_product_page(html, url, store_slug):
    """Return a normalized product record from a product page."""
    data = jsonld.best_product(html)
    text = visible_text(html)
    if data is None or not data.get("price"):
        # Stores that publish no structured data: read the price from their markup.
        picked = selectors.extract(store_slug, html)
        if picked and picked.get("price"):
            title = re.search(r"<title>(.*?)</title>", html, re.S)
            data = {
                "name": unescape(title.group(1)).strip() if title else url,
                "brand": None, "sku": None, "mpn": None, "gtin": None,
                "price": picked["price"], "currency": "EGP",
                "availability": picked.get("availability"), "list_price": None,
                "url": url, "image": None, "description": None,
                "price_evidence": "; ".join(picked.get("evidence") or []),
                "monthly_only": picked.get("monthly_only"),
                "selector_notes": picked.get("notes") or [],
            }
    if data is None:
        shell = jsonld.best_product(html, allow_no_price=True)
        if shell is not None:
            shell["availability"] = shell.get("availability") or "no_price"
            shell["no_price_note"] = "structured data carried no positive price"
            data = shell
    if data is None:
        # last resort: OpenGraph price
        m = re.search(r'property=["\']product:price:amount["\'][^>]*content=["\']([\d\.,]+)', html)
        title = re.search(r"<title>(.*?)</title>", html, re.S)
        if not m:
            title = _title_shell(html, url)
            return title
        data = {
            "name": unescape(title.group(1)).strip() if title else url,
            "brand": None, "sku": None, "mpn": None, "gtin": None,
            "price": float(m.group(1).replace(",", "")),
            "currency": "EGP", "availability": None, "list_price": None,
            "url": url, "image": None, "description": None,
        }
    data["url"] = url
    data["store"] = store_slug
    data["list_price"] = data.get("list_price") or struck_price(html)
    providers = installments.detect_providers(text)
    plans, notes = installments.parse_plans(text, data.get("price") or 0.0)
    data["providers"] = providers
    data["plans"] = plans
    if data.get("monthly_only"):
        notes = list(notes) + list(data.get("selector_notes") or [])
    data["installment_notes"] = notes
    data["installment_status"] = installments.summarize(providers, plans, text)
    data["offer"] = offers.extract(store_slug, html, data)
    ident = identity.identity(data)
    data.update(ident)
    data["page_text_len"] = len(text)
    return data
