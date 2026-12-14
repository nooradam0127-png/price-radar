"""Grouping and comparison rules for cross-store offers."""
from . import offers


SPEC_FIELDS = ("watts", "capacity_kg", "capacity_l", "storage_gb", "ram_gb")


def spec_conflict(a, b):
    """A published spec that both listings give and that differs.

    The same model number can sit on two different products when a store reuses
    it (a 180 W and a 1800 W listing under one sku, for instance). Those are not
    the same product, so they are never ranked against each other.
    """
    specs_a, specs_b = a.get("specs") or {}, b.get("specs") or {}
    for field in SPEC_FIELDS:
        va, vb = specs_a.get(field), specs_b.get(field)
        if va and vb and str(va).strip().lower() != str(vb).strip().lower():
            return field, va, vb
    return None


def _cluster(rows):
    """Split rows into groups that share a model key without contradicting specs."""
    clusters = []
    for row in rows:
        for cluster in clusters:
            if all(spec_conflict(row, other) is None for other in cluster):
                cluster.append(row)
                break
        else:
            clusters.append([row])
    return clusters


def _stores(products):
    return {p.get("store") for p in products}


def duplicates(products):
    """Same store, same model, more than one listing. Keyed by (store, match key).

    Two listings of one model at one store are not a comparison: they are
    duplicate listings, and the caller reports them as such.
    """
    out = {}
    for group in same_model_offers(products):
        if group["kind"] == "duplicate":
            out[(group["store"], group["key"])] = group["rows"]
    return out


def same_model_offers(products):
    """Same-model listings at one store, split into duplicates and separate offers.

    A shared model number is necessary but not sufficient: offers that differ in
    seller, fulfiller, warranty or delivery are separate offers, not duplicates.
    """
    buckets = {}
    for product in products:
        key = product.get("match_key")
        if not key:
            continue
        buckets.setdefault((product.get("store"), key), []).append(product)
    out = []
    for (store, key), rows in buckets.items():
        if len(rows) < 2:
            continue
        for index, cluster in enumerate(_cluster(rows)):
            if len(cluster) < 2:
                continue
            first = cluster[0].get("offer") or {}
            differences = []
            for row in cluster[1:]:
                for item in offers.differences(first, row.get("offer") or {}):
                    if item not in differences:
                        differences.append(item)
            out.append({
                "store": store,
                "key": key if len(rows) == len(cluster) else "%s#%d" % (key, index),
                "rows": cluster,
                "kind": "separate" if differences else "duplicate",
                "differences": differences,
            })
    return out


def group(products, rules):
    """Group products by exact match key. Products with no published model stay alone."""
    groups = {}
    for product in products:
        key, rule = product.get("match_key"), None
        if key:
            for candidate in rules:
                if product.get("model_key") in candidate["models"]:
                    rule = candidate
                    key = candidate["canonical"]
                    break
        bucket = groups.setdefault(key, {"key": key, "products": [], "rule": rule})
        bucket["products"].append(product)
        if rule:
            bucket["rule"] = rule
    split = {}
    for key, bucket in groups.items():
        if not key:
            split[key] = bucket
            continue
        clusters = _cluster(bucket["products"])
        for index, cluster in enumerate(clusters):
            name = key if len(clusters) == 1 else "%s#%d" % (key, index)
            split[name] = {"key": key, "products": cluster, "rule": bucket["rule"]}
    return split


def pick(products, rules):
    """Choose the comparable set for one query.

    Returns (comparable_products, excluded, rule). Only products sharing one exact
    match key are comparable; everything else is returned in `excluded` with the
    reason, so the caller can show "different model" instead of a price ranking.
    """
    groups = group(products, rules)
    usable = {k: v for k, v in groups.items() if k and len(v["products"]) > 1}
    cross_store = {k: v for k, v in usable.items() if len(_stores(v["products"])) > 1}
    best = None
    if cross_store:
        # a real cross-store comparison beats duplicate listings at one store
        best = max(cross_store.values(),
                   key=lambda v: (len(_stores(v["products"])), len(v["products"])))
    elif usable:
        best = max(usable.values(), key=lambda v: len(v["products"]))
    else:
        identified = {k: v for k, v in groups.items() if k}
        if identified:
            best = max(identified.values(), key=lambda v: len(v["products"]))
    if best is None:
        comparable, chosen_key, rule = [], None, None
    else:
        comparable, chosen_key, rule = best["products"], best["key"], best["rule"]
    excluded = []
    for product in products:
        if product in comparable:
            continue
        other_key, other_rule = product.get("match_key"), None
        if other_key:
            for candidate in rules:
                if product.get("model_key") in candidate["models"]:
                    other_rule = candidate
                    other_key = candidate["canonical"]
                    break
        if not other_key:
            reason = "store publishes no model number, so it cannot be matched"
        elif chosen_key and other_key == chosen_key:
            conflict = None
            for other in comparable:
                conflict = conflict or spec_conflict(product, other)
            if conflict:
                reason = "same model number, different published %s (%s vs %s)" % conflict
            else:
                reason = "not in the compared set"
        elif chosen_key and other_key != chosen_key:
            reason = "different model"
        else:
            reason = "not in the compared set"
        excluded.append({"product": product, "reason": reason,
                         "model": product.get("model_raw"), "rule": other_rule})
    return comparable, excluded, rule
