# Metrivue yol haritası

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
