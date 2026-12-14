"""Command line interface for the price radar."""
import argparse
import json
import os
import re
import sys
import unicodedata

from . import compare, config, db, identity, offers as offers_mod, parse, search, stores, verdict as verdict_mod
from .http import PoliteFetcher
from .text import norm_text, tokens


def fmt_money(value):
    if value is None:
        return "-"
    return "{:,.0f}".format(value)


def cmd_init(args):
    conn = db.connect(args.db)
    slugs = [r["slug"] for r in conn.execute("SELECT slug FROM stores")]
    print("initialised database at %s" % (args.db or config.DB_PATH))
    print("stores:", ", ".join(slugs))
    return 0


def _make_fetcher(conn):
    def log(**kw):
        db.log_request(conn, **kw)
    return PoliteFetcher(log=log, min_interval=config.MIN_INTERVAL)


def _store_record(conn, rec):
    pid = db.upsert_product(conn, rec)
    db.record_snapshot(conn, pid, rec)
    return pid


def cmd_crawl(args):
    conn = db.connect(args.db)
    fetcher = _make_fetcher(conn)
    urls = list(args.url or [])
    if args.keyword:
        targets = [args.store] if args.store else list(config.STORES)
        for slug in targets:
            cands, notes = search.discover(slug, args.keyword, fetcher, limit=args.limit)
            print("[%s] discovered %d candidate(s) for %r" % (slug, len(cands), args.keyword))
            for note in notes:
                print("  note: %s" % note)
            for cand in cands:
                print("  candidate %-28s %9s EGP  %-12s %s" % (
                    (cand["model_raw"] or "-")[:28], fmt_money(cand["price"]),
                    cand["availability"] or "-", cand["url"]))
            urls.extend(c["url"] for c in cands)
    elif args.store:
        adapter = stores.adapter_for(args.store, fetcher)
        found = adapter.discover(keyword=None, limit=args.limit)
        print("[%s] listed %d known url(s)" % (args.store, len(found)))
        urls.extend(found)
    if not urls:
        print("nothing to crawl: pass --store, --keyword or --url")
        return 2
    ok = fail = 0
    seen = set()
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        adapter = stores.adapter_for(url, fetcher)
        try:
            rec = adapter.fetch_record(url)
        except Exception as exc:
            fail += 1
            print("  FAIL %s (%s)" % (url, exc))
            continue
        if not rec:
            fail += 1
            print("  FAIL %s (page not readable)" % url)
            continue
        if rec.get("price") is None:
            rec["availability"] = rec.get("availability") or "no_price"
            _store_record(conn, rec)
            ok += 1
            print("  ok  %-9s no readable price  %-11s %-28s %s (stored: the listing exists but"
                  " publishes no price)" % (rec["store"], rec.get("availability") or "-",
                                            (rec.get("installment_status") or "-"),
                                            (rec.get("name") or "")[:40]))
            continue
        _store_record(conn, rec)
        ok += 1
        print("  ok  %-9s %9.0f EGP  %-11s %-28s %s" % (
            rec["store"], rec["price"], rec.get("availability") or "-",
            (rec.get("installment_status") or "-"), (rec.get("name") or "")[:58]))
    _update_capabilities(conn)
    print("crawled %d product page(s), %d failed, %d HTTP requests made"
          % (ok, fail, fetcher.requests))
    return 0


def _catalog_candidates(conn, query, extra_ids=()):
    """Catalog products for a query: everything just discovered, plus token hits."""
    query_tokens = tokens(query)
    rows = conn.execute(
        "SELECT id, store, url, name, brand, model_raw, model_source, match_key, specs"
        " FROM products").fetchall()
    extra = set(extra_ids)
    picked, scored = [], []
    for row in rows:
        product = _row_product(row)
        if row["id"] in extra:
            picked.append(product)
            continue
        hay = norm_text((row["name"] or "") + " " + (row["model_raw"] or ""))
        hit = sum(1 for token in query_tokens if token in hay)
        if hit:
            scored.append((hit, product))
    scored.sort(key=lambda pair: -pair[0])
    taken = {p["id"] for p in picked}
    merged = picked + [p for _, p in scored if p["id"] not in taken]
    merged = merged[:14]
    terms = db.latest_offers(conn, [p["id"] for p in merged])
    for product in merged:
        product["offer"] = terms.get(product["id"]) or {}
    return merged


def _discover_and_crawl(conn, fetcher, query, per_store):
    """Ask each store's own search, then read the candidate product pages."""
    crawled, notes = [], []
    for slug in config.STORES:
        cands, store_notes = search.discover(slug, query, fetcher, limit=per_store)
        notes.extend("[%s] %s" % (slug, note) for note in store_notes)
        print("  [%s] discovered %d candidate(s)" % (slug, len(cands)))
        for cand in cands:
            adapter = stores.adapter_for(cand["url"], fetcher)
            try:
                rec = adapter.fetch_record(cand["url"])
            except Exception as exc:
                print("    skip %s (%s)" % (cand["url"], exc))
                continue
            if not rec:
                print("    skip %s (page not readable)" % cand["url"])
                continue
            if rec.get("price") is None:
                rec["availability"] = rec.get("availability") or "no_price"
                crawled.append(_store_record(conn, rec))
                print("    read %-9s no readable price  %-12s %s" % (
                    rec["store"], rec.get("availability") or "-", cand["url"]))
                continue
            crawled.append(_store_record(conn, rec))
            print("    read %-9s %9s EGP  %-12s %-26s %s" % (
                rec["store"], fmt_money(rec["price"]), rec.get("availability") or "-",
                (rec.get("model_raw") or "-")[:26], cand["url"]))
    _update_capabilities(conn)
    return crawled, notes


def _update_capabilities(conn):
    rows = conn.execute(
        "SELECT p.store AS store, ip.status AS status, COUNT(*) AS n FROM installment_plans ip"
        " JOIN products p ON p.id=ip.product_id GROUP BY p.store, ip.status").fetchall()
    per_store = {}
    for r in rows:
        per_store.setdefault(r["store"], {})[r["status"]] = r["n"]
    for slug, statuses in per_store.items():
        summary = ", ".join("%s=%d" % (k, v) for k, v in sorted(statuses.items()))
        db.set_capability(conn, slug, "installment_status_counts", summary)


def _row_product(row):
    import json as _json
    try:
        specs = _json.loads(row["specs"] or "{}")
    except Exception:
        specs = {}
    return {
        "id": row["id"], "store": row["store"], "url": row["url"], "name": row["name"],
        "model_raw": row["model_raw"], "model_source": row["model_source"],
        "match_key": row["match_key"], "specs": specs,
        "model_key": parse.normalize_key(row["model_raw"]) if row["model_raw"] else None,
    }


