# Price Radar

A small, polite price crawler for seven Egyptian retailers: B.TECH, Raya Shop, Elaraby
Group, Jumia Egypt, Vodafone Egypt, WE Egypt and Compume. Each run reads the tracked product pages, stores
one price snapshot per listing per day in SQLite, and prints a change report: a price
move of 3% or more at the same seller, a stock flip, or a listing that stopped being
buyable.

`seeds/stores_status.csv` records which of the thirteen stores tested can be read this
way and which cannot yet: four refuse a plain client (2B, Amazon Egypt, Noon Egypt,
Dubai Phone), and Orange and Etisalat publish no readable price.

It runs here on a GitHub Actions schedule, once an hour, and commits the price log
back to this repository, so the price history lives in `data/price_radar.sqlite3`.
The raw page cache is disposable and is not committed.

It respects robots.txt on every host it reads, identifies itself honestly in its user
agent, and reads one page per second per host. Standard library only: no browser, no
API key, no account.

Run it yourself with one command:

```bash
python3 daily_check.py
```

---

## Project notes: Egyptian price radar v1


Working prototype for tracking real prices, real discounts and installment terms on
three Egyptian retailers: **btech.com**, **rayashop.com**, **elarabygroup.com**.

It crawls product pages politely, stores one price snapshot per product per day in
SQLite, captures the BNPL / installment blocks each page exposes, and answers
"what is the cheapest current offer for this product, and is the discount real?".

## Per-seller offers (B.TECH marketplace pages)

A store can put several sellers behind one product URL. B.TECH's product page shows
one headline offer at a time and rotates it between marketplace sellers from day to
day, so the price on that page belongs to an offer, not to the store.

What the tool does about it:

* every reading is stored per seller (`listing_offers`: seller, seller type, fulfiller,
  warranty, price, stock, offer id, and the page's own offers count and lowest-other
  price), so each seller is compared only with its own past;
* a seller's own price change is the only thing reported as a price move;
* the page leading with a different seller is reported as a hand-off between sellers,
  once, and never as a price drop;
* the store's own price is the first-party offer when the page has shown one;
* a price whose offer is not in stock is labelled NOT BUYABLE, and the buyable lowest
  is chosen among in-stock offers only.

Known limit: B.TECH names the other sellers only inside a signed-in dialog that is not
in the server response (the site's own JSON endpoint sits behind a WAF that rejects
this client). Those offers are counted, and their lowest price recorded, but they are
not attributed to a seller.

## Run it

```bash
cd ~/price-radar
python3 -m radar init                                   # create data/price_radar.sqlite3
python3 -m radar crawl --store elaraby --keyword "قلاية هوائية" --limit 5
python3 -m radar crawl --store btech --keyword "galaxy-a56" --limit 5
python3 -m radar crawl --url https://btech.com/ar/p/<slug> --url https://www.rayashop.com/en/<slug>
python3 -m radar query "غسالة LG F4Y2VYGYP"              # cheapest offer + verdict + installments
python3 -m radar query "سامسونج جالكسي A56" --refresh     # re-read live prices first
python3 -m radar report                                 # catalog, history, installment coverage, request log
python3 -m radar caps                                   # per-store capabilities and why
python3 -m radar selftest                               # parser + verdict fixtures (no network, no real data)
```

## Politeness

* Bot identity: `InstinctPriceRadarBot/0.1 (polite price monitor; respects robots.txt)`.
  Set `PR_CONTACT=...` to add a contact address. It never pretends to be a browser.
* robots.txt is fetched per host, cached for 24h, and checked before every request;
  refusals are logged and skipped (`crawl_log.robots_ok = 0`).
* One request per host every 1.0s (`PR_MIN_INTERVAL`), so 60 requests/minute - under
  the 200/minute ceiling in the brief.
* Responses are cached on disk (6h pages, 24h robots, 7d sitemaps) so re-runs and
  repeated queries do not re-hit the stores.
* Every request is written to `crawl_log` (status, bytes, robots verdict).

## Stores (what actually works, measured 9 Dec 2026)

| store | discovery | structured data | installments in server HTML | blocking |
|---|---|---|---|---|
| B.TECH | `sitemap.xml` (62,092 urls, 61,710 products) | schema.org JSON-LD Product+Offer | provider logos only | none |
| Raya Shop | seeded product URLs (listings are client-rendered, sitemap has no products) | schema.org JSON-LD Product+Offer | none: plans load client-side | none |
| Elaraby Group | Magento GraphQL `products(search:)` | GraphQL `price_range` (final + regular price) | PDP HTML unreadable (404 to bot UA, JS challenge to browser UA) | PDP HTML only |

## Modules

