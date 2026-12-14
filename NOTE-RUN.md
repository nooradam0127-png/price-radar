# Running the price crawl from a clean machine

## What this is
A polite price crawler for three Egyptian stores (B.TECH, Raya Shop, Elaraby Group).
One run reads every tracked listing, stores one price snapshot per listing per day,
and prints a change report. No browser, no account, no API key.

## Python
Tested on Python 3.10.12. Requires 3.9 or newer (the code uses `zoneinfo`).
On a GitHub runner, `python3` (3.11/3.12) works as-is.

## Dependencies
None. The crawler is standard library only: `urllib`, `sqlite3`, `json`, `re`, `csv`,
`statistics`, `zoneinfo`.
`beautifulsoup4` and `lxml` are optional: if they happen to be installed the HTML text
extraction uses them, otherwise an equivalent standard-library path runs. Both paths
produced identical parsed records on all 24 cached product pages, and a run with bs4
and lxml deliberately blocked read 3 listings with 0 failures. So no `pip install`
step is needed in the workflow.

## The one command
```
cd price-radar
python3 daily_check.py
```
Run it from the project root: the modules import as `radar.*` relative to the working
directory. It creates `data/` on the first run and loads the tracked listings from
`seeds/tracked.csv` when the database is empty.

Optional environment variables (all have safe defaults):
`PR_MIN_INTERVAL` (seconds between requests to one host, default 1.0),
`PR_CACHE_TTL` (page cache seconds, default 21600; `daily_check.py` sets it to 0 so a
daily reading is always today's page), `PR_TIMEOUT` (45),
`PR_CONTACT` (an email address added to the bot's user agent),
`PR_SEED_LIMIT` (cap how many seeded listings the first run loads, for a smoke test).

## How long one crawl takes
About 30 seconds for the 30 tracked listings (30 HTTP requests, one at a time per host,
about one request per second). A 4-listing smoke test took 4.6 seconds. Runtime is
dominated by the deliberate rate limit, not by parsing.

## Browser requirement
None. Plain HTTPS with `urllib`, HTML and embedded JSON parsed in-process. No headless
Chrome, no Selenium, no Playwright, nothing to install.

## Where it writes
* `data/price_radar.sqlite3` - the price log. Created automatically; a few hundred KB
  for 30 listings over a few days.
* `data/cache/` - raw page cache, disposable, safe to delete (about 2 MB for 30 pages).
* stdout - the change report (what the workflow log shows).
Nothing is written outside the project directory.

## Credentials
None. No API key, no login, no cookie, no account. The crawler identifies itself as
`InstinctPriceRadarBot/0.1` and respects each store's `robots.txt`. Raya's search API is
rate limited and answers 429: the code retries once after a 45 second pause and then
stops using that endpoint for the rest of the run.

## Files in the bundle
* `radar/` - the crawler: `http.py` (robots, rate limit, cache), `jsonld.py` (schema.org
  Product/Offer), `parse.py` (page parsing), `identity.py` (model extraction and exact
  matching), `offers.py` (per-offer terms), `compare.py` (same-model grouping),
  `search.py` (name search per store), `stores.py` (per-store adapters),
  `installments.py`, `db.py` (SQLite), `verdict.py` (price analysis), `cli.py`.
* `daily_check.py` - the daily entry point used by the schedule.
* `seeds/tracked.csv` - the tracked models: 30 listings, `store,url,name,model,...`.
  This is the list to edit to track a different product.
* `seeds/terms.json` - Arabic-to-English glossary used to widen a product-name search.
* `seeds/rayashop.txt` - seed product URLs for Raya (its listing pages are
  client-rendered, so its catalogue cannot be walked like B.TECH's sitemap).
* `seeds/aliases.json` - explicit variant-equivalence rules. Empty on purpose: no
  alias is applied until the user rules on one.
* `samples/price_log_sample.csv` - the shape of the stored price log (two crawl days).
* `samples/listing_offers_sample.csv` - the per-seller offer rows for the same days.

## Two rules the output keeps
1. A change of seller is never reported as a price move. B.TECH rotates the headline
   offer between marketplace sellers, so each seller is compared only with its own past.
2. A price whose offer is not in stock is labelled `NOT BUYABLE`, and the "buyable
   lowest" is chosen among in-stock offers only.

## Notes for the GitHub Actions workflow (for whoever writes it)
* Cron runs in UTC. Cairo is UTC+2 in winter and UTC+3 in summer (Egypt reinstated
  daylight saving), so a fixed `0 7 * * *` is 09:00 in winter and 08:00 in summer.
  Either accept the seasonal hour or use two cron lines and let the crawler skip a run
  it has already done that day.
* The SQLite file has to survive between runs: commit `data/price_radar.sqlite3` back
  to the repo, or carry it as a workflow artifact and download it before the crawl.
  `data/cache/` does not need to survive.
* The repo must be public for the free Actions minutes; the code and the data contain
  no credentials.
* First run: `PR_SEED_LIMIT=3 python3 daily_check.py` proves the workflow end to end in
  a few seconds before turning on the full 30-listing crawl.

## The thirteen stores (as tested on 14 Dec 2026)

| store | status | tracked listings | what was found |
|---|---|---|---|
| B.TECH | live | 10 | JSON-LD Product/Offer on the product page |
| Raya Shop | live | 14 | store's own product data; rate limited, one query at a time |
| Elaraby Group | live | 6 | GraphQL product data; the product page itself is not readable by a plain client |
| Jumia Egypt | live | 1 | product page 200 with schema.org Product JSON-LD (the homepage returns 403, product URLs work) |
| Vodafone Egypt | live | 1 | eshop.vodafone.com.eg product page with JSON-LD ProductGroup and a price meta tag |
| WE Egypt | live (selector) | 1 | no JSON-LD; price read from the Liferay price block in `radar/selectors.py` |
| Compume | live (selector) | 1 | no JSON-LD; price read from the OpenCart `cash_price` block. The page's "20 EGP/month" mini-cash figure is recorded as a monthly figure with the total unknown |
| Orange Egypt | not readable | 0 | Angular SSR app: the served HTML has no price and no price meta, and the page bundle exposes no API base to call |
| Etisalat e& | not readable | 0 | the e-shop host stopped answering this client (connection error on repeat attempts); the one answer it gave was an 8.8 KB app shell with no product data |
| 2B | blocked | 0 | robots.txt and product pages both answer 403 to this client |
| Amazon Egypt | blocked | 0 | product page answers 503 to this client; robots.txt also disallows search paths |
| Noon Egypt | blocked | 0 | noon.com/egypt-en does not answer this client at all |
| Dubai Phone | throttled | 0 | two attempts, minutes apart, both answered 429 |

`seeds/stores_status.csv` carries the same table so the workflow can print it.

### Adding a store that is not live yet
The generic reader is already wired: a store needs product URLs in `seeds/tracked.csv`,
a host mapping in `radar/stores.py` (`HOSTS`) and an entry in `radar/config.py`
(`STORES`). The reader is JSON-LD first, then a page-text fallback for price and terms.
WE and Compume are now live through a per-store selector in `radar/selectors.py`
(`EXTRACTORS` maps a store slug to a function that returns price, stock and any
installment figure the page itself shows). Adding another markup-only store is one
function there. Orange and Etisalat are not read at all: Orange serves an Angular app
with no price in the HTML and no API base in its bundle, and the Etisalat e-shop host
refuses this client outright.

### Installment capture on the phone operators
Vodafone's e-shop page and Jumia's product page both advertise installment providers in
the page text, and the crawler records the provider list. Neither publishes plan amounts
(monthly figure, upfront payment, total) in the server response, so the installment line
reads `unknown - providers advertised: ...` rather than an estimate. A store that
publishes only a monthly figure would be reported as a monthly figure with the total
stated as unknown, never multiplied out.