def _spec_text(specs):
    order = ("capacity_kg", "capacity_l", "storage_gb", "ram_gb", "watts", "colour")
    parts = [specs[k] for k in order if specs.get(k)]
    return ", ".join(parts) or "-"


def _price_state(analysis):
    """How a price should be described: one reading is not a current price."""
    count = analysis.get("observations") or 0
    if count == 1:
        return "single observation, not re-read since"
    if count == 0:
        return "no readable price"
    return "%d observations" % count


def _listing_label(product):
    """Short id for one listing, so two listings at one store stay distinguishable."""
    url = product.get("url") or ""
    tail = search.url_tail(url)
    if tail:
        return tail[-22:]
    return "uuid " + url.rstrip("/")[-8:]


def _fmt_ts(value):
    if not value:
        return "-"
    try:
        from datetime import datetime
        return datetime.fromisoformat(value).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return str(value)[:16]


def _installment_line(plans):
    """Installment total: verified, partial, or unknown. Never a monthly figure alone."""
    parsed = [p for p in plans if p.get("status") == "parsed"]
    if parsed:
        parts = []
        for plan in parsed:
            parts.append("%s %s months x %s EGP%s = %s EGP, arithmetic %+.2f%% vs cash" % (
                plan.get("provider"), plan.get("months"), fmt_money(plan.get("monthly")),
                (" + %s upfront" % fmt_money(plan.get("down_payment"))) if plan.get("down_payment") else "",
                fmt_money(plan.get("total")), plan.get("markup_pct") or 0.0))
        return "partial (not verified)", "; ".join(parts) + "; mandatory fees not confirmed"
    providers = [p.get("provider") for p in plans if p.get("provider")]
    names = ", ".join(sorted({n for p in providers for n in p.split(",") if n}))
    status = plans[0].get("status") if plans else "no data"
    detail = {
        "providers_without_terms": "providers advertised: %s; plan amounts are loaded after interaction" % (names or "-"),
        "not_readable": "product page not readable by this client; no installment data",
        "none_detected": "no installment block found on the page",
        "mentioned_without_terms": "installments mentioned but no amounts in the page",
    }.get(status, "no installment data (%s)" % status)
    return "unknown", detail


