"""Product identity: model extraction, specs, and the exact-match rule.

The rule this module enforces: two listings are only comparable when the model
string each store publishes is the same after case/punctuation normalisation, and
their storage signature agrees. No name similarity, no fuzzy matching. Variant
naming is resolved only by an explicit alias rule (seeds/aliases.json) that names
the exact model strings it covers.
"""
import json
import os
import re

from . import config

HEX_SKU = re.compile(r"^[0-9A-F]{16,26}$")
STRICT_MODEL = re.compile(r"^[A-Z]{2,8}\d{2,6}(?:[-/][A-Z0-9]{1,8})*$")
MODEL_LABEL = re.compile(
    r"(?:رقم\s*الموديل|الموديل|موديل|model\s*(?:number|no\.?|#)?|mpn)\s*[:：]?\s*"
    r"([A-Za-z0-9][A-Za-z0-9\-/\.\(\)\+]{2,29})", re.I)
NAME_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9\-/]{2,19}")
CONNECTIVITY = {"5G", "4G", "3G", "LTE", "WIFI", "RAM", "GB", "TB", "LED", "LCD"}

COLOURS = {
    "فضي": "silver", "أسود": "black", "اسود": "black", "ابيض": "white", "أبيض": "white",
    "جرافيت": "graphite", "رمادي": "grey", "أزرق": "blue", "ازرق": "blue",
    "ذهبي": "gold", "بلاتنيوم": "platinum silver", "ستانلس": "stainless",
    "silver": "silver", "black": "black", "white": "white", "graphite": "graphite",
    "grey": "grey", "blue": "blue", "gold": "gold",
}
SPEC_PATTERNS = [
    ("capacity_kg", re.compile(r"(\d+(?:\.\d+)?)\s*(?:كجم|كيلو(?:جرام)?|kg)\b", re.I), "kg"),
    ("capacity_l", re.compile(r"(\d+(?:\.\d+)?)\s*(?:لتر|liter|litre|liters|litres)\b", re.I), "L"),
    ("storage_gb", re.compile(r"(\d{2,4})\s*(?:جيجا\s*بايت|جيجابايت|gb)\b", re.I), "GB"),
    ("watts", re.compile(r"(\d{3,4})\s*(?:وات|watt|watts|w)\b", re.I), "W"),
]
RAM_PATTERNS = [
    re.compile(r"رام\s*(\d{1,2})\b"),
    re.compile(r"(\d{1,2})\s*(?:جيجا\s*)?رام"),
    re.compile(r"(\d{1,2})\s*gb\s*ram", re.I),
]


def normalize_model(text):
    if not text:
        return ""
    return re.sub(r"[^A-Z0-9]", "", str(text).upper())


def looks_like_model(token):
    """A published model number, not an internal sku or a colour word."""
    if not token:
        return False
    tok = str(token).strip().strip(".,;")
    if " " in tok or len(tok) < 4 or len(tok) > 30:
        return False
    upper = tok.upper()
    if HEX_SKU.match(upper) and not re.search(r"[G-Z]", upper):
        return False
    letters = sum(ch.isalpha() for ch in tok)
    digits = sum(ch.isdigit() for ch in tok)
    return letters >= 1 and digits >= 1


def _from_description(text):
    if not text:
        return None
    m = MODEL_LABEL.search(text)
    if m:
        candidate = m.group(1).strip().strip(".,;")
        if looks_like_model(candidate):
            return candidate
    return None


def _sku_is_model(sku):
    """Only a sku that looks like a model number may stand in for one.

    Retailer-internal codes are long unbroken runs ("2F7DEB2B11FC5E806A6E",
    "AP848MP28X9QPNAFAMZ"); a model usually has a separator ("8162-Teba",
    "HD9200/91") or is short enough to be one ("KFDF80RTEK2").
    """
    sku = sku.strip()
    if not STRICT_MODEL.match(sku.upper()):
        return False
    if re.search(r"[-/._]", sku):
        return True
    return len(sku) <= 12 and any(ch.isdigit() for ch in sku) and any(ch.isalpha() for ch in sku)


def _from_name_tail(name):
    if not name:
        return None
    for sep in (" - ", " – ", " — "):
        if sep in name:
            tail = name.rsplit(sep, 1)[1].strip()
            if looks_like_model(tail):
                return tail
    return None


def _from_name_model_token(name):
    """A part number printed in the name, e.g. "... Black - HD9200 ( International Warranty"."""
    for tok in re.findall(r"[A-Za-z][A-Za-z0-9\-/]{3,24}", name or ""):
        candidate = tok.strip("/-")
        if STRICT_MODEL.match(candidate.upper()):
            return candidate
    return None


