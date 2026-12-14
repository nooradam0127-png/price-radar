# Demo run - 2026-12-10 07:39 (Africa/Cairo)

Verbatim output of `bash demo.sh`, regenerated on every run.

```
=== price-radar demo 2026-12-10 07:38 EET ===

########## 1) NAME SEARCH: the user types a product name in Arabic
QUERY: مكواة بخار فيليبس محمولة
DISCOVERY: the catalog holds no cross-store pair for this name, so each store's
           own search is asked now:
  [btech] discovered 3 candidate(s)
    skip https://btech.com/ar/p/philips-electric-handheld-steam-iron-900-watt-white-sth1000-10 (page not found: the sitemap entry is stale)
    read btech         6,499 EGP  in_stock     HS115                      https://btech.com/ar/p/arshia-handheld-steam-iron-1800-watt-black-blue-hs115-3069
    read btech         2,297 EGP  in_stock     HS115                      https://btech.com/ar/p/arshia-handheld-steam-iron-180-watt-black-hs115-3069
  [rayashop] discovered 3 candidate(s)
    read rayashop      2,499 EGP  in_stock     DST3020/26                 https://www.rayashop.com/en/philips-3000-series-steam-iron-2200-watt-blue-dst3020-26-5849e232
    read rayashop      3,775 EGP  in_stock     DST5010/10                 https://www.rayashop.com/en/philips-5000-series-steam-iron-2400-watt-grey-dst501010-188295-talaat-8ccf28f4-e678dac0
    read rayashop     10,299 EGP  in_stock     DST8041-86-black-Teba      https://www.rayashop.com/en/philips-series-8000-steam-iron-3000-watt-350-ml-black-dst804186-international-warranty-2
  [elaraby] discovered 1 candidate(s)
    skip https://www.elarabygroup.com/ar/karcher-steam-cleaner-2000-watt-white-sc-4easy-fix-iron (Elaraby's product page is unreadable to this client and its GraphQL search did not return this listing)
MATCH: model HS115 from one store only (btech: description)

LOWEST OF THE LISTINGS CHECKED
  store      model         variant / specs           last read stock        read at (local)
  -----------------------------------------------------------------------------------------
  btech      HS115         1800 W, black                 6,499 in_stock     2026-12-10 07:38*
  * one reading only: a price we have read once, at the timestamp shown, not a confirmed current price
  -> lowest of the 1 listings checked: btech HS115, 6,499 EGP as last read 2026-12-10 07:38, in_stock, single observation, not re-read since
     https://btech.com/ar/p/arshia-handheld-steam-iron-1800-watt-black-blue-hs115-3069
  -> not a buyability claim: delivery cost and any mandatory fees were not checked
  -> every listing above is from one store, so this is not a cross-store comparison

OFFER TERMS AS PUBLISHED ON EACH LISTING ('not stated' means the page did not say)
  btech          6,499 EGP  seller Nile_store (marketplace seller) trading as Mohamed Kottb, fulfilled by the seller, warranty ضمان 30 يوم, delivery home delivery available; cost not stated
      other offers on this page: 3 offer(s) on this model; next lowest 2299 EGP

OBSERVED PRICE CHANGE AT THE SAME SELLER (our own readings only)
  btech      -black-blue-hs115-3069 1 observation (2026-12-10 07:38): no earlier reading, so no drop can be claimed
  -> readings arrive once per crawl. On the current daily schedule a change is seen at
     the next crawl, so it can be up to about 24 hours old when reported. No instant alerts.

INSTALLMENT TOTAL
  btech      -black-blue-hs115-3069 unknown - providers advertised: aman, contact, mylo, souhoola, valu; plan amounts are loaded after interaction
  -> verified only when the upfront payment, every instalment and all mandatory fees are
     known and the arithmetic is shown; a monthly figure alone is never reported

DISCOUNT CHECK AGAINST OUR OWN HISTORY
  btech      -black-blue-hs115-3069 insufficient_history - 1 observation(s) so far; 7 are needed before any discount verdict

NOT COMPARABLE (so no cheaper/pricier claim is made):
  btech      model HS115          180 W, black                 2,297 EGP  -> same model number, different published watts (180 W vs 1800 W)
      https://btech.com/ar/p/arshia-handheld-steam-iron-180-watt-black-hs115-3069

########## 2) NAME SEARCH inside the crawler: a model number, one store
[rayashop] discovered 6 candidate(s) for 'STH3020'
  note: search API answered 429; one retry after a 45s wait
  candidate STH3020/16                       3,299 EGP  in_stock     https://www.rayashop.com/en/philips-3000-series-garment-steamers-1000-watt-120-ml-white-sth302016-international-warranty-2
  candidate STH3020/10                       6,452 EGP  in_stock     https://www.rayashop.com/en/philips-3000-series-portable-steam-iron-1000-watt-120-ml-white-sth302010-international-warranty-3
  candidate STH3020/16                       2,999 EGP  in_stock     https://www.rayashop.com/en/philips-3000-series-portable-steam-iron-1000-watt-120-ml-white-sth302016-2
  candidate STH3020/16                       5,736 EGP  in_stock     https://www.rayashop.com/en/philips-3000-series-garment-steamers-1000-watt-120-ml-white-sth302016-international-warranty-1
  candidate HPT302S                          5,346 EGP  in_stock     https://www.rayashop.com/en/purity-exep-built-in-gas-hob-2-burners-30-cm-stainless-steel-hpt302s-hpt302s-stainless-steel-smarthomeappliances
  candidate BT3520                           2,312 EGP  in_stock     https://www.rayashop.com/en/braun-series-3-rechargeable-beard-trimmer-black-bt3520-4-4b7e56fc
  ok  rayashop       3299 EGP  in_stock    providers_without_terms      Philips 3000 Series Portable Steam Iron, 1000 Watt, 120 ml
  ok  rayashop       6452 EGP  in_stock    providers_without_terms      Philips 3000 Series Portable Steam Iron, 1000 Watt, 120 ml
  ok  rayashop       2999 EGP  in_stock    providers_without_terms      Philips 3000 Series Portable Steam Iron, 1000 Watt, 120 ml
  ok  rayashop       5736 EGP  in_stock    providers_without_terms      Philips 3000 Series Portable Steam Iron, 1000 Watt, 120 ml
  ok  rayashop       5346 EGP  in_stock    providers_without_terms      Purity EXEP Built In Gas Hob, 2 Burners, 30 cm, Stainless 
  ok  rayashop       2312 EGP  in_stock    providers_without_terms      Braun Series 3 Rechargeable Beard Trimmer, Black - BT3520
crawled 6 product page(s), 0 failed, 7 HTTP requests made

########## 3) THE SAME PRODUCT ACROSS STORES, plus same-store duplicate listings
QUERY: STH3020/16
MATCH: exact model STH3020-16, STH3020/16 (btech: description, rayashop: name-model, rayashop: name-tail)

LOWEST OF THE LISTINGS CHECKED
  store      model         variant / specs           last read stock        read at (local)
  -----------------------------------------------------------------------------------------
  btech      STH3020-16    1000 W, white                 2,880 in_stock     2026-12-10 07:37*
  rayashop   STH3020/16    1000 W, white                 2,999 in_stock     2026-12-10 07:39*
  rayashop   STH3020/16    1000 W, white                 3,299 in_stock     2026-12-10 07:39*
  * one reading only: a price we have read once, at the timestamp shown, not a confirmed current price
  -> lowest of the 3 listings checked: btech STH3020-16, 2,880 EGP as last read 2026-12-10 07:37, in_stock, single observation, not re-read since
     https://btech.com/en/p/2fca4b96-c5d9-4198-af12-ec92a849d9f3
  -> not a buyability claim: delivery cost and any mandatory fees were not checked
  -> these listings have different sellers or terms (see OFFER TERMS below), so the
     lowest price is not automatically the better buy

SAME MODEL, SEPARATE OFFERS (terms differ, so neither replaces the other)
  terms that differ: seller, warranty
  rayashop       3,299 EGP  in_stock     read 2026-12-10 07:39  (single observation)
      seller Raya Distribution (first party (Raya)), fulfilled by not stated, warranty 2 Years (i2 Warranty), delivery 3 - 5 business days inside Cairo & Giza; cost not stated for this listing
      https://www.rayashop.com/en/philips-3000-series-garment-steamers-1000-watt-120-ml-white-sth302016-international-warranty-2
  rayashop       2,999 EGP  in_stock     read 2026-12-10 07:39  (single observation)
      seller Raya Shop (first party (Raya)), fulfilled by not stated, warranty 1 Year, delivery 3 - 5 business days inside Cairo & Giza; cost not stated for this listing
      https://www.rayashop.com/en/philips-3000-series-portable-steam-iron-1000-watt-120-ml-white-sth302016-2
  -> the cheaper listing is not automatically the better buy: the warranty,
     seller or delivery terms above are different, and the user picks which matters

OFFER TERMS AS PUBLISHED ON EACH LISTING ('not stated' means the page did not say)
  btech          2,880 EGP  seller Nile_store (marketplace seller) trading as Mohamed Kottb, fulfilled by B.TECH, warranty 30 days warranty, delivery home delivery available; cost not stated
      other offers on this page: 2 offer(s) on this model; next lowest 2878 EGP
  rayashop       2,999 EGP  seller Raya Shop (first party (Raya)), fulfilled by not stated, warranty 1 Year, delivery 3 - 5 business days inside Cairo & Giza; cost not stated for this listing
  rayashop       3,299 EGP  seller Raya Distribution (first party (Raya)), fulfilled by not stated, warranty 2 Years (i2 Warranty), delivery 3 - 5 business days inside Cairo & Giza; cost not stated for this listing

OBSERVED PRICE CHANGE AT THE SAME SELLER (our own readings only)
  btech      uuid a849d9f3          1 observation (2026-12-10 07:37): no earlier reading, so no drop can be claimed
  rayashop   0-ml-white-sth302016-2 1 observation (2026-12-10 07:39): no earlier reading, so no drop can be claimed
  rayashop   ternational-warranty-2 1 observation (2026-12-10 07:39): no earlier reading, so no drop can be claimed
  -> readings arrive once per crawl. On the current daily schedule a change is seen at
     the next crawl, so it can be up to about 24 hours old when reported. No instant alerts.

INSTALLMENT TOTAL
  btech      uuid a849d9f3          unknown - providers advertised: aman, contact, mylo, souhoola, valu; plan amounts are loaded after interaction
  rayashop   0-ml-white-sth302016-2 unknown - providers advertised: contact, takseety; plan amounts are loaded after interaction
  rayashop   ternational-warranty-2 unknown - providers advertised: contact, takseety; plan amounts are loaded after interaction
  -> verified only when the upfront payment, every instalment and all mandatory fees are
     known and the arithmetic is shown; a monthly figure alone is never reported

DISCOUNT CHECK AGAINST OUR OWN HISTORY
  btech      uuid a849d9f3          insufficient_history - 1 observation(s) so far; 7 are needed before any discount verdict
  rayashop   0-ml-white-sth302016-2 insufficient_history - 1 observation(s) so far; 7 are needed before any discount verdict
      store's struck price 3,749: unverified. We have no reading of this store at that
      price; a lower price at another store for the same model is a cross-store
      difference, not evidence about this store's past.
  rayashop   ternational-warranty-2 insufficient_history - 1 observation(s) so far; 7 are needed before any discount verdict
      store's struck price 4,124: unverified. We have no reading of this store at that
      price; a lower price at another store for the same model is a cross-store
      difference, not evidence about this store's past.

NOT COMPARABLE (so no cheaper/pricier claim is made):
  rayashop   model STH3020/16-White-INT-Teba 1000 W, white                5,736 EGP  -> different model
      https://www.rayashop.com/en/philips-3000-series-garment-steamers-1000-watt-120-ml-white-sth302016-international-warranty-1
  rayashop   model STH3020/10-White-INT-Teba 1000 W, white                6,452 EGP  -> different model
      https://www.rayashop.com/en/philips-3000-series-portable-steam-iron-1000-watt-120-ml-white-sth302010-international-warranty-3

########## 4) HOME APPLIANCE / KITCHENWARE / PHONE (earlier demos, unchanged)
QUERY: غسالة LG F4Y2VYGYP
MATCH: exact model F4Y2VYGYP (btech: description, rayashop: name-tail)

LOWEST OF THE LISTINGS CHECKED
  store      model         variant / specs           last read stock        read at (local)
  -----------------------------------------------------------------------------------------
  rayashop   F4Y2VYGYP     9 kg, silver                 28,647 in_stock     2026-12-10 07:38
  btech      F4Y2VYGYP     9 kg, silver                 29,999 in_stock     2026-12-10 07:38
  -> lowest of the 2 listings checked: rayashop F4Y2VYGYP, 28,647 EGP as last read 2026-12-10 07:38, in_stock, 2 observations
     https://www.rayashop.com/en/lg-thinq-digital-front-load-full-automatic-washing-machine-with-inverter-technology-9-kg-platinum-silver-f4y2vygyp
  -> not a buyability claim: delivery cost and any mandatory fees were not checked
  -> these listings have different sellers or terms (see OFFER TERMS below), so the
     lowest price is not automatically the better buy

OFFER TERMS AS PUBLISHED ON EACH LISTING ('not stated' means the page did not say)
  rayashop      28,647 EGP  seller Appliance Zone (marketplace seller), fulfilled by not stated, warranty 5 Years, delivery 5 - 7 business days inside Cairo & Giza; cost not stated for this listing
  btech         29,999 EGP  seller NIDC-STORE (marketplace seller), fulfilled by the seller, warranty ضمان 5 سنوات, delivery home delivery available; cost not stated
      other offers on this page: 4 offer(s) on this model; next lowest 29600 EGP

OBSERVED PRICE CHANGE AT THE SAME SELLER (our own readings only)
  rayashop   tinum-silver-f4y2vygyp 2 observations, 2026-12-09 21:41 .. 2026-12-10 07:38: 28,647 -> 28,647 (+0.00%)
  btech      tinum-silver-f4y2vygyp 2 observations, 2026-12-09 21:40 .. 2026-12-10 07:38: 29,999 -> 29,999 (+0.00%)
  -> readings arrive once per crawl. On the current daily schedule a change is seen at
     the next crawl, so it can be up to about 24 hours old when reported. No instant alerts.

INSTALLMENT TOTAL
  rayashop   tinum-silver-f4y2vygyp unknown - providers advertised: contact, takseety; plan amounts are loaded after interaction
  btech      tinum-silver-f4y2vygyp unknown - providers advertised: aman, contact, mylo, souhoola, valu; plan amounts are loaded after interaction
  -> verified only when the upfront payment, every instalment and all mandatory fees are
     known and the arithmetic is shown; a monthly figure alone is never reported

DISCOUNT CHECK AGAINST OUR OWN HISTORY
  rayashop   tinum-silver-f4y2vygyp insufficient_history - 2 observation(s) so far; 7 are needed before any discount verdict
      store's struck price 35,809: unverified. We have no reading of this store at that
      price; a lower price at another store for the same model is a cross-store
      difference, not evidence about this store's past.
  btech      tinum-silver-f4y2vygyp insufficient_history - 2 observation(s) so far; 7 are needed before any discount verdict
QUERY: Tornado TM-25MK
MATCH: exact model TM-25MK (btech: description, elaraby: sku)

LOWEST OF THE LISTINGS CHECKED
  store      model         variant / specs           last read stock        read at (local)
  -----------------------------------------------------------------------------------------
  elaraby    TM-25MK       25 L, 900 W, black            6,499 out_of_stock 2026-12-10 07:38
  btech      TM-25MK       25 L, 900 W, black            7,499 in_stock     2026-12-10 07:38
  -> lowest of the 2 listings checked: btech TM-25MK, 7,499 EGP as last read 2026-12-10 07:38, in_stock, 2 observations
     https://btech.com/ar/p/tornado-microwave-25l-900w-tm-25mk
     note: elaraby is 6,499 EGP but out of stock
  -> not a buyability claim: delivery cost and any mandatory fees were not checked
  -> every listing above is from one store, so this is not a cross-store comparison

OFFER TERMS AS PUBLISHED ON EACH LISTING ('not stated' means the page did not say)
  elaraby        6,499 EGP  seller not stated, fulfilled by not stated, warranty not stated, delivery not stated; cost not stated
  btech          7,499 EGP  seller معرض غصن الزيتون (marketplace seller), fulfilled by the seller, warranty ضمان 12 شهر, delivery home delivery available; cost not stated
      other offers on this page: 4 offer(s) on this model; next lowest 7490 EGP

OBSERVED PRICE CHANGE AT THE SAME SELLER (our own readings only)
  elaraby    tt-black-color-tm-25mk 2 observations, 2026-12-09 21:41 .. 2026-12-10 07:38: 6,499 -> 6,499 (+0.00%)
  btech      owave-25l-900w-tm-25mk 2 observations, 2026-12-09 21:41 .. 2026-12-10 07:38: 7,499 -> 7,499 (+0.00%)
  -> readings arrive once per crawl. On the current daily schedule a change is seen at
     the next crawl, so it can be up to about 24 hours old when reported. No instant alerts.

INSTALLMENT TOTAL
  elaraby    tt-black-color-tm-25mk unknown - product page not readable by this client; no installment data
  btech      owave-25l-900w-tm-25mk unknown - providers advertised: aman, contact, mylo, souhoola, valu; plan amounts are loaded after interaction
  -> verified only when the upfront payment, every instalment and all mandatory fees are
     known and the arithmetic is shown; a monthly figure alone is never reported

DISCOUNT CHECK AGAINST OUR OWN HISTORY
  elaraby    tt-black-color-tm-25mk insufficient_history - 2 observation(s) so far; 7 are needed before any discount verdict
  btech      owave-25l-900w-tm-25mk insufficient_history - 2 observation(s) so far; 7 are needed before any discount verdict
QUERY: Samsung Galaxy A56
MATCH: none - no store publishes a model number for these listings

NO MODEL PUBLISHED: no store gives a model number for these listings, so no
cheapest/cheaper claim is made. Prices are listed for reference only:
  rayashop   256 GB, 8 GB, graphite        27,299 EGP  in_stock     2 observation(s), read 2026-12-10 07:38
      https://www.rayashop.com/en/samsung-galaxy-a56-dual-sim-256gb-8gb-ram-5g-awesome-graphite-13
  btech      256 GB, 8 GB, graphite        25,242 EGP  in_stock     2 observation(s), read 2026-12-10 07:38
      https://btech.com/ar/p/samsung-galaxy-a56-256gb-8gb-ram-5g-dual-sim-awesome-graphite

DISCOUNT CHECK AGAINST OUR OWN HISTORY
  rayashop   insufficient_history - 2 observation(s) so far; 7 are needed before any discount verdict
  btech      insufficient_history - 2 observation(s) so far; 7 are needed before any discount verdict

########## catalog, history, capabilities
== catalog
  btech        10 products,   9 distinct models
  elaraby       6 products,   6 distinct models
  rayashop     14 products,  13 distinct models
== price history
  36 snapshots across 2 day(s), 2026-12-09 .. 2026-12-10
== observations behind each verdict
  btech      A56              2 observation(s)  2026-12-09T21:40 .. 2026-12-10T07:38
  btech      F4Y2VYGYP        2 observation(s)  2026-12-09T21:40 .. 2026-12-10T07:38
  btech      HD9200/91        1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  btech      HS115            1 observation(s)  2026-12-10T07:38 .. 2026-12-10T07:38
  btech      HS115            1 observation(s)  2026-12-10T07:38 .. 2026-12-10T07:38
  btech      KF-AF70RT-S3     1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  btech      STH3020-16       1 observation(s)  2026-12-10T07:37 .. 2026-12-10T07:37
  btech      TB-600/2-LBLUE   1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  btech      TM-25MK          2 observation(s)  2026-12-09T21:41 .. 2026-12-10T07:38
  btech      TWT-TLN10LWT     1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  elaraby    H3WS38TAMF7B-ELA 1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  elaraby    KF-AF70RT-ES2    1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  elaraby    TFE-A1808MS1A    1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  elaraby    THF-133D         1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  elaraby    TM-25MK          2 observation(s)  2026-12-09T21:41 .. 2026-12-10T07:38
  elaraby    TWT-TLN10LWT     1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  rayashop   6223013811652-PremiumWay 1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  rayashop   A56              2 observation(s)  2026-12-09T21:40 .. 2026-12-10T07:38
  rayashop   BT3520           1 observation(s)  2026-12-10T07:39 .. 2026-12-10T07:39
  rayashop   DST3020/26       1 observation(s)  2026-12-10T07:38 .. 2026-12-10T07:38
  rayashop   DST5010/10       1 observation(s)  2026-12-10T07:38 .. 2026-12-10T07:38
  rayashop   DST8041-86-black-Teba 1 observation(s)  2026-12-10T07:38 .. 2026-12-10T07:38
  rayashop   F4Y2VYGYP        2 observation(s)  2026-12-09T21:41 .. 2026-12-10T07:38
  rayashop   HD9200           1 observation(s)  2026-12-09T21:41 .. 2026-12-09T21:41
  rayashop   HPT302S          1 observation(s)  2026-12-10T07:39 .. 2026-12-10T07:39
  rayashop   KF-DF80RT-EK2    1 observation(s)  2026-12-09T21:40 .. 2026-12-09T21:40
  rayashop   STH3020/10-White-INT-Teba 1 observation(s)  2026-12-10T07:39 .. 2026-12-10T07:39
  rayashop   STH3020/16       1 observation(s)  2026-12-10T07:39 .. 2026-12-10T07:39
  rayashop   STH3020/16       1 observation(s)  2026-12-10T07:39 .. 2026-12-10T07:39
  rayashop   STH3020/16-White-INT-Teba 1 observation(s)  2026-12-10T07:39 .. 2026-12-10T07:39
  cadence: one reading per product per crawl; a daily crawl means detection latency of
  up to about 24 hours, so this build cannot deliver instant alerts.
== installment coverage
  btech      providers_without_terms 13
  elaraby    not_readable           7
  rayashop   providers_without_terms 16
== capabilities
  btech      blocking                     none for a plain HTTP client with a declared bot UA
  btech      discovery                    sitemap https://btech.com/sitemap.xml (62,092 urls, 61,710 product urls)
  btech      installment_status_counts    providers_without_terms=13
  btech      installment_terms_source     store copy states interest and admin fees depend on the plan chosen after the order; nothing per-product in server HTML
  btech      installments                 provider logos only (Mylo/Valu/Souhoola/Aman/Contact): plan amounts are fetched after interaction, no numbers in the HTML
  btech      keyword_search               sitemap product URLs plus category-page product payload; marketplace listings published only under /en/p/<uuid> (e.g. STH3020-16) are in neither, and the site search page is disallowed by robots.txt
  btech      robots                       product pages allowed; disallows /ar/s, /ar/account, /ar/checkout, /ar/not-found
  btech      structured_data              schema.org JSON-LD Product+Offer on every PDP (price, EGP, availability, sku, brand)
  elaraby    blocking                     PDP HTML blocked for plain clients; GraphQL works
  elaraby    discovery                    Magento GraphQL products(search:) at /graphql (no auth)
  elaraby    installment_status_counts    not_readable=7
  elaraby    installments                 PDP HTML returns 404 to a declared bot UA and a JS challenge to a browser UA, so the bank-installment labels on the page cannot be read; no installment field in the GraphQL schema
  elaraby    keyword_search               GraphQL products(search:) matches Arabic terms; English-only terms returned no items for the same product
  elaraby    robots                       SEO product paths allowed; /catalog/product/view/, /catalogsearch/, /customer/ disallowed; /graphql not mentioned
  elaraby    structured_data              GraphQL price_range with final_price and regular_price plus stock_status (regular>final gives a real struck price)
  rayashop   blocking                     none for a plain HTTP client
  rayashop   discovery                    product URLs come from the store's own GraphQL search endpoint; category, brand and sitemap pages carry no product URLs (client-rendered)
  rayashop   duplicate_listings           same model sold through several listing URLs at different prices (STH3020/16: 2,999 / 3,299 / 5,736 EGP); reported as duplicates, never averaged
  rayashop   installment_status_counts    providers_without_terms=16
  rayashop   installments                 installment-plans-section renders a skeleton then loads plans client-side; only provider names are in server HTML
  rayashop   keyword_search               its own GraphQL endpoint (api-rayashop.global.ssl.fastly.net/graphql); answers 429 to this client on most requests, so one retry after 20s then stop; that host's robots.txt is itself 429 to us, while www robots.txt disallows the HTML search pages (/ar/search/, /*?q=)
  rayashop   robots                       product pages allowed; disallows /ar/search/, /ar/cart/, /ar/checkout/, /ar/account/ and query-string filters
  rayashop   structured_data              schema.org JSON-LD Product+Offer on PDP (price, EGP, availability; no struck-through price)
== requests
  (robots.txt)   17 requests, 0 robots-blocked, last 2026-12-10T07:38:48+02:00
  btech        19 requests, 0 robots-blocked, last 2026-12-10T07:38:38+02:00
  elaraby      48 requests, 0 robots-blocked, last 2026-12-10T07:38:47+02:00
  rayashop     47 requests, 0 robots-blocked, last 2026-12-10T07:39:40+02:00

btech      blocking                     none for a plain HTTP client with a declared bot UA  (https://btech.com/robots.txt)
btech      discovery                    sitemap https://btech.com/sitemap.xml (62,092 urls, 61,710 product urls)  (https://btech.com/sitemap.xml)
btech      installment_status_counts    providers_without_terms=13  (-)
btech      installment_terms_source     store copy states interest and admin fees depend on the plan chosen after the order; nothing per-product in server HTML  (https://btech.com/ar/p/lg-inverterwashing-machine-9kg-platinum-silver-f4y2vygyp)
btech      installments                 provider logos only (Mylo/Valu/Souhoola/Aman/Contact): plan amounts are fetched after interaction, no numbers in the HTML  (https://btech.com/ar/p/lg-inverterwashing-machine-9kg-platinum-silver-f4y2vygyp)
btech      keyword_search               sitemap product URLs plus category-page product payload; marketplace listings published only under /en/p/<uuid> (e.g. STH3020-16) are in neither, and the site search page is disallowed by robots.txt  (-)
btech      robots                       product pages allowed; disallows /ar/s, /ar/account, /ar/checkout, /ar/not-found  (https://btech.com/robots.txt)
btech      structured_data              schema.org JSON-LD Product+Offer on every PDP (price, EGP, availability, sku, brand)  (https://btech.com/ar/p/lg-inverterwashing-machine-9kg-platinum-silver-f4y2vygyp)
elaraby    blocking                     PDP HTML blocked for plain clients; GraphQL works  (https://www.elarabygroup.com/graphql)
elaraby    discovery                    Magento GraphQL products(search:) at /graphql (no auth)  (https://www.elarabygroup.com/graphql)
elaraby    installment_status_counts    not_readable=7  (-)
elaraby    installments                 PDP HTML returns 404 to a declared bot UA and a JS challenge to a browser UA, so the bank-installment labels on the page cannot be read; no installment field in the GraphQL schema  (https://www.elarabygroup.com/ar/sharp-air-fryer-1650-watt-7-liter-electronic-touch-screen-glass-panel-stainless-kf-af70rt-es2)
elaraby    keyword_search               GraphQL products(search:) matches Arabic terms; English-only terms returned no items for the same product  (-)
elaraby    robots                       SEO product paths allowed; /catalog/product/view/, /catalogsearch/, /customer/ disallowed; /graphql not mentioned  (https://www.elarabygroup.com/robots.txt)
elaraby    structured_data              GraphQL price_range with final_price and regular_price plus stock_status (regular>final gives a real struck price)  (https://www.elarabygroup.com/graphql)
rayashop   blocking                     none for a plain HTTP client  (https://www.rayashop.com/robots.txt)
rayashop   discovery                    product URLs come from the store's own GraphQL search endpoint; category, brand and sitemap pages carry no product URLs (client-rendered)  (-)
rayashop   duplicate_listings           same model sold through several listing URLs at different prices (STH3020/16: 2,999 / 3,299 / 5,736 EGP); reported as duplicates, never averaged  (-)
rayashop   installment_status_counts    providers_without_terms=16  (-)
rayashop   installments                 installment-plans-section renders a skeleton then loads plans client-side; only provider names are in server HTML  (https://www.rayashop.com/ar/zero-interest-zero-down-payment)
rayashop   keyword_search               its own GraphQL endpoint (api-rayashop.global.ssl.fastly.net/graphql); answers 429 to this client on most requests, so one retry after 20s then stop; that host's robots.txt is itself 429 to us, while www robots.txt disallows the HTML search pages (/ar/search/, /*?q=)  (-)
rayashop   robots                       product pages allowed; disallows /ar/search/, /ar/cart/, /ar/checkout/, /ar/account/ and query-string filters  (https://www.rayashop.com/robots.txt)
rayashop   structured_data              schema.org JSON-LD Product+Offer on PDP (price, EGP, availability; no struck-through price)  (https://www.rayashop.com/en/lg-thinq-digital-front-load-full-automatic-washing-machine-with-inverter-technology-9-kg-platinum-silver-f4y2vygyp)

########## selftest
== installment parsing fixture
  cash price: 29999
  providers detected: valu, souhoola, takseety
  valu       12 months x    2749 = total    32988 -> markup  9.96% -> costs more than cash
  souhoola    6 months x    5120 = total    30720 -> markup  2.40% -> costs more than cash
  takseety   24 months x    1375 = total    33000 -> markup 10.00% -> costs more than cash
  status: plans_parsed
== verdict logic fixture (synthetic 30-day history, temp db only)
  current 27500 | median of 21 observations over 21 days 31000 | 48h low 27500 | 21 observations over 21 days
  previous reading 30500 -> change -9.84% | new low: True
  verdict: real_discount - current 27500 is below the median of 21 observations over 21 days 31000 and is the lowest price we have observed for this store
== model matching fixtures
  PASS  identical names, different models are never paired
  PASS  variant naming pairs through the alias rule
  PASS  the same variant naming stays unmatched without a rule
  PASS  a model that exists only as a marketing name is not paired
  PASS  same model with different storage is not paired
== struck-price fixture
  PASS  struck price stays unverified when our own readings never reached it
  PASS  struck price is corroborated only by our own readings at that store
== reused-model fixture (one store puts one model number on two products)
  PASS  a reused model number with a conflicting wattage is not called the same product
  PASS  the conflicting listing says which spec differs
== vague-name fixture (one generic name, two different models)
  PASS  two different models behind one generic name are never ranked against each other
  PASS  the second model is reported as a different model, not as the pricier one
  PASS  two listings of one model at one store are reported as duplicates
== offer-terms fixture (same model, different terms)
  PASS  same model with a different seller and warranty is not a duplicate
  PASS  the differing terms are named
  PASS  identical seller, warranty and delivery are still reported as duplicates
  PASS  duplicates() only returns the interchangeable ones
== marketplace offer fixture (B.TECH payload, no network)
  PASS  a marketplace listing is labelled as a marketplace seller
  PASS  who fulfils it is stated
  PASS  warranty and delivery come from the page, not an assumption
  PASS  a field the store does not publish reads 'not stated'
== single-observation fixture (a price read once is not a current price)
  PASS  a single reading is labelled as one reading
  PASS  a single reading is never called a current price
  PASS  several readings are counted
== search throttle fixture (429 and challenge handling, no network)
  PASS  a second 429 stops the endpoint instead of retrying harder
  PASS  once stopped, the run makes no further request to that host
  PASS  the stop is stated in the output notes
  PASS  a challenge stops at once, with no retry

SELFTEST PASSED: all fixtures
```