def _print_offers(conn, comparable, excluded, rule, args_text, now, want_json):
    offers = []
    for product in comparable:
        analysis = verdict_mod.analyze(conn, product["id"], now)
        plans = conn.execute(
            "SELECT provider, months, monthly, down_payment, total, markup_pct, interest_free, status"
            " FROM installment_plans WHERE product_id=?"
            " AND day=(SELECT MAX(day) FROM installment_plans WHERE product_id=?)",
            (product["id"], product["id"])).fetchall()
        merged = {}
        for plan in plans:
            key = plan["status"]
            if key not in merged:
                merged[key] = dict(plan)
            elif plan["provider"] and plan["provider"] not in (merged[key]["provider"] or ""):
                merged[key]["provider"] = ",".join(
                    x for x in [(merged[key]["provider"] or ""), plan["provider"]] if x)
        offers.append({"product": product, "analysis": analysis, "plans": list(merged.values())})

    ranked = sorted(offers, key=lambda o: o["analysis"].get("current") or 1e12)

    print("")
    print("LOWEST OF THE LISTINGS CHECKED")
    header = "  %-10s %-13s %-24s %10s %-12s %s" % (
        "store", "model", "variant / specs", "last read", "stock", "read at (local)")
    print(header)
    print("  " + "-" * (len(header) - 2))
    single = False
    for offer in ranked:
        a = offer["analysis"]
        if a.get("observations") == 1:
            single = True
        print("  %-10s %-13s %-24s %10s %-12s %s%s" % (
            offer["product"]["store"], offer["product"]["model_raw"] or "-",
            _spec_text(offer["product"]["specs"])[:24], fmt_money(a.get("current")),
            (a.get("availability") or "-")[:12], _fmt_ts(a.get("last_read")),
            "*" if a.get("observations") == 1 else ""))
    if single:
        print("  * one reading only: a price we have read once, at the timestamp shown, not a"
              " confirmed current price")
    priced = [o for o in ranked if o["analysis"].get("current")]
    in_stock = [o for o in priced if (o["analysis"].get("availability") or "in_stock") != "out_of_stock"]
    pool = in_stock or priced
    if pool:
        low = min(pool, key=lambda o: o["analysis"]["current"])
        print("  -> lowest of the %d listings checked: %s %s, %s EGP as last read %s, %s, %s" % (
            len(priced), low["product"]["store"], low["product"]["model_raw"],
            fmt_money(low["analysis"]["current"]), _fmt_ts(low["analysis"].get("last_read")),
            low["analysis"].get("availability") or "unknown stock",
            _price_state(low["analysis"])))
        print("     %s" % low["product"]["url"])
        cheapest_any = min(priced, key=lambda o: o["analysis"]["current"])
        if in_stock and cheapest_any is not low:
            print("     note: %s is %s EGP but out of stock, so not buyable at that price" % (
                cheapest_any["product"]["store"], fmt_money(cheapest_any["analysis"]["current"])))
        if (low["analysis"].get("availability") or "") == "out_of_stock":
            print("     -> not buyable: nothing in stock was priced in this query, so the cheapest")
            print("        number above is a listing price without a buyable offer behind it")
    print("  -> not a buyability claim: delivery cost and any mandatory fees were not checked")
    if len({(o["product"].get("offer") or {}).get("seller") for o in pool}) > 1:
        print("  -> these listings have different sellers or terms (see OFFER TERMS below), so the")
        print("     lowest price is not automatically the better buy")
    if len({o["product"]["store"] for o in pool}) < 2 and pool:
        print("  -> every listing above is from one store, so this is not a cross-store comparison")

    groups = compare.same_model_offers([o["product"] for o in offers])
    for group in groups:
        print("")
        if group["kind"] == "duplicate":
            print("SAME MODEL, DUPLICATE LISTINGS (same seller, fulfiller, warranty and delivery)")
        else:
            print("SAME MODEL, SEPARATE OFFERS (terms differ, so neither replaces the other)")
            print("  terms that differ: %s" % ", ".join(sorted({d[0] for d in group["differences"]})))
        for row in group["rows"]:
            analysis = verdict_mod.analyze(conn, row["id"], now)
            print("  %-10s %9s EGP  %-12s read %s%s" % (
                row["store"], fmt_money(analysis.get("current")),
                (analysis.get("availability") or "-")[:12], _fmt_ts(analysis.get("last_read")),
                "  (single observation)" if analysis.get("observations") == 1 else ""))
            print("      %s" % offers_mod.describe(row.get("offer")))
            print("      %s" % row["url"])
        if group["kind"] == "duplicate":
            print("  -> duplicates share every published term, so the cheaper one is the same offer")
        else:
            print("  -> the cheaper listing is not automatically the better buy: the warranty,")
            print("     seller or delivery terms above are different, and the user picks which matters")

    print("")
    print("EVERY OFFER THE STORE PUBLISHES FOR THIS LISTING (one row per seller we have read)")
    for offer in ranked:
        a = offer["analysis"]
        raw = offer["product"].get("offer") or {}
        label = _listing_label(offer["product"])
        store = offer["product"]["store"]
        sellers = a.get("sellers") or []
        if not sellers:
            print("  %-10s %-22s the page publishes no seller, so there is no per-seller view"
                  % (store, label))
            continue
        for s in sorted(sellers, key=lambda x: (not x.get("in_stock"), x.get("last_price") or 0)):
            terms = []
            if s.get("warranty") and s["warranty"] != offers_mod.NOT_STATED:
                terms.append("warranty %s" % s["warranty"])
            if s.get("fulfiller") and s["fulfiller"] != offers_mod.NOT_STATED:
                terms.append("fulfilled by %s" % s["fulfiller"])
            print("  %-10s %-22s %-26s %9s EGP  %-28s %d reading(s), last read %s" % (
                store, label, s["seller"][:26], fmt_money(s["last_price"]),
                "in stock" if s["in_stock"] else "NOT BUYABLE (out of stock)",
                s["readings"], _fmt_ts(s["last_read"])))
            if terms:
                print("  %-10s %-22s %-26s %s" % ("", "", "", ", ".join(terms)))
        if raw.get("offers_count"):
            low_other = raw.get("lowest_other_price")
            print("      the page says %d offer(s) exist on this model%s" % (
                raw["offers_count"],
                "" if not low_other else "; lowest other price %s EGP" % fmt_money(low_other)))
            print("      the other sellers are named only inside a dialog the page does not publish")
            print("      to this client, so they are counted here and not attributed to anyone")
        if a.get("store_own_price"):
            print("      store's own price (first party %s): %s EGP read %s" % (
                a.get("store_own_seller"), fmt_money(a["store_own_price"]),
                _fmt_ts(a.get("store_own_read"))))

    print("")
    print("OFFER TERMS AS PUBLISHED ON EACH LISTING ('not stated' means the page did not say)")
    for offer in ranked:
        print("  %-10s %9s EGP  %s" % (
            offer["product"]["store"], fmt_money(offer["analysis"].get("current")),
            offers_mod.describe(offer["product"].get("offer"))))
        raw = offer["product"].get("offer") or {}
        extra = raw.get("other_offers")
        if extra and extra != offers_mod.NOT_STATED and (raw.get("offers_count") or 0) > 0:
            print("      other offers on this page: %s" % extra)

    print("")
    print("OBSERVED PRICE CHANGE AT THE SAME SELLER (our own readings only, one line per seller)")
    for offer in ranked:
        a = offer["analysis"]
        label = _listing_label(offer["product"])
        store = offer["product"]["store"]
        sellers = a.get("sellers") or []
        if not sellers:
            print("  %-10s %-22s %d observation(s) at %s: %s EGP, no seller published, so no"
                  % (store, label, a["observations"], _fmt_ts(a.get("last_read")),
                     fmt_money(a.get("current"))))
            print("  %-10s %-22s same-seller comparison is possible" % ("", ""))
            continue
        for seller in sorted(sellers, key=lambda x: (not x.get("in_stock"), x.get("last_price") or 0)):
            stock = "in stock" if seller["in_stock"] else "NOT BUYABLE (out of stock)"
            if seller["change_pct"] is None:
                print("  %-10s %-22s %-26s single observation %s: %s EGP, %s" % (
                    store, label, seller["seller"][:26], _fmt_ts(seller["last_read"]),
                    fmt_money(seller["last_price"]), stock))
            else:
                print("  %-10s %-22s %-26s %d readings %s .. %s: %s -> %s EGP (%+.2f%%), %s" % (
                    store, label, seller["seller"][:26], seller["readings"],
                    _fmt_ts(seller["first_read"]), _fmt_ts(seller["last_read"]),
                    fmt_money(seller["first_price"]), fmt_money(seller["last_price"]),
                    seller["change_pct"], stock))
        if a.get("headline_switches"):
            print("  %-10s %-22s the offer the page led with changed hands %d time(s) across our"
                  % (store, label, a["headline_switches"]))
            print("  %-10s %-22s readings: a hand-off between sellers is not a price move" % ("", ""))

    print("  -> readings arrive once per crawl. On the current daily schedule a change is seen at")
    print("     the next crawl, so it can be up to about 24 hours old when reported. No instant alerts.")

    print("")
    print("INSTALLMENT TOTAL")
    for offer in ranked:
        status, detail = _installment_line(offer["plans"])
        print("  %-10s %-22s %s - %s" % (offer["product"]["store"], _listing_label(offer["product"]),
                                         status, detail))
    print("  -> verified only when the upfront payment, every instalment and all mandatory fees are")
    print("     known and the arithmetic is shown; a monthly figure alone is never reported")

    print("")
    print("DISCOUNT CHECK AGAINST OUR OWN HISTORY")
    for offer in ranked:
        a = offer["analysis"]
        print("  %-10s %-22s %s - %s" % (offer["product"]["store"], _listing_label(offer["product"]),
                                         a["verdict"], a["reason"]))
        if a["struck_status"] == "unverified":
            print("      store's struck price %s: unverified. We have no reading of this store at that"
                  % fmt_money(a.get("struck_price")))
            print("      price; a lower price at another store for the same model is a cross-store")
            print("      difference, not evidence about this store's past.")
        elif a["struck_status"] == "corroborated":
            print("      store's struck price %s: corroborated by our own readings at this store"
                  % fmt_money(a.get("struck_price")))

    shown_excluded = []
    compared_models = [identity.normalize_model(p["model_raw"]) for p in comparable if p["model_raw"]]
    for item in excluded:
        other = identity.normalize_model(item["model"]) if item["model"] else ""
        if compared_models and other:
            shared = max((len(os.path.commonprefix([m, other])) for m in compared_models), default=0)
            if shared < 5:
                continue
        shown_excluded.append(item)
    if shown_excluded:
        print("")
        print("NOT COMPARABLE (so no cheaper/pricier claim is made):")
        for item in shown_excluded[:6]:
            product = item["product"]
            analysis = verdict_mod.analyze(conn, product["id"], now)
            print("  %-10s model %-14s %-24s %9s EGP  -> %s" % (
                product["store"], product["model_raw"] or "(none published)",
                _spec_text(product["specs"])[:24], fmt_money(analysis.get("current")), item["reason"]))
            print("      %s" % product["url"])

    if want_json:
        print(json.dumps({"query": args_text, "offers": offers,
                          "not_comparable": [{"store": i["product"]["store"], "model": i["model"],
                                              "reason": i["reason"]} for i in excluded]},
                         ensure_ascii=False, indent=2, default=str))


