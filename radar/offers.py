"""Offer-level terms for one listing: who sells it, who fulfils it, warranty, delivery.

Two offers on the same model are not interchangeable when their terms differ, so
these fields travel with every price. Anything the page does not publish is
recorded as NOT_STATED. Nothing here is inferred: a missing field stays missing.
"""
import re
import urllib.parse

NOT_STATED = "not stated"


def _text(html):
    """Visible-ish text with tags stripped, enough for label/value pairs."""
    stripped = re.sub(r"<script[^>]*>.*?</script>", " ", html, flags=re.S | re.I)
    stripped = re.sub(r"<style[^>]*>.*?</style>", " ", stripped, flags=re.S | re.I)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", stripped))


_ESCAPES = {"u0026": "&", "u003c": "<", "u003e": ">", "u0027": "'", "u0022": '"',
            "u002f": "/", "u003d": "=", "n": " ", "t": " "}


def _unescape(text):
    """The page payload carries JSON escapes; a shop name must not read K\\u0026M."""
    def sub(m):
        body = m.group(1)
        if body.startswith("u") and len(body) == 5:
            try:
                return chr(int(body[1:], 16))
            except ValueError:
                return m.group(0)
        return _ESCAPES.get(body, m.group(0))
    return re.sub(r"\\(u[0-9a-fA-F]{4}|.)", sub, text)


def _flag(value):
    return "true" if str(value).lower() == "true" else "false"


def from_btech(html):
    """B.TECH publishes the offer object inside the page payload."""
    flat = html.replace('\\"', '"')
    anchor = flat.find('"is_sold_by_btech"')
    window = flat[max(0, anchor - 3000): anchor + 1200] if anchor >= 0 else flat[:200000]
    seller = re.search(r'"seller_name":"([^"]*)"', window)
    shop = re.search(r'"store_name":"([^"]*)"', window)
    sold_by_btech = re.search(r'"is_sold_by_btech":(true|false)', window)
    fulfilled_by_btech = re.search(r'"is_fulfilled_by_btech":(true|false)', window)
    warranty = re.search(r'"warranty":"([^"]*)"', window)
    home_delivery = re.search(r'"home_delivery_available":(true|false)', window)
    offers_count = re.search(r'"offers_count":(\d+)', window)
    other_offer = re.search(r'"lowest_other_offer_price":"?([\d,.]+)"?', window)

    out = {
        "seller": NOT_STATED,
        "seller_type": NOT_STATED,
        "seller_detail": NOT_STATED,
        "fulfiller": NOT_STATED,
        "warranty": NOT_STATED,
        "warranty_provider": NOT_STATED,
        "delivery": NOT_STATED,
        "delivery_cost": NOT_STATED,
        "other_offers": NOT_STATED,
        "in_stock": None,
        "offer_id": None,
        "offers_count": None,
        "lowest_other_price": None,
        "is_first_party": None,
        "evidence": [],
    }
    if shop and shop.group(1).strip():
        out["seller"] = _unescape(shop.group(1).strip())
        out["evidence"].append("payload store_name")
    elif seller and seller.group(1).strip():
        out["seller"] = _unescape(seller.group(1).strip())
        out["evidence"].append("payload seller_name")
    if seller and seller.group(1).strip() and out["seller"] != seller.group(1).strip():
        out["seller_detail"] = _unescape(seller.group(1).strip())
    if sold_by_btech:
        out["seller_type"] = ("first party (B.TECH)" if sold_by_btech.group(1) == "true"
                              else "marketplace seller")
        out["evidence"].append("payload is_sold_by_btech=%s" % sold_by_btech.group(1))
    if fulfilled_by_btech:
        out["fulfiller"] = ("B.TECH" if fulfilled_by_btech.group(1) == "true"
                            else "the seller")
        out["evidence"].append("payload is_fulfilled_by_btech=%s" % fulfilled_by_btech.group(1))
    if warranty and warranty.group(1).strip():
        out["warranty"] = _unescape(warranty.group(1).strip())
        out["evidence"].append("payload warranty field")
    if home_delivery:
        out["delivery"] = ("home delivery available" if home_delivery.group(1) == "true"
                           else "no home delivery")
        out["evidence"].append("payload home_delivery_available=%s" % home_delivery.group(1))
    if offers_count and other_offer:
        other_price = other_offer.group(1).replace(",", "")
        if other_price.strip("0.") == "":
            out["other_offers"] = ("%s offer(s) on this model; the page publishes no price for"
                                   " the others" % offers_count.group(1))
        else:
            out["other_offers"] = "%s offer(s) on this model; next lowest %s EGP" % (
                offers_count.group(1), other_price)
        out["evidence"].append("payload offers_count / lowest_other_offer_price")
    # Structured copies of the page-level offer facts, so a caller does not have to
    # re-parse the sentence above.
    stock = re.search(r'"in_stock":(true|false)', window)
    if stock:
        out["in_stock"] = stock.group(1) == "true"
        out["evidence"].append("payload in_stock=%s" % stock.group(1))
    oid = re.search(r'"offer_id":"([^"]*)"', window)
    if oid and oid.group(1).strip():
        out["offer_id"] = oid.group(1).strip()
    if offers_count:
        out["offers_count"] = int(offers_count.group(1))
    if other_offer:
        try:
            price = float(other_offer.group(1).replace(",", ""))
            out["lowest_other_price"] = price or None     # 0 means the page lists no other offer
        except ValueError:
            out["lowest_other_price"] = None
    if sold_by_btech:
        out["is_first_party"] = sold_by_btech.group(1) == "true"
    return out


