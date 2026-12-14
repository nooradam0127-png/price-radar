"""Price analysis for one store listing, from our own observations only.

Three separate things are computed and must stay separate in the output:

  * the lowest price among the listings we actually read (a snapshot of today,
    not a claim about the market);
  * an observed price change at the same seller, which needs at least two
    observations of that same store and product;
  * whether the store's own struck-through price is corroborated, which can only
    come from our own history at that store. Another store's price for the same
    model says nothing about this store's past, so it is never used as evidence.
"""
import statistics
from datetime import timedelta

MIN_OBSERVATIONS = 7          # distinct readings before any discount verdict
FULL_WINDOW_DAYS = 60         # below this the median is not a 90-day median


def observations(conn, product_id, now, days=90):
    since = (now - timedelta(days=days)).isoformat()
    return conn.execute(
        "SELECT day, captured_at, price, regular_price, availability FROM snapshots"
        " WHERE product_id=? AND captured_at>=? ORDER BY captured_at",
        (product_id, since)).fetchall()


def seller_history(conn, product_id):
    """One entry per seller seen on this listing, each with its own price series.

    A store that rotates its buy box between marketplace sellers has several
    sellers on one URL. Each of them is compared only with itself.
    """
    rows = conn.execute(
        "SELECT day, captured_at, seller, seller_type, fulfiller, warranty, price, in_stock,"
        " is_first_party, offers_count, lowest_other_price FROM listing_offers"
        " WHERE product_id=? AND seller IS NOT NULL AND seller<>'' ORDER BY captured_at",
        (product_id,)).fetchall()
    order, per = [], {}
    for row in rows:
        if row["seller"] not in per:
            per[row["seller"]] = []
            order.append(row["seller"])
        # One reading per seller per day: a page read twice in a day is one observation.
        if per[row["seller"]] and per[row["seller"]][-1]["day"] == row["day"]:
            per[row["seller"]][-1] = row
        else:
            per[row["seller"]].append(row)
    out = []
    for seller in order:
        readings = per[seller]
        last = readings[-1]
        prev = readings[-2] if len(readings) > 1 else None
        change = None
        if prev is not None and prev["price"] and last["price"]:
            change = round((last["price"] / prev["price"] - 1) * 100, 2)
        out.append({
            "seller": seller,
            "seller_type": last["seller_type"],
            "fulfiller": last["fulfiller"],
            "warranty": last["warranty"],
            "readings": len(readings),
            "first_read": readings[0]["captured_at"],
            "last_read": last["captured_at"],
            "first_price": readings[0]["price"],
            "last_price": last["price"],
            "prev_price": prev["price"] if prev else None,
            "prev_read": prev["captured_at"] if prev else None,
            "prev_in_stock": prev["in_stock"] if prev else None,
            "change_pct": change,
            "in_stock": last["in_stock"],
            "is_first_party": last["is_first_party"],
            "offers_count": last["offers_count"],
            "lowest_other_price": last["lowest_other_price"],
        })
    return out


def buyable_lowest(sellers):
    """Cheapest offer that is actually in stock, or None when nothing is buyable."""
    live = [s for s in sellers if s.get("in_stock") and s.get("last_price")]
    return min(live, key=lambda s: s["last_price"]) if live else None


