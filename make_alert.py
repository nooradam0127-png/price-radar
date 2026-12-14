"""Write one short markdown alert per run when the price log actually changed.

A change here is the same thing the crawl's change report prints: a seller moving its
own price 3% or more, or a seller's own stock flipping. When nothing changed, no file
is written at all, so an empty alerts/ folder means a quiet hour.

An identical alert (same store, model, seller and numbers) is not written twice within
24 hours, so one real move produces one file rather than one per hourly run.
"""
import datetime
import hashlib
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from radar import db, verdict as verdict_mod

ROOT = os.path.dirname(os.path.abspath(__file__))
ALERT_DIR = os.path.join(ROOT, "alerts")
DEDUPE_HOURS = 24


def money(value):
    return "{:,.0f} EGP".format(value) if value else "unknown"


def collect(conn, now):
    events = []
    products = conn.execute(
        "SELECT id, store, url, model_raw, name FROM products ORDER BY store, id").fetchall()
    for row in products:
        analysis = verdict_mod.analyze(conn, row["id"], now)
        model = row["model_raw"] or row["name"] or "-"
        for seller in analysis.get("same_seller_moves") or []:
            pct = seller.get("change_pct")
            if pct is None or abs(pct) < 3:
                continue
            events.append({
                "store": row["store"], "model": model, "seller": seller["seller"],
                "what": "price moved %+.1f%% at the same seller" % pct,
                "old": seller.get("prev_price"), "new": seller.get("last_price"),
                "in_stock": seller.get("in_stock"), "url": row["url"],
            })
        for seller in analysis.get("sellers") or []:
            if seller.get("prev_in_stock") is None:
                continue
            if bool(seller["prev_in_stock"]) == bool(seller["in_stock"]):
                continue
            events.append({
                "store": row["store"], "model": model, "seller": seller["seller"],
                "what": "stock changed", "old": seller.get("prev_price"),
                "new": seller.get("last_price"), "in_stock": seller["in_stock"],
                "url": row["url"],
            })
    return events


def fingerprint(events):
    body = "\n".join(sorted(
        "%s|%s|%s|%s|%s|%s" % (e["store"], e["model"], e["seller"], e["what"], e["old"], e["new"])
        for e in events))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:16]


def already_written(stamp_now, print_fp):
    if not os.path.isdir(ALERT_DIR):
        return None
    cutoff = stamp_now - datetime.timedelta(hours=DEDUPE_HOURS)
    for name in sorted(os.listdir(ALERT_DIR), reverse=True):
        if not re.match(r"^\d{8}T\d{6}Z\.md$", name):
            continue
        try:
            when = datetime.datetime.strptime(name[:15], "%Y%m%dT%H%M%S").replace(
                tzinfo=datetime.timezone.utc)
        except ValueError:
            continue
        if when < cutoff:
            continue
        with open(os.path.join(ALERT_DIR, name), encoding="utf-8") as handle:
            head = handle.read(400)
        match = re.search(r"fingerprint: ([0-9a-f]{16})", head)
        if match and match.group(1) == print_fp:
            return name
    return None


def main():
    conn = db.connect(None)
    now = db.now_local()
    events = collect(conn, now)
    conn.close()
    if not events:
        print("alerts: no change, no file written")
        return 0
    stamp = datetime.datetime.now(datetime.timezone.utc)
    fp = fingerprint(events)
    previous = already_written(stamp, fp)
    if previous:
        print("alerts: same change already recorded in %s, no new file" % previous)
        return 0
    os.makedirs(ALERT_DIR, exist_ok=True)
    name = stamp.strftime("%Y%m%dT%H%M%SZ") + ".md"
    path = os.path.join(ALERT_DIR, name)
    lines = [
        "# Price alert",
        "",
        "crawl time: %s (UTC %s)" % (now.isoformat(timespec="seconds"),
                                     stamp.strftime("%Y-%m-%dT%H:%M:%SZ")),
        "fingerprint: %s" % fp,
        "",
        "| store | model | seller | what changed | old price | new price | in stock |",
        "|---|---|---|---|---|---|---|",
    ]
    for event in events:
        lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
            event["store"], event["model"], event["seller"], event["what"],
            money(event["old"]), money(event["new"]),
            "yes" if event["in_stock"] else "no"))
    lines += [
        "",
        "Prices are the prices the store published at that reading. A change is only",
        "reported for the same seller: a page that switches between sellers is not a",
        "price move.",
    ]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines) + "\n")
    print("alerts: wrote %s (%d change(s))" % (name, len(events)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
