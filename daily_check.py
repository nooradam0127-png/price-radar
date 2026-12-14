"""Daily crawl + change report.

Crawls every tracked listing, then reports only what changed: a price move of 3%
or more at the same seller, a stock flip, a listing that failed, or a listing with
no readable price. Observation counts are distinct days, not crawl runs.
"""
import csv
import os
import sys

sys.path.insert(0, ".")
from radar import config, db, stores, verdict as verdict_mod
from radar.http import PoliteFetcher


def bootstrap_from_seeds(conn):
    """A clean machine has an empty database: load the tracked listings from seeds."""
    if conn.execute("SELECT COUNT(*) FROM products").fetchone()[0]:
        return 0
    path = os.path.join(config.SEED_DIR, "tracked.csv")
    if not os.path.exists(path):
        return 0
    limit = int(os.environ.get("PR_SEED_LIMIT", "0") or 0)
    added = 0
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            db.upsert_product(conn, {
                "store": row["store"], "url": row["url"], "name": row.get("name") or None,
                "model_raw": row.get("model_raw") or None,
                "model_key": row.get("model") or None,
                "model_source": row.get("model_source") or "description",
                "specs": {}, "match_key": None})
            added += 1
            if limit and added >= limit:
                break
    print("first run: loaded %d tracked listing(s) from %s" % (added, path))
    return added


def main():
    # A daily reading must be today's price, not a cached copy from earlier in the day.
    config.CACHE_TTL = int(__import__("os").environ.get("PR_CACHE_TTL", "0"))
    conn = db.connect(None)
    bootstrap_from_seeds(conn)

    def log(**kw):
        db.log_request(conn, **kw)

    fetcher = PoliteFetcher(log=log, min_interval=config.MIN_INTERVAL)
    rows = conn.execute("SELECT id, store, url FROM products ORDER BY store, id").fetchall()
    ok = failed = 0
    failures = []
    for row in rows:
        adapter = stores.adapter_for(row["url"], fetcher)
        try:
            rec = adapter.fetch_record(row["url"])
        except Exception as exc:
            failed += 1
            failures.append((row["store"], row["url"], str(exc)[:120]))
            continue
        if not rec:
            failed += 1
            failures.append((row["store"], row["url"], "page not readable"))
            continue
        if rec.get("price") is None:
            rec["availability"] = rec.get("availability") or "no_price"
        db.record_snapshot(conn, row["id"], rec)
        ok += 1

    now = db.now_local()
    print("crawl: %d listing(s) read, %d failed, %d HTTP requests" % (ok, failed, fetcher.requests))
    for store, url, why in failures:
        print("  FAILED %-9s %s (%s)" % (store, url, why))

    print("")
    print("changes since the previous reading (same seller only):")
    changes = 0
    for row in conn.execute(
            "SELECT id, store, model_raw, url FROM products ORDER BY store, id").fetchall():
        snaps = conn.execute(
            "SELECT day, captured_at, price, availability FROM snapshots WHERE product_id=?"
            " ORDER BY captured_at", (row["id"],)).fetchall()
        analysis = verdict_mod.analyze(conn, row["id"], now)
        label = "%-9s %-22s" % (row["store"], (row["model_raw"] or "-")[:22])
        if len(snaps) < 2:
            continue
        last, prev = snaps[-1], snaps[-2]
        notes = []
        money = lambda v: "{:,.0f}".format(v or 0)
        sellers = analysis.get("sellers") or []
        # 1) a seller's own price moving: the only thing that counts as a price change
        for seller in analysis.get("same_seller_moves") or []:
            if seller["change_pct"] is not None and abs(seller["change_pct"]) >= 3:
                notes.append("%s moved its own price %s -> %s EGP (%+.1f%%)" % (
                    seller["seller"], money(seller["prev_price"]), money(seller["last_price"]),
                    seller["change_pct"]))
        # 2) a seller's own stock flipping
        for seller in sellers:
            if seller["prev_in_stock"] is None:
                continue
            if bool(seller["prev_in_stock"]) != bool(seller["in_stock"]):
                notes.append("%s stock %s -> %s" % (
                    seller["seller"], "in" if seller["prev_in_stock"] else "out",
                    "in" if seller["in_stock"] else "out"))
        # 3) the page leading with a different seller: a hand-off, never a price move
        if analysis.get("seller_changed_recent"):
            notes.append("the page now leads with %s instead of %s (a hand-off between sellers,"
                         " not a price move)" % (analysis["seller_last"], analysis["seller_prev"]))
        if not sellers and last["price"] and prev["price"]:
            move = (last["price"] / prev["price"] - 1) * 100
            if abs(move) >= 3:
                notes.append("price %s -> %s EGP (%+.1f%%)" % (
                    money(prev["price"]), money(last["price"]), move))
        if not sellers and (last["availability"] or "") != (prev["availability"] or ""):
            notes.append("stock %s -> %s" % (prev["availability"], last["availability"]))
        # 4) the listing stopped being buyable today (not a listing that was already out)
        if (analysis.get("not_buyable") and (prev["availability"] or "") != "out_of_stock"
                and not any("stock" in note for note in notes)):
            notes.append("no buyable offer at the last reading (out of stock)")
        if notes:
            changes += 1
            print("  %s %s  [%d observation(s)]" % (label, "; ".join(notes), analysis["observations"]))
    if not changes:
        print("  none: no price moved 3% or more and no stock changed")

    print("")
    print("observation counts behind the verdicts:")
    thin = conn.execute(
        "SELECT COUNT(*) FROM (SELECT product_id, COUNT(*) n FROM snapshots GROUP BY product_id"
        " HAVING n < 7)").fetchone()[0]
    total = conn.execute("SELECT COUNT(DISTINCT product_id) FROM snapshots").fetchone()[0]
    print("  %d of %d listings have fewer than 7 distinct observations, so no discount verdict is"
          " possible yet; readings arrive once per crawl, so a change is seen up to about 24 hours"
          " after it happens." % (thin, total))
    conn.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