def analyze(conn, product_id, now):
    rows = observations(conn, product_id, now)
    prices = [r["price"] for r in rows if r["price"] is not None]
    out = {
        "observations": len(prices),
        "first_read": rows[0]["captured_at"] if rows else None,
        "last_read": rows[-1]["captured_at"] if rows else None,
        "current": prices[-1] if prices else None,
        "availability": rows[-1]["availability"] if rows else None,
        "struck_price": rows[-1]["regular_price"] if rows else None,
        "previous_price": None,
        "previous_read": None,
        "drop_pct": None,
        "new_low": None,
        "median": None,
        "min_window": None,
        "max_window": None,
        "min_48h": None,
        "span_days": 0,
        "window_label": None,
        "first_price": None,
        "seller_first": None,
        "seller_last": None,
        "seller_changed": False,
        "seller_first_read": None,
        "seller_first_price": None,
        "seller_prev": None,
        "seller_prev_read": None,
        "seller_prev_price": None,
        "seller_changed_recent": False,
        "sellers": [],
        "headline_by_day": [],
        "headline_seller": None,
        "headline_switches": 0,
        "store_own_price": None,
        "store_own_read": None,
        "store_own_seller": None,
        "same_seller_moves": [],
        "buyable_lowest": None,
        "not_buyable": False,
        "struck_status": "none",
        "verdict": "no_data",
        "reason": "no price recorded yet",
    }
    if not prices:
        if rows:
            out["availability"] = rows[-1]["availability"]
            out["reason"] = ("%d observation(s) but no readable price: the page's structured data"
                             " was empty or published price 0" % len(rows))
        return out

    if len(prices) >= 2:
        out["previous_price"] = prices[-2]
        out["previous_read"] = rows[-2]["captured_at"]
        if prices[-2]:
            out["drop_pct"] = round((prices[-1] / prices[-2] - 1) * 100, 2)
        out["new_low"] = prices[-1] < min(prices[:-1])

    out["first_price"] = prices[0]
    # A price comparison only means something at the same seller: the buy box can
    # switch seller between two readings.
    seller_rows = conn.execute(
        "SELECT day, captured_at, seller FROM offer_terms WHERE product_id=?"
        " AND seller IS NOT NULL AND seller<>'' ORDER BY captured_at", (product_id,)).fetchall()
    # One headline seller per day, so a page read twice in a day is not a hand-off.
    per_day = {}
    for row in conn.execute(
            "SELECT day, captured_at, seller FROM listing_offers WHERE product_id=?"
            " AND is_headline=1 ORDER BY captured_at", (product_id,)).fetchall():
        per_day[row["day"]] = row
    days = sorted(per_day)
    out["headline_by_day"] = [(d, per_day[d]["seller"]) for d in days]
    out["seller_first"] = per_day[days[0]]["seller"] if days else None
    out["seller_last"] = per_day[days[-1]]["seller"] if days else None
    out["seller_first_read"] = per_day[days[0]]["captured_at"] if days else None
    out["seller_prev"] = per_day[days[-2]]["seller"] if len(days) >= 2 else None
    out["seller_prev_read"] = per_day[days[-2]]["captured_at"] if len(days) >= 2 else None

    def _price_on(day):
        row = conn.execute(
            "SELECT price FROM snapshots WHERE product_id=? AND day=?",
            (product_id, day)).fetchone()
        return row["price"] if row else None

    out["seller_first_price"] = _price_on(days[0]) if days else None
    out["seller_prev_price"] = _price_on(days[-2]) if len(days) >= 2 else None
    # Over our whole history: did the offer behind this URL ever change hands?
    out["seller_changed"] = bool(out["seller_first"] and out["seller_last"]
                                 and out["seller_first"] != out["seller_last"])
    # Since the previous reading only: a switch reported once, not every day after it.
    out["seller_changed_recent"] = bool(out["seller_prev"] and out["seller_last"]
                                        and out["seller_prev"] != out["seller_last"])

    # ---- per-seller view: the buy box can rotate between marketplace sellers ----
    sellers = seller_history(conn, product_id)
    out["sellers"] = sellers
    out["headline_seller"] = out["seller_last"]
    out["buyable_lowest"] = buyable_lowest(sellers)
    out["not_buyable"] = (out["availability"] or "") == "out_of_stock"
    seq = [seller for _, seller in out["headline_by_day"]]
    out["headline_switches"] = sum(1 for a, b in zip(seq, seq[1:]) if a != b)
    out["same_seller_moves"] = [s for s in sellers if s["change_pct"] not in (None, 0)]
    own = [s for s in sellers if s["is_first_party"]]
    if own:
        latest = max(own, key=lambda s: s["last_read"])
        out["store_own_price"] = latest["last_price"]
        out["store_own_read"] = latest["last_read"]
        out["store_own_seller"] = latest["seller"]

    out["median"] = round(statistics.median(prices), 2)
    out["min_window"] = min(prices)
    out["max_window"] = max(prices)
    cutoff_48 = (now - timedelta(hours=48)).isoformat()
    recent = [r["price"] for r in rows if r["price"] is not None and r["captured_at"] >= cutoff_48]
    out["min_48h"] = min(recent) if recent else None

    first_day = rows[0]["day"]
    last_day = rows[-1]["day"]
    try:
        from datetime import date
        y1, m1, d1 = (int(x) for x in first_day.split("-"))
        y2, m2, d2 = (int(x) for x in last_day.split("-"))
        out["span_days"] = (date(y2, m2, d2) - date(y1, m1, d1)).days + 1
    except Exception:
        out["span_days"] = 1
    out["window_label"] = (
        "median of %d observations over %d days" % (len(prices), out["span_days"])
        if out["span_days"] < FULL_WINDOW_DAYS
        else "90-day median (%d observations)" % len(prices))

    # Struck-through price: corroborated only by our own readings at this store.
    struck = out["struck_price"]
    if struck and prices[-1] and struck > prices[-1] * 1.01:
        corroborated = out["max_window"] >= struck * 0.95
        out["struck_status"] = "corroborated" if corroborated else "unverified"

    if len(prices) < MIN_OBSERVATIONS:
        out["verdict"] = "insufficient_history"
        out["reason"] = ("%d observation(s) so far; %d are needed before any discount verdict"
                         % (len(prices), MIN_OBSERVATIONS))
        return out

    below_median = prices[-1] < out["median"] * 0.995
    at_window_low = prices[-1] <= out["min_window"] * 1.001
    if out["struck_status"] == "unverified":
        out["verdict"] = "discount_unverified"
        out["reason"] = ("current %.0f is below the %s %.0f, but the store's struck price %.0f "
                         "was never seen in our own readings for this store"
                         % (prices[-1], out["window_label"], out["median"], struck))
    elif below_median and at_window_low:
        out["verdict"] = "real_discount"
        out["reason"] = ("current %.0f is below the %s %.0f and is the lowest price we have "
                         "observed for this store" % (prices[-1], out["window_label"], out["median"]))
    elif below_median:
        out["verdict"] = "below_median_not_lowest"
        out["reason"] = ("below the %s %.0f, but %.0f was observed cheaper earlier in the window"
                         % (out["window_label"], out["median"], out["min_window"]))
    else:
        out["verdict"] = "no_real_discount"
        out["reason"] = ("current %.0f is not below the %s %.0f"
                         % (prices[-1], out["window_label"], out["median"]))
    return out