def cmd_find(args):
    """Turn a product name into candidate listings, store by store."""
    conn = db.connect(args.db)
    fetcher = _make_fetcher(conn)
    print("FIND: %s" % args.text)
    print("search terms: %s" % " | ".join(search.expand(args.text)))
    total = 0
    for slug in ([args.store] if args.store else list(config.STORES)):
        cands, notes = search.discover(slug, args.text, fetcher, limit=args.limit)
        total += len(cands)
        print("")
        print("[%s] %d candidate(s)" % (slug, len(cands)))
        for note in notes:
            print("  note: %s" % note)
        for cand in cands:
            label = cand["model_raw"] or ("url: " + search.url_tail(cand["url"])) or "-"
            print("  %-34s %9s EGP  %-12s %-22s %s" % (
                label[:34], fmt_money(cand["price"]), cand["availability"] or "-",
                (cand.get("source") or "")[:22], cand["url"]))
            if cand.get("name"):
                print("      %s" % cand["name"][:90])
    print("")
    print("discovery found %d candidate listing(s); crawl them with"
          " crawl --keyword, or let query do it" % total)
    return 0 if total else 1


def cmd_query(args):
    conn = db.connect(args.db)
    fetcher = _make_fetcher(conn)
    print("QUERY: %s" % args.text)

    candidates = _catalog_candidates(conn, args.text)
    comparable, excluded, rule = compare.pick(candidates, identity.load_aliases())
    if args.discover and len({p["store"] for p in comparable}) < 2:
        print("DISCOVERY: the catalog holds no cross-store pair for this name, so each store's")
        print("           own search is asked now:")
        crawled, notes = _discover_and_crawl(conn, fetcher, args.text, args.max_candidates)
        for note in notes:
            print("  note: %s" % note)
        if crawled:
            candidates = _catalog_candidates(conn, args.text, extra_ids=crawled)
        else:
            print("  no store search returned a usable listing")

    if args.refresh:
        for product in candidates:
            adapter = stores.adapter_for(product["url"], fetcher)
            try:
                rec = adapter.fetch_record(product["url"])
            except Exception:
                rec = None
            if rec and rec.get("price") is not None:
                _store_record(conn, rec)
        candidates = _catalog_candidates(conn, args.text, extra_ids=[c["id"] for c in candidates])

    rules = identity.load_aliases()
    comparable, excluded, rule = compare.pick(candidates, rules)
    now = db.now_local()

    models = {p["model_raw"] for p in comparable if p["model_raw"]}
    sources = ", ".join("%s: %s" % (p["store"], p["model_source"]) for p in comparable)
    if not comparable:
        print("MATCH: none - no store publishes a model number for these listings")
    elif rule:
        print("MATCH: model %s via alias rule %s (%s)" % (
            ", ".join(sorted(models)), rule["id"], rule["note"] or "approved variant naming"))
    elif len(comparable) > 1:
        print("MATCH: exact model %s (%s)" % (", ".join(sorted(models)), sources))
    else:
        print("MATCH: model %s from one store only (%s)" % (", ".join(sorted(models)) or "-", sources))

    if not comparable:
        if not candidates:
            print("")
            print("No listing in the catalog and no store search returned anything for this name.")
            return 1
        print("")
        print("NO MODEL PUBLISHED: no store gives a model number for these listings, so no")
        print("cheapest/cheaper claim is made. Prices are listed for reference only:")
        for product in candidates:
            analysis = verdict_mod.analyze(conn, product["id"], now)
            print("  %-10s %-26s %9s EGP  %-12s %d observation(s), read %s" % (
                product["store"], _spec_text(product["specs"])[:26],
                fmt_money(analysis.get("current")), (analysis.get("availability") or "-")[:12],
                analysis["observations"], _fmt_ts(analysis.get("last_read"))))
            print("      %s" % product["url"])
        print("")
        print("DISCOUNT CHECK AGAINST OUR OWN HISTORY")
        for product in candidates:
            analysis = verdict_mod.analyze(conn, product["id"], now)
            print("  %-10s %s - %s" % (product["store"], analysis["verdict"], analysis["reason"]))
        return 0

    _print_offers(conn, comparable, excluded, rule, args.text, now, bool(args.json))
    return 0


FIXTURE_PAGE = """
<html><head>
<meta property="product:price:amount" content="29999">
<title>غسالة أوتوماتيك 9 كجم</title></head><body>
<h1>غسالة أوتوماتيك 9 كجم</h1>
<div class="price">29,999 جنيه</div>
<div class="installments">
  <p>قسطها على 12 شهر بـ 2,749 جنيه/شهر مع فاليو (مقدم 0 جنيه)</p>
  <p>أو 6 شهور بـ 5,120 جنيه/شهر مع سهولة</p>
  <p>أو 24 شهر بـ 1,375 جنيه/شهر مع تكسطيلي بدون فوائد</p>
</div>
</body></html>
"""


