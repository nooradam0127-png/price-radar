"""SQLite store: one price snapshot per product per day."""
import os
import sqlite3
from datetime import datetime
from zoneinfo import ZoneInfo

from . import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS stores(
  slug TEXT PRIMARY KEY, name TEXT, base TEXT);

CREATE TABLE IF NOT EXISTS products(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  store TEXT NOT NULL,
  url TEXT NOT NULL,
  store_sku TEXT,
  name TEXT,
  brand TEXT,
  model TEXT,
  model_key TEXT,
  model_raw TEXT,
  model_source TEXT,
  specs TEXT,
  match_key TEXT,
  category TEXT,
  first_seen TEXT,
  last_seen TEXT,
  UNIQUE(store, url));
CREATE INDEX IF NOT EXISTS ix_products_model_key ON products(model_key);
CREATE INDEX IF NOT EXISTS ix_products_store ON products(store);

CREATE TABLE IF NOT EXISTS snapshots(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id INTEGER NOT NULL,
  day TEXT NOT NULL,
  captured_at TEXT NOT NULL,
  price REAL,
  regular_price REAL,
  currency TEXT,
  availability TEXT,
  UNIQUE(product_id, day));

CREATE TABLE IF NOT EXISTS installment_plans(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  product_id INTEGER NOT NULL,
  day TEXT NOT NULL,
  provider TEXT,
  months INTEGER,
  monthly REAL,
  down_payment REAL,
  total REAL,
  cash_price REAL,
  markup_pct REAL,
  interest_free INTEGER,
  status TEXT,
  evidence TEXT,
  UNIQUE(product_id, day, provider, months, monthly));

CREATE TABLE IF NOT EXISTS offer_terms(
  product_id INTEGER NOT NULL,
  day TEXT NOT NULL,
  captured_at TEXT,
  seller TEXT,
  seller_type TEXT,
  seller_detail TEXT,
  fulfiller TEXT,
  warranty TEXT,
  warranty_provider TEXT,
  delivery TEXT,
  delivery_cost TEXT,
  other_offers TEXT,
  evidence TEXT,
  PRIMARY KEY(product_id, day));

CREATE TABLE IF NOT EXISTS listing_offers(
  product_id INTEGER NOT NULL,
  day TEXT NOT NULL,
  captured_at TEXT,
  seller TEXT NOT NULL,
  seller_type TEXT,
  fulfiller TEXT,
  warranty TEXT,
  price REAL,
  in_stock INTEGER,
  is_first_party INTEGER,
  is_headline INTEGER,
  offer_id TEXT,
  offers_count INTEGER,
  lowest_other_price REAL,
  PRIMARY KEY(product_id, day, seller));
CREATE INDEX IF NOT EXISTS ix_listing_offers_product ON listing_offers(product_id);

CREATE TABLE IF NOT EXISTS capabilities(
  store TEXT NOT NULL,
  key TEXT NOT NULL,
  value TEXT NOT NULL,
  source_url TEXT,
  observed_at TEXT,
  PRIMARY KEY(store, key));

CREATE TABLE IF NOT EXISTS crawl_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ts TEXT, store TEXT, url TEXT, status INTEGER, nbytes INTEGER,
  robots_ok INTEGER, note TEXT);
