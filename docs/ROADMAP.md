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

## Pilot dalı ilerleme özeti (2026-12-25)

- **Paket 1 (birleştirildi):** Haftalık performans özeti (GA4/GSC/AdSense çift
  dönem doğrudan toplamları, en fazla 5 API çağrısı) ve yerel değişiklik günlüğü.
- **Paket 2 — PR #5 (birleştirildi, `433ce5b`):** Takip geçmişinde aynı URL'nin
  iki UTC teknik taramasını karşılaştırma, yerel güvenli Markdown çıktısı,
  `<template>` içi eski SEO denetiminin korunması ve eşdeğer boş değer
  normalizasyonu.
- **Paket 3 — `paket-3-esik-uyarilari` (PR incelemesinde):** Mevcut haftalık
  raporlarda isteğe bağlı yerel düşüş eşik uyarıları ve tekrarsız teknik olay
  geçmişi (`alert_rules`, `alert_events`); yeni ağ/API çağrısı ve arka plan
  yoklaması yok.
- **Rakip araştırması önerileri (kapsam onayı bekliyor):** Ahrefs, Screaming
  Frog, Sitechecker ve Databox karşılaştırmasından çıkarılan eksik özellikler
  onay verilmeden kodlanmayacaktır. Gerçek Windows ve canlı Google paneli
  kabulü henüz tamamlanmadı.