def cmd_selftest(args):
    """Prove the parsers and the verdict logic on fixtures (never on live data)."""
    import tempfile
    from . import parse as parse_mod
    print("== installment parsing fixture")
    rec = parse_mod.parse_product_page(FIXTURE_PAGE, "https://example.invalid/p/1", "fixture")
    print("  cash price: %.0f" % rec["price"])
    print("  providers detected: %s" % ", ".join(rec["providers"]))
    for plan in rec["plans"]:
        print("  %-10s %2s months x %7.0f = total %8.0f -> markup %5.2f%% -> %s" % (
            plan["provider"], plan["months"], plan["monthly"], plan["total"],
            plan["markup_pct"], "INTEREST-FREE" if plan["interest_free"] else "costs more than cash"))
    print("  status: %s" % rec["installment_status"])

    print("== verdict logic fixture (synthetic 30-day history, temp db only)")
    tmp = tempfile.mktemp(suffix=".sqlite3")
    conn = db.connect(tmp)
    rec2 = dict(rec)
    rec2["store"] = "fixture"
    rec2["url"] = "https://example.invalid/p/1"
    rec2["model_key"] = "FIXTURE1"
    pid = db.upsert_product(conn, rec2)
    from datetime import timedelta
    now = db.now_local()
    history = [31000, 30500, 29999, 31000, 31500, 30500, 30000, 30999, 31500, 32000,
               30500, 31000, 29999, 31500, 31000, 30500, 32000, 31500, 31000, 30500]
    for i, price in enumerate(history):
        day = now - timedelta(days=len(history) - i)
        conn.execute("INSERT OR REPLACE INTO snapshots(product_id,day,captured_at,price,currency,availability)"
                     " VALUES(?,?,?,?,?,?)",
                     (pid, day.strftime("%Y-%m-%d"), day.isoformat(), price, "EGP", "in_stock"))
    conn.execute("INSERT OR REPLACE INTO snapshots(product_id,day,captured_at,price,currency,availability)"
                 " VALUES(?,?,?,?,?,?)",
                 (pid, now.strftime("%Y-%m-%d"), now.isoformat(), 27500, "EGP", "in_stock"))
    conn.commit()
    a = verdict_mod.analyze(conn, pid, now)
    print("  current %.0f | %s %.0f | 48h low %.0f | %d observations over %d days" % (
        a["current"], a["window_label"], a["median"], a["min_48h"], a["observations"], a["span_days"]))
    print("  previous reading %.0f -> change %+.2f%% | new low: %s" % (
        a["previous_price"], a["drop_pct"] or 0.0, a["new_low"]))
    print("  verdict: %s - %s" % (a["verdict"], a["reason"]))
    conn.close()
    import os
    os.unlink(tmp)

    print("== model matching fixtures")
    failures = []

    def product(store, name, model_raw, source, specs):
        return {"store": store, "name": name, "model_raw": model_raw, "model_source": source,
                "model_key": identity.normalize_model(model_raw) if model_raw else None,
                "specs": specs,
                "match_key": identity.match_key(model_raw, specs)
                if source in identity.PUBLISHED_SOURCES else None}

    def check(label, condition, detail=""):
        print(("  PASS  " if condition else "  FAIL  ") + label + ("" if condition else " :: " + detail))
        if not condition:
            failures.append(label)

    a = product("storeA", "Samsung Galaxy A56 256GB", "SM-A566B", "sku", {"storage_gb": "256 GB"})
    b = product("storeB", "Samsung Galaxy A56 256GB", "SM-A565F", "sku", {"storage_gb": "256 GB"})
    comp, excl, _ = compare.pick([a, b], [])
    check("identical names, different models are never paired",
          len(comp) == 1 and excl and excl[0]["reason"] == "different model",
          "comparable=%d excluded=%s" % (len(comp), [e["reason"] for e in excl]))

    c = product("storeA", "Sharp air fryer 7L", "KF-AF70RT-S3", "description", {"capacity_l": "7 L"})
    d = product("storeB", "Sharp air fryer 7L", "KF-AF70RT-ES2", "sku", {"capacity_l": "7 L"})
    rule = [{"id": "sharp-kf-af70rt", "models": ["KFAF70RTS3", "KFAF70RTES2"],
             "canonical": "KFAF70RT", "note": "retailer suffix", "evidence": "fixture"}]
    comp, excl, applied = compare.pick([c, d], rule)
    check("variant naming pairs through the alias rule",
          len(comp) == 2 and applied is not None and applied["id"] == "sharp-kf-af70rt",
          "comparable=%d rule=%s" % (len(comp), applied))

    comp, excl, applied = compare.pick([c, d], [])
    check("the same variant naming stays unmatched without a rule",
          len(comp) == 1 and excl and excl[0]["reason"] == "different model",
          "comparable=%d" % len(comp))

    e = product("storeA", "Samsung Galaxy A56 256GB", "A56", "name-token", {"storage_gb": "256 GB"})
    f = product("storeB", "SAMSUNG Galaxy A56 256GB", "A56", "name-token", {"storage_gb": "256 GB"})
    comp, excl, _ = compare.pick([e, f], [])
    check("a model that exists only as a marketing name is not paired",
          len(comp) == 0 and len(excl) == 2, "comparable=%d" % len(comp))

    g = product("storeA", "iPhone 16", "A3288", "sku", {"storage_gb": "128 GB"})
    h = product("storeB", "iPhone 16", "A3288", "sku", {"storage_gb": "256 GB"})
    comp, excl, _ = compare.pick([g, h], [])
    check("same model with different storage is not paired", len(comp) == 1,
          "comparable=%d" % len(comp))

    print("== struck-price fixture")
    from datetime import timedelta as _td
    tmp2 = tempfile.mktemp(suffix=".sqlite3")
    conn2 = db.connect(tmp2)
    base = {"store": "fixture", "name": "LG F4Y2VYGYP", "sku": "F4Y2VYGYP", "brand": "LG",
            "model_raw": "F4Y2VYGYP", "model_source": "name-tail", "match_key": "F4Y2VYGYP",
            "specs": {}, "price": 28647, "list_price": 35809, "currency": "EGP",
            "availability": "in_stock"}
    insert = ("INSERT OR REPLACE INTO snapshots(product_id,day,captured_at,price,regular_price,"
              "currency,availability) VALUES(?,?,?,?,?,?,?)")
    pid_a = db.upsert_product(conn2, dict(base, url="https://example.invalid/a"))
    for i in range(10):
        day = now - _td(days=9 - i)
        conn2.execute(insert, (pid_a, day.strftime("%Y-%m-%d"), day.isoformat(), 28647, 35809,
                               "EGP", "in_stock"))
    conn2.commit()
    a_struck = verdict_mod.analyze(conn2, pid_a, now)
    check("struck price stays unverified when our own readings never reached it",
          a_struck["struck_status"] == "unverified", a_struck["struck_status"])

    pid_b = db.upsert_product(conn2, dict(base, url="https://example.invalid/b"))
    for i in range(10):
        day = now - _td(days=9 - i)
        price = 35809 if i == 3 else 28647
        conn2.execute(insert, (pid_b, day.strftime("%Y-%m-%d"), day.isoformat(), price, 35809,
                               "EGP", "in_stock"))
    conn2.commit()
    b_struck = verdict_mod.analyze(conn2, pid_b, now)
    check("struck price is corroborated only by our own readings at that store",
          b_struck["struck_status"] == "corroborated", b_struck["struck_status"])
    conn2.close()
    os.unlink(tmp2)

    print("== reused-model fixture (one store puts one model number on two products)")
    def _row(store, url, model, specs, price):
        return {"id": url, "store": store, "url": url, "name": model,
                "model_raw": model, "model_source": "description", "match_key": model,
                "specs": specs, "model_key": parse.normalize_key(model)}

    reused = [_row("shopC", "https://c.invalid/180", "HS115", {"watts": 180}, 2297),
              _row("shopC", "https://c.invalid/1800", "HS115", {"watts": 1800}, 6499)]
    check("a reused model number with a conflicting wattage is not called the same product",
          compare.duplicates(reused) == {}, str(compare.duplicates(reused)))
    _comp, excl_reused, _r = compare.pick(reused, [])
    check("the conflicting listing says which spec differs",
          any("different published" in e["reason"] for e in excl_reused),
          "; ".join(e["reason"] for e in excl_reused) or "nothing excluded")

    print("== vague-name fixture (one generic name, two different models)")
    tmp3 = tempfile.mktemp(suffix=".sqlite3")
    conn3 = db.connect(tmp3)

    def _fixture(store, url, name, price):
        rec = {"store": store, "url": url, "name": name, "brand": None, "sku": None,
               "price": price, "list_price": None, "currency": "EGP",
               "availability": "in_stock"}
        rec.update(identity.identity(rec))
        return db.upsert_product(conn3, rec)

    _fixture("shopA", "https://a.invalid/sth", "مكواة بخار محمولة فيليبس - STH3020/16", 2880)
    _fixture("shopA", "https://a.invalid/sth-dup", "مكواة بخار محمولة فيليبس - STH3020/16", 3299)
    _fixture("shopB", "https://b.invalid/tst", "مكواة بخار محمولة تورنيدو - TST-HS100S", 1499)
    conn3.commit()
    rows = conn3.execute(
        "SELECT id, store, url, name, brand, model_raw, model_source, match_key, specs"
        " FROM products").fetchall()
    products = [_row_product(row) for row in rows]
    comp, excl, _rule = compare.pick(products, [])
    check("two different models behind one generic name are never ranked against each other",
          len({p["store"] for p in comp}) < 2, "%d store(s) in the compared set" % len({p["store"] for p in comp}))
    check("the second model is reported as a different model, not as the pricier one",
          any(e["reason"] == "different model" for e in excl),
          ", ".join(sorted({e["reason"] for e in excl})) or "nothing excluded")
    dupes = compare.duplicates(products)
    check("two listings of one model at one store are reported as duplicates",
          len(dupes) == 1 and len(list(dupes.values())[0]) == 2,
          "%d duplicate group(s)" % len(dupes))
    conn3.close()
    os.unlink(tmp3)

    print("== seller-switch fixture (the buy box changed hands)")
    tmp4 = tempfile.mktemp(suffix=".sqlite3")
    conn4 = db.connect(tmp4)
    pid = db.upsert_product(conn4, {"store": "shopE", "url": "https://e.invalid/wm",
                                    "name": "Tornado TWT-TLN10LWT", "brand": "Tornado",
                                    "sku": "TWT-TLN10LWT", "model_raw": "TWT-TLN10LWT",
                                    "model_source": "description", "match_key": "TWT-TLN10LWT",
                                    "specs": {}, "price": 18499, "list_price": None,
                                    "currency": "EGP", "availability": "in_stock"})
    from datetime import timedelta as _td2
    for offset, price, seller in ((4, 18499, "Market Place"), (3, 18499, "Market Place"),
                                  (2, 18499, "Market Place"), (1, 18499, "Market Place"),
                                  (0, 14999, "The Store")):
        day = now - _td2(days=offset)
        conn4.execute("INSERT OR REPLACE INTO snapshots(product_id,day,captured_at,price,currency,"
                      "availability) VALUES(?,?,?,?,?,?)",
                      (pid, day.strftime("%Y-%m-%d"), day.isoformat(), price, "EGP", "in_stock"))
        conn4.execute("INSERT OR REPLACE INTO offer_terms(product_id,day,captured_at,seller) "
                      "VALUES(?,?,?,?)",
                      (pid, day.strftime("%Y-%m-%d"), day.isoformat(), seller))
        conn4.execute("INSERT OR REPLACE INTO listing_offers(product_id,day,captured_at,seller,"
                      "seller_type,price,in_stock,is_first_party,is_headline)"
                      " VALUES(?,?,?,?,?,?,?,?,?)",
                      (pid, day.strftime("%Y-%m-%d"), day.isoformat(), seller,
                       "first party (shopE)" if seller == "The Store" else "marketplace seller",
                       price, 1, 1 if seller == "The Store" else 0, 1))
    conn4.commit()
    switched = verdict_mod.analyze(conn4, pid, now)
    check("a listing whose seller changed is flagged as a seller change, not a price drop",
          switched["seller_changed"] is True,
          "%s -> %s" % (switched["seller_first"], switched["seller_last"]))
    check("the switch is reported against the previous reading, once",
          switched["seller_changed_recent"] is True
          and switched["seller_prev"] == "Market Place",
          "%s -> %s" % (switched["seller_prev"], switched["seller_last"]))
    # The next reading at the same new seller must not re-report the switch.
    # One reading per listing per day, so the next reading is the next day.
    later = now + _td2(days=1)
    conn4.execute("INSERT OR REPLACE INTO snapshots(product_id,day,captured_at,price,currency,"
                  "availability) VALUES(?,?,?,?,?,?)",
                  (pid, later.strftime("%Y-%m-%d"), later.isoformat(), 14999, "EGP", "in_stock"))
    conn4.execute("INSERT OR REPLACE INTO offer_terms(product_id,day,captured_at,seller) "
                  "VALUES(?,?,?,?)",
                  (pid, later.strftime("%Y-%m-%d"), later.isoformat(), "The Store"))
    conn4.execute("INSERT OR REPLACE INTO listing_offers(product_id,day,captured_at,seller,"
                  "seller_type,price,in_stock,is_first_party,is_headline)"
                  " VALUES(?,?,?,?,?,?,?,?,?)",
                  (pid, later.strftime("%Y-%m-%d"), later.isoformat(), "The Store",
                   "first party (shopE)", 14999, 1, 1, 1))
    conn4.commit()
    after = verdict_mod.analyze(conn4, pid, later)
    check("a seller switch is not reported again on the next unchanged reading",
          after["seller_changed_recent"] is False and after["seller_changed"] is True,
          "recent=%s history=%s" % (after["seller_changed_recent"], after["seller_changed"]))
    conn4.close()
    os.unlink(tmp4)

    print("== multi-offer page fixture (one URL, the buy box rotates between sellers)")
    tmp5 = tempfile.mktemp(suffix=".sqlite3")
    conn5 = db.connect(tmp5)
    pid5 = db.upsert_product(conn5, {"store": "shopF", "url": "https://f.invalid/wm",
                                     "name": "Tornado TWT-TLN10LWT", "brand": "Tornado",
                                     "sku": "TWT-TLN10LWT", "model_raw": "TWT-TLN10LWT",
                                     "model_source": "description", "match_key": "TWT-TLN10LWT",
                                     "specs": {}, "price": 18499, "list_price": None,
                                     "currency": "EGP", "availability": "in_stock"})
    from datetime import timedelta as _td3

    def _add_day(conn, pid, day, price, offers, availability="in_stock"):
        conn.execute("INSERT OR REPLACE INTO snapshots(product_id,day,captured_at,price,currency,"
                     "availability) VALUES(?,?,?,?,?,?)",
                     (pid, day.strftime("%Y-%m-%d"), day.isoformat(), price, "EGP", availability))
        for seller, seller_type, s_price, in_stock in offers:
            conn.execute("INSERT OR REPLACE INTO listing_offers(product_id,day,captured_at,seller,"
                         "seller_type,price,in_stock,is_first_party,is_headline,offers_count,"
                         "lowest_other_price) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                         (pid, day.strftime("%Y-%m-%d"), day.isoformat(), seller, seller_type,
                          s_price, in_stock, 1 if seller_type.startswith("first party") else 0,
                          1, 3, 18499))

    # Four days, two marketplace sellers taking turns at the same price.
    _add_day(conn5, pid5, now - _td3(days=3), 18499,
             [("Market Place", "marketplace seller", 18499, 1)])
    _add_day(conn5, pid5, now - _td3(days=2), 18499,
             [("Nile_store", "marketplace seller", 18499, 1)])
    _add_day(conn5, pid5, now - _td3(days=1), 18499,
             [("Market Place", "marketplace seller", 18499, 1)])
    _add_day(conn5, pid5, now, 18499,
             [("Nile_store", "marketplace seller", 18499, 1),
              ("B.TECH", "first party (B.TECH)", 20499, 1)])
    conn5.commit()
    rotating = verdict_mod.analyze(conn5, pid5, now)
    check("every seller on one URL is kept as its own offer",
          len(rotating["sellers"]) == 3, str([s["seller"] for s in rotating["sellers"]]))
    check("no seller's own price is reported as moving when only the seller changed",
          rotating["same_seller_moves"] == [] and
          all(s["change_pct"] in (0.0, None) for s in rotating["sellers"]),
          str([(s["seller"], s["change_pct"]) for s in rotating["sellers"]]))
    check("the hand-offs are counted", rotating["headline_switches"] == 3,
          "switches=%s" % rotating["headline_switches"])
    check("the store's own price is the first-party offer",
          rotating["store_own_price"] == 20499 and rotating["store_own_seller"] == "B.TECH",
          "%s %s" % (rotating["store_own_price"], rotating["store_own_seller"]))

    # One seller cutting its own price is a real move at that seller.
    _add_day(conn5, pid5, now + _td3(days=1), 16499,
             [("Nile_store", "marketplace seller", 16499, 1),
              ("B.TECH", "first party (B.TECH)", 20499, 1)])
    conn5.commit()
    moved = verdict_mod.analyze(conn5, pid5, now + _td3(days=1))
    moves = {m["seller"]: m["change_pct"] for m in moved["same_seller_moves"]}
    check("a seller cutting its own price is reported as a move at that seller",
          moves.get("Nile_store") is not None and abs(moves["Nile_store"] + 10.82) < 0.05,
          str(moves))

    # A cheaper offer that is out of stock is not the buyable lowest.
    tmp6 = tempfile.mktemp(suffix=".sqlite3")
    conn6 = db.connect(tmp6)
    pid6 = db.upsert_product(conn6, {"store": "shopG", "url": "https://g.invalid/fryer",
                                     "name": "Philips HD9200/91", "brand": "Philips",
                                     "sku": "HD9200/91", "model_raw": "HD9200/91",
                                     "model_source": "description", "match_key": "HD9200/91",
                                     "specs": {}, "price": 4599, "list_price": None,
                                     "currency": "EGP", "availability": "out_of_stock"})
    _add_day(conn6, pid6, now, 4599,
             [("NOOR_Marketplace", "marketplace seller", 4599, 0)], availability="out_of_stock")
    conn6.commit()
    dead = verdict_mod.analyze(conn6, pid6, now)
    check("a price with no in-stock offer is marked not buyable",
          dead["not_buyable"] is True and dead["buyable_lowest"] is None,
          "not_buyable=%s buyable=%s" % (dead["not_buyable"], dead["buyable_lowest"]))
    check("a cheaper out-of-stock offer is not the buyable lowest",
          verdict_mod.buyable_lowest([
              {"seller": "cheap", "last_price": 4599, "in_stock": 0},
              {"seller": "dear", "last_price": 5199, "in_stock": 1}])["seller"] == "dear",
          "buyable lowest picked the wrong seller")
    conn5.close()
    conn6.close()
    os.unlink(tmp5)
    os.unlink(tmp6)

    print("== offer-terms fixture (same model, different terms)")
    def _offer_row(url, model, watts, price, offer):
        row = _row("shopD", url, model, {"watts": watts}, price)
        row["offer"] = offer
        return row

    a = _offer_row("https://d.invalid/a", "STH3020/16", "1000 W", 2999,
                   {"seller": "Raya Shop", "seller_type": "first party (Raya)",
                    "warranty": "1 Year", "delivery": "3 - 5 business days"})
    b = _offer_row("https://d.invalid/b", "STH3020/16", "1000 W", 3299,
                   {"seller": "Raya Distribution", "seller_type": "first party (Raya)",
                    "warranty": "2 Years", "delivery": "3 - 5 business days"})
    c = _offer_row("https://d.invalid/c", "STH3020/16", "1000 W", 3199,
                   {"seller": "Raya Shop", "seller_type": "first party (Raya)",
                    "warranty": "1 Year", "delivery": "3 - 5 business days"})
    groups = compare.same_model_offers([a, b])
    check("same model with a different seller and warranty is not a duplicate",
          len(groups) == 1 and groups[0]["kind"] == "separate",
          groups[0]["kind"] if groups else "no group")
    check("the differing terms are named",
          bool(groups) and {d[0] for d in groups[0]["differences"]} == {"seller", "warranty"},
          str(sorted({d[0] for d in groups[0]["differences"]})) if groups else "-")
    same = compare.same_model_offers([a, c])
    check("identical seller, warranty and delivery are still reported as duplicates",
          bool(same) and same[0]["kind"] == "duplicate",
          same[0]["kind"] if same else "no group")
    check("duplicates() only returns the interchangeable ones",
          len(compare.duplicates([a, b])) == 0 and len(compare.duplicates([a, c])) == 1,
          "%d vs %d" % (len(compare.duplicates([a, b])), len(compare.duplicates([a, c]))))

    print("== marketplace offer fixture (B.TECH payload, no network)")
    marketplace_html = ('{"store_name":"Nile_store","seller_name":"Mohamed Kottb",'
                        '"is_sold_by_btech":false,"is_fulfilled_by_btech":true,'
                        '"warranty":"30 days warranty","home_delivery_available":true,'
                        '"offers_count":2,"lowest_other_offer_price":"2,878"}')
    offer = offers_mod.from_btech(marketplace_html)
    check("a marketplace listing is labelled as a marketplace seller",
          offer["seller_type"] == "marketplace seller", offer["seller_type"])
    check("who fulfils it is stated", offer["fulfiller"] == "B.TECH", offer["fulfiller"])
    check("warranty and delivery come from the page, not an assumption",
          offer["warranty"] == "30 days warranty" and "home delivery" in offer["delivery"],
          "%s / %s" % (offer["warranty"], offer["delivery"]))
    blank = offers_mod.from_elaraby()
    check("a field the store does not publish reads 'not stated'",
          all(blank[field] == "not stated" for field in ("seller", "fulfiller", "warranty",
                                                        "delivery", "delivery_cost")),
          offers_mod.describe(blank))

    print("== single-observation fixture (a price read once is not a current price)")
    once = _price_state({"observations": 1})
    check("a single reading is labelled as one reading", "single observation" in once, once)
    check("a single reading is never called a current price", "current" not in once, once)
    check("several readings are counted", _price_state({"observations": 3}) == "3 observations",
          _price_state({"observations": 3}))

    print("== search throttle fixture (429 and challenge handling, no network)")
    import radar.search as search_mod

    class _Resp:
        def __init__(self, error=None, text="{}"):
            self.error, self.text = error, text

    class _Fake:
        def __init__(self, errors):
            self.errors, self.calls = list(errors), 0

        def post_json(self, url, payload, store=None, headers=None):
            self.calls += 1
            return _Resp(self.errors.pop(0) if self.errors else None,
                         '{"data":{"products":{"items":[]}}}')

    saved_backoff = config.SEARCH_BACKOFF
    config.SEARCH_BACKOFF = 0
    search_mod._STOPPED.clear()
    fake = _Fake(["HTTP 429", "HTTP 429", None])
    searcher = search_mod.RayaSearch(fake)
    searcher.search("qqqxxvv", limit=5)
    check("a second 429 stops the endpoint instead of retrying harder",
          fake.calls == 2, "%d request(s)" % fake.calls)
    searcher.search("qqqxxvv2", limit=5)
    check("once stopped, the run makes no further request to that host",
          fake.calls == 2, "%d request(s)" % fake.calls)
    check("the stop is stated in the output notes",
          any("SEARCH STOPPED" in note for note in searcher.notes),
          "; ".join(searcher.notes[-2:]) or "no note")
    search_mod._STOPPED.clear()
    fake2 = _Fake(["HTTP 403", None])
    search_mod.RayaSearch(fake2).search("qqqxxvv3", limit=5)
    check("a challenge stops at once, with no retry", fake2.calls == 1, "%d request(s)" % fake2.calls)
    config.SEARCH_BACKOFF = saved_backoff
    search_mod._STOPPED.clear()

    print("")
    if failures:
        print("SELFTEST FAILED: %d case(s)" % len(failures))
        return 1
    print("SELFTEST PASSED: all fixtures")
    return 0