def _from_name_token(name):
    if not name:
        return None
    candidates = []
    for tok in NAME_TOKEN.findall(name):
        if tok.upper() in CONNECTIVITY:
            continue
        if not re.search(r"\d", tok):
            continue
        digits = sum(ch.isdigit() for ch in tok)
        candidates.append((digits, len(tok), tok))
    if not candidates:
        return None
    candidates.sort(key=lambda c: (-c[0], -c[1]))
    best = candidates[0]
    if best[0] >= 2 or re.match(r"^[A-Za-z]{1,4}\d{1,4}$", best[2]):
        return best[2]
    return None


def extract_model(rec):
    """Return (model_raw, source). Sources: mpn, description, name-tail, sku, name-token."""
    mpn = rec.get("mpn")
    if mpn and looks_like_model(mpn):
        return str(mpn).strip(), "mpn"
    desc = rec.get("description") or ""
    found = _from_description(desc)
    if found:
        return found, "description"
    found = _from_name_tail(rec.get("name"))
    if found:
        return found, "name-tail"
    sku = rec.get("sku")
    if sku and looks_like_model(sku) and _sku_is_model(str(sku)):
        return str(sku).strip(), "sku"
    found = _from_name_model_token(rec.get("name"))
    if found:
        return found, "name-model"
    found = _from_name_token(rec.get("name"))
    if found:
        return found, "name-token"
    return None, None


def extract_specs(rec):
    """Capacity / storage / wattage / colour, taken from the text the store publishes.

    The product URL slug is included because stores put the spec there and not in
    the name ("...-180-watt-..." vs "...-1800-watt-..."). It is never used for the
    model number.
    """
    slug = str(rec.get("url") or "").rstrip("/").split("/")[-1].replace("-", " ")
    text = " ".join(str(rec.get(k) or "") for k in ("name", "description")) + " " + slug
    specs = {}
    for key, pattern, unit in SPEC_PATTERNS:
        m = pattern.search(text)
        if m:
            value = m.group(1)
            specs[key] = "%s %s" % (value, unit)
            if key == "storage_gb":
                break
    for pattern in RAM_PATTERNS:
        m = pattern.search(text)
        if m:
            specs["ram_gb"] = "%s GB" % m.group(1)
            break
    for word, colour in COLOURS.items():
        if re.search(re.escape(word), text, re.I):
            specs["colour"] = colour
            break
    return specs


def storage_signature(specs):
    return specs.get("storage_gb", "")


def match_key(model_raw, specs):
    """Exact-match key: normalised model plus the storage signature when published."""
    if not model_raw:
        return None
    key = normalize_model(model_raw)
    storage = normalize_model(storage_signature(specs))
    return "%s|%s" % (key, storage) if storage else key


PUBLISHED_SOURCES = ("mpn", "description", "name-tail", "sku", "name-model")


def identity(rec):
    """Identity for one listing.

    A model found only as a marketing token inside the name (source "name-token",
    e.g. "A56") is kept for display but never used for matching: the store did not
    publish a model number, so the listing cannot be paired with anything.
    """
    model_raw, source = extract_model(rec)
    specs = extract_specs(rec)
    published = source in PUBLISHED_SOURCES
    return {
        "model_raw": model_raw,
        "model_source": source,
        "model_published": published,
        "model_key": normalize_model(model_raw) if model_raw else None,
        "specs": specs,
        "match_key": match_key(model_raw, specs) if published else None,
    }


def load_aliases(path=None):
    """Explicit, reviewable alias rules. Each rule names exact model strings."""
    path = path or os.path.join(config.SEED_DIR, "aliases.json")
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        rules = json.load(fh)
    out = []
    for rule in rules:
        models = [normalize_model(m) for m in rule.get("models", [])]
        if len(models) < 2 or not rule.get("canonical"):
            continue
        out.append({
            "id": rule.get("id") or "-".join(models),
            "models": models,
            "canonical": normalize_model(rule["canonical"]),
            "note": rule.get("note", ""),
            "evidence": rule.get("evidence", ""),
            "approved_by": rule.get("approved_by", ""),
        })
    return out


def alias_for(model_key, rules):
    if not model_key:
        return None
    for rule in rules:
        if model_key in rule["models"]:
            return rule
    return None


def group_key_for(model_raw, specs, rules):
    """Match key after applying an approved alias rule, plus the rule that applied."""
    base = match_key(model_raw, specs)
    if not base:
        return None, None
    model_key = normalize_model(model_raw)
    rule = alias_for(model_key, rules)
    if rule:
        storage = normalize_model(storage_signature(specs))
        key = "%s|%s" % (rule["canonical"], storage) if storage else rule["canonical"]
        return key, rule
    return base, None
