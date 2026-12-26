# Metrivue

**See what changed. Understand why.**

Website health, SEO, traffic and publisher revenue in one local desktop application.

[Product preview / Tanıtım](https://cisey.github.io/metrivue/) · [English](#english) · [Türkçe](#türkçe) · [Windows pilot releases](https://github.com/cisey/metrivue/releases) · [Pilot branch](https://github.com/cisey/metrivue/tree/pilot-onceligi) · [License](LICENSE)

## English

Metrivue is a Python desktop application for website owners and independent publishers. It combines technical website checks with optional Google Analytics 4, Search Console and AdSense reports, so you can investigate performance changes from one place.

### Pilot screenshots

These are actual Metrivue desktop screenshots from development pilots `a582220` (PR #25) and `307687d` (PR #30), using **synthetic sample data**, not real Google account results. The screenshots show a development pilot, not a claim that the default branch or currently published Windows package includes every shown feature. Verify the release/commit before testing. English localization is still in beta.

![Metrivue dark-theme sample: AdSense earnings change and contributing factors](docs/assets/pilot-a582220-revenue-attribution-dark-en.png)

<details>
<summary>More pilot screenshots: Search Console and event comparison</summary>

![Metrivue dark-theme sample: Search Console click change and impression/CTR contributions](docs/assets/pilot-a582220-search-attribution-dark-en.png)

![Metrivue dark-theme sample: before and after event-period comparison](docs/assets/pilot-a582220-before-after-dark-en.png)

</details>

[View the full bilingual product preview](https://cisey.github.io/metrivue/).

### AI analysis brief (development pilot)

Export already-loaded weekly comparison evidence and a structured analysis rubric into a local Markdown file. The brief omits identifiers, raw URLs and free-form notes; review the remaining aggregates and share the file manually with your preferred AI if you choose. No AI integration, automatic upload or AI-generated interpretation is claimed. Real-account acceptance is still pending.

[Example Markdown (synthetic)](docs/assets/pilot-307687d-ai-brief-sample-en.md) · [Weekly export screenshot (synthetic)](docs/assets/pilot-307687d-ai-brief-dark-en.png) · [Pilot documentation](https://github.com/cisey/metrivue/blob/307687d303d6d98a97ba1229436754694196ca41/docs/AI_BRIEF.md)

### Features

| Area | Initial main branch | Pilot development |
| --- | --- | --- |
| Website health | Single-page checks, CLI, JSON/text results | Multi-URL technical SEO, scan history and comparison |
| Search and traffic | 33 Google report definitions, date comparisons, filtering | Page-level analysis, traffic loss and query opportunities |
| Revenue | Optional AdSense reports | Site-level revenue comparison and policy signals |
| Reporting | Local CSV and Markdown exports | Combined overview, weekly performance, local change notes, AI analysis brief and report library |
| Experience | Python desktop application | Portable Windows x64 prerelease, dark/light theme and TR/EN interface (translation still incomplete) |

The **main** branch contains the initial integration. The active [pilot branch](https://github.com/cisey/metrivue/tree/pilot-onceligi) contains newer features; unpublished draft changes are not part of the released pilot.

### Try Metrivue

- **Windows pilot:** Visit [Releases](https://github.com/cisey/metrivue/releases), download the latest pilot's Windows x64 ZIP asset, extract the entire archive and launch `Metrivue.exe`. Keep supporting files beside it. This is a prerelease, not a final production release.
- **Source:** Python 3.9+ with Tkinter. Double-click `metrivue.pyw` on Windows or run `python metrivue.py` from the repository.

Website health checks do not need a Google account, paid API or extra Python packages. Google reporting is optional: in your own Google Cloud project, enable Analytics Data, Analytics Admin, Search Console and AdSense Management APIs; create a desktop OAuth client, save its JSON as `client_secret.json` next to the launcher, install `requirements.txt` when running from source, and select **Google'a Bağlan** (Connect to Google).

### Privacy and reliability

Credentials, settings and reports remain local. Do not upload tokens, OAuth files or private report data. The app does not automatically migrate existing records. Missing data is not zero; correlations and technical observations do not establish causation. Google APIs and account permissions may limit available reports. Real-user acceptance and release validation are ongoing. Metrivue is independent and is not affiliated with Google.

[Verified status and limitations](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/STATUS.md) · [Roadmap](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/ROADMAP.md) · [Pilot guide](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/PILOT.md)

## Türkçe

Metrivue, site sahipleri ve bağımsız yayıncılar için geliştirilmekte olan bir Python masaüstü uygulamasıdır. Teknik site kontrollerini isteğe bağlı Google Analytics 4, Search Console ve AdSense raporlarıyla birleştirerek performans değişikliklerini tek yerden incelemenizi sağlar.

### Pilot ekran görüntüleri

Geliştirme pilotları `a582220` (PR #25) ve `307687d` (PR #30) üzerinden alınmış gerçek Metrivue masaüstü ekranlarıdır. **Temsili (sentetik) veriler** kullanılmıştır; gerçek Google hesabı sonuçları değildir. Bu ekranlar geliştirme pilotunu gösterir; main dalının veya yayımlanan Windows paketinin gösterilen tüm özellikleri içerdiği anlamına gelmez. Denemeden önce sürüm/commit bilgisini kontrol edin. İngilizce çeviri henüz beta aşamasındadır.

![Metrivue koyu tema temsili ekranı: AdSense gelir farkı ve katkıda bulunan etkenler](docs/assets/pilot-a582220-revenue-attribution-dark-tr.png)

<details>
<summary>Diğer pilot ekranları: Search Console ve olay karşılaştırması</summary>

![Metrivue koyu tema temsili ekranı: Search Console tıklama farkı, gösterim ve CTR katkıları](docs/assets/pilot-a582220-search-attribution-dark-tr.png)

![Metrivue koyu tema temsili ekranı: olay öncesi ve sonrası dönem karşılaştırması](docs/assets/pilot-a582220-before-after-dark-tr.png)

</details>

[İki dilde ürün tanıtımının tamamını görüntüleyin](https://cisey.github.io/metrivue/).

### Yapay zekâ analiz dosyası (geliştirme pilotu)

Yüklenmiş haftalık karşılaştırma kanıtlarını, yapılandırılmış analiz sorularıyla yerel Markdown dosyasına aktarın. Kimlikler, ham URL'ler ve serbest metinler çıkarılır; kalan toplamları gözden geçirip isterseniz tercih ettiğiniz yapay zekâya kendiniz verin. Yapay zekâ entegrasyonu, otomatik yükleme veya yapay zekâ tarafından üretilmiş yorum iddiası yoktur. Gerçek hesap kabul testi henüz tamamlanmadı.

[Temsili Markdown örneği](docs/assets/pilot-307687d-ai-brief-sample-tr.md) · [Haftalık dışa aktarma ekranı (temsili)](docs/assets/pilot-307687d-ai-brief-dark-tr.png) · [Pilot belgesi](https://github.com/cisey/metrivue/blob/307687d303d6d98a97ba1229436754694196ca41/docs/AI_BRIEF.md)

### Özellikler

| Alan | İlk main sürümü | Pilot geliştirme |
| --- | --- | --- |
| Site sağlığı | Tek sayfa denetimi, CLI, JSON/metin sonuçları | Çoklu URL teknik SEO, tarama geçmişi ve karşılaştırma |
| Arama ve trafik | 33 Google rapor tanımı, dönem kıyaslaması, filtreler | Sayfa analizi, trafik kaybı ve sorgu fırsatları |
| Gelir | İsteğe bağlı AdSense raporları | Site düzeyi gelir karşılaştırması ve politika sinyalleri |
| Raporlama | Yerel CSV ve Markdown dışa aktarımı | Birleşik genel bakış, haftalık performans, yerel değişiklik notları, yapay zekâ analiz dosyası ve rapor kütüphanesi |
| Deneyim | Python masaüstü uygulaması | Taşınabilir Windows x64 ön sürümü, açık/koyu tema ve TR/EN arayüz (çeviri henüz tamamlanmadı) |

**Main** dalı ilk birleşimi içerir. Yeni özellikler aktif [pilot dalında](https://github.com/cisey/metrivue/tree/pilot-onceligi) bulunur; yayımlanmamış taslak değişiklikler dağıtılan pilot sürüme dahil değildir.

### Metrivue'yi deneyin

- **Windows pilotu:** [Sürümler](https://github.com/cisey/metrivue/releases) sayfasından en yeni pilotun Windows x64 ZIP dosyasını indirin, arşivin tamamını çıkarıp `Metrivue.exe` dosyasını açın. Destekleyici dosyaları yanında tutun. Bu bir ön sürümdür, nihai ürün sürümü değildir.
- **Kaynak kod:** Tkinter dahil Python 3.9+ gerekir. Windows'ta `metrivue.pyw` dosyasına çift tıklayın veya depo dizininde `python metrivue.py` çalıştırın.

Site sağlığı kontrolleri Google hesabı, ücretli API veya ek Python paketi gerektirmez. Google raporları isteğe bağlıdır: kendi Google Cloud projenizde Analytics Data, Analytics Admin, Search Console ve AdSense Management API'lerini etkinleştirin; masaüstü OAuth istemcisi oluşturun, JSON dosyasını başlatıcının yanına `client_secret.json` olarak kaydedin, kaynak koddan çalıştırıyorsanız `requirements.txt` dosyasını kurun ve **Google'a Bağlan** düğmesini seçin.

### Gizlilik ve güvenilirlik

Kimlik bilgileri, ayarlar ve raporlar yerelde kalır. Token, OAuth dosyası ve özel rapor verisi yüklemeyin. Uygulama eski kayıtları otomatik taşımaz. Eksik veri sıfır değildir; ilişkiler ve teknik gözlemler kesin nedensellik kanıtı değildir. Google API'leri ve hesap izinleri raporları sınırlayabilir. Gerçek kullanıcı kabulü ve sürüm doğrulaması sürmektedir. Metrivue bağımsızdır ve Google ile resmî bir bağlantısı yoktur.

[Doğrulanmış durum ve sınırlar](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/STATUS.md) · [Yol haritası](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/ROADMAP.md) · [Pilot kılavuzu](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/PILOT.md)

## Development / Geliştirme

```sh
python metrivue.py https://example.com --mode general --json
python -m unittest test_sitehealth -v
python -m unittest discover -s tests -v
```

## License and history / Lisans ve geçmiş

[MIT license / lisansı](LICENSE). Metrivue originated from the author's earlier Python SiteHealth and GMetrics Desk projects, now consolidated here. Their original MIT notices and historical source details are preserved in [SOURCES.md](docs/SOURCES.md).

Metrivue, geliştiricinin önceki Python tabanlı SiteHealth ve GMetrics Desk projelerinin burada birleştirilmesiyle doğdu. Özgün MIT bildirimleri ve tarihsel kaynak ayrıntıları [SOURCES.md](docs/SOURCES.md) dosyasında korunur.
