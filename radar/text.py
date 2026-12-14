"""Arabic-aware normalisation shared by the CLI and the search layer."""
import re
import unicodedata

AR_NORMALIZE = {
    "أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ئ": "ي", "ؤ": "و",
    "ة": "ه", "گ": "ك", "ڤ": "ف",
}
STOP = {"في", "من", "على", "مع", "the", "and", "for", "with", "سعر", "أفضل", "افضل",
        "اريد", "عايز", "محتاج"}


def norm_text(text):
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", str(text)).lower()
    for src, dst in AR_NORMALIZE.items():
        text = text.replace(src, dst)
    text = re.sub(r"[\u064b-\u0652\u0640]", "", text)
    text = re.sub(r"[\u200e\u200f\u061c]", "", text)
    text = re.sub(r"[^0-9a-z\u0600-\u06ff]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def tokens(text):
    return [t for t in norm_text(text).split() if len(t) > 1 and t not in STOP]


def score(needles, haystack):
    """How many of the query tokens appear in the candidate text."""
    hay = norm_text(haystack)
    return sum(1 for t in needles if t and t in hay)
