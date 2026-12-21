# 📊 GMetrics Desk

**Kod lisansı:** [MIT](LICENSE), yalnızca `cisey` tarafından yazılan özgün kodu kapsar. Üçüncü taraf bağımlılıklar, Google hizmetleri ve rapor verileri kendi koşullarına tabidir.

[![Python](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](https://www.python.org/)
[![Platform](https://img.shields.io/badge/Platform-Windows%20%7C%20macOS%20%7C%20Linux-0078D6.svg)](https://www.python.org/)

**Dil / Language:** [Türkçe](#tr) | [English](#en)

---

<a id="tr"></a>

## Türkçe

Google Analytics 4 (GA4), Google Search Console ve Google AdSense verilerini tek masaüstü penceresinde toplayan, önceki dönemle karşılaştıran ve CSV / Markdown olarak dışa aktaran hafif analiz aracı.

### Özellikler

- 📈 **GA4 Raporları** — Özet, temiz/şüpheli trafik ayrımı, sayfalar, giriş sayfaları, kanallar, kaynak/ortam, ülke/şehir, cihaz/tarayıcı/işletim sistemi, günlük ve saatlik kırılımlar, olaylar ve GA4 reklam geliri
- 🔍 **Search Console Raporları** — Özet, sorgular, sayfalar, sorgu + sayfa, ülke, cihaz ve günlük trend
- 💰 **AdSense Raporları** — Özet, site bazlı kırılım, günlük, ülke, platform ve reklam birimi; isteğe bağlı olarak tek bir AdSense sitesine göre filtrelenebilir
- 🔗 **Birleşik Rapor (`AD+GA`)** — Temiz ve şüpheli GA4 oturumlarını AdSense günlük kazancıyla birleştirip 1000 temiz oturum başına kazancı hesaplar
- ⚡ **Çift dönem optimizasyonu** — GA4 karşılaştırma sorgularını tek API isteğinde çeker ve birleşik raporda mevcut veriyi önbellekten yeniden kullanır
- 📄 **Dışa Aktarma** — Tekil tablo için Türkçe Excel uyumlu (`;` ayraçlı, UTF-8 BOM) CSV kaydı; tüm tabloları tek seferde yapay zeka araçlarına veya arşivlemeye uygun Markdown (`.md`) dosyasına aktarma
- 🎯 **Otomatik site eşleştirme** — Seçilen GA4 mülküne göre ilgili Search Console ve AdSense sitelerini otomatik eşleştirir

### Gereksinimler

- Python 3.9 veya üzeri (Tkinter dahil)
- `requirements.txt` içindeki Google API istemci kütüphaneleri

### Kurulum

1. **Google Cloud Console** üzerinden bir proje oluşturun ve şu 4 API'yi etkinleştirin:
   - `Google Analytics Data API`
   - `Google Analytics Admin API`
   - `Google Search Console API`
   - `AdSense Management API`
2. **OAuth 2.0 İstemcisi (Masaüstü Uygulaması / Desktop App)** oluşturup JSON dosyasını indirin ve proje köküne `client_secret.json` adıyla kaydedin.
3. Gerekli paketleri kurun (Windows'ta `kur.bat` dosyasına çift tıklayabilir veya isteğe bağlı `.venv` içinde çalıştırabilirsiniz):
   ```bash
   pip install -r requirements.txt
   ```

### Kullanım

- **Windows (konsolsuz pencere)**: `analytics_analiz.pyw` dosyasına çift tıklayın veya:
  ```bash
  pythonw analytics_analiz.pyw
  ```
- **Tüm platformlar (Windows / macOS / Linux)**:
  ```bash
  python analytics_analiz.py
  ```

İlk çalıştırmada tarayıcı açılır ve Google hesabınızla okuma izinlerini onaylamanız istenir; onay sonrasında `token.json` yerel klasöre kaydedilir.

### Trafik filtresi

`Trafik` menüsü yalnızca GA4 tablolarını etkiler (`Tümü`, `Temiz trafik`, `Direct / Unassigned`). Varsayılan `["Direct", "Unassigned"]` filtresi bir önayardır ve doğrudan gelen gerçek ziyaretçileri de kapsayabilir. Hariç tutulacak kanalları `ayarlar.json` üzerinden özelleştirebilirsiniz:

```json
{
  "excluded_channels": ["Direct", "Unassigned"]
}
```

### Testler

Çevrimdışı birim test paketini çalıştırmak için:

```bash
python -m unittest discover -s tests -v
```

### Gizlilik ve güvenlik

`client_secret.json`, `token.json`, `ayarlar.json` ve `ciktilar/` klasörü kimlik bilgilerinizi ve site verilerinizi içerir. Bu dosyaları paylaşmayın ve Git deposuna eklemeyin (`.gitignore` içinde otomatik olarak hariç tutulur).

### Destek

Projeyi faydalı bulduysanız GitHub üzerinden yıldız vermeyi düşünebilirsiniz!

---

<a id="en"></a>

## English

A lightweight desktop analytics tool that combines Google Analytics 4 (GA4), Google Search Console, and Google AdSense metrics in one window, compares periods, and exports to CSV / Markdown.

### Features

- 📈 **GA4 Reports** — Summary, clean/suspicious traffic split, pages, landing pages, channels, source/medium, country/city, device/browser/OS, daily and hourly breakdowns, events, and GA4 ad revenue
- 🔍 **Search Console Reports** — Summary, queries, pages, query + page, country, device, and daily trend
- 💰 **AdSense Reports** — Summary, per-site breakdown, daily, country, platform, and ad unit; optionally filtered to a single AdSense site
- 🔗 **Combined Report (`AD+GA`)** — Joins clean/suspicious GA4 sessions with daily AdSense earnings to compute revenue per 1,000 clean sessions
- ⚡ **Dual-range optimization** — Fetches GA4 comparison queries in a single API request and reuses cached daily data for the combined report
- 📄 **Export** — Single-table Excel-friendly CSV (`;` delimiter, UTF-8 BOM), or full multi-table Markdown (`.md`) export ready for archiving or AI analysis
- 🎯 **Auto site matching** — Automatically matches the corresponding Search Console and AdSense sites when selecting a GA4 property

### Requirements

- Python 3.9 or later (with Tkinter)
- Google API client packages listed in `requirements.txt`

### Setup

1. Create a project in **Google Cloud Console** and enable these 4 APIs:
   - `Google Analytics Data API`
   - `Google Analytics Admin API`
   - `Google Search Console API`
   - `AdSense Management API`
2. Create an **OAuth 2.0 Client ID (Desktop App)**, download the JSON file, and save it as `client_secret.json` in the project root.
3. Install dependencies (on Windows you can double-click `kur.bat`, or use an optional `.venv`):
   ```bash
   pip install -r requirements.txt
   ```

### Usage

- **Windows (no console window)**: double-click `analytics_analiz.pyw` or run:
  ```bash
  pythonw analytics_analiz.pyw
  ```
- **Cross-platform (Windows / macOS / Linux)**:
  ```bash
  python analytics_analiz.py
  ```

On the first run, a browser window opens to authorize read-only access with your Google account; credentials are cached locally in `token.json`.

### Traffic filter

The `Trafik` selector affects GA4 tables only (`Tümü`, `Temiz trafik`, `Direct / Unassigned`). The default `["Direct", "Unassigned"]` filter is a preset and may also match real direct visitors. You can customize excluded channels in `ayarlar.json`:

```json
{
  "excluded_channels": ["Direct", "Unassigned"]
}
```

### Tests

Run the offline unit test suite:

```bash
python -m unittest discover -s tests -v
```

### Privacy & security

`client_secret.json`, `token.json`, `ayarlar.json`, and `ciktilar/` contain your credentials and site data. Never share or commit these files (they are automatically excluded via `.gitignore`).

### Support

If you find this project useful, consider giving it a star on GitHub!
