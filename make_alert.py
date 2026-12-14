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
    """The same four rules the crawl's change report prints, kept in step with it."""
    events = []
    products = conn.execute(
        "SELECT id, store, url, model_raw, name FROM products ORDER BY store, id").fetchall()
    for row in products:
        analysis = verdict_mod.analyze(conn, row["id"], now)
        model = row["model_raw"] or row["name"] or "-"
        snaps = conn.execute(
            "SELECT day, captured_at, price, availability FROM snapshots"
            " WHERE product_id=? ORDER BY captured_at", (row["id"],)).fetchall()
        if len(snaps) < 2:
            continue
        last, prev = snaps[-1], snaps[-2]
        sellers = analysis.get("sellers") or []
        found = []
        for seller in analysis.get("same_seller_moves") or []:
            pct = seller.get("change_pct")
            if pct is None or abs(pct) < 3:
                continue
            found.append((seller["seller"], "price moved %+.1f%% at the same seller" % pct,
                          seller.get("prev_price"), seller.get("last_price"),
                          seller.get("in_stock")))
        for seller in sellers:
            if seller.get("prev_in_stock") is None:
                continue
            if bool(seller["prev_in_stock"]) == bool(seller["in_stock"]):
                continue
            found.append((seller["seller"], "stock changed", seller.get("prev_price"),
                          seller.get("last_price"), seller["in_stock"]))
        if not sellers and last["price"] and prev["price"]:
            move = (last["price"] / prev["price"] - 1) * 100
            if abs(move) >= 3:
                found.append(("-", "price moved %+.1f%%" % move, prev["price"],
                              last["price"], last["availability"] != "out_of_stock"))
        if not sellers and (last["availability"] or "") != (prev["availability"] or ""):
            found.append(("-", "stock changed", prev["price"], last["price"],
                          last["availability"] != "out_of_stock"))
        if (analysis.get("not_buyable") and (prev["availability"] or "") != "out_of_stock"
                and not any("stock" in what for _, what, _, _, _ in found)):
            found.append(("-", "no buyable offer at this reading", prev["price"],
                          last["price"], False))
        for seller, what, old, new, in_stock in found:
            events.append({"store": row["store"], "model": model, "seller": seller,
                           "what": what, "old": old, "new": new,
                           "in_stock": in_stock, "url": row["url"]})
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
