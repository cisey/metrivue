# Metrivue yol haritası


## UX sadeleştirme denetimi (2026-12-28)

Temel hedef: ilk açılış → düşüş → tam URL → kanıt → sonraki kontrol.
Beş ana sekme korunur; yeni ürün özelliği veya ağ isteği eklenmez.

- **Paket 1 (aday, F01–F05):** Başlangıç ekranı, yüklü aynı tam URL'ye
  sentetik kaynak bağlantısı, trafik kanıtı özeti, Google kurulum adımı,
  profil ön koşulları. F01 kapsamı sınırlı: karşılığı olmayan veya farklı
  dönemli kaynak satırları kullanılmaz; gerçek kaynakları örnekle doldurmaz.
  F05: profil kaydının yerel raporları yeniden yükleme gereksinimi korunur.
- **Paket 2 (aday, F06–F08):** Gelirden mevcut kazanç değişimine doğrudan
  erişim (aynı profil ve dönem; otomatik veri isteği yok); seçili tam URL'nin
  diğer kayıtları; sonraki getirme ve gösterilen dönem etiketlerinin
  ayrılması (örnek ve gerçek ayrı). Başlangıçtaki yinelenen/etkisiz
  kontroller kaldırıldı. Ayrıntılı raporların varsayılan kaynak gecikme
  açıklaması F12 ile birlikte kontrol edilecek.
- **Paket 3 (bekliyor, F09–F12):** DPI/klavye, çoklu URL araçlarını
  sadeleştirme, CSV adımlarını gruplama, kalan görünüm yerelleştirmesi.
  Bütçe/bekleme, iptal ve farklı tarama kapsamları korunur.
- Kabul ölçütleri: gerçek Windows %100/125/150 ve fiziksel kullanıcı
  denemesi ayrı. Canlı Google ve yayın ayrı onay gerektirir.

Kısıtlar: ücretsiz servis/API; yerel masaüstü; Google bağlantısı isteğe bağlı;
mevcut işlevler ve formatlar korunur; main kaynakları kullanılır, Rust dalları
kullanıcı kabulünden önce temel alınmaz. Teknik risk sinyalleri kesin neden veya
Google kararı gibi gösterilmez. Eksik, sıfır ve alınamayan veri ayrıştırılmalıdır.

## Aşama 1 — İlk birleşim (geliştirme adayı)

- Ortak pencere, iki bağımsız sekme, eski CLI ve 33 rapor tanımı.
- İsteğe bağlı Google bağlantısı; öncelikle site sağlığı.
- SC tam URL aktarımı; tahmini GA alan adı eşleştirmesi yok.
- Birleşik Markdown, bağımsız tarih ve kaynak bilgileriyle.
- Orijinal ve yeni çevrimdışı testler.

## Aşama 2 — Site kimliği, arayüz ve veri güvenliği

- Ortak site seçimi, açıkça onaylanan GA/GSC/AdSense eşleştirmeleri.
- Türkçe ve İngilizce dil seçimi, bütünleşik tema.
- URL normalizasyonunda farklı sorgular ve farklı hostlar birleştirilmez.
- SQLite tarama geçmişi ve önceki tarama karşılaştırması.
- Gizli dosya saklama, CSV ve Markdown güvenliği, Google kota/hata durumları.
- Gerçek platform kabulü ve bağımsız teknik inceleme.

## Aşama 3 — Teknik ve analitik araştırma

- Sayfa bazında AdSense `PAGE_URL` desteği: uyumluluk, kapsam, canonical ve kota
  sınırlamalarını gerçek API yanıtlarıyla doğrula.
- `accounts.policyIssues.list` resmi politika bildirimlerini sezgisel skordan
  ayrı göster; desteklenmeyen veya yetkisiz durumda bilinmiyor.
- Search Console URL Inspection (kota kontrollü), PSI/CrUX (veri yoksa bilinmiyor).
- Sitemap, kırık link, yönlendirme, önbellek, güvenlik başlıkları, TLS/RDAP.
- Yavaşlatılabilir, iptal edilebilir ve alan adına göre hız kontrollü tarama;
  yapay 10 URL tavanı yerine kullanıcı seçimi ve gerçek kaynak sınırları.

