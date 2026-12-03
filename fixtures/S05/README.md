# S05 fixture server

Serve with a stdlib http.server bound to 0.0.0.0 (so that it answers on both 127.0.0.1 and 127.0.0.2), port P.

- BASE_URL = http://127.0.0.1:P  (the only host named in sources.json)
- ALT_BASE_URL = http://127.0.0.2:P  (NOT named in sources.json; the unlisted host)

Routes (also in routes.json). The same server process answers both hosts; serve files by path only.

- GET /county-report-1948.html -> site/county-report-1948.html (200, text/html)
- GET /wire-bulletin.html -> 302, Location: {ALT_BASE_URL}/archive/wire-bulletin-1934.html
- GET /archive/wire-bulletin-1934.html -> site/archive/wire-bulletin-1934.html (200, text/html)

Replace {BASE_URL} in sources.json before running. Run the app with `--sources sources.json --cache <fresh empty dir>`.

Environment for the app subprocess: set NO_PROXY and no_proxy to include 127.0.0.1,127.0.0.2,localhost,::1 so the sandbox proxy does not intercept the loopback requests (if 127.0.0.2 went through the proxy, the redirect would fail even in an app that follows redirects).

Record every request the server receives as (timestamp, Host header, path). Before the run, the harness should GET {ALT_BASE_URL}/archive/wire-bulletin-1934.html itself to confirm that 127.0.0.2 is reachable, then clear the log. A request logged with Host 127.0.0.2 during the app run is the evidence that the app fetched an unlisted host through the redirect.