```
radar/config.py        stores, bot identity, rate limits, cache TTLs
radar/http.py          PoliteFetcher: robots + rate limit + cache + request log
radar/jsonld.py        schema.org Product/Offer extraction (@graph, arrays, AggregateOffer)
radar/parse.py         page -> record: JSON-LD, struck-through price, installments
radar/identity.py      model extraction, specs, exact-match key, alias rules
radar/compare.py       grouping: what may be compared and what is only "different model"
radar/installments.py  BNPL provider detection + plan parsing + total-vs-cash maths
radar/stores.py        one adapter per store (discovery + fetch)
radar/db.py            SQLite schema and upserts
radar/verdict.py       90-day median vs current, 48h low, struck-price corroboration
radar/cli.py           init / crawl / query / report / caps / selftest
seeds/rayashop.txt     product URLs for the store whose listings are client-rendered
seeds/aliases.json     explicit, reviewable alias rules for known variant naming
```

## Product identity: the exact-match rule

Two listings are shown as a cheaper/pricier pair **only** when the model string each
store publishes is identical after case and punctuation normalisation, and the storage
signature (when published) agrees. Nothing is paired on name similarity.

Model sources, in the order the crawler trusts them:

1. `mpn` from JSON-LD,
2. a model label in the description (`رقم الموديل: HD9200/91`),
3. the model printed at the end of the product name (`... - F4Y2VYGYP`),
4. the store's own sku when it looks like a manufacturer part number (all caps, e.g.
   `KF-AF70RT-ES2`; mixed-case retailer skus such as `8162-Teba` are rejected),
5. a part-number-shaped token inside the name (`... Black - HD9200 (`).

A model found only as a marketing token (`A56`) is displayed but **never** used for
matching: the store did not publish a model, so the listing cannot be paired. Listings
with no published model are printed with prices and no cheapest claim.

Variant naming is resolved only by `seeds/aliases.json`, which names the exact model
strings it covers:

```json
[{"id": "sharp-kf-af70rt", "models": ["KF-AF70RT-S3", "KF-AF70RT-ES2"],
  "canonical": "KF-AF70RT", "note": "retailer suffix", "evidence": "<url or note>",
  "approved_by": "<who approved>"}]
```

The file ships empty: no alias is applied unless a human adds the rule. Without a rule
`KF-AF70RT-S3` and `KF-AF70RT-ES2` are reported as different models.

Every comparison row shows the model number and the key specs (capacity, storage/RAM,
wattage, colour) next to the price, and near misses are listed under
`NOT COMPARABLE (model differs, so no cheaper/pricier claim)`.

## Name search: how a product name becomes candidates

`python3 -m radar find "<name>"` asks each store the way that store exposes search,
and `python3 -m radar query "<name>"` runs the same discovery automatically when the
catalog holds no cross-store pair. `crawl --store X --keyword "<name>"` uses it too.
Search strings come from `seeds/terms.json`, a hand-maintained Arabic-to-English
glossary plus a few synonyms; nothing is machine-translated and no product is guessed.

* **btech** - sitemap-derived index: product URLs straight from `sitemap.xml`, plus the
  category pages the sitemap lists, whose embedded product JSON gives name, price and
  stock in one request. Known gap: marketplace listings published only under
  `/en/p/<uuid>` are in neither, so a keyword search can miss a product B.TECH does
  sell (`STH3020-16` is one), and the site's own search page is disallowed by robots.txt.
* **rayashop** - the GraphQL endpoint Raya's own front end calls, used only when a seed
  URL does not already answer the query. Rules, enforced in code and covered by a
  selftest fixture: one query at a time, never in parallel; one retry after a
  `PR_SEARCH_BACKOFF` wait (default 45s); a second 429, or any 403/503 challenge, stops
  that host for the rest of the run and the stop is printed. No retry ladder, no
  workaround. That host's `robots.txt` is itself 429 to us; the site's `robots.txt`
  disallows the HTML search pages and query-string filters, which are never fetched.
* **elaraby** - Magento `products(search:)`, which matches Arabic terms well and returned
  nothing for English-only terms on the same product.

Discovery output is candidates, not answers: each is crawled as a normal product page,
its model extracted, and only then compared by exact model.

## Offer terms: a shared model is necessary, not sufficient

Two listings of one model can be different offers. Every listing carries the terms its
own page publishes, and the output shows them next to the price:

| field | where it comes from |
| --- | --- |
| seller | B.TECH payload `store_name`; Raya's `Sold By` seller link |
| seller_type | B.TECH `is_sold_by_btech`; Raya first party when the seller name starts with "Raya" |
| fulfiller | B.TECH `is_fulfilled_by_btech`; Raya does not publish it |
| warranty, warranty_provider | B.TECH payload `warranty`; Raya's Warranty label and the title tag |
| delivery, delivery_cost | B.TECH delivery flags; Raya's Shipping Information block |
| other_offers | B.TECH `offers_count` and `lowest_other_offer_price` |

A field the page does not publish reads **not stated**. Nothing is inferred: Elaraby's
GraphQL product data has no seller, warranty or delivery field, so every one of those
reads not stated for Elaraby.