def cmd_report(args):
    conn = db.connect(args.db)
    print("== catalog")
    for r in conn.execute(
            "SELECT store, COUNT(*) n, COUNT(DISTINCT model_key) models FROM products GROUP BY store"):
        print("  %-10s %4d products, %3d distinct models" % (r["store"], r["n"], r["models"]))
    print("== price history")
    for r in conn.execute(
            "SELECT COUNT(*) n, MIN(day) first_day, MAX(day) last_day, COUNT(DISTINCT day) days FROM snapshots"):
        print("  %d snapshots across %d day(s), %s .. %s" % (r["n"], r["days"], r["first_day"], r["last_day"]))
    print("== observations behind each verdict")
    for r in conn.execute(
            "SELECT p.store store, p.model_raw model, COUNT(s.id) n, MIN(s.captured_at) first_read,"
            " MAX(s.captured_at) last_read FROM products p"
            " LEFT JOIN snapshots s ON s.product_id=p.id GROUP BY p.id ORDER BY p.store, p.model_raw"):
        print("  %-10s %-16s %d observation(s)  %s .. %s" % (
            r["store"], r["model"] or "-", r["n"], (r["first_read"] or "-")[:16], (r["last_read"] or "-")[:16]))
    print("  cadence: one reading per product per crawl; a daily crawl means detection latency of")
    print("  up to about 24 hours, so this build cannot deliver instant alerts.")
    print("== installment coverage")
    for r in conn.execute(
            "SELECT p.store store, ip.status status, COUNT(*) n FROM installment_plans ip"
            " JOIN products p ON p.id=ip.product_id GROUP BY p.store, ip.status ORDER BY p.store"):
        print("  %-10s %-22s %d" % (r["store"], r["status"], r["n"]))
    print("== capabilities")
    for r in db.capabilities(conn):
        print("  %-10s %-28s %s" % (r["store"], r["key"], r["value"]))
    print("== requests")
    for r in conn.execute(
            "SELECT store, COUNT(*) n, SUM(robots_ok=0) blocked, MAX(ts) last FROM crawl_log GROUP BY store"):
        print("  %-10s %4d requests, %d robots-blocked, last %s" % (
            r["store"] or "(robots.txt)", r["n"], r["blocked"], r["last"]))
    return 0