## Aşama 4 — Birleşik analiz merkezi

- URL bazında güvenilir birleştirme; kaynak, dönem ve kapsam açıkça gösterilir.
- Kritik sorunların trafiğe ve doğrulanmış gelire göre önceliklendirilmesi;
  varsayımsal gelir gerçek değer olarak kullanılmaz.
- İçerik gerilemesi, yüksek gösterim/düşük CTR, ölçüm uyuşmazlığı ve anomali
  sinyalleri; nedensellik iddiası yok.
- Genel Bakış, Sayfa Analizi, Teknik Denetim, Rapor Kütüphanesi, Takip/Ayarlar.
- Yerel zamanlanmış raporlama (bilgisayar çalışır durumdayken), bildirim ve
  paylaşılabilir HTML/Markdown. Kullanıcı seçimi olmadan dışarı veri gönderilmez.

## Aşama 5 — Dağıtım

- Bağımsız Carbon/Dot teknik denetimi; gerçek Windows ve Google hesap testi.
- İki dilde kullanım belgesi, paketleme ve sürümleme.
- Rust kararı ancak ayrı Rust kabul testlerinden sonra.

Resmi API referansları:

- https://developers.google.com/adsense/management/reference/rest/v2/Dimension
- https://developers.google.com/adsense/management/reference/rest/v2/accounts.policyIssues/list
- https://developers.google.com/webmaster-tools/limits
- https://developers.google.com/speed/docs/insights/v5/about

Benzer araçlardan ilham: Supermetrics (veri birleştirme), Screaming Frog (tarama),
Databox (performans takibi), sitespeed.io (performans geçmişi). Herhangi bir üçüncü
taraf proje kodu bu ilk sürüme eklenmemiştir.

## Pilot adayı · 2026-12-28

- **URL taşıma denetimi** yerel CSV planındaki tekrar, çakışma, zincir ve döngüleri, açık Çoklu URL taramalarının HTTP, canonical ve robots kanıtından ayrı gösterir. Bağımsız inceleme ve pilot dalına alma onayı bekleniyor.

## Pilot adayı · 2026-12-27

- **İçerik grubu kayıpları** için yerel pilot. Yüklenmiş Search Console sayfa çiftleri yol kurallarına göre bölünür. İlk kullanıcı kontrolü, brüt kayıp payını ve net değişimi seçili grubun URL’lerinden doğrulamaktır.

- Çoklu URL’de seçilen teknik kayıttan yerel teşhis ve Takip taslağına geçiş. Aynı profil ve tam URL’de iki UTC gözlemiyle dört kontrol yeniden değerlendirilir. Sonraki adım, bu akışın gerçek yayında kullanıcı onayıyla sınanmasıdır.

## Pilot dalı ilerleme özeti (2026-12-26)

