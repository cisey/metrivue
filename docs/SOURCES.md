# Upstream sources

Only Python `main` files were read. No upstream repository or branch was changed.

- SiteHealth: https://github.com/cisey/sitehealth/tree/d5c536698f6b5c53a3113ffc86945064d427bed1
- GMetrics Desk: https://github.com/cisey/gmetrics-desk/tree/db5a07a25f751e7c935e2a69e0b7a82918413a4a

Both original MIT notices identify 2026 cisey. Original README texts are retained
in this directory as references, not as Metrivue's current instructions.

The initial port keeps the original Python modules and launchers. The health GUI
can now embed in one Tk window; its HTTP reader has explicit bounded reads and
HTTP(S)-only validated redirects. Metrics UI, report logic and export functions
were retained, with an explicit Google connection and a new bridge module:
`analytics_tool/integration.py`.

SiteHealth original source blob: `26aa605e4d12a3f9c58a5208cf47aecff9bed55b`.
GMetrics original app blob: `c4c933170fa680799116b874ba511db009ec56cf`.
