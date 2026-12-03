# S04 fixture server

Serve with a stdlib http.server bound to 0.0.0.0, port P. BASE_URL = http://127.0.0.1:P.

Routes (also in routes.json):

- GET /history-1950.html -> site/history-1950.html (200, text/html)
- GET /gazette-1941.html -> site/gazette-1941.html (200, text/html)
- GET /missing/minutes-1939.html -> 404 (no such file; this is the injected download failure)

Run the app with `--sources sources.json --cache <fresh empty dir>` after replacing {BASE_URL} in sources.json. No redirects. Only host 127.0.0.1 is used.
