"""Per-store price extraction for pages that publish no structured data.

Each function reads the price, stock and any installment figure the page itself
shows. Nothing is inferred: a figure the page does not publish stays None, and a
monthly installment figure is recorded as a monthly figure, never multiplied into
a total.
"""
import re

MONEY = r"([\d][\d,\.]{0,12})"


def _num(value):
    if value is None:
        return None
    try:
        return float(str(value).replace(",", "").strip())
    except ValueError:
        return None


def _first(patterns, html, flags=re.S):
    for pattern in patterns:
        m = re.search(pattern, html, flags)
        if m:
            value = _num(m.group(1))
            if value:
                return value
    return None


def compume(html):
    """Compume (OpenCart): the cash price sits in a cash_price div."""
    price = _first([r'class="cash_price"\s*>\s*' + MONEY,
                    r'id="price-new"[^>]*>\s*' + MONEY], html)
    monthly = _first([r'price_minicash[^>]*>\s*' + MONEY], html)
    stock = None
    m = re.search(r"Availability:\s*</span>\s*([^<]{1,40})", html)
    if m:
        stock = "in_stock" if re.search(r"in stock|متوفر", m.group(1), re.I) else "out_of_stock"
    notes = []
    if monthly:
        notes.append("page shows %s EGP/month (mini cash) with no months or total published"
                     % ("{:,.0f}".format(monthly)))
    return {"price": price, "availability": stock, "monthly_only": monthly, "notes": notes,
            "evidence": ["OpenCart cash_price block"] if price else []}


def we(html):
    """WE Egypt (Liferay): the device price is in the price header span."""
    price = _first([r'class="choose-plan-price-currency">\s*</span>\s*(?:&nbsp;|\s)*<span>\s*' + MONEY,
                    r'class="price"[^>]*>.*?<span>\s*' + MONEY], html)
    stock = None
    if re.search(r"غير متوفر|out of stock", html, re.I):
        stock = "out_of_stock"
    elif re.search(r"متوفر|in stock", html, re.I):
        stock = "in_stock"
    monthly = _first([r'class="choose-plan-price-currency"[^>]*>\s*' + MONEY], html)
    notes = []
    if monthly:
        notes.append("page shows %s EGP/month with no months or total published"
                     % ("{:,.0f}".format(monthly)))
    return {"price": price, "availability": stock, "monthly_only": monthly, "notes": notes,
            "evidence": ["Liferay price block"] if price else []}


def orange(html):
    """Orange e-shop: price markup on the product page."""
    price = _first([r'class="[^"]*price[^"]*"[^>]*>\s*' + MONEY,
                    r'data-price="' + MONEY + '"'], html)
    stock = None
    if re.search(r"out of stock|غير متوفر", html, re.I):
        stock = "out_of_stock"
    return {"price": price, "availability": stock, "monthly_only": None,
            "notes": [], "evidence": ["price element"] if price else []}


def etisalat(html):
    """e& Egypt e-shop: price markup, if the page carries one."""
    price = _first([r'class="[^"]*price[^"]*"[^>]*>\s*' + MONEY,
                    r'"price"\s*:\s*' + MONEY], html)
    stock = None
    if re.search(r"out of stock|غير متوفر", html, re.I):
        stock = "out_of_stock"
    return {"price": price, "availability": stock, "monthly_only": None,
            "notes": [], "evidence": ["price element"] if price else []}


EXTRACTORS = {"compume": compume, "we": we, "orange": orange, "etisalat": etisalat}


def extract(store_slug, html):
    fn = EXTRACTORS.get(store_slug)
    if not fn:
        return None
    try:
        return fn(html)
    except Exception:
        return None