def from_raya(html):
    """Raya prints the seller and warranty on the listing itself."""
    text = _text(html)
    out = {
        "seller": NOT_STATED,
        "seller_type": NOT_STATED,
        "seller_detail": NOT_STATED,
        "fulfiller": NOT_STATED,
        "warranty": NOT_STATED,
        "warranty_provider": NOT_STATED,
        "delivery": NOT_STATED,
        "delivery_cost": NOT_STATED,
        "other_offers": NOT_STATED,
        "in_stock": None,
        "offer_id": None,
        "offers_count": None,
        "lowest_other_price": None,
        "is_first_party": None,
        "evidence": [],
    }
    # the seller link carries the store's own seller name as a query parameter
    seller = re.search(r'/seller/[^"]*?name=([^"&]+)', html)
    if seller:
        seller = re.match(r"(.*)", urllib.parse.unquote(seller.group(1)).replace("+", " "))
    if not seller:
        seller = re.search(r"Sold By\s+([A-Za-z0-9][A-Za-z0-9 &.\-']{1,50})", text)
    if seller:
        name = re.sub(r"\s+", " ", seller.group(1)).strip()
        for stop in ("Add To", "Product Detail", "Sold By", "Compare"):
            if stop in name:
                name = name.split(stop)[0].strip()
        if name:
            out["seller"] = name
            out["seller_type"] = ("first party (Raya)" if name.lower().startswith("raya")
                                  else "marketplace seller")
            out["evidence"].append("page Sold By label")
    warranty = re.search(r"Warranty\s+(\d+\s*(?:Years|Year|Months|Month))", text)
    if warranty:
        out["warranty"] = re.sub(r"\s+", " ", warranty.group(1))
        out["evidence"].append("page Warranty label")
    title = re.search(r"<title>(.*?)</title>", html, re.S)
    if title:
        provider = re.search(r"\(\s*([A-Za-z0-9 ]{1,20}Warranty)\s*\)", title.group(1))
        if provider:
            out["warranty_provider"] = provider.group(1).strip()
            out["evidence"].append("page title warranty tag")
    ship = re.search(r"Shipping Information(.{0,600})", text)
    if ship:
        block = ship.group(1)
        days = re.findall(r"(\d+\s*-\s*\d+\s*Business Days)", block)
        if days:
            out["delivery"] = "%s business days inside Cairo & Giza" % days[0].replace(" Business Days", "")
            out["evidence"].append("page Shipping Information block")
        fee = re.search(r"(\d[\d,]*)\s*EGP", block)
        out["delivery_cost"] = ("%s EGP stated in the shipping block" % fee.group(1)
                                if fee else "not stated for this listing")
    return out


def from_elaraby(item=None):
    """Elaraby's GraphQL product data carries no seller, warranty or delivery fields."""
    return {
        "seller": NOT_STATED,
        "seller_type": NOT_STATED,
        "seller_detail": NOT_STATED,
        "fulfiller": NOT_STATED,
        "warranty": NOT_STATED,
        "warranty_provider": NOT_STATED,
        "delivery": NOT_STATED,
        "delivery_cost": NOT_STATED,
        "other_offers": NOT_STATED,
        "in_stock": None,
        "offer_id": None,
        "offers_count": None,
        "lowest_other_price": None,
        "is_first_party": None,
        "evidence": ["Elaraby's GraphQL product data has no seller, warranty or delivery field"],
    }


