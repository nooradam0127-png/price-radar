"""Static configuration for the price radar."""
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(ROOT, "data")
CACHE_DIR = os.path.join(DATA_DIR, "cache")
DB_PATH = os.path.join(DATA_DIR, "price_radar.sqlite3")
SEED_DIR = os.path.join(ROOT, "seeds")

# Bot identity. Never impersonate a browser: sites that block this string are
# recorded as blocked rather than worked around.
CONTACT = os.environ.get("PR_CONTACT", "").strip()
USER_AGENT = "InstinctPriceRadarBot/0.1 (polite price monitor; respects robots.txt" + (
    "; contact: %s)" % CONTACT if CONTACT else ")"
)

# Politeness: one request per host every MIN_INTERVAL seconds -> 60 req/min,
# well under the 200/min ceiling in the brief.
MIN_INTERVAL = float(os.environ.get("PR_MIN_INTERVAL", "1.0"))
CACHE_TTL = int(os.environ.get("PR_CACHE_TTL", "21600"))          # 6h page cache
ROBOTS_TTL = int(os.environ.get("PR_ROBOTS_TTL", "86400"))        # 24h robots cache
SITEMAP_TTL = int(os.environ.get("PR_SITEMAP_TTL", "604800"))     # 7d sitemap cache
MAX_BYTES = int(os.environ.get("PR_MAX_BYTES", "62914560"))       # 60 MB per response
# A store search API that answers 429 gets one retry after this pause, then we stop.
SEARCH_BACKOFF = int(os.environ.get("PR_SEARCH_BACKOFF", "45"))
SEARCH_TERMS = int(os.environ.get("PR_SEARCH_TERMS", "3"))         # search strings tried per store
TIMEOUT = int(os.environ.get("PR_TIMEOUT", "45"))

STORES = {
    "btech": {
        "name": "B.TECH",
        "base": "https://btech.com",
        "sitemap": "https://btech.com/sitemap.xml",
        "product_prefix": "/ar/p/",
    },
    "rayashop": {
        "name": "Raya Shop",
        "base": "https://www.rayashop.com",
        "sitemap": "https://www.rayashop.com/ar-sitemap.xml",
        "product_prefix": "/ar/",
        # The endpoint Raya's own front end calls for search and product data.
        # It is rate limited hard: back off and give up rather than retry.
        "graphql": "https://api-rayashop.global.ssl.fastly.net/graphql",
    },
    "elaraby": {
        "name": "Elaraby Group",
        "base": "https://www.elarabygroup.com",
        "graphql": "https://www.elarabygroup.com/graphql",
    },
}

# Local timezone for the daily snapshot bucket.
TZ = "Africa/Cairo"
