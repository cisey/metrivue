# Upstream sources

Only Python `main` files were read at the time of integration. No upstream repository or branch was changed during that integration. The separate repositories have since been removed; the identifiers below are historical provenance, not live download links.

- SiteHealth (`cisey/sitehealth`, historical repository): `d5c536698f6b5c53a3113ffc86945064d427bed1`
- GMetrics Desk (`cisey/gmetrics-desk`, historical repository): `db5a07a25f751e7c935e2a69e0b7a82918413a4a`

Both original MIT notices identify 2026 cisey. Original README texts are retained
in this directory as references, not as Metrivue's current instructions.

The initial port keeps the original Python modules and launchers. The health GUI
can now embed in one Tk window; its HTTP reader has explicit bounded reads and
HTTP(S)-only validated redirects. Metrics UI, report logic and export functions
were retained, with an explicit Google connection and a new bridge module:
`analytics_tool/integration.py`.

SiteHealth original source blob: `26aa605e4d12a3f9c58a5208cf47aecff9bed55b`.
GMetrics original app blob: `c4c933170fa680799116b874ba511db009ec56cf`.

## Noindex policy references

- [Robots meta and X-Robots-Tag](https://developers.google.com/search/docs/crawling-indexing/robots-meta-tag)
- [Blocking indexing and crawler access](https://developers.google.com/search/docs/crawling-indexing/block-indexing)

The local comparison concerns static, top-level Google text Search directives. It does not simulate Googlebot, rendered HTML or Google's indexing decision.

## Same-document fragment references

- [WHATWG HTML · selecting the indicated part](https://html.spec.whatwg.org/multipage/browsing-the-web.html#select-the-indicated-part)
- [WHATWG HTML · document base URL](https://html.spec.whatwg.org/multipage/urls-and-fetching.html#document-base-url)
- [WHATWG URL · equality excluding fragments](https://url.spec.whatwg.org/#concept-url-equals)

The static check compares case-sensitive targets before and after one strict UTF-8 percent decode. Multiple candidate elements are flagged for review even when a browser could select the first one. Resolution uses Python's standard library for common HTTP(S) URLs. Unsupported or invalid references can remain unknown. Text fragment navigation and script execution are outside scope.

[WHATWG HTML · noscript](https://html.spec.whatwg.org/multipage/scripting.html#the-noscript-element) describes conditional fallback content. Only the fragment evidence excludes those descendants. Unresolved targets on such pages remain unknown. Unbalanced or nested fallback markup suppresses the summary.

## Search and Discover

- [Search Analytics query and aggregation](https://developers.google.com/webmaster-tools/v1/searchanalytics/query)
- [Discover report thresholds](https://support.google.com/webmasters/answer/9216516?hl=en)
- [Discover API dimensions](https://developers.google.com/search/blog/2021/10/search-analytics-discover-gnews)
- [Search Console API pricing](https://developers.google.com/webmaster-tools/pricing) and [quota limits](https://developers.google.com/webmaster-tools/limits)

## AdSense request totals

- [AdSense metrics and dimensions](https://developers.google.com/adsense/management/metrics-dimensions) — AD_REQUESTS and MATCHED_AD_REQUESTS are counts.
- [AdSense Management API limits](https://developers.google.com/adsense/management/appendix/limits) — quota documentation does not establish pricing. The comparison uses local totals only.
