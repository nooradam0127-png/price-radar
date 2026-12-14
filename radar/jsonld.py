"""schema.org JSON-LD extraction for Product / Offer."""
import json
import re
from html import unescape

SCRIPT_RE = re.compile(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
                       re.S | re.I)


def _walk(node, out):
    if isinstance(node, list):
        for item in node:
            _walk(item, out)
    elif isinstance(node, dict):
        t = node.get("@type")
        types = t if isinstance(t, list) else [t]
        if any(isinstance(x, str) and x.lower() == "product" for x in types):
            out.append(node)
        for key in ("@graph", "itemListElement", "mainEntity", "hasVariant"):
            if key in node:
                _walk(node[key], out)


def extract_product_nodes(html):
    nodes = []
    for raw in SCRIPT_RE.findall(html):
        raw = raw.strip()
        if not raw:
            continue
        try:
            data = json.loads(raw)
        except Exception:
            try:
                data = json.loads(unescape(raw))
            except Exception:
                continue
        _walk(data, nodes)
    return nodes


def _offer_list(offers):
    if offers is None:
        return []
    if isinstance(offers, list):
        return offers
    if isinstance(offers, dict):
        if "@type" in offers and str(offers.get("@type")).lower() in ("offer", "aggregateoffer"):
            return [offers]
        if "offers" in offers:
            return _offer_list(offers["offers"])
    return []


def _num(value):
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    try:
        cleaned = re.sub(r"[^0-9.,]", "", str(value)).replace(",", "")
        return float(cleaned) if cleaned else None
    except Exception:
        return None


def _availability(value):
    if not value:
        return None
    text = str(value).rsplit("/", 1)[-1].strip()
    mapping = {
        "InStock": "in_stock",
        "LimitedAvailability": "limited",
        "OutOfStock": "out_of_stock",
        "SoldOut": "out_of_stock",
        "PreOrder": "preorder",
        "BackOrder": "backorder",
        "OnlineOnly": "in_stock",
    }
    return mapping.get(text, text.lower())


def best_product(html, allow_no_price=False):
    """Return a normalized dict for the first usable Product node, else None.

    With allow_no_price the node is kept even when it publishes no positive
    price, so a listing that exists but shows nothing usable can still be
    recorded as "no price" instead of vanishing.
    """
    for node in extract_product_nodes(html):
        offers = _offer_list(node.get("offers"))
        price = None
        currency = None
        availability = None
        list_price = None
        offer_url = None
        for offer in offers:
            p = _num(offer.get("price"))
            if p is None:
                spec = offer.get("priceSpecification")
                if isinstance(spec, dict):
                    p = _num(spec.get("price"))
                    list_price = list_price or _num(spec.get("listPrice"))
            if p is not None:
                price = p
                currency = offer.get("priceCurrency") or currency
                availability = _availability(offer.get("availability")) or availability
                offer_url = offer.get("url") or offer_url
                break
        for key in ("listPrice", "highPrice", "msrp"):
            if node.get(key) is not None and list_price is None:
                list_price = _num(node.get(key))
        spec = node.get("priceSpecification")
        if isinstance(spec, dict) and list_price is None:
            list_price = _num(spec.get("listPrice"))
        brand = node.get("brand")
        if isinstance(brand, dict):
            brand = brand.get("name")
        if not node.get("name"):
            continue
        if (price is None or price <= 0) and not allow_no_price:
            continue
        return {
            "name": str(node.get("name")).strip(),
            "brand": (str(brand).strip() if brand else None),
            "sku": (str(node.get("sku")).strip() if node.get("sku") else None),
            "mpn": (str(node.get("mpn")).strip() if node.get("mpn") else None),
            "gtin": node.get("gtin13") or node.get("gtin"),
            "price": price if price and price > 0 else None,
            "currency": currency or "EGP",
            "availability": availability,
            "list_price": list_price,
            "url": offer_url,
            "image": node.get("image") if isinstance(node.get("image"), str) else None,
            "description": node.get("description"),
        }
    return None
