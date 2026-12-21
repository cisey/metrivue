# SiteHealth

**Dil / Language:** [Türkçe](#tr) | [English](#en)

---

<a id="tr"></a>

## Türkçe

Blogger'lar ve AdSense yayıncıları için tek dosyalık, yalnızca Python standart kütüphanesini kullanan site sağlık kontrol aracı.

`pip install` gerektirmez. Python 3.8+ ile çalışır.

### Neleri kontrol eder?

- **Temel** — HTTPS, SSL sertifika doğrulama ve bitiş tarihi, `viewport`, `html lang`, GA4 / Google etiketi, `noindex` (`meta robots`/`googlebot` ve `X-Robots-Tag`), `title`, `meta description`, Open Graph, JSON-LD, görsel `alt` metinleri.
- **AdSense (otomatik algılanır veya zorlanır)** — `adsbygoogle.js`, yayıncı kimliği (`ca-pub-*`), reklam birimleri (`<ins>`), `ads.txt` + `google.com` satırı ve yayıncı kimliği eşleşmesi.
- **Hız** — indirme süresi (medyan), gzip sıkıştırma, HTML boyutu, render engelleyen kaynaklar, istek sayısı, lazy-load görseller, görsel boyut ipuçları (`width`/`height`/`srcset`).
- **Politika riski (sezgisel)** — zayıf içerik (thin content), reklam yoğunluğu, gizli metin.
- **Yapı / SEO** — başlık hiyerarşisi (`h1`/`h2`), `canonical` etiketi, `robots.txt`.

### Modlar

- `auto` (varsayılan) — Yalnızca sayfada AdSense algılanırsa AdSense kontrollerini çalıştırır
- `general` — Saf SEO/erişilebilirlik/hız kontrolü; tüm AdSense mantığını atlar
- `adsense` — AdSense kontrollerini zorlar (ör. `ads.txt` hata ayıklama için)

### Kullanım

GUI:

```bash
pythonw SiteHealth.py
```

CLI:

```bash
python SiteHealth.py https://example.com
python SiteHealth.py https://example.com --json
python SiteHealth.py https://example.com --mode general
python SiteHealth.py https://example.com --mode adsense
python SiteHealth.py --version
python SiteHealth.py --help
```

### Testler

Çevrimdışı birim test paketini çalıştırmak için:

```bash
python -m unittest test_sitehealth.py
```

### Neden harici bağımlılık yok?

Her şey Python standart kütüphanesi üzerinde çalışır: `urllib`, `ssl`, `socket`, `gzip`, `re`, `html.parser`, `tkinter`, `json`, `argparse`. Sıfır kurulum zahmeti ve tedarik zinciri riski yoktur.

### Puanlama

- **Hız puanı (0–100):** 100 üzerinden başlar; yavaş indirme, gzip olmaması, aşırı büyük HTML, render engelleyen kaynaklar ve eksik lazy loading için puan düşer.
- **Politika riski (LOW / MEDIUM / HIGH):** Metin uzunluğu, reklam yoğunluğu ve gizli metne dayalı sezgisel bir tahmindir; kesin bir Google kararı değildir. Yalnızca AdSense algılanan makale sayfalarında (veya `--mode adsense` zorlandığında) uygulanır.

### Lisans

MIT — ayrıntılar için [LICENSE](LICENSE) dosyasına bakın.

---

<a id="en"></a>

## English

A single-file, stdlib-only site health checker for bloggers and AdSense publishers.

No `pip install` needed. Runs on Python 3.8+.

### What it checks

- **Basic** — HTTPS, SSL certificate validation and expiry, `viewport`, `html lang`, GA4 / Google tag, `noindex` (`meta robots`/`googlebot` and `X-Robots-Tag`), `title`, `meta description`, Open Graph, JSON-LD, image `alt` text.
- **AdSense (auto-detected or forced)** — `adsbygoogle.js`, publisher ID (`ca-pub-*`), ad units (`<ins>`), `ads.txt` + `google.com` line & publisher ID matching.
- **Speed** — download time (median), gzip compression, HTML size, render-blocking resources, request count, lazy images, image size hints (`width`/`height`/`srcset`).
- **Policy risk (heuristic)** — thin content, ad density, hidden text.
- **Structure / SEO** — heading hierarchy (`h1`/`h2`), `canonical` tag, `robots.txt`.

### Modes

- `auto` (default) — AdSense checks only if AdSense is detected on the page
- `general` — Pure SEO/a11y/speed, skip all AdSense checks
- `adsense` — Force AdSense checks (e.g. debugging `ads.txt`)

### Usage

GUI:

```bash
pythonw SiteHealth.py
```

CLI:

```bash
python SiteHealth.py https://example.com
python SiteHealth.py https://example.com --json
python SiteHealth.py https://example.com --mode general
python SiteHealth.py https://example.com --mode adsense
python SiteHealth.py --version
python SiteHealth.py --help
```

### Tests

Run the offline unit test suite:

```bash
python -m unittest test_sitehealth.py
```

### Why no dependencies?

Everything runs on the Python standard library: `urllib`, `ssl`, `socket`, `gzip`, `re`, `html.parser`, `tkinter`, `json`, `argparse`. Zero install friction, no supply-chain risk.

### Scoring

- **Speed score (0–100):** starts at 100, with penalties for slow download, no gzip, oversized HTML, render-blocking resources, and missing lazy loading.
- **Policy risk (LOW / MEDIUM / HIGH):** heuristic based on text length, ad density, and hidden text. Not a Google verdict. Only applies to article pages with AdSense detected (or when `--mode adsense` is forced).

### License

MIT — see [LICENSE](LICENSE).