"""


def _migrate(conn):
    have = {row["name"] for row in conn.execute("PRAGMA table_info(products)")}
    for column in ("model_raw", "model_source", "specs", "match_key"):
        if column not in have:
            conn.execute("ALTER TABLE products ADD COLUMN %s TEXT" % column)
    conn.commit()


def now_local():
    return datetime.now(ZoneInfo(config.TZ))


def connect(path=None):
    path = path or config.DB_PATH
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    _migrate(conn)
    for slug, meta in config.STORES.items():
        conn.execute("INSERT OR REPLACE INTO stores(slug,name,base) VALUES(?,?,?)",
                     (slug, meta["name"], meta["base"]))
    conn.commit()
    return conn


def log_request(conn, store=None, url=None, status=None, nbytes=None, robots_ok=1, note=""):
    conn.execute(
        "INSERT INTO crawl_log(ts,store,url,status,nbytes,robots_ok,note) VALUES(?,?,?,?,?,?,?)",
        (now_local().isoformat(timespec="seconds"), store, url, status, nbytes, robots_ok, note))
    conn.commit()


def upsert_product(conn, rec):
    ts = now_local().isoformat(timespec="seconds")
    row = conn.execute("SELECT id FROM products WHERE store=? AND url=?",
                       (rec["store"], rec["url"])).fetchone()
    model = rec.get("model_key")
    import json as _json
    fields = (rec.get("model_raw"), rec.get("model_source"),
              _json.dumps(rec.get("specs") or {}, ensure_ascii=False), rec.get("match_key"))
    if row:
        pid = row["id"]
        conn.execute(
            "UPDATE products SET store_sku=COALESCE(?,store_sku), name=?, brand=?, model_key=?,"
            " model_raw=?, model_source=?, specs=?, match_key=?, last_seen=? WHERE id=?",
            (rec.get("sku"), rec.get("name"), rec.get("brand"), model) + fields + (ts, pid))
    else:
        cur = conn.execute(
            "INSERT INTO products(store,url,store_sku,name,brand,model,model_key,model_raw,"
            "model_source,specs,match_key,category,first_seen,last_seen)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (rec["store"], rec["url"], rec.get("sku"), rec.get("name"), rec.get("brand"),
             model, model) + fields + (rec.get("category"), ts, ts))
        pid = cur.lastrowid
    conn.commit()
    return pid


def record_offer_terms(conn, product_id, rec):
    """Store the offer terms published on the listing, for that day."""
    offer = rec.get("offer") or {}
    if not offer:
        return
    now = now_local()
    conn.execute(
        "INSERT OR REPLACE INTO offer_terms(product_id,day,captured_at,seller,seller_type,"
        "seller_detail,fulfiller,warranty,warranty_provider,delivery,delivery_cost,other_offers,"
        "evidence) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (product_id, now.strftime("%Y-%m-%d"), now.isoformat(timespec="seconds"),
         offer.get("seller"), offer.get("seller_type"), offer.get("seller_detail"),
         offer.get("fulfiller"), offer.get("warranty"), offer.get("warranty_provider"),
         offer.get("delivery"), offer.get("delivery_cost"), offer.get("other_offers"),
         "; ".join(offer.get("evidence") or [])))


def latest_offers(conn, product_ids):
    """Most recent offer terms per product id."""
    if not product_ids:
        return {}
    rows = conn.execute(
        "SELECT o.* FROM offer_terms o JOIN ("
        "  SELECT product_id, MAX(day) AS day FROM offer_terms WHERE product_id IN (%s)"
        "  GROUP BY product_id) last ON last.product_id=o.product_id AND last.day=o.day"
        % ",".join("?" * len(product_ids)), list(product_ids)).fetchall()
    return {row["product_id"]: dict(row) for row in rows}


def record_listing_offers(conn, product_id, rec):
    """One row per seller seen on this listing today.

    B.TECH publishes a single headline offer per page and hides the rest behind a
    dialog, so what arrives here is the offer the page actually showed us. Keeping
    it per seller is what lets a seller be compared with its own past.
    """
    offer = rec.get("offer") or {}
    seller = (offer.get("seller") or "").strip()
    if not seller or seller == "not stated":
        return
    now = now_local()
    in_stock = offer.get("in_stock")
    if in_stock is None:
        in_stock = (rec.get("availability") or "") != "out_of_stock"
    first_party = (offer.get("seller_type") or "").startswith("first party")
    conn.execute(
        "INSERT OR REPLACE INTO listing_offers(product_id,day,captured_at,seller,seller_type,"
        "fulfiller,warranty,price,in_stock,is_first_party,is_headline,offer_id,offers_count,"
        "lowest_other_price) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (product_id, now.strftime("%Y-%m-%d"), now.isoformat(timespec="seconds"), seller,
         offer.get("seller_type"), offer.get("fulfiller"), offer.get("warranty"),
         rec.get("price"), 1 if in_stock else 0, 1 if first_party else 0, 1,
         offer.get("offer_id"), offer.get("offers_count"), offer.get("lowest_other_price")))


def record_snapshot(conn, product_id, rec):
    now = now_local()
    day = now.strftime("%Y-%m-%d")
    conn.execute(
        "INSERT INTO snapshots(product_id,day,captured_at,price,regular_price,currency,availability)"
        " VALUES(?,?,?,?,?,?,?)"
        " ON CONFLICT(product_id,day) DO UPDATE SET"
        " captured_at=excluded.captured_at, price=excluded.price,"
        " regular_price=COALESCE(excluded.regular_price, regular_price),"
        " availability=excluded.availability",
        (product_id, day, now.isoformat(timespec="seconds"), rec.get("price"),
         rec.get("list_price"), rec.get("currency") or "EGP", rec.get("availability")))
    record_offer_terms(conn, product_id, rec)
    record_listing_offers(conn, product_id, rec)
    conn.execute("DELETE FROM installment_plans WHERE product_id=? AND day=?", (product_id, day))
    if rec.get("plans"):
        for plan in rec["plans"]:
            conn.execute(
                "INSERT OR REPLACE INTO installment_plans(product_id,day,provider,months,monthly,"
                "down_payment,total,cash_price,markup_pct,interest_free,status,evidence)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (product_id, day, plan.get("provider"), plan.get("months"), plan.get("monthly"),
                 plan.get("down_payment"), plan.get("total"), rec.get("price"),
                 plan.get("markup_pct"),
                 None if plan.get("interest_free") is None else int(bool(plan["interest_free"])),
                 "parsed", plan.get("evidence")))
    else:
        conn.execute(
            "INSERT OR REPLACE INTO installment_plans(product_id,day,provider,months,monthly,"
            "down_payment,total,cash_price,markup_pct,interest_free,status,evidence)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (product_id, day, ",".join(rec.get("providers") or []) or None, None, None, None,
             None, rec.get("price"), None, None, rec.get("installment_status") or "unknown",
             "; ".join(rec.get("installment_notes") or [])[:400] or None))
    conn.commit()


def set_capability(conn, store, key, value, source_url=None):
    conn.execute(
        "INSERT OR REPLACE INTO capabilities(store,key,value,source_url,observed_at) VALUES(?,?,?,?,?)",
        (store, key, value, source_url, now_local().isoformat(timespec="seconds")))
    conn.commit()


def capabilities(conn, store=None):
    if store:
        return conn.execute("SELECT * FROM capabilities WHERE store=? ORDER BY key", (store,)).fetchall()
    return conn.execute("SELECT * FROM capabilities ORDER BY store, key").fetchall()
