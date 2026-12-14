"""Installment / BNPL capture.

Two jobs:
  1. detect which BNPL providers a product page advertises;
  2. parse concrete plan numbers when the page carries them server-side, then
     compare total payable against the cash price.

Where a store only renders plans after interaction we say so, we never guess.
"""
import re

PROVIDERS = {
    "valu": [r"\bvalu\b", r"val\s?u", r"فاليو"],
    "souhoola": [r"souhoola", r"سهولة"],
    "aman": [r"\baman\b", r"أمان", r"امان للتقسيط"],
    "takseety": [r"takseety", r"تكسطيلي", r"تقسيطي"],
    "mylo": [r"\bmylo\b", r"مايلو"],
    "sympl": [r"sympl", r"سيمبل"],
    "contact": [r"\bcontact\b", r"كونتكت"],
    "bank": [r"\bcib\b", r"\bhdb\b", r"\bnbe\b", r"\bbanque\b", r"بنك"],
}
PROVIDER_LABELS = {
    "valu": "Valu", "souhoola": "Souhoola", "aman": "Aman", "takseety": "Takseety",
    "mylo": "Mylo (B.TECH)", "sympl": "Sympl", "contact": "Contact", "bank": "Bank installments",
}

MONEY = r"(\d[\d,\.]{0,9})"
MONTHLY_RE = re.compile(MONEY + r"\s*(?:جنيه|ج\.م|جنية|EGP|LE|L\.E\.)?\s*(?:/|\\|في|كل)\s*(?:شهر|شهرًا|شهرا)")
MONTHS_RE = re.compile(r"(\d{1,2})\s*(?:شهر|شهور|أشهر|اقساط|أقساط|قسط)")
DOWN_RE = re.compile(r"(?:مقدم|دفعة أولى|down\s*payment)[^\d]{0,12}" + MONEY)
TOTAL_RE = re.compile(r"(?:الإجمالي|اجمالى|إجمالى|المبلغ الكلي|total)[^\d]{0,20}" + MONEY)
INTEREST_WORDS = re.compile(r"بدون فوائد|بدون فوايد|interest[- ]free|0%\s*(?:interest|فائدة)|صفر فائدة")
INTEREST_CHARGED = re.compile(r"فوائد|فائدة|interest", re.I)


def _money(text):
    try:
        return float(str(text).replace(",", "").strip())
    except Exception:
        return None


def detect_providers(text):
    found = []
    low = text or ""
    for key, pats in PROVIDERS.items():
        if any(re.search(p, low, re.I) for p in pats):
            found.append(key)
    return found


def _window(text, start, end, pad=170):
    return text[max(0, start - pad): min(len(text), end + pad)]


def _segments(text):
    """Split plan copy into independent clauses so months/amounts are not cross-paired."""
    parts = re.split(r"[|\n\u2022]|\sأو\s|\sor\s|؛|;", text)
    return [p.strip() for p in parts if p.strip()]


def parse_plans(text, cash_price):
    """Extract plans written out in the page text.

    Each clause is parsed on its own: a monthly amount is only paired with the
    number of months stated in that same clause, and only attributed to a provider
    named in that clause. Anything else stays unattributed rather than guessed.
    """
    text = re.sub(r"\s+", " ", text or "")
    plans, notes = [], []
    seen = set()
    for clause in _segments(text):
        monthlies = list(MONTHLY_RE.finditer(clause))
        if not monthlies:
            continue
        months_hits = [(m.start(), int(m.group(1))) for m in MONTHS_RE.finditer(clause)
                       if 1 <= int(m.group(1)) <= 60]
        provider = None
        for key in detect_providers(clause):
            if key != "bank":
                provider = key
                break
        down = None
        dm = DOWN_RE.search(clause)
        if dm:
            down = _money(dm.group(1))
        claim_free = bool(INTEREST_WORDS.search(clause))
        total = None
        tm = TOTAL_RE.search(clause)
        if tm:
            total = _money(tm.group(1))
        for m in monthlies:
            monthly = _money(m.group(1))
            if not monthly or monthly <= 0:
                continue
            months = None
            if months_hits:
                before = [h for h in months_hits if h[0] < m.start()]
                pool = before or months_hits
                months = min(pool, key=lambda h: abs(m.start() - h[0]))[1]
            plan_total = total or (round(monthly * months + (down or 0), 2) if months else None)
            markup = None
            interest_free = None
            if plan_total and cash_price:
                markup = round((plan_total / cash_price - 1) * 100, 2)
                interest_free = markup <= 0.5
            key = (provider or "unattributed", months, monthly)
            if key in seen:
                continue
            seen.add(key)
            plans.append({
                "provider": provider or "unattributed",
                "months": months,
                "monthly": monthly,
                "down_payment": down,
                "total": plan_total,
                "markup_pct": markup,
                "interest_free": interest_free,
                "claims_interest_free": claim_free,
                "contradiction": bool(claim_free and interest_free is False),
                "evidence": clause[:240],
            })
    if not plans and INTEREST_WORDS.search(text):
        notes.append("page claims interest-free wording but no plan amounts")
    return plans, notes


def summarize(providers, plans, page_text):
    """Turn raw detection into the per-product installment status the CLI shows."""
    if plans:
        return "plans_parsed"
    if providers:
        return "providers_without_terms"
    if re.search(r"تقسيط|installment|قسط", page_text or "", re.I):
        return "mentioned_without_terms"
    return "none_detected"