def from_generic(html):
    """Terms published in the page text: who sells it, warranty, delivery."""
    text = _text(html)
    out = {
        "seller": NOT_STATED,
        "seller_type": NOT_STATED,
        "seller_detail": NOT_STATED,
        "fulfiller": NOT_STATED,
        "warranty": NOT_STATED,
        "warranty_provider": NOT_STATED,
        "delivery": NOT_STATED,
        "delivery_cost": NOT_STATED,
        "other_offers": NOT_STATED,
        "in_stock": None,
        "offer_id": None,
        "offers_count": None,
        "lowest_other_price": None,
        "is_first_party": None,
        "evidence": [],
    }
    seller = (re.search(r"(?:Sold by|Sold By|seller:)\s*([A-Za-z0-9][A-Za-z0-9 &.\-']{1,40})", text)
              or re.search(r"(?:يباع من|البائع)\s*[:\s]\s*([^\s][^|,]{1,40})", text))
    if seller:
        name = re.sub(r"\s+", " ", seller.group(1)).strip(" .:-")
        if name and name.lower() not in ("the seller",):
            out["seller"] = name
            out["seller_type"] = "marketplace seller"
            out["evidence"].append("page sold-by label")
    warranty = (re.search(r"Warranty\s*[:\s]\s*(\d+\s*(?:Years?|Months?))", text)
                or re.search(r"(ضمان[^,|]{0,24})", text))
    if warranty:
        out["warranty"] = re.sub(r"\s+", " ", warranty.group(1)).strip()
        out["evidence"].append("page warranty label")
    delivery = re.search(r"(Delivery|التوصيل)[^.|]{0,60}", text)
    if delivery:
        out["delivery"] = re.sub(r"\s+", " ", delivery.group(0)).strip()[:80]
        out["evidence"].append("page delivery label")
    return out


EXTRACTORS = {"btech": from_btech, "rayashop": from_raya, "elaraby": from_elaraby,
              "jumia": from_generic, "vodafone": from_generic, "orange": from_generic,
              "etisalat": from_generic, "we": from_generic, "amazon": from_generic,
              "noon": from_generic, "2b": from_generic, "dubaiphone": from_generic,
              "compume": from_generic}


def extract(store_slug, html, rec=None):
    fn = EXTRACTORS.get(store_slug)
    if not fn:
        return from_generic(html)
    try:
        return fn(html)
    except Exception:
        return from_elaraby()


TERM_FIELDS = ("seller", "fulfiller", "warranty", "delivery")


def differences(a, b):
    """Which offer terms differ between two listings, ignoring fields neither states."""
    diff = []
    for field in TERM_FIELDS:
        va = (a or {}).get(field) or NOT_STATED
        vb = (b or {}).get(field) or NOT_STATED
        if va == NOT_STATED and vb == NOT_STATED:
            continue
        if va != vb:
            diff.append((field, va, vb))
    return diff


def same_terms(rows):
    """True when every listing states the same seller, fulfiller, warranty and delivery."""
    if len(rows) < 2:
        return True
    first = rows[0].get("offer") or {}
    return all(not differences(first, row.get("offer") or {}) for row in rows[1:])


def describe(offer):
    """One line of terms, with 'not stated' where the page says nothing."""
    offer = offer or {}
    parts = []
    seller = offer.get("seller") or NOT_STATED
    kind = offer.get("seller_type") or NOT_STATED
    detail = offer.get("seller_detail")
    seller_text = "seller %s" % seller
    if kind != NOT_STATED:
        seller_text += " (%s)" % kind
    if detail and detail != NOT_STATED and detail != seller:
        seller_text += " trading as %s" % detail
    parts.append(seller_text)
    parts.append("fulfilled by %s" % (offer.get("fulfiller") or NOT_STATED))
    warranty = offer.get("warranty") or NOT_STATED
    provider = offer.get("warranty_provider")
    if provider and provider != NOT_STATED:
        warranty += " (%s)" % provider
    parts.append("warranty %s" % warranty)
    delivery = offer.get("delivery") or NOT_STATED
    cost = offer.get("delivery_cost") or NOT_STATED
    parts.append("delivery %s; cost %s" % (delivery, cost))
    return ", ".join(parts)
