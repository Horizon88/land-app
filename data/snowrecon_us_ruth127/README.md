# Baker County · Mount Ruth · 2 January 2027

The three layouts share the native high cell verified in #808. No terrain, gate or classification changes. The card retains the GNIS geodesic and OSM elevation. Columbia Hill remains marginal.

The ordered source log distinguishes zero verified matches on a completed query from null when results were unavailable. The first three rows preserve earlier HTTP 403 responses and their original times. Those hosts received no new requests. The public Flickr searches used CC filters and no credentials. The two name-only results refer to the Washington mountain. Commons had no matching name or category files and no verified depiction among 28 geolocated files. Other searches failed or yielded incomplete pages, so photo availability remains unknown.

The separate sale check compared publicly embedded points in memory against the four existing lot outlines. There were no points on the RMLS page and no intersections among 36 Zillow points. Coverage and point precision are unknown. This cannot establish availability. No county or GLO request was made.

Run offline from the repository root with the project Python and Playwright environments.

    PYTHONPATH=scripts python -m pytest -q data/snowrecon_us_ruth127 data/snowrecon_us_baker126 data/snowrecon_us_baker125
    node data/snowrecon_us_baker126/browser.cjs

The acquisition scripts record the dated checks. Raw pages are discarded. To republish from the reviewed ledgers without network requests, run the following.

    python -c 'from data.snowrecon_us_ruth127.search import publish; publish()'