def cmd_caps(args):
    conn = db.connect(args.db)
    for r in db.capabilities(conn, args.store):
        print("%-10s %-28s %s  (%s)" % (r["store"], r["key"], r["value"], r["source_url"] or "-"))
    return 0


def cmd_setcap(args):
    conn = db.connect(args.db)
    db.set_capability(conn, args.store, args.key, args.value, args.source)
    print("capability recorded")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="radar", description="Egyptian price radar (v1)")
    p.add_argument("--db", default=None)
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("init", help="create the SQLite store")
    sp.set_defaults(func=cmd_init)

    sp = sub.add_parser("crawl", help="crawl product pages politely")
    sp.add_argument("--store", choices=list(config.STORES))
    sp.add_argument("--keyword")
    sp.add_argument("--limit", type=int, default=10)
    sp.add_argument("--url", action="append")
    sp.set_defaults(func=cmd_crawl)

    sp = sub.add_parser("find", help="turn a product name into candidate listings")
    sp.add_argument("text")
    sp.add_argument("--store", choices=list(config.STORES))
    sp.add_argument("--limit", type=int, default=10)
    sp.set_defaults(func=cmd_find)

    sp = sub.add_parser("query", help="cheapest current offer for a product")
    sp.add_argument("text")
    sp.add_argument("--refresh", action="store_true")
    sp.add_argument("--discover", dest="discover", action="store_true", default=True,
                    help="ask each store's own search when the catalog has no cross-store pair")
    sp.add_argument("--no-discover", dest="discover", action="store_false")
    sp.add_argument("--max-candidates", type=int, default=3,
                    help="candidate listings to read per store during discovery")
    sp.add_argument("--json", action="store_true")
    sp.set_defaults(func=cmd_query)

    sp = sub.add_parser("selftest", help="run parser + verdict fixtures")
    sp.set_defaults(func=cmd_selftest)

    sp = sub.add_parser("report", help="catalog / history / politeness report")
    sp.set_defaults(func=cmd_report)

    sp = sub.add_parser("caps", help="show per-store capabilities")
    sp.add_argument("--store")
    sp.set_defaults(func=cmd_caps)

    sp = sub.add_parser("setcap", help="record a store capability")
    sp.add_argument("store")
    sp.add_argument("key")
    sp.add_argument("value")
    sp.add_argument("--source")
    sp.set_defaults(func=cmd_setcap)

    args = p.parse_args(argv)
    return args.func(args) or 0


if __name__ == "__main__":
    sys.exit(main())