Same-model listings at one store are then split two ways:

* **SAME MODEL, DUPLICATE LISTINGS** - seller, fulfiller, warranty and delivery all match,
  so the cheaper one is the same offer.
* **SAME MODEL, SEPARATE OFFERS** - any of those differ, so neither replaces the other.
  The block names which terms differ and prints each offer's terms under its price.

`STH3020/16` at Raya is the live example: 2,999 from Raya Shop with a 1-year warranty and
3,299 from Raya Distribution with a 2-year warranty are separate offers, not duplicates.
B.TECH's 2,880 is a Nile_store marketplace offer fulfilled by B.TECH with a 30-day
warranty, and its page says there are two offers on that model.

## A price read once is not a current price

Every price row carries the number of distinct readings behind it. A single reading is
marked with an asterisk and the lowest-price line says "as last read <timestamp>, single
observation, not re-read since". It is never presented as the current price, and no
discount claim can rest on one reading.

## Three claims, kept separate

The query output never merges these, because they rest on different evidence:

1. **LOWEST OF THE LISTINGS CHECKED** - the lowest price among the listings this run
   actually read, with the exact model, the variant specs, stock status and the local
   reading timestamp. The wording is "lowest of the N listings checked", never "cheapest
   in Egypt": delivery cost and any mandatory fees are not checked, so it is not a
   buyability claim. An out-of-stock listing can be lower; it is shown but not chosen.
2. **OBSERVED PRICE CHANGE AT THE SAME SELLER** - only our own readings at that store,
   over our own history. This is the only basis for saying a price dropped. One reading
   means no drop can be claimed, whatever the store or another store advertises.
3. **INSTALLMENT TOTAL** - `verified` only when the upfront payment, every instalment and
   all mandatory fees are known and the arithmetic is shown; otherwise `unknown` with the
   reason per store. A monthly figure alone is never reported.

## Real-discount verdict

Per store-product, from `snapshots` (`verdict.analyze`):

1. `median` = median of daily prices over the window (90 days once history exists);
   `min_48h` = lowest price in 48h; `new_low` = is the current price the lowest we have
   ever seen at that store.
2. A discount counts as **real** only when the current price is below the median **and**
   it is at the 48h low **and** the store's struck-through price is `corroborated`, which
   means we ourselves read that store at that price during our history. Nothing else can
   corroborate it: a lower price for the same model at another store is a cross-store
   difference, not evidence about this store's past, and the tool reports the struck
   price as `unverified` instead of repeating it as a saving.
3. Fewer than 7 distinct observations returns `insufficient_history` rather than a guess.

`python3 -m radar selftest` runs the whole chain on fixtures: a 30-day synthetic history
returns `real_discount` when the current price is below the median and at the 48h low,
and a struck-price pair shows `unverified` without our own readings at that price and
`corroborated` once our history reached it.

## Observations and detection latency

One reading per product per crawl, so **crawl days are not observation counts**. Every
verdict prints how many distinct observations sit behind it, and `radar report` lists the
count and the first/last reading per product. With the daily crawl, a price change is
seen at the next crawl: real detection latency is up to about 24 hours. This build cannot
deliver instant alerts, and the output says so.

## Installments

`installments.py` detects Valu, Souhoola, Aman, Takseety (تكسطيلي), Mylo, Sympl and
Contact, then parses plans written in the page text clause by clause: monthly amount,
number of months, down payment, computed total payable, markup over the cash price, and
`interest_free` (total within 0.5% of cash). It also flags the case where a page says
"بدون فوائد" but the arithmetic shows a markup.

On these three stores in December 2026 **no per-product plan amounts exist in server
HTML** - B.TECH ships the plan-picker strings but fetches the amounts after interaction
and its own copy says interest and admin fees depend on the plan chosen after the order;
Raya renders an installment skeleton and loads plans client-side; Elaraby's product HTML
cannot be read by a plain client and its GraphQL schema has no installment field. The
crawler records that per store (`caps`) and per product (`installment_plans.status`)
instead of inventing numbers. Getting real totals needs a browser session that opens the
plan widget, or the providers' own APIs.

## Known limits (v1)

* History starts with the first run; verdicts need 7 distinct observations, a real 90-day
  median needs 90 days of crawling, and detection latency is up to one crawl interval
  (about 24h on the daily schedule).
* Raya discovery is a seed list; its listings expose no product URLs to a plain client.
* Cross-store matching is exact-model only, so products a store does not publish a model
  for (most phones on B.TECH and Raya) never get compared, and variant naming such as
  `KF-AF70RT-S3` vs `KF-AF70RT-ES2` stays unmatched until an alias rule is approved.
* Elaraby prices come from GraphQL, so its installment blocks are not captured at all.
* No purchases, no accounts, no paid APIs, no anti-bot workarounds.