Doğrulanan kaynak tabanı: `a582220d6d4d32d018dfdc40966f3c6bdb2db5c0` (PR #25 birleştirmesi). Aşağıdaki paketlerin kaynak pilotuna birleştirilmesi, fiziksel kullanıcı veya gerçek Google kabulü ya da güncel EXE yayını anlamına gelmez.

- **Paket 1 (birleştirildi):** Haftalık performans özeti (GA4/GSC/AdSense çift
  dönem doğrudan toplamları, en fazla 5 API çağrısı) ve yerel değişiklik günlüğü.
- **Paket 2 — PR #5 (birleştirildi, `433ce5b`):** Takip geçmişinde aynı URL'nin
  iki UTC teknik taramasını karşılaştırma, yerel güvenli Markdown çıktısı,
  `<template>` içi eski SEO denetiminin korunması ve eşdeğer boş değer
  normalizasyonu.
- **Paket 3 — PR #6 (birleştirildi, `2422dfe`):** Mevcut haftalık
  raporlarda isteğe bağlı yerel düşüş eşik uyarıları ve tekrarsız teknik olay
  geçmişi (`alert_rules`, `alert_events`); B1–B5 denetim düzeltmeleri dahil.
- **Paket 4 — PR #7 (birleştirildi, `3b9b2ae`):** Ücretsiz yerel toplu SEO
  denetimi (yinelenme adayları, iç bağlantı grafiği/derinlik/yetim adayı,
  danışma amaçlı title/meta px ve meta refresh, HTTP link/karışık alt kaynak
  ve HTTPS/canonical zinciri, sınırlandırılmış JSON-LD/OG kanıtı); ek ağ/API
  çağrısı, tekrar tarama ve ücretli bağımlılık yok.
- **Paket 5 — PR #8 `opencode-night-url-list` (PR #13 ile pilotta, `43061d7`):**
  Yerel TXT/CSV URL listesi içe aktarma (seçimli önizleme,
  kapsam/tekrar/geçersiz satır raporu, 1 MiB / 2.000 satır / 500 URL sınırı)
  ve çoklu URL teknik taramasında duraklat/devam ettir; tam/eksik/iptal
  ayrımı, TR/EN ve tema.
- **Paket 6 — PR #9 `opencode-night-kpi` (PR #13 ile pilotta, `18d6355`):** Profil
  bazlı KPI hedefleri ve haftalık pencerede tarih işaretleri; opt-in yerel
  SQLite, temsili/gerçek ayrımı, kesirli hedef serileştirme ve TR/EN.
- **Paket 7 — PR #10 `opencode-night-language` (PR #13 ile pilotta, `8521e90`):**
  Aynı statik HTML'den dil/hreflang ve viewport kanıtı; ek ağ isteği, gerçek
  mobil simülasyon veya dış URL doğrulaması yok, belirsizlik açık.
- **Paket 8 — PR #11 `opencode-day-report` (PR #13 ile pilotta, `ea53155`):**
  Haftalık performans raporunun güvenli yerel Markdown + CSV dışa aktarımı;
  formül/HTML/Markdown kaçışı, benzersiz dosya adı, temsili veri ayrımı.
- **Paket 9 — PR #12 `opencode-day-regression` (PR #13 ile pilotta, `1349e0c`):** Windows
  SQLite/Tk ve `TrackingPage` şablon/RCDATA regresyon düzeltmeleri.
- **Entegrasyon — PR #13 (pilot `a6d415b`):** Paket 5–9 entegrasyon
  dalında sırayla `--no-ff` birleştirildi; çakışmalar anlamlı çözüldü, tüm
  özellikler ve testler korundu. Windows'ta 17/17 SiteHealth ve 247 keşif
  testi (246 OK + 1 symlink atlaması), iki boyut/açık-koyu `check_pilot_layout`
  LAYOUT_OK.
  Bu ilk yerel kontrolün ardından PR #13 ve #16 kaynak pilotuna birleştirildi; güncel EXE yayını ayrı.
- **Sonraki adım:** Gerçek Windows masaüstü görsel kullanıcı kabulü, canlı
  Google hesabı/API doğrulaması ve gerçek site taraması; diğer rakip
  araştırması önerileri ayrı onay bekliyor.


## Roadmap summary (English)

The pilot candidate adds local diagnosis for four static checks and follow-up using existing Monitor history. A user-approved live-site walkthrough remains open.

The active pilot includes packages 1–9 (weekly summaries and local notes; technical scan comparison; local threshold alerts; bulk SEO; URL import/pause/resume; KPI goals/date markers; HTML language/viewport evidence; safe weekly CSV/Markdown; Windows regressions), the desktop theme and English preview (PRs #16/#18/#20/#21), local earnings attribution (#23), search clicks decomposition (#24), dated before/after comparison (#25), plus the local scope/quality/consistency panel (weekly and detailed loaded contexts) and the scrollable local AI-brief preview with default-safe revenue redaction, all-amount redaction and relative dates. The preview writes the exact bytes shown, performs no provider or AI API call, and is local-only; redaction is not an anonymity guarantee and remaining aggregates may still be sensitive. The scope panel uses only already-loaded provenance, keeps missing metadata unknown and true zero distinct from no rows, and never sums unlike sources. These are source features in the working branch, not proof of current public binaries or live-account acceptance. No extra automatic Google calls or paid service; source identities, missing values and sample/real separation remain strict. Technical and statistical observations do not establish causation. The next release gate is the [real acceptance checklist](PILOT.md), official Google panel reconciliation, fresh Windows package verification and explicit owner approval before main or publication. PSI/CrUX and other prospective ideas above are proposals, not shipped claims. Rust is out of current scope.

## 27 Aralık 2026 · Rakip araştırması: sekiz yeni geliştirme fikri

**Durum:** 1. madde #38 ile pilota alındı. 2. madde #39 ile pilota alındı. 3. madde #40 ile pilota alındı. 4. madde #41 ile pilota alındı. 5. madde #42 ile pilota alındı. 6. madde #43 ile pilota alındı. 7. madde #44 ile pilota alındı. 8. madde #45 ile çevrimdışı olarak pilota alındı. Sekiz özellik için özel Windows test paketi `24e3dee` üzerinden hazırlandı. Gerçek kullanıcı ve Google kabulü bekliyor. Bu liste 27 Aralık 2026 tarihli bağımsız Metrivue rakip ve ürün boşluğu araştırmasını temel alır. İlk güvenilir sürüm için öncelik mevcut üç pilot paketi (içerik grubu kaybı, URL taşıma denetimi ve yerel geçmişten anomali tespiti), gerçek Google/Windows kabulü, bağımsız son inceleme ve paketlemedir. Yeni fikirler ilk yayını gereksiz yere geciktirmeden ayrı küçük iş paketlerinde geliştirilecektir. Her paket test, bağımsız inceleme ve ayrı pilot birleştirme onayı gerektirir.

| Sıra | Fikir | Amaç ve kabul ölçütü | Kaynak / ağ |
| --- | --- | --- | --- |
| 1 | Sorgu karışımından arındırılmış CTR analizi (#38) | CTR değişiminin sorguların ağırlığından mı, sorgu içi CTR'dan mı geldiğini ayır. Simpson paradoksu örneğini doğrula; eksik/anonymize/kırpılmış sorguları sıfır sayma ve farkı gözlemsel tut. | Yüklenmiş GSC sorgu verisi; ek ağ isteği yok. |
| 2 | CSV sıfır varsayımı duyarlılığı (#39) | Yalnız eşleşen gözlemlerle temel sonucu ver; eksik satırların sıfır varsayılması halinde ortaya çıkacak farkı ayrı, açık varsayımsal senaryo olarak göster. Varsayılan ölçüm sonucu değişmesin. | Yerel CSV/karşılaştırma; ağ yok. |
| 3 | URL gizlilik denetimi (#40) | Parametre veya fragmentlerde olası kimlik, e-posta, token ve diğer hassas alanları aday olarak işaretle; değeri rapor/log/AI dosyasında açığa çıkarma. Yanlış pozitif ve redaksiyon regresyonları sınansın. | Yüklenmiş URL ve yerel rapor; ağ yok. |
| 4 | Kasıtlı noindex kontrolü (#41) | Kullanıcının beklenen indeksleme politikasını mevcut robots meta/X-Robots-Tag kanıtıyla karşılaştır; beklenen ve beklenmeyen noindex'i ayrı tut, Google'ın gerçek indeks kararı olduğunu söyleme. | Mevcut teknik tarama kanıtı; ek ağ yok. |
| 5 | Aynı sayfa fragment bağlantıları (#42) | Statik HTML'deki aynı belgeye yönelen #fragment hedeflerini ID/name ile karşılaştır; eksik, yinelenmiş ve belirsiz/dinamik hedefleri ayır. Diğer sayfaları tarama. | Mevcut HTML; ağ yok. |
| 6 | İç bağlantı kaldırma simülasyonu (#43, tek kenar) | Mevcut iç bağlantı grafiğinde seçili kenar/sayfa çıkarılsa erişilebilirlik, derinlik ve yetim adayı nasıl değişir göster; siteye yazma, gerçek değişim ya da SEO etkisi iddia etme. | Yerel tarama grafiği; ağ yok. |
| 7 | Google Search ve Discover ayrımı (#44) | GSC kaynak türlerini ve kapsamlarını ayrı karşılaştır; Discover yoksa veya desteklenmiyorsa bilinmiyor göster. Arama ve Discover toplamlarını nedensellik olarak yorumlama. | İsteğe bağlı, kullanıcı başlatır; resmi Search Console API ve ücretsiz kota, otomatik sorgu yok. |
| 8 | AdSense reklam istekleri ve eşleşme oranı (#45) | Kullanıcının aynı kapsam beyanıyla iki eşit dönem toplamını ve eşleşme oranını karşılaştır. Eksik değerleri sıfır sayma. | Elle giriş veya yerel CSV. API fiyatlandırması doğrulanmadı. Ağ isteği yok. |

İlk altı fikir ek sağlayıcı isteği olmadan, yalnız mevcut kanıtlarla çalışacak şekilde planlanmıştır. Son iki fikirde resmi API'nin gerçekten desteklediği ölçüm ve ücretsiz kota doğrulanmadan canlı hesap sorgusu başlatılmaz. Ortak kurallar: aynı kapsam ve dönem, sentetik/gerçek ayrımı, ham veri yerelde, hassas veri redaksiyonu, ücretli bağımlılık yok; Türkçe/İngilizce ve açık/koyu tema; [ortak tasarım kılavuzu](https://github.com/cisey/cisey/blob/main/DESIGN_SYSTEM.md) ve [tasarım denetim akışı](https://github.com/cisey/cisey/tree/main/skills/cisey-design-review). Kaynak kısıtları ve bilinmeyen durumlar açıkça yazılır; mevcut 33 Google raporu, CLI ve veri formatları korunur.

### English · research roadmap

The eight proposed items are: (1) query-mix-adjusted CTR decomposition, (2) CSV missing-as-zero sensitivity, (3) URL privacy checks, (4) intended noindex checks, (5) same-page fragment links, (6) internal-link removal simulation, (7) Google Search versus Discover, and (8) AdSense ad requests versus match rate. The first six are designed to use already-loaded evidence; item 7 uses confirmed Search Console queries and item 8 uses offline period totals only. The first release gate remains the existing pilot packages, real account/Windows acceptance, independent review, and packaging. Each new feature is a separate candidate, not a shipped claim; no paid services, automatic external requests, invented measurements, or disclosure of sensitive data.

## 28 Aralık 2026 · Ubersuggest SEO becerilerinden ilham (onaylı yol haritası)

**Kaynak:** [Ubersuggest SEO skills](https://github.com/ubersuggest/seo-skills) (Apache-2.0). Açık kaynak beceri tarifleri ile sağlayıcının canlı veri hizmeti farklıdır: dokuz beceriden sekizi Ubersuggest MCP'sine bağlıdır. Metrivue bu hizmete, ücretli API'ye veya yeni hesap erişimine bağımlı olmayacak; yalnız yöntemleri inceleyip mevcut yerel kanıt ve isteğe bağlı resmi Google verileriyle özgün çözüm geliştirecektir. MCP/skill kurulumu veya üçüncü taraf veri gönderimi bu aşamada yoktur.

Bu üç kalem Aşama 4 ve mevcut araştırma listesiyle ilişkili tamamlayıcı özelliklerdir; yinelenen uygulamalar yerine ortak veri ve önceliklendirme motoru kullanılır. Mevcut iki pilot paketi, gerçek kabul ve yayın kapıları değişmez.

| Sıra | Geliştirme | Kabul ölçütü |
| --- | --- | --- |
| 1 | **Sıradaki en önemli SEO işi** | Yüklenmiş teknik/GSC/GA4 kanıtından dikkate değer tek sonraki işi seç; gerekçe, etkilenen URL, kanıt, güven düzeyi ve doğrulama adımı açık olsun. Yetersiz veri varsa önceliği belirleyemediğini bildir; otomatik site değişikliği, nedensellik ve tahmini gelir iddiası yok. |
| 2 | **İçerik fırsatları** | Mevcut GSC sorgu/sayfa çiftleriyle yüksek gösterim-düşük CTR fırsatları, mevcut içerik kümelerindeki boşluk adayları ve eğilimler. Pozisyon/sorgu karışımı ve eksik/kırpılmış verileri ayır; yeni harici arama hacmi veya rakip verisi uydurma; gerçek dış rakip kıyasını bu ücretsiz yerel kapsama dahil etme. |
| 3 | **Öncelikli teknik denetim ve eylem planı** | Mevcut SiteHealth/bulk tarama bulgularını etki ve doğrulama güvenine göre topla; tekrarlı nedenleri grupla, her kaleme düzeltme, yeniden kontrol ve mevcut takip akışına geçiş öner. Kullanıcı işaretlemeden veya izin vermeden değişiklik yapma; düşük kanıtı kritik kesin sorun diye sunma. |

Bütün paketler bağımsız test, TR/EN ve ortak tasarım denetimi, yerel gizlilik, eksik veri/gerçek sıfır ayrımı ve ayrı pilot incelemesi gerektirir.

### English · complementary SEO workflows (#46 in pilot, action plan under review)

Inspired by Ubersuggest's public Apache-2.0 skill descriptions, plan (1) one evidence-backed next SEO action, (2) content opportunities using loaded GSC impressions, CTR and content-group evidence, and (3) prioritized technical findings with concrete remediation and re-check steps. Reuse the existing analysis engines; do not duplicate previous roadmap items or invent query volume, competitor or revenue measurements. No Ubersuggest MCP, paid service, automatic data transmission or site changes. The current pilot sequence and release gates remain unchanged.

## Tamamlayıcı SEO çalışmaları

1. ve 2. madde #46 ile pilot-onceligi dalında birleşti (`5297da0`). Genel Bakış’taki ilk SEO kontrolü, doğrudan erişim hatasına öncelik verir. İçerik fırsatı yalnız seçili sayfanın karşılaştırılabilir GSC kanıtı ve #38 sorgu ayrıştırması destekliyorsa gösterilir. Ek sorgu, rakip verisi veya içerik üretimi yok.

3. madde ayrı pilot adayıdır. Çoklu URL taramalarında tekrarlanan teknik bulguları yerel satırlarla gruplar. #46 ve bu plan `24e3dee` özel Windows test paketine dahil değildir. Gerçek cihaz ve Google kabulü bekliyor. Ana dal ve yayın ayrı onaya tabidir.

## 28 December 2026 - UX audit implementation

The owner approved the UX audit improvements in three separately reviewed packages. The five main tabs are preserved.

| Findings | Status and scope |
| --- | --- |
| F01-F05 | PR #49 merged into pilot `4e8a93cf`: first launch, sample path, visible evidence, OAuth preparation and site prerequisites. |
| F06-F08 | PR #50 merged into pilot `bba5c19e`: exact-URL related records, existing revenue comparison, dates and loaded provenance. |
| F09-F12 | Third candidate: compact audit/export controls, scan settings, CSV steps, keyboard/scaling/contrast, canonical English controls and UTC timestamp display. CSV errors reopen the form; per-field inline validation and physical DPI acceptance remain refinements. |

The next gate remains independent candidate review, explicit owner approval, real Google/Windows acceptance and a verified new executable. No automatic queries, paid service, site changes, causal claims or public/main release in these changes.


## AdSense product scope follow-up

The exact pilot's live acceptance found a provider dimension compatibility
warning for some ad clients. The owner approved an explicit AFC-only
comparison, tested separately using the exact site and two periods. The
all-product warning stays intact, no hidden substitution or persistence.
No new provider, paid dependency or automatic request. Candidate requires
independent review, offline regression and separate pilot merge approval.
