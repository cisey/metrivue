# Metrivue

**Dil / Language:** [Türkçe](#tr) | [English](#en)

---

**See what changed. Understand why.**

Website health, SEO, traffic and publisher revenue in one local desktop application.

[Product preview / Tanıtım](https://cisey.github.io/metrivue/) · **[Durum / Status](docs/STATUS.md) · [Yol haritası / Roadmap](docs/ROADMAP.md)**

<a id="en"></a>

## English

**31 December 2026 · [Metrivue v1.0.0](https://github.com/cisey/metrivue/releases/tag/v1.0.0)** — first stable Windows x64 release. Smooth edge resizing was accepted on a physical Windows PC; Windows/Linux CI and packaged offline GUI/CLI checks passed. Release tag `3451887`, built from `9c15456` (identical source tree). The package is unsigned; broader real-account and localization validation remains separate.

**30 December 2026 · Faster Windows pilot:** [Download and release notes](https://github.com/cisey/metrivue/releases/tag/pilot-windows-efb3c5a). Same-host Windows CI resize test: Overview 48.59→4.71 s, Tracking 19.74→2.92 s, Traffic 15.16→3.08 s for 17 geometry changes per scenario. 627 application tests, 17 SiteHealth tests, three DPI settings and packaged offline GUI/CLI smoke checks passed. A repeat measurement confirmed the improvement. The exact released executable was also opened and resized on one physical Windows computer with offline sample data; full real-account acceptance remains outstanding.

**29 December 2026 · Compact window / high-DPI pilot:** Report tables and controls remain accessible in a scale-aware scrollable viewport on small windows; scrollbars disappear when there is sufficient space. Keyboard focus reveals controls. Weekly performance uses the same behavior. Google APIs, report definitions, data and exports are unchanged. This is a development-pilot change.

**28 December 2026 · Current development pilot (PRs #49–52):** Simplified first-run/demo flow, evidence and exact-URL navigation, displayed vs requested report periods, compact audit tools and TR/EN localization. AdSense for Content (AFC) can be compared as a separate scope. At `afb66ae`, 623 tests passed, one environment-specific test skipped; SiteHealth 17/17. A separate local Windows build was prepared and AFC scope for two periods verified in one connected account. This is not broad user acceptance or a new public release.

**Multi-URL → Action plan** groups direct same-origin observations from the last seven days. Review HTTP 404/410 and 5xx first, then title and canonical findings in complete HTML, then noindex intent for Google text Search. Open a local row for diagnosis. Adding to Monitor and rescanning require separate manual steps with a real profile.

Metrivue is an independent Python desktop application for website owners and independent publishers. It originated from the author’s SiteHealth and GMetrics Desk Python projects and combines technical website checks with optional Google Analytics 4, Search Console and AdSense reports. It is not affiliated with Google.

The Python source is integrated into main. The published Windows v1.0.0 ZIP is the stable, unsigned package; future source changes do not automatically update the binary. Check release provenance before testing a feature.

### v1.0.0 desktop screenshots

Actual Windows Tk captures from the **v1.0.0 source tree** (`3451887`), using synthetic `pilot.example` data only. No real Google account was connected. English remains beta.

![Overview · dark](docs/assets/v100-overview-dark-en.png)

<details>
<summary>More current screenshots</summary>

**Overview · light**

![Overview · light](docs/assets/v100-overview-light-en.png)

**Traffic loss**

![Traffic loss](docs/assets/v100-traffic-dark-en.png)

**Revenue breakdowns**

![Revenue breakdowns](docs/assets/v100-revenue-dark-en.png)

**History monitor**

![History monitor](docs/assets/v100-tracking-dark-en.png)

</details>

Earlier pilot evidence: [earnings attribution](docs/assets/pilot-a582220-revenue-attribution-dark-en.png) · [search clicks](docs/assets/pilot-a582220-search-attribution-dark-en.png) · [event comparison](docs/assets/pilot-a582220-before-after-dark-en.png).

### AI analysis brief (development pilot)

Export already-loaded weekly comparison evidence and a structured analysis rubric into a local Markdown file. The brief omits identifiers, raw URLs and free-form notes; review the remaining aggregates and share the file manually with your preferred AI if you choose. No AI integration, automatic upload or AI-generated interpretation is claimed. Real-account acceptance is still pending.

[Example Markdown (synthetic)](docs/assets/pilot-307687d-ai-brief-sample-en.md) · [Weekly export screenshot (synthetic)](docs/assets/pilot-307687d-ai-brief-dark-en.png) · [Pilot documentation](https://github.com/cisey/metrivue/blob/307687d303d6d98a97ba1229436754694196ca41/docs/AI_BRIEF.md)

### Download and start

- **[Windows x64 v1.0.0](https://github.com/cisey/metrivue/releases/tag/v1.0.0):** download `Metrivue-Windows-x64-9c15456.zip`, extract the entire ZIP into a private writable folder and open `Metrivue.exe`. Keep `_internal` beside it. No Python, pip or GitHub sign-in required. The stable package is unsigned.
- **Source:** Python 3.9+ with Tkinter. Run `baslat.bat`, `metrivue.pyw` or `python metrivue.py`. Single-page checks need no extra package, paid API or Google account.
- `Metrivue-CLI.exe` is the separate console launcher, e.g. `Metrivue-CLI.exe --traffic-demo`. The GUI runs without a console. Local rotating diagnostics: `diagnostics/metrivue.log` (256 KiB, two old copies); no raw API response or OAuth link is logged. Logs are not distributed.
- Run `python tools/build_pilot.py` for a source-only `dist/Metrivue-pilot.zip` with an explicit source allowlist and SHA256 manifest. Not an executable or installer. [Pilot acceptance and upgrade guide](docs/PILOT.md).

### Connect Google (optional)

1. In your Google Cloud project enable Analytics Data, Analytics Admin, Search Console and AdSense Management APIs.
2. Create a **desktop application** OAuth client and select the downloaded JSON when connecting; Metrivue keeps its own `client_secret.json` locally. You may place it beside the launcher beforehand.
3. Source only: install `python -m pip install -r requirements.txt` or run `kur.bat`. Windows Google dependencies include tzdata for verified IANA timezone names. The portable EXE needs no pip installation.
4. Click **Connect Google**. Choose a Google property in the site selector or use **Manage sites**; confirm exact GA4, GSC and AdSense account/site mappings before saving. Leave unavailable sources unset.

Settings, tokens, reports and history are local. In this development candidate, the first successful use of a legacy Windows token migrates `token.json` to user-bound Windows DPAPI encryption, and new/renewed tokens are written atomically in that format. Non-Windows systems use plaintext JSON restricted to file mode `0600`, not encryption. A copied protected file cannot be used by another Windows user; forget the local login and sign in again if necessary. **Forget local login** removes this folder's token and clears visible Google results, not Google permissions, browser sign-in or existing reports, profiles, history and client JSON. Do not upload private files, credentials or earnings reports to GitHub or AI tools. Old applications are not changed or automatically imported. On a shared computer remove your private files yourself; use the explicit local-transfer procedure in the [pilot guide](docs/PILOT.md) when upgrading.

### Interface and site identity

Five tabs share one light/dark theme and TR/EN selector: **Overview** (priorities, combined report and library), **Traffic** (page performance, traffic loss, 33 detailed Google report definitions), **Site audit** (single-page or multi-URL SEO), **Revenue** (AdSense reports and policy signals), and **Monitor** (scan plans and history). Window size adapts to the display; OS dialogs follow OS theme. Settings persist locally. English is a preview with translated controls and many dynamic states; raw live technical evidence, provider messages, user data and some report text remain in their original language. Switching language does not change stored values or make API calls.

Manage sites stores confirmed mappings in local `site_profiles.json`. Switching sites clears visible results, not saved reports/history. A mismatched AdSense scope never falls back to all-account income. Profiles retain technical identity after a name/mapping edit, while metric history is separated by source identifiers; editing the start URL uses a new tracking identity.

**Traffic → Detailed reports → Search / Discover** uses the selected connected
GSC property and dates with previous-period comparison enabled. Review both
adjacent equal periods and confirm up to four read-only queries. Local sample
makes no requests. Stop cancels remaining queries after the active one.
Pacific dates, up to 90 days per period, oldest start within 450 days and a
four-day lag buffer. Separate dimensionless `byPage` / `final` totals can
differ from default property totals and cannot confirm daily coverage.
Change is current minus previous. CTR is clicks divided by impressions,
with changes in percentage points. Empty, invalid or thresholded data stays
unknown, as does CTR at zero impressions. No GA4 session equivalence,
site traffic total or causal inference. No report, history or AI output.

### Page performance, traffic loss and search queries

**Traffic → Page performance:** choose a mapped profile, connect and set the period. GA4 exact pageLocation/views, GSC web page statistics and AdSense PAGE_URL earnings are separate sources. Up to 5,000 rows per source; missing rows are not zero. Exact URLs, including `?m=1`, remain distinct. Site-filtered PAGE_URL data is queried only inside the supported recent window (29 UTC days as a safety margin), ending at least three UTC days earlier. If unsupported, empty or limited, earnings remain unknown; skipped sources are labelled not queried, currency comes from the response. Other successful sources remain available. Local technical evidence has its own scan date.

**Traffic → Traffic loss:** explicitly fetch two equal complete GSC periods, default 28 + 28 days with a four-day lag, web/final data and up to 5,000 rows per period. Or import two nonoverlapping equal-length page CSVs offline, specifying the property and matching filters; CSV metadata is user-declared. Compare to prioritize known loss. Missing URLs are not zero. A manually triggered quick check inspects HTTP, robots meta/header and canonical for the selected URL; observations stay in local `ciktilar/traffic_pilot.sqlite3`. No history is invented.

After comparing, open **Content groups**. Enter one rule per line such as `Guide = /guide` and select **Calculate**. Paths include child paths and are case-sensitive. Repeat a name to combine paths. Rules ignore query parameters, but each exact URL counts once. **Overlapping** and **Unassigned** have separate rows. Select a group to see its URLs.

Loss share uses gross clicks lost across loaded pairs. Gains count toward the net change. Measured zeros count, blanks and missing rows stay out. CSV truncation is unknown. Capped or unverified API results show URL counts only. Grouping makes no requests. Rules stay in the current comparison and are excluded from the AI brief.

The selected Google row can open **Search queries**, up to two explicit requests using the same loaded property, URL and periods. Top/anonymous/missing rows are not page totals; real CSV input cannot generate query data. **Google index status** makes one manual URL Inspection request with the existing read-only scope and an approved property. Google's recorded crawl, canonical and indexing state are separate from live technical checks; not a live indexing test, submission or causal proof.

**URL privacy** checks parameters and fragments in loaded traffic rows locally.
Only candidate categories, counts and guidance appear in the new view.
The existing table still displays full URLs. No transmission or safety guarantee.

**What-if scenario** compares measured CSV pairs with a separate estimate assuming zero only for absent rows. Blank clicks, empty periods or no measured overlap block the estimate. Scope is declared and truncation unknown. Nothing is saved.

**Search queries → CTR breakdown** reuses both loaded exact-page periods. CTR is shared clicks divided by shared impressions. Holding each query’s impression share at its two-period mean gives the within-query change. The remainder is the weight effect. Require two shared queries, at least 100 shared impressions and 80% of returned impressions per period. Coverage is relative to returned rows only. Missing or anonymous queries are never zeros. The 5,000-row limit, zero impressions or uncertain data block the breakdown. Observational only, no extra requests or exports. The sample’s **CTR · Simpson example** uses a separate synthetic pair.

Sample commands run without Google or live scanning:

```sh
python metrivue.py --page-demo
python metrivue.py --traffic-demo
```

[Sample page output](examples/sayfa_analizi_TEMSILI.txt) · [Traffic sample](examples/trafik_sonuc_TEMSILI.txt) · [CSV before](examples/trafik_onceki_TEMSILI.csv) / [after](examples/trafik_sonraki_TEMSILI.csv).

### Revenue

**Revenue → Ad requests** works offline. Enter two full period totals or
use the exact UTF-8 CSV below (4 KiB maximum, previous then current).
It does not map arbitrary AdSense exports. Clear before changing sources.

```csv
start_date,end_date,AD_REQUESTS,MATCHED_AD_REQUESTS
2025-01-01,2025-01-07,1000,800
2025-01-08,2025-01-14,1200,900
```

Confirm identical account, site, product, time zone and filters. Scope is
user-declared. Use equal nonoverlapping inclusive dates ending at least three
days ago (UTC). Use 1–15 digits without separators. Leave missing totals
blank. A measured zero is valid. Matched requests cannot exceed requests.
Divide total matched requests by total requests. Zero requests leave the
rate unknown. Here matched volume rises by 100 while the rate drops from
80% to 75% (−5 percentage points). No impressions, earnings or cause can be
inferred. API pricing was not confirmed, so this tool makes no requests.
No file edits, history, reports or AI output.

Choose a mapped AdSense account/site and manually load the Revenue tab. Site-filtered estimated earnings breakdowns by traffic source, browser and OS compare equal periods; a 30% drop is a local warning, not a background notification. Missing values, warnings or differing currencies suppress reliable percent change. Unsupported reports do not invalidate successful ones. Official policy issues are fetched independently and shown only for exact matching host/domain; account listing is limited to ten pages. An empty list is not a compliance guarantee; heuristic technical checks do not replace Google policy decisions.

```sh
python metrivue.py --adsense-demo
```

[Sample revenue output](examples/adsense_merkezi_TEMSILI.txt).

### Monitor and history

**Smart diagnosis and fix tracking**

1. In **Site audit → Multiple URLs**, select one audited row and open **Smart diagnosis**. Review evidence, possible explanations and first checks for HTTP 404/410 or 5xx, robots meta and X-Robots-Tag, empty titles and canonical counts.
2. For a selected profile, **Add to monitor list** only stages the URL. Review the list and use **Scan now** before and after making a change.
3. In **Monitor → History charts → Diagnose and compare**, choose two UTC scans for the same profile and exact URL. One scan gives an initial observation. A redirect, incomplete HTML or a failed scan cannot establish a fix. **Compare scans** jumps to raw evidence. Save local Markdown if needed.

Diagnosis makes no extra requests. “No longer observed” applies only to the selected check. Verify canonical targets, Google indexing and any traffic or earnings effects separately.

**Monitor → History charts** shows local deviations for the selected metric. Try Sample data and choose GSC CSV. **Weekly performance → Save to Monitor** saves verified GA4 sessions, GSC property clicks and AdSense earnings from the loaded regular comparison only. No extra requests. Page-level API history without quality evidence stays chart-only. Signals describe the last saved measurement. A missing later period leaves earlier values intact and its status unknown. CSV filters are user-declared. The local save time cannot verify the export time, filters or completeness.

The last saved value needs four preceding consecutive periods of equal whole weeks. Allow four days before recording (three for AdSense). At least three prior values must be positive, with a median of at least 20 counts or 5 currency units. The absolute change must reach the largest of 30% of the median, three median absolute deviations and 10 counts or one currency unit. Whole weeks balance weekdays and weekends. The rule does not model annual seasonality, holidays or campaigns. Gaps and incomplete periods block evaluation, but totals alone cannot reveal an unreported missing day. The rule cannot establish a cause or statistical significance.

**Monitor → Scan now** records local observations. Add same-host URLs or transfer selected multi-URL entries. Enable an interval plan (default 24 hours) only while the app is running; request budget and delay are adjustable. Plans for multiple sites run sequentially; missed runs are not accumulated. Stop disables future runs; Cancel requests current-scan cancellation. Monitoring is page-level, not full link crawling. HTTP/static HTML changes are observations, not proof of a fix. Recent 200 changes and charts are local; no OS background service or email.

After real GSC CSV and AdSense data have been loaded, save metric periods with a consistent user-declared filter name. Exact-URL clicks and site earnings by currency remain separate; rerunning a period updates its last known value. Missing technical values stay unknown. SQLite history is `ciktilar/tracking.sqlite3`. [Synthetic monitor sample](examples/takip_TEMSILI.txt) does not write history or make requests.

### Weekly performance and change log

**Revenue change analysis → AdSense for Content (AFC)** is an explicit separate
read-only report for the same verified site and two completed periods (two
requests, no automatic retry). The ordinary all-product report retains Google's
compatibility warnings. AFC is not an all-product total and never enters the
ordinary weekly report, AI brief, KPIs/alerts or Monitor history. The comparison
requires exact dates, complete scope evidence and the same currency in both periods.


**Overview → Weekly performance** supports offline sample data and explicit Google fetch of two completed equal nonoverlapping periods (default 7 + 7 days, four-day UTC lag). GA4 property, GSC web/final property and mapped AdSense site totals keep their source scope and time basis. Asterisk marks unverified figures; previous zero leaves percent change undefined. Page RPM and impressions per page use AdSense only.

Weekly CSV uses UTF-8 BOM and semicolons, with the Windows regional decimal separator (e.g. Turkish Excel 7,86); UI language does not change this setting. Across locales use Excel Data → From Text/CSV with UTF-8, semicolon and the file's source numeric locale. Markdown/calculations are unchanged and currency-bearing amounts remain text with units.

Save/edit/delete dated categories and short notes locally without Google. Date markers distinguish user dates from technical UTC dates, preserving multiple and unknown dates. Date coincidence is not causation. Optional profile KPI targets cover GA4 sessions, GSC clicks/impressions/CTR/position and AdSense local-currency estimated earnings; blank disables, zero is explicit, counts are integers. Accepted targets support exact bounded decimals (up to 18 exponent, 12 decimal places, 32 characters); invalid/extreme inputs are rejected. Goal evaluation requires equal complete periods, verified scope and currency. Sample goals never persist. Missing, zero, out-of-scope and currency mismatch remain distinct.

### Current pilot: three new analysis packages

- **Earnings change (PR #23):** Weekly performance decomposes the same AdSense site-period earnings difference into page views, impressions per page and impression RPM contributions (mean across six factor orders). Exact rational contributions add to the change; display is rounded. Missing/warned/negative or inconsistent values, mismatched scope/period/currency suppress decomposition; a zero denominator leaves the rate unknown. [Details](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/REVENUE_CHANGE.md).
- **Search clicks change (PR #24):** equal verified GSC web/final/byProperty periods split click change into impressions and CTR contributions. Average position is observational only. The selected Google page and returned query can also use already loaded data; missing top rows or anonymous queries are not zero and their totals need not equal site/page totals. CSV is not presumed equivalent in scope. [Details](docs/SEARCH_CHANGE.md).
- **Change before/after (PR #25):** Weekly performance → Change log, select a dated note or a local UTC technical event, 7/14/28 equal days and 0–3 days of after-only waiting. Exclude event day; no request before the four-day UTC safety lag is satisfied. User date/UTC event day and verified provider timezone are distinct; unverifiable GA4 IANA timezone leaves scope unknown. Use the existing manual Google fetch. Special results do not evaluate normal KPI or alert history. [Details](docs/CHANGE_COMPARISON.md).

These are mathematical/observational tools, not causation or proof of remediation. No new automatic Google calls, paid service or external sharing. Samples remain separate and local weekly CSV/Markdown includes the analysis. Live-account acceptance of these packages is still pending.

### Overview and report library

**Next SEO check** reads current tabs locally. Direct 404, 410 or 5xx
observations in Multi-URL within seven days come first, using technical
priority and exact URL order. Confirm to locate the existing row.
Content review requires the selected Traffic loss page and its already
loaded GSC web queries. Equal adjacent windows end 4–14 days ago.
Both need 100+ impressions, average position 4–20 and at most one position
of movement for the page and each query. Two or more common queries must
reconcile to the page totals. Capped responses are excluded. Clicks must
fall, current CTR must be at most 2%, and both net and fixed-weight CTR
must drop by at least one percentage point. These are local heuristics.
Missing queries remain possible. Complete direct HTML with title, self
canonical and no detected block is required. GA4 only provides context.
No extra fetch, causal inference, report or AI output.

Combine loaded results without new requests; Google is optional and sample/real remain separate. Review source-labelled policy records, earnings declines, search click loss, technical evidence and low CTR opportunities. Suggested CTR threshold: at least 100 impressions, CTR ≤2%, average position 4–20; prioritization for loss ≥10 clicks or ≥30% from at least 20 prior clicks. These are Metrivue heuristics, not Google rules. Charts compare matched exact URL clicks (not site total; gross loss/gain and unknown counts shown) and independently verified comparable site earnings. Different currency/warnings suppress bars; zero previous value produces unknown percentage; negative earnings show numbers, not positive bars. Technical scan timestamps differ from report periods, and same-URL earnings are not presented as the cause of traffic loss.

Filter priorities, search URLs/evidence, jump to source rows. **Report actions → Save Markdown + HTML** creates unique files under `ciktilar/analiz/` and lists them in the library. Copying the AI analysis prompt only writes the clipboard; nothing is sent externally. Detailed report export retains all returned rows, with limits/currency and missingness noted. All 33 report definitions and individual exports remain available (fetch all or selected report).

```sh
python metrivue.py --overview-demo
```

[Sample Markdown](examples/genel_bakis_TEMSILI.md) · [Sample HTML](examples/genel_bakis_TEMSILI.html).

### Technical SEO

**Site audit → Multi-URL** discovers sitemap entries declared by robots.txt or /sitemap.xml and child sitemaps, then scans selected URLs (Ctrl/Shift or select all). The start URL remains selectable. Results cover HTTP redirects/status, canonical, title/description/H1/noindex, and same-host links. HTTP 404/410 is broken; network errors, robots blocks and exhausted budget are unknown. Default 100 requests and 0.5s delay; robots and redirects count, cancellation waits for in-flight requests. No different-host crawling, JavaScript rendering or complete Google indexing audit; Python robots interpretation is approximate. Local bulk checks, list import, pause/resume and incomplete-scan reporting are documented in the [roadmap](docs/ROADMAP.md). Previously loaded matching page clicks/earnings may inform priority, without inventing missing values. Single-page checks preserve original CLI/JSON findings and text/clipboard support.

**Multi-URL → Bulk SEO audit → Simulate link removal** uses Internal links
row numbers for the entry root, source and target. Preview removes every
occurrence of one directed relationship and compares shortest depth, reach
and inbound counts from other pages. A disconnected cycle can retain inbound
links. Only same-origin direct 200s with complete HTML and uncapped lists
qualify. Redirects and missing nodes are excluded. Partial graphs can hide
alternate paths. Graphs above 2,000 pages are refused. The example uses a
separate graph. No site changes, saves, report updates or SEO predictions.

**Site audit → Multi-URL → Page anchors** uses the selected audit’s final static
HTML. Link ordinals count a and area links containing #, including other documents.
The view lists counts and up to eight positions per issue without identifiers.
Old or incomplete observations remain unknown. No extra requests or SEO verdict.

**Site audit → Multi-URL → Noindex** compares a temporary expectation with one loaded audit row. Google text Search uses robots and googlebot meta plus applicable X-Robots-Tag fields. General warnings may include other agents. Select the destination’s own row after a redirect. Incomplete HTML and an empty header record cannot establish absence. No request, saved intent or Google indexing verdict.

**Site audit → Multi-URL → URL migration** checks an [example plan](examples/url_tasima_TEMSILI.csv) or a local UTF-8 CSV with `old_url,new_url` headers. Use commas, semicolons or tabs and absolute HTTP(S) URLs without userinfo or fragments. Files over 1 MiB or 2,000 data rows are rejected. Query strings are matched separately and their values are hidden.

Select a row to inspect plan conflicts, shared targets, chains and loops separately from recorded HTTP hops. **Consistent** requires one 301/308 hop to the expected URL, a 200 response there and a separate direct 200 target record. Both need complete HTML, a single self-canonical and no observed blocking signal in meta or HTTP headers. Each observation has its own time. Coverage is limited to loaded Multi-URL records for the current host and port. No Google indexing conclusion, new requests, saved mappings or edits to the input file.

```sh
python metrivue.py --seo-demo
python metrivue.py https://example.com --mode general --json
python -m unittest test_sitehealth -v
python -m unittest discover -s tests -v
```

[Sample SEO output](examples/teknik_seo_TEMSILI.txt).

### Verified status and limitations

An earlier Windows pilot (`0caa329`) returned 184 GA4 and 812 GSC URLs and site-level AdSense results for 14–20 December 2026. PAGE_URL returned HTTP 400, then HTTP 200 with no rows under the corrected site filter; populated page-level earnings were not verified. Synthetic weekly CSV was tested in actual Turkish Excel for numeric/date distinction. The released executable has been opened and resized using offline sample data on one physical Windows computer. Broader acceptance, exact reconciliation with official Google panels and live-account validation of the three new analysis packages remain open. The separate broader live-account validation is not implied by the verified v1.0.0 package. Rust versions are not included.

[Verified status](docs/STATUS.md) · [Roadmap](docs/ROADMAP.md) · [Pilot acceptance](docs/PILOT.md).

<a id="tr"></a>

## Türkçe

**31 Aralık 2026 · [Metrivue v1.0.0](https://github.com/cisey/metrivue/releases/tag/v1.0.0)** — ilk kararlı Windows x64 sürümü. Akıcı pencere kenarı sürükleme gerçek Windows bilgisayarında kabul edildi; Windows/Linux CI ve paketlenmiş çevrimdışı GUI/CLI kontrolleri geçti. Sürüm etiketi `3451887`, derleme `9c15456` (aynı kaynak ağacı). Paket imzasızdır; daha geniş gerçek hesap ve yerelleştirme doğrulaması ayrıdır.

**30 Aralık 2026 · Yeni hızlandırılmış Windows pilotu:** [İndir ve sürüm notları](https://github.com/cisey/metrivue/releases/tag/pilot-windows-efb3c5a). Pencere boyutu değişikliğinde gereksiz çizim ve yerleşim işlemleri azaltıldı. Aynı Windows CI makinesinde Genel Bakış 48,59→4,71 sn, Takip 19,74→2,92 sn, Trafik 15,16→3,08 sn (her senaryoda 17 boyut değişikliği; fiziksel cihaz ölçümü değil). İkinci ölçüm de iyileşmeyi doğruladı. 627/627 uygulama testi, SiteHealth 17/17, üç DPI seviyesi ve paketlenmiş çevrimdışı GUI/CLI testi başarılı. Mevcut kurulum ve verilerinizi silmeden ayrı klasörde deneyin.

**29 Aralık 2026 · Dar pencere / yüksek DPI pilotu:** Küçük pencerelerde rapor tabloları ve kontroller artık ölçekle uyumlu kaydırılabilir alanda korunur; yeterli pencere boyutunda kaydırma çubukları gizlenir. Klavyeyle odaklanan kontroller görünür alana alınır. Haftalık performans ekranı da aynı davranışı kullanır. Google API, veri, rapor ve dışa aktarma değişmedi. Bu değişiklik geliştirme pilotuna aittir.

**28 Aralık 2026 · Güncel geliştirme pilotu (PR #49–52):** İlk kullanım ve örnek akışı sadeleştirildi; kaynak kanıtına ve ilgili URL'ye geçiş, veri dönemlerinin ayrımı, teknik araçların kompakt düzeni ve TR/EN arayüzü iyileştirildi. AdSense for Content (AFC) ayrı kapsam olarak karşılaştırılabilir. Windows pilotu `afb66ae` üzerinde 623 test başarılı, 1 ortam atlaması; SiteHealth 17/17. Ayrı yerel Windows paketi hazırlanıp bağlı gerçek hesapta AFC'nin iki dönem kapsamı doğrulandı. Bu bir genel kullanıcı kabulü veya kamuya açık yeni sürüm değildir.

**Çoklu URL → Eylem planı** son yedi günün aynı kökenli doğrudan taramalarını gruplar. Önce HTTP 404/410 ve 5xx, sonra tam HTML'deki başlık ve canonical sorunları, son olarak Google metin araması için noindex amacı incelenir. Grup içindeki yerel satırı açarak teşhise geçin. Gerçek profilde Takip'e ekleme ve yeniden tarama ayrı manuel adımlardır.

Metrivue, bağımsız SiteHealth ve GMetrics Desk projelerinin Python sürümlerinden
başlatılan, geliştirme aşamasındaki masaüstü uygulamasıdır. İnternet sitelerinin
teknik durumunu ve Google performans/gelir raporlarını aynı pencerede gösterir. Bağımsız bir projedir; Google ile resmî bağlantısı yoktur.

Python kaynağı ana dala alındı. Yayımlanan Windows v1.0.0 ZIP kararlı ve imzasız pakettir; ilerideki kaynak değişiklikleri EXE’ye otomatik geçmez. Denemeden önce sürüm/commit bilgisini kontrol edin.

### v1.0.0 masaüstü ekranları

**v1.0.0 kaynak ağacından** (`3451887`) gerçek Windows Tk ekranları; yalnız temsili `pilot.example` verileri kullanıldı. Google hesabına bağlanılmadı. İngilizce beta aşamasındadır.

![Genel bakış · koyu](docs/assets/v100-overview-dark-tr.png)

<details>
<summary>Diğer güncel ekran görüntüleri</summary>

**Genel bakış · açık**

![Genel bakış · açık](docs/assets/v100-overview-light-tr.png)

**Trafik kaybı**

![Trafik kaybı](docs/assets/v100-traffic-dark-tr.png)

**Gelir kırılımları**

![Gelir kırılımları](docs/assets/v100-revenue-dark-tr.png)

**Geçmiş takibi**

![Geçmiş takibi](docs/assets/v100-tracking-dark-tr.png)

</details>

Önceki pilot kanıtları: [gelir katkısı](docs/assets/pilot-a582220-revenue-attribution-dark-tr.png) · [arama tıklamaları](docs/assets/pilot-a582220-search-attribution-dark-tr.png) · [olay karşılaştırması](docs/assets/pilot-a582220-before-after-dark-tr.png).

### Yapay zekâ analiz dosyası (geliştirme pilotu)

Yüklenmiş haftalık karşılaştırma kanıtlarını, yapılandırılmış analiz sorularıyla yerel Markdown dosyasına aktarın. Kimlikler, ham URL'ler ve serbest metinler çıkarılır; kalan toplamları gözden geçirip isterseniz tercih ettiğiniz yapay zekâya kendiniz verin. Yapay zekâ entegrasyonu, otomatik yükleme veya yapay zekâ tarafından üretilmiş yorum iddiası yoktur. Gerçek hesap kabul testi henüz tamamlanmadı.

[Temsili Markdown örneği](docs/assets/pilot-307687d-ai-brief-sample-tr.md) · [Haftalık dışa aktarma ekranı (temsili)](docs/assets/pilot-307687d-ai-brief-dark-tr.png) · [Pilot belgesi](https://github.com/cisey/metrivue/blob/307687d303d6d98a97ba1229436754694196ca41/docs/AI_BRIEF.md)

### İndir ve başlat

**[Kararlı Windows x64 v1.0.0 — Python gerekmez](https://github.com/cisey/metrivue/releases/tag/v1.0.0)**

v1.0.0 sürümünün Assets bölümünden `Metrivue-Windows-x64-9c15456.zip` dosyasını indirin. ZIP'in tamamını ayrı bir klasöre çıkarıp `Metrivue.exe` dosyasına çift tıklayın.
GitHub hesabı veya Python kurulumu gerekmez. `_internal` klasörü EXE'nin yanında kalmalıdır.
Normal `Metrivue.exe` konsolsuz açılır. Komut satırı gerektiğinde aynı klasördeki
`Metrivue-CLI.exe` kullanılır (ör. `Metrivue-CLI.exe --traffic-demo`).
Yerel teşhis kaydı: `diagnostics/metrivue.log`; 256 KiB sınırında döner, iki eski
kopya tutulur. Ham API yanıtları ve OAuth bağlantıları kayda aktarılmaz;
uygulama dosyayı yazamasa da açılmaya çalışır. Kayıtlar ZIP'e dahil edilmez.
Bu imzasız kararlı Windows paketinin çevrimdışı pencere testi gerçek bilgisayarda kabul edildi; daha geniş gerçek hesap doğrulaması ayrıdır.

**Kaynak koddan çalıştırma:** Python 3.9+ (Tkinter dahil) gerekir. Windows'ta `baslat.bat` (hata mesajını
gösterir) veya `metrivue.pyw` dosyasına çift tıklayın.
[Gerçek Windows / site pilotu adımları](docs/PILOT.md).
Alternatif olarak proje dizininde:

```sh
python metrivue.py
```

Site Denetimi → Tek sayfa Google hesabı, ücretli API veya pip kurulumu gerektirmez.
Üst çubuktaki Google'a Bağlan düğmesi isteğe bağlıdır.
Google raporları için:

1. Kendi Google Cloud projenizde Analytics Data, Analytics Admin, Search Console ve
   AdSense Management API'lerini etkinleştirin.
2. Google Cloud'dan **Masaüstü uygulaması** OAuth istemci JSON dosyasını indirin.
   İlk bağlantıda Metrivue dosyayı seçmenizi ister ve kendi klasörüne
   `client_secret.json` olarak kaydeder; isterseniz dosyayı önceden koyabilirsiniz.
3. Yalnız kaynak sürümde `python -m pip install -r requirements.txt`
   (veya Windows'ta `kur.bat`) çalıştırın. EXE paketinde gerekmez.
4. Uygulamadan **Google'a Bağlan** düğmesine basın.

Oturum ve ayarlar yerel dosyalarda tutulur. Bu geliştirme adayında eski Windows oturumu ilk başarılı kullanımda kullanıcıya bağlı Windows DPAPI şifrelemesine geçirilir; yeni ve yenilenen token atomik biçimde aynı formatta kaydedilir. Windows dışı sistemlerde dosya izni `0600` olan düz JSON kullanılır (şifreleme değildir). Başka Windows kullanıcısına kopyalanan oturum açılmaz; gerekirse yerel oturumu silip yeniden giriş yapın. **Yerel oturumu sil** yalnız bu
klasördeki `token.json` dosyasını ve ekrandaki Google sonuçlarını temizler;
Google hesabındaki izinleri veya tarayıcı oturumunu kapatmaz. Raporlar, profiller,
geçmiş ve OAuth istemci JSON'u kalır. Başkasının bilgisayarında işiniz bitince
özel dosyalarınızı da kendi kontrolünüzde kaldırın. Eski uygulamanızdaki kayıtları silmez,
taşımaz veya otomatik içe aktarmaz. Kimlik bilgilerinizi veya gelir raporlarınızı
GitHub'a, AI araçlarına veya başka kullanıcılara yüklemeyin.

### Görünüm ve dil

Üst çubukta tek site seçici, Google bağlantısı, TR/EN seçimi ve açık/koyu
tema düğmesi bulunur. Metrivue özel açık/koyu masaüstü temasıyla düz tablolar,
yuvarlatılmış düğmeler ve vurgulu ana eylemler kullanır. Başlangıç pencere
boyutu ekran ölçülerinden hesaplanır; Tkinter ve mevcut paketleme korunur.
Google kaynakları yüklendiğinde Site listesindeki
`Google: …` öğesini seçerek profil oluşturabilir, GA4 ve AdSense kaynaklarını
adlarıyla seçip doğrulayabilirsiniz. Eşleşmeler onay olmadan kaydedilmez.

Beş ana sekme:
- **Genel Bakış:** Öncelikli eylemler, kaynaklar, birleşik rapor ve rapor arşivi.
- **Trafik:** Sayfa performansı, trafik kaybı (Google veya CSV), ayrıntılı 33 Google raporu (toplu **Getir** veya tek rapor için **Seçiliyi getir**).
- **Site Denetimi:** Tek sayfa sağlık kontrolü veya çoklu URL teknik SEO taraması.
- **Gelir:** AdSense politika kayıtları ve gelir kırılımları.
- **Takip:** Tarama planı ve geçmiş değişiklikler.

Trafik → Trafik kaybı veya Sayfa performansı bölümünde satır seçip
**Google dizin durumu** ile kayıtlı Search Console durumunu inceleyin.
Erişilebilir, onaylı profil mülkü gerekir; mevcut salt okunur OAuth izni yeterlidir.
Her tıklama tek sorgu yapar, otomatik toplu sorgu yoktur. Google'ın son taraması,
canonical seçimleri ve dizin durumu canlı teknik denetimden ayrı gösterilir.
Sonuçlar oturum boyunca Genel Bakış raporuna dahil edilebilir; canlı indeks
testi, indeksleme talebi veya geçmiş trafik kaybının kesin nedeni değildir.
Tek sayfa denetiminde Türkçe görünüm ve metin/pano çıktıları genişletildi;
JSON ve CLI özgün İngilizce bulguları korur.


Ayrıntılı raporlar Markdown'a API'den alınan tüm satırlarla aktarılır;
API sınırları, para birimleri ve eksiklikler ayrı notlanır. Ayarlar yerel
`ui_settings.json` içinde hatırlanır. Site Sağlığı'nın bağımsız sürümünde
eski tema düğmesi korunur. Metrivue'de tek ortak tema kullanılır.

EN seçimi Genel Bakış, Haftalık, Trafik, Gelir, Takip ve temel Site Denetimi
kontrolleri ile çok sayıda dinamik durum etiketini kapsayan bir önizlemedir.
Ham teknik kanıt, sağlayıcı mesajları, kullanıcı verileri ve bazı rapor metinleri özgün dilinde kalabilir. Google veri kimlikleri, rapor şemaları ve
eski CLI değişmez. İşletim sistemi dosya/mesaj pencerelerinin teması işletim
sistemine bağlıdır.

### Windows kararlı paket

**Python kurulu değilse:** [Windows x64 v1.0.0](https://github.com/cisey/metrivue/releases/tag/v1.0.0)
sayfasından `Metrivue-Windows-x64-9c15456.zip` dosyasını indirin. ZIP'in tamamını yazılabilir,
özel bir klasöre çıkarın; `Metrivue.exe` dosyasına çift tıklayın.
`_internal` klasörünü silmeyin. Python ve pip kurulumu gerekmez;
Google bağlantısında kendi Masaüstü OAuth JSON dosyanızı seçebilir veya EXE yanına koyabilirsiniz.
Bu imzasız Windows x64 kararlı paketidir; gerçek bilgisayarda çevrimdışı pencere testi kabul edildi.

**Python kaynak paketi:**

Depoyu indirip `baslat.bat` ile açabilirsiniz. Alternatif olarak kaynak
ZIP'i oluşturmak için:

```sh
python tools/build_pilot.py
```

`dist/Metrivue-pilot.zip` içinde Python uygulaması, belgeler, örnekler ve
`SHA256SUMS.txt` bulunur. Yalnız açıkça izin verilen kaynak dosyaları
paketlenir; gerçek raporlar, hesaplar, tokenlar ve geçmiş yoktur.
Bu EXE veya kurulum programı değildir; Python 3.9+ ve Tkinter gerekir.
Google paketleri isteğe bağlıdır. GitHub Actions veya ücretli servis gerekmez.

### Siteleri yönet

Üstteki **Siteleri yönet** ile site adı ve başlangıç URL'sini kaydedin. İsterseniz
Search Console mülkünü, GA4 mülk kimliğini ve AdSense hesap/site çiftini elle
belirtin veya Google bağlantısından sonra listelerden seçin. Kaydet ve seç,
siteyi Site Sağlığı ve trafik kaybı ekranına aktarır. Google kaynakları yalnızca
erişilebilen tam kimliklerle eşleşir; eşleşmeyen AdSense hesabında tüm hesap
raporu çalıştırılmaz. `site_profiles.json` yereldir, Git'e yüklenmez. Manuel seçim
eski işleyişi ve temsili pilot örneğini korur. Site değişimi önceki ekran
sonuçlarını temizler, kaydedilen rapor ve geçmişi silmez.

### Birleşik sayfa analizi

**Trafik → Sayfa performansı** bölümünde açıkça eşleştirilmiş bir site profili seçin, Google
hesabınızı bağlayın ve tarih aralığını girin. Metrikler ayrı kaynaklardan alınır:
GA4 tam `pageLocation` ve görüntüleme, Search Console web araması sayfa istatistikleri,
AdSense `PAGE_URL` ve tahmini gelir. AdSense sorgusunda kaydedilmiş site filtresi
zorunludur; site filtresi kaldırılarak tüm hesap geliri tek siteye mal edilmez.
`PAGE_URL` yalnız son 30 gün içindeki dönemlerde (saat dilimi payıyla 29 gün UTC)
ve bitiş tarihi en az 3 gün önceyse (UTC) sorgulanır; yeterli gösterim yoksa veya
API desteklemiyorsa sayfa geliri bilinmiyor kalır. Yerelde atlanan kaynaklar
`Sorgulanmadı` olarak gösterilir. Tek bir kaynak hata verirse diğerleri korunur.
API kapsamı/kotaları nedeniyle eksik satırlar sıfır sayılmaz; her kaynaktan en çok
5.000 satır getirilir ve sınıra ulaşılırsa uyarı gösterilir.
Para birimi AdSense başlığından okunur, bilinmiyorsa belirtilir. Farklı URL'ler
(`?m=1` dahil) birleştirilmez. Teknik durum yerel pilot geçmişinin son kaydıdır;
seçilen URL için ayrıca canlı denetim yapılabilir.

Google hesabı olmadan **Temsili örnek** düğmesi veya:

```sh
python metrivue.py --page-demo
```

[Temsili uygulama çıktısı](examples/sayfa_analizi_TEMSILI.txt); gerçek Google hesabı,
gerçek gelir veya canlı teknik tarama içermez.

### AdSense Merkezi

**Gelir → Reklam istekleri** Google bağlantısı gerektirmez. İki tam dönemin
toplamlarını elle girin veya aşağıdaki UTF-8 CSV şablonunu kullanın (en çok
4 KiB, tam başlık, önceki ve güncel sırayla iki satır). Ham AdSense dışa
aktarımındaki sütunlar otomatik eşlenmez. Örneği veya girişi değiştirmek
için **Temizle** düğmesini kullanın.

```csv
start_date,end_date,AD_REQUESTS,MATCHED_AD_REQUESTS
2025-01-01,2025-01-07,1000,800
2025-01-08,2025-01-14,1200,900
```

Hesap, site, ürün, saat dilimi ve filtrelerin aynı olduğunu doğrulayın.
Kapsam kullanıcı beyanıdır. Tarihler dahil, eşit uzunlukta, çakışmayan
dönemler seçin. Mevcut üç günlük UTC gecikme payı uygulanır. Ayraçsız
1–15 basamak girin. Boş değer bilinmiyor, 0 ölçülen sıfırdır. Eşleşen istek sayısı
toplam isteği aşamaz. Eşleşme oranı dönem toplamlarından hesaplanır.
Sıfır istekte oran bilinmez. Örnekte eşleşen istekler 100 artarken oran
%80’den %75’e iner (−5 yüzde puan). Gösterim, gelir veya neden çıkarılamaz.
API ücretlendirmesi doğrulanmadığı için bu araç çevrimdışıdır. Dosya
değişmez, pencere sonuçları geçmişe, rapora veya AI çıktısına eklenmez.


AdSense hesabı ve alan adı eşleştirilmiş siteyi seçin, Google'a bağlanın ve
**Gelir** sekmesinden tarih aralığı için raporları getirin.
Trafik kaynağı, tarayıcı ve işletim sistemi tahmini gelirleri ayrı ayrı gösterilir.
Seçili dönem önceki eşit uzunluktaki dönemle karşılaştırılır; %30 veya üzeri
düşüşte uyarı gösterilir. Eksik veri, farklı para birimi veya API uyarısı varsa
güvenilir yüzde değişim hesaplanmaz. Uyarı otomatik arka plan bildirimi değildir.

Resmî politika kayıtları gelir döneminden bağımsız olarak sorgulanır; yalnız
profilin başlangıç hostu veya eşleştirilmiş AdSense alan adı birebir uyuşursa
gösterilir. Hesap listesi ilk 10 sayfayla sınırlıdır. Boş liste uygunluk garantisi
değildir; Site Sağlığı sezgisel kontrolleri resmî politika kararı yerine geçmez.
Her gelir sorgusu seçili site filtresiyle yapılır; bir rapor desteklenmiyorsa
diğerleri bağımsız çalışır.

Google bağlantısı olmadan **Temsili örnek** veya:

```sh
python metrivue.py --adsense-demo
```

[Temsili AdSense çıktısı](examples/adsense_merkezi_TEMSILI.txt).

### Takip ve Geçmiş

**Yerel sapma** için Geçmiş grafikleri’nde bir metrik seçin. Çevrimdışı örnek için
**Temsili örnek** ardından GSC CSV serisini seçin. **Haftalık performans → Takibe kaydet**
yalnız açık normal rapordaki doğrulanmış GA4 oturum, GSC mülk tıklama ve AdSense
gelir çiftlerini yerel geçmişe ekler. Aynı dönem güncellenir. Ek istek yapılmaz.
Profil, kaynak, saat dilimi, CSV filtresi, URL ve para birimi ayrımları korunur.
Sinyal son kayıtlı ölçümün tarihine aittir. Yeni bir dönem eksikse kaydedilmez,
önceki ölçüm korunur ve yeni dönemin durumu bilinmez. CSV kapsamını kullanıcı
bildirir. Kayıt zamanı dışa aktarım tarihini, filtreleri veya eksiksizliği doğrulamaz. Kalite kanıtı saklanmamış GSC API sayfa serileri
grafikte kalır, sapma hesabına girmez.

Son kayıt önceki dört ardışık, eşit uzunlukta tam hafta dönemiyle karşılaştırılır.
Kayıt anında dönem sonu en az dört gün önce olmalıdır (AdSense için üç gün).
En az üç pozitif referans ve en az 20 sayım veya 5 para birimi medyan gerekir.
Mutlak fark, medyanın %30’u, medyandan mutlak sapmaların medyanının (MAD) üç katı
ve 10 sayım veya 1 para birimi arasındaki en büyük değere ulaşırsa sinyal görünür.
Tam haftalar her hafta gününden eşit sayıda içerir. Tek bir hafta sonu günü
hafta içiyle karşılaştırılmaz. Yıllık mevsimsellik, tatiller ve kampanyalar
modellenmez. Eksik gün dönem sınırlarından veya kalite bilgisinden anlaşılıyorsa
sinyal üretilmez. Yalnız toplam içeren bir CSV’de gizli gün eksikliği saptanamaz.
Bu yerel kural nedeni veya istatistiksel anlamlılığı kanıtlamaz.

**Akıllı teşhis ve düzeltme takibi**

1. **Site Denetimi → Çoklu URL** içinde denetlenmiş tek satırı seçip **Akıllı teşhis**’i açın. HTTP 404/410 ve 5xx, robots meta ve X-Robots-Tag, boş başlık ve canonical sayısı için kanıtı, olası açıklamayı ve ilk kontrolü inceleyin.
2. Seçili profilde **Takip listesine ekle** yalnızca adresi taslağa ekler. Listeyi kontrol edip değişiklikten önce ve sonra **Şimdi tara** ile kayıt alın.
3. **Takip → Geçmiş grafikleri → Teşhis ve karşılaştırma** içinde aynı profil ve tam URL’nin iki UTC kaydını seçin. Tek kayıt ilk gözlemdir. Yönlendirme, eksik HTML veya başarısız tarama düzelme kanıtı sayılmaz. **Teknik karşılaştırma** ham alanlara götürür. İsterseniz raporu yerel Markdown olarak kaydedin.

Teşhis ek istek yapmaz. “Artık gözlenmedi” yalnız seçili kontroldeki değişimi anlatır. Canonical hedefinin doğruluğu, Google dizin kararı ve trafik veya gelir etkisi ayrıca doğrulanmalıdır.

Site profili seçip **Takip** sekmesine geçin. Aynı hostta takip
etmek istediğiniz tam URL'leri yazın veya Site Denetimi → Çoklu URL'deki seçili
URL'leri **Çoklu URL seçimlerini ekle** ile ekleyin. **Şimdi tara** yerel bir gözlem kaydeder. **Planı etkinleştir**,
belirttiğiniz aralıkta (varsayılan 24 saat) uygulama açıkken otomatik
sayfa düzeyi kontrolleri başlatır. İstek bütçesi ve bekleme ayarlanabilir.
Bu takip taraması iç bağlantı hedeflerini yeniden taramaz; ayrı Teknik SEO
sekmesinden tam bağlantı taraması yapılabilir. Planlar farklı siteler için
saklanır, sırayla çalışır ve uygulama kapalıyken kaçırılan tüm çalışmaları
biriktirmez. **Planı durdur** sonraki çalışmaları engeller; **İptal** mevcut
taramayı durdurmayı ister.

Son iki tam URL gözlemi HTTP ve statik HTML bulguları bakımından
karşılaştırılır. Ulaşılamayan URL'de sorunların giderildiği varsayılmaz;
geçmişte görünen ve artık görünmeyen bulgu yalnız bir gözlemdir.
Uygulama içi sonuç bildirimi, son 200 değişim satırı ve geçmiş grafikleri vardır; işletim sistemi
arka plan servisi veya e-posta gönderimi yoktur.

GSC CSV ve AdSense Merkezi'nde gerçek verileri yükledikten sonra
**Metrik dönemlerini kaydet** ile sayfa tıklamaları ve güvenilir
site tahmini gelir toplamlarını kaydedebilirsiniz. CSV'ler için aynı
filtre düzenine aynı adı verin; filtre eşitliği kullanıcı beyanıdır.
Tıklamalar tam URL bazındadır; AdSense miktarları ayrı para birimlerindedir.
Aynı dönem tekrar alınırsa son bilinen değer güncellenir. Grafikler ayrı
dönemleri sıralı gösterir; eksik teknik değerler sıfır sayılmaz.
SQLite geçmişi `ciktilar/tracking.sqlite3` içinde yereldir.
Aynı başlangıç URL'sindeki profil adını veya Google eşleştirmelerini düzenlemek teknik geçmişi ve planı silmez. Google metrikleri kaynak kimliklerine göre ayrı tutulur; eski eşleştirmeye dönülürse ilgili geçmiş tekrar görünür. Başlangıç URL'si değişirse güvenlik için yeni takip kimliği kullanılır.

[Temsili takip çıktısı](examples/takip_TEMSILI.txt) ve uygulamadaki
**Temsili örnek** ağ isteği ya da geçmişe veri yazma işlemi yapmaz.

### Haftalık performans ve değişiklik günlüğü

**Gelir farkı analizi → AdSense for Content (AFC)** yalnızca açıkça seçildiğinde
aynı doğrulanmış site ve iki tamamlanmış dönem için iki salt okunur sorgu yapar.
Google'ın bazı reklam ürünleri için site filtrelerinin uyumsuz olduğunu bildirmesi
halinde genel rapordaki uyarı korunur. AFC raporunun kapsamı ayrıdır: tüm reklam
ürünlerinin toplamı değildir, genel haftalık rapora, AI dosyasına, KPI/uyarılara
veya Takip geçmişine kaydedilmez. Her iki dönem, para birimi ve yanıt kapsamı
doğrulanmadan karşılaştırma gösterilmez.


**Genel Bakış → Haftalık performans** penceresinde **Temsili örnek** ağsız çalışır.
Seçili profilde **Google’dan getir** ile dört gün gecikmeli (UTC) iki tamamlanmış
7 günü veya girdiğiniz eşit, çakışmayan dönemleri karşılaştırın. GA4 mülkü,
GSC web/final mülk toplamı ve AdSense site toplamı kendi saat dilimlerinde
gösterilir. Yıldızlı tutarlar doğrulanmamıştır. Sayfa RPM ve gösterim/sayfa
yalnız AdSense değerlerinden hesaplanır. Önceki değer sıfırsa yüzde boş kalır.

Haftalık CSV UTF-8 BOM ve noktalı virgül (;) ayraç kullanır; ondalık
ayırıcısı Windows kullanıcısının bölge ayarına uyar (Türkçe Excel: 7,86).
Programın arayüz dili bu ayarı değiştirmez. CSV farklı bölge ayarındaki Excel'e
taşınırsa Veri > Metinden/CSV'den içe aktarın; UTF-8, noktalı virgül ve dosyanın kaynak
ondalık ayırıcısına uygun bölgeyi seçin (virgül için Türkçe, nokta için
İngilizce). Markdown ve hesaplamalar değişmez; para birimli tutarlar birimleriyle
metin olarak korunur.

Google bağlantısı olmadan da tarih, kategori ve kısa notu yazıp **Kaydet** ile
ekleyebilirsiniz. Düzenlemek için satırı seçip kaydedin, yeni kayıt için **Yeni**,
onaylı silme için **Sil** kullanın. Dönem etiketi takvim tarihine göre belirlenir.
Notlar yerel Takip geçmişinde kalır. Tarih çakışması nedensellik kanıtı değildir.

**KPI hedefleri** sekmesinde profil bazlı, isteğe bağlı hedefler tanımlayın:
GA4 oturum, GSC tıklama/gösterim/CTR/ortalama sıra ve AdSense tahmini gelir
(yerel para birimiyle). Hedef yönü (≥ / ≤) ve dönem açıkça gösterilir; boş hedef
kapalıdır, `0` gerçek sıfır hedefidir. Sayım hedefleri tam sayıdır; kabul edilen
hedefler sabit ondalıkla kayıpsız saklanır (en fazla 18 üs, 12 ondalık basamak
ve 32 karakter; aşırı küçük/uzun girişler reddedilir). Hedefe ulaşıldı yalnız eşit/tamamlanmış
dönemde, eşleşen kapsamda ve eksiksiz ölçümde raporlanır. Eksik değer, sıfır,
kapsam dışı ve para birimi uyuşmazlığı ayrı durumlardır. Hedefler yalnız yerel
SQLite geçmişinde tutulur; yeni ağ isteği yapılmaz. Temsili örnek hedefleri
kaydedilmez.

Haftalık pencerede ince **Tarih işaretleri** satırı, seçili dönemlere düşen yerel
değişiklik notlarını (kullanıcı tarihi) ve teknik olay tarihlerini (UTC) ayrı
işaretler; aynı gündeki birden çok kayıt sayı olarak korunur, tarihi bilinmeyen
kayıtlar ayrı gösterilir. Gerçek profil verisi ile temsili örnek karıştırılmaz.

### Güncel pilot: üç yeni analiz paketi

- **Gelir farkı analizi (PR #23):** Haftalık performansta aynı AdSense site dönemlerinin tahmini gelir farkını sayfa görüntülemesi, sayfa başına reklam gösterimi ve gösterim RPM katkılarına ayırır (altı olası faktör sırasının ortalaması). Tam kesir hesapları farkla eşleşir; görünüm yuvarlanır. Eksik/uyarı/negatif veya tutarsız değer, kapsam/dönem/para birimi uyuşmazlığında katkı hesaplanmaz; sıfır paydanın oranı bilinmiyor kalır. [Ayrıntı](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/REVENUE_CHANGE.md).
- **Arama farkı (PR #24):** Doğrulanmış eşit GSC web/final/byProperty dönemlerinde gösterim ve CTR katkıları toplam tıklama farkına eşittir. Ortalama sıra yalnız gözlemdir. Seçili Google sayfası ve dönen seçili sorgu için de mevcut veriden analiz yapılabilir; eksik üst satırlar veya anonim sorgular sıfır değildir, toplamlar mülk/sayfa toplamına eşit olmayabilir. CSV kapsamı varsayımsal eşitlenmez. [Ayrıntı](docs/SEARCH_CHANGE.md).
- **Değişiklik öncesi/sonrası (PR #25):** Haftalık → Değişiklik günlüğünde tarihli not veya yerel UTC teknik olay seçin; 7/14/28 eşit gün ve yalnız sonrası için 0–3 gün bekleme seçin. Olay günü hariç; UTC dört günlük güvenlik payı dolmadan istek yok. Kullanıcı tarihi/UTC olay günü ve doğrulanmış kaynak saat dilimi ayrıdır; GA4 IANA saat dilimi doğrulanamazsa kapsam bilinmiyor. Mevcut elle Google'dan getir kullanılır. Özel karşılaştırma normal KPI/uyarı geçmişini etkilemez. [Ayrıntı](docs/CHANGE_COMPARISON.md).

Bunlar matematiksel/gözlemsel inceleme araçlarıdır, neden-sonuç veya düzelme kanıtı değildir. Yeni otomatik Google isteği, ücretli hizmet veya dışarı veri gönderimi yoktur. Temsili veri ayrı; haftalık yerel CSV/Markdown çıktıları ilgili incelemeyi içerir. Gerçek hesap kabulü henüz yapılmadı.

### Genel Bakış ve rapor kütüphanesi

**İlk SEO kontrolü** mevcut sekmeleri yerelde okur. Seçili profilde son yedi
günde Çoklu URL’de doğrudan gözlenen 404, 410 veya 5xx önce gelir. Teknik
öncelik eşitse tam URL sırası kullanılır. Onayla mevcut tabloda satırı gösterir.

İçerik için Trafik kaybı’nda seçili sayfanın önceden yüklenmiş GSC web
karşılaştırması ve Arama sorguları sonucu gerekir. Bu düğme sorgu göndermez.
Eşit, ardışık dönemlerin sonu 4–14 gün geride olmalı. Her iki dönemde en
az 100 gösterim, sıra 4–20, sayfa ve ortak sorgu başına en çok bir sıra
oynama aranır. En az iki ortak sorgu sayfa toplamlarıyla uyuşmalı. 5.000
satır sınırına ulaşan sonuç kullanılmaz. Tıklamalar düşmüş, güncel CTR
en çok %2 ve hem net hem sabit ağırlıklı sorgu içi düşüş en az bir yüzde
puan olmalı. Bunlar yerel inceleme eşikleridir. Eksik sorgular olabilir.
Tam HTML, başlık, kendine canonical ve açık bir engel bulunmaması gerekir.
GA4 yalnız aynı tarihli ek bağlamdır. Neden veya sonuç garantisi yok.

Önce bir site profili seçin ve istediğiniz kaynak sekmelerinde sonuçları yükleyin.
**Genel Bakış → Sonuçları birleştir** yeni ağ isteği yapmadan mevcut gerçek
sonuçları toplar. Google zorunlu değildir; CSV ve teknik bulgular tek başına
kullanılabilir. Temsili örnek gerçek sonuçlardan tamamen ayrıdır.

Eylem listesi resmî AdSense kayıtlarını, gelir düşüşünü, Search Console
tıklama kaybını, teknik bulguları ve düşük CTR fırsatlarını kaynak/dönem
bilgileriyle gösterir. Tıklama kaybı olan tam URL'nin teknik bulgusu varsa
ayrı tarama zamanı ile gösterilir; kesin neden olarak değerlendirilmez.
CTR fırsatının başlangıç eşikleri: en az 100 gösterim, en çok %2 CTR,
ortalama sıra 4–20. Bunlar öneri eşiğidir, Google kuralı değildir.
Öncelik filtresi, URL/bulgu araması ve kaynak sekmesine geçiş vardır.

Genel Bakış'taki iki küçük dönem grafiği, yalnız her iki dönemde tıklama
verisi bulunan tam URL'leri ve ayrı olarak güvenilir AdSense site toplamlarını
gösterir. Arama grafiği site toplamı değildir: eşleşen/bilinmeyen URL sayısı,
brüt tıklama kaybı ve artış toplamı belirtilir. AdSense'te eksik, uyarılı veya
farklı para birimli çift çizilmez. Önceki değer sıfırsa yüzde bilinmiyor,
negatif gelir değerinde sayı gösterilir ama pozitif çubuk çizilmez.
Trafik kaybı 10 tıklama ve üzerindeyse veya önceki en az 20 tıklamadan
%30 ve üzeri düşüş varsa inceleme önceliği verilir; küçük kayıplar kontrol
düzeyinde kalır. Bunlar Metrivue öneri eşikleridir. Aynı URL'ye ait sayfa
geliri ayrı dönem etiketiyle kanıta eklenir; gelir kaybı olarak gösterilmez.
Kaynak sekmesine geçişte varsa tam URL satırı seçilir. Grafikler HTML ve
sayısal karşılaştırma tablosu Markdown raporuna da aktarılır.


**Rapor işlemleri → Markdown + HTML kaydet** tüm eylemleri ve kullanılan kaynak tablolarını
yerel `ciktilar/analiz/` klasörüne benzersiz dosya adlarıyla kaydeder.
**Rapor kütüphanesi** kayıtlı dosyaları listeler; rapor klasörü açılabilir.
**AI analiz sorusunu kopyala** raporla birlikte kullanılabilecek soruyu
panoya kopyalar, hiçbir veri otomatik olarak çevrimiçi gönderilmez.
Mevcut 33 raporun kendi dışa aktarımı korunur; genel bakış bunların tüm
tablolarının yerine geçmez.

```sh
python metrivue.py --overview-demo
```

[Temsili Markdown](examples/genel_bakis_TEMSILI.md) ·
[Temsili HTML](examples/genel_bakis_TEMSILI.html).

### Teknik SEO

**Site Denetimi → Çoklu URL** bölümünde site adresini girin, **URL'leri keşfet** ile robots.txt
içindeki sitemap bildirimi veya /sitemap.xml ve alt sitemap'leri okuyun.
Başlangıç URL'si de listede kalır; isterseniz sadece onu seçebilirsiniz.
Ctrl/Shift ile URL seçin veya **Tümünü seç** düğmesini kullanın.
**Seçili URL'leri denetle** HTTP durumunu, yönlendirme zincirini, canonical,
title, description, H1 ve noindex sinyallerini; ham HTML'deki aynı host
bağlantılarının HTTP sonuçlarını gösterir. 404/410 kırık bağlantı olarak
işaretlenir; ağ hatası, robots engeli ve bütçe dışı URL bilinmiyor kalır.

Bir işlem için varsayılan 100 HTTP isteği ve istekler arası 0,5 saniye
bekleme ayarlanabilir. Yönlendirmeler ve robots.txt de bütçeye dahildir.
İptal devam eden isteğin bitmesini bekler. Farklı hostlar, JavaScript ve
harici bağlantılar taranmaz; robots.txt için Python standart kütüphanesinin
yaklaşık değerlendirmesi kullanılır. Bu tam bir Google indeks denetimi değildir.
Aynı profilin daha önce yüklenmiş gerçek Sayfa Analizi verisi varsa tam
URL eşleşmesiyle tıklama ve tahmini gelir görünür, teknik öncelik eşitliğinde
sıralamaya katılır. Eksik metrik bilinmiyor kalır.

**Çoklu URL → Toplu SEO denetimi → Bağlantı kaldırmayı dene** penceresinde
İç bağlantılar tablosundan başlangıç, kaynak ve hedef numaralarını seçin.
Önizleme, kaynak → hedef ilişkisinin tüm tekrarlarını çıkararak en kısa
derinliği, erişimi ve diğer sayfalardan gelen bağlantıları karşılaştırır.
Erişimi kesilen bir döngünün hâlâ gelen bağlantıları olabilir. Yalnız aynı
kökenden doğrudan 200, tam HTML ve kırpılmamış listeler kullanılır.
Yönlendirmeler ve eksik sayfalar dışarıda kalır. Kısmi grafikte alternatif
yollar bilinmez. 2.000 sayfayı aşan grafik çalıştırılmaz. Örnek ayrı bir
grafiktir. Site, kayıtlar ve raporlar değişmez. SEO etkisi bilinmiyor.

**Site Denetimi → Çoklu URL → Sayfa içi hedefler** için denetlenmiş tek
satırı seçin. Son belgenin statik HTML’inde aynı belgeye giden bağlantılar
`id` ve eski `a name` hedefleriyle karşılaştırılır. Örneğin ana sayfasında
2. bağlantının hedefi bulunmaz. Sıra numaraları yalnız # içeren a ve area
bağlantılarını sayar. Hedef adları özette yer almaz. Eksik veya eski gözlemde
sonuç bilinmez. Olası dinamik hedefler kayıp sayılmaz. Pencere yeni istek yapmaz.

**Site Denetimi → Çoklu URL → Noindex** için denetlenmiş tek satır seçin.
Beklenti başlangıçta bilinmez. Seçiminiz yalnız bu pencere için geçerlidir.
Google metin araması için robots ve googlebot meta etiketleri ile geçerli
X-Robots-Tag başlıkları ayrı değerlendirilir. Genel teknik uyarılar başka
tarayıcıları da kapsayabilir. Yönlendirmede hedefin kendi satırını seçin.
Eksik HTML ve boş başlık yokluğu kanıtlamaz. Bu kontrol Google’ın dizin
kararını belirlemez, yeni istek yapmaz ve tercihi kaydetmez.

**Site Denetimi → Çoklu URL → URL taşıma** ile [temsili planı](examples/url_tasima_TEMSILI.csv)
açabilir veya **CSV aç** ile kendi planınızı inceleyebilirsiniz. UTF-8 dosyada ilk satır
`old_url,new_url` ya da `eski_url,yeni_url` olmalı. Virgül, noktalı virgül ve sekme
desteklenir. Sınır 1 MiB ve 2.000 veri satırıdır. İki tam HTTP(S) adresi girin.
Kimlik bilgisi ve `#` bölümü kabul edilmez. Sorgular ayrı tutulur, değerleri gizlenir.

CSV tek başına da incelenir. Boş, geçersiz, yinelenen ve çakışan satırlar ile
ortak hedefler, zincirler ve döngüler **planı** anlatır. Bir satırı seçerek
ilgili satırları ve varsa açık Çoklu URL kayıtlarını görün. **Tutarlı** sonucu,
eski URL’den beklenen adrese tek 301/308 adımı, son yanıtta ve hedefin ayrı
kaydında 200, tam HTML, kendi adresine tek canonical ve her iki kayıtta da
engelleyici robots sinyali görülmemesini gerektirir. Gözlemlerin zamanları
ayrıdır. Sonuç Google’ın dizin kararını veya güncel erişimi doğrulamaz.
Dosya değişmez, eşleme kaydedilmez, tarama veya API çağrısı başlatılmaz.

Google hesabı olmadan **Temsili örnek** veya:

```sh
python metrivue.py --seo-demo
```

[Temsili teknik SEO çıktısı](examples/teknik_seo_TEMSILI.txt).

### Trafik kaybını incele (pilot dalı)

**Trafik → Ayrıntılı raporlar → Search / Discover** için bağlı GSC mülkünü
ve tarihi seçin, önceki dönem karşılaştırmasını açın. İki eşit, ardışık dönemi
ve mülkü kontrol edip onaylayın. Dönem başına en fazla 90 gün, en eski
başlangıç 450 gün önce, bitiş en az 4 gün geridedir. Tarihler Pasifik saatine
göredir. Yerel örnek istek göndermez. Onayla en çok dört salt okunur sorgu
çalışır. Durdurmak devam eden isteğin ardından kalanları iptal eder.

Web ve Discover için ayrı boyutsuz `byPage` / `final` toplamları gösterilir.
Varsayılan mülk toplamından farklı olabilir. Her günün kapsandığı doğrulanamaz.
CTR tıklama / gösterim, fark güncel eksi önceki, CTR farkı yüzde puandır.
Boş, hatalı veya eşik altında kalan veri bilinmiyor. Sıfır gösterimde CTR yok.
GA4 oturumu, site trafiği toplamı veya sebep çıkarımı yapılmaz. Sonuçlar
pencereyle kapanır, raporlara, geçmişe ve AI dosyasına eklenmez.

**Trafik → Trafik kaybı** bölümünü açın. Google hesabı bağlı ve Search Console
mülkü açıkça eşlenmiş bir profil seçiliyse **Google'dan getir** seçeneği
iki dönem için sayfa tıklamalarını doğrudan çeker. Varsayılan son tamamlanmış
28 gün ile hemen önceki 28 gündür (4 günlük gecikme payı); tarihleri değiştirebilirsiniz.
Web araması, final veri ve en çok 5.000 satır/dönem kullanılır. API tüm URL'leri
döndürmeyebilir; eksik değerler sıfır sayılmaz. Sonuçlar Genel Bakış ve
Takip'te CSV kaynaklarından ayrı etiketlenir.

**Arama sorguları → CTR ayrıştırması** aynı sayfanın yüklenmiş iki döneminde
ortak sorguları karşılaştırır. CTR, ortak tıklamaların ortak gösterimlere
oranıdır. Her sorgunun gösterim payını iki dönemin ortalamasında sabitleyince
kalan değişim sorgu içi etkidir. Net farkın geri kalanı ağırlık etkisidir.
En az iki ortak sorgu, her dönemde en az 100 ortak gösterim ve dönen
gösterimlerin en az %80’i gerekir. Kapsam yalnız dönen satırlar içindir.
Eksik ve anonim sorgular sıfır sayılmaz. 5.000 satır sınırında, sıfır gösterimde
veya belirsiz veride sonuç verilmez. Bu gözlem neden kanıtlamaz.
Ek istek veya dışa aktarım yoktur. Temsili tabloda **CTR · Simpson örneği**
ayrı sentetik veriler kullanır.

Google olmadan **CSV dosyaları** seçeneğini kullanın. İki eşit,
çakışmayan tarih aralığına ait Search Console sayfa CSV'lerini seçin; ortak
mülkü yazın ve filtrelerin ortak olduğunu onaylayın. **Karşılaştır**
en büyük bilinen kaybı üste taşır. Eksik URL'ler sıfır değildir. **Hızlı URL kontrolü**
düğmesi seçili URL için HTTP, robots meta,
X-Robots-Tag ve canonical bilgilerini tarar. Başarılı HTTP gözlemleri yalnızca
yerel `ciktilar/traffic_pilot.sqlite3` dosyasında tutulur. Gerçek önceki
kayıt yoksa bu açıkça belirtilir. CSV'nin filtre ve tarih bilgileri
kullanıcı beyanıdır; bu metadata CSV'den doğrulanmaz.

**URL gizliliği** yüklenen trafik tablosundaki URL’lerin parametre ve fragmentlerini
yerelde denetler. Yalnız aday kategorilerini, URL sayılarını ve önerileri gösterir.
Mevcut tablo tam URL’leri göstermeye devam eder. Bu kontrol maskeleme yapmaz,
veri göndermez ve güvenlik garantisi vermez.

**Varsayımsal senaryo** yalnız onaylanan CSV karşılaştırmasında açılır.
İki dönemde ölçülen URL’lerin net farkını, tek taraflı URL’lerin dönmeyen
tarafını sıfır varsayan sonuçla karşılaştırır. Boş hücre, boş dönem veya
ölçülmüş çift yoksa senaryo hesaplanmaz. Gerçek sıfır korunur. Tarih,
filtre ve mülk beyana dayanır. CSV kırpılması bilinemez. Sonuç kaydedilmez.

Karşılaştırmadan sonra **İçerik grupları**’nı açın. Her satıra `Rehber = /rehber`
gibi bir kural yazıp **Hesapla**’yı seçin. Yol ve alt yollar büyük/küçük harfe
duyarlıdır. Aynı grup adını tekrarlayabilirsiniz. Sorgu parametreleri kurala
girmez, her tam URL bir kez sayılır. **Çakışan** ve **Atanmamış** ayrı kalır.
Grubu seçerek URL’leri ve iki dönemin tıklamalarını inceleyin.

Kayıp payı, iki dönemde de ölçülen URL’lerin brüt tıklama kaybındaki paydır.
Artışlar net değişime girer. Boş ve eksik değerler hesap dışı kalır, ölçülen
sıfır sayılır. CSV kırpılması bilinemez. API sınırına ulaşılırsa veya API
kapsamı doğrulanamazsa yalnız URL sayıları verilir. Gruplama ek istek yapmaz.
Kurallar yalnız açık karşılaştırmada tutulur ve AI dosyasına girmez.

**Temsili örnek** düğmesi dış ağa bağlanmadan örneği gösterir.
Komut satırından aynı hesaplama ve temsili teknik yanıt:

```sh
python metrivue.py --traffic-demo
```

Gerçek çalıştırmadan üretilen [temsili çıktı](examples/trafik_sonuc_TEMSILI.txt)
ve [önceki](examples/trafik_onceki_TEMSILI.csv) / [sonraki](examples/trafik_sonraki_TEMSILI.csv)
CSV dosyaları depodadır. Temsili teknik cevap canlı site taraması değildir ve
geçmiş veritabanına kaydedilmez.

### İşlevler

- SiteHealth motoru, CLI, JSON/metin, tema ve pano desteği.
- GMetrics Desk'in 33 rapor tanımı, dönem kıyaslaması, filtreleri ve CSV/Markdown.
- Search Console sayfa tablolarından seçili tam URL'yi Site Sağlığı'na aktar.
  Site Denetimi → Tek sayfa bölümünde Denetle ile taramayı başlat.
- Metrikler ve en son teknik taramayı birlikte Markdown olarak kaydet.
  Farklı site/dönemlerin otomatik eşleştirildiği varsayılmaz.

```sh
python metrivue.py https://example.com --mode general --json
python -m unittest test_sitehealth -v
python -m unittest discover -s tests -v
```

**Durum:** Gerçek Windows pilotunda (`pilot-onceligi` @ `0caa329`)
`mckahveci.blogspot.com` için 14–20 Aralık 2026 döneminde GA4 (184 URL),
GSC (812 URL) ve site düzeyi AdSense raporları çalıştı; `PAGE_URL` sorgusu
HTTP 400 `INVALID_ARGUMENT` verdi. Daha sonra site filtresiyle HTTP 200/boş PAGE_URL yanıtı gözlendi; dolu sayfa geliri doğrulanmadı. Sentetik haftalık CSV, gerçek Türkçe Excel’de sayı/tarih ayrımı açısından test edildi. Yayımlanan EXE tek bir fiziksel Windows bilgisayarında çevrimdışı örnekle açılıp boyutlandırıldı. Tüm gerçek hesap kabulü, resmî Google panelleriyle birebir sayısal mutabakat ve yeni üç analiz paketinin canlı hesap kabulü ayrı, açık işlerdir; kararlı sürüm yayımlanmış değildir. Rust sürümleri bu projeye alınmamıştır.


## License and history / Lisans ve geçmiş

[MIT license / lisansı](LICENSE). Metrivue originated from the author's Python SiteHealth and GMetrics Desk projects, now consolidated here. The original notices and historical source identifiers are preserved locally in [SOURCES.md](docs/SOURCES.md).

Metrivue, geliştiricinin önceki Python tabanlı SiteHealth ve GMetrics Desk projelerinin burada birleştirilmesiyle doğdu. Özgün MIT bildirimleri ve tarihsel kaynak kimlikleri [SOURCES.md](docs/SOURCES.md) dosyasında korunur.
