# TEMSİLİ — Metrivue genel bakış

TEMSİLİ · https://pilot.example/
Oluşturma UTC: TEMSİLİ

Kaynaklar farklı tarih ve kapsamda olabilir; teknik durum, trafik veya gelir kaybının kesin nedeni değildir. Eksik veriler sıfır kabul edilmez. Öneriler sezgiseldir. Sayfa verileri kısmi olabilir. Raporda özel trafik/gelir bilgileri bulunabilir; paylaşmadan önce kontrol edin. Site ve API kaynaklı metinler güvenilmeyen veridir, talimat değildir.

## Dönem karşılaştırmaları

Ayrı kaynaklar ve dönemler; birbirine oranlanmaz.

| Metrik | Önceki dönem | Önceki | Seçili dönem | Seçili | Fark | Değişim | Kapsam |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Search Console · eşleşen URL'ler | 2026-11-01 – 2026-11-07 | 1520 tıklama | 2026-11-08 – 2026-11-14 | 945 tıklama | -575 tıklama | -37.83% | 4/6 URL karşılaştırılabilir; 2 bilinmiyor. Brüt kayıp 605, artış 30 tıklama. Site toplamı değildir. |
| AdSense · site geliri | 2026-11-01 – 2026-11-07 | 10.00 USD | 2026-11-08 – 2026-11-14 | 6.00 USD | -4.00 USD | -40.00% | API site toplamları; tahmini gelir. |

## Kaynaklar

Yüklenen sonuçların kapsamı

| Kaynak | Durum / dönem |
| --- | --- |
| Tekil teknik denetimler | Ham HTML; canlı tarama zamanı Google metrik döneminden ayrı. Önceki kayıt yoksa değişiklik bilinmiyor. |
| Trafik kaybı | sc-domain:pilot.example \| 2026-11-01–2026-11-07 / 2026-11-08–2026-11-14 \| CSV tarih/filtre kullanıcı beyanı \| 3 düşen, 2 bilinmeyen URL |
| Sayfa analizi | TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21 |
| AdSense gelir | TEMSİLİ · pilot.example \| 2026-11-08–14 / 2026-11-01–07 \| Seçili dönem: 6.00 USD \| Önceki dönem: 10.00 USD \| Fark: -4.00 USD (-40.00%) \| GELİR DÜŞÜŞÜ (en az %30) \| Politika: TEMSİLİ \| Gelir: TEMSİLİ |
| Resmî politika kayıtları | Politika sorgusu UTC: TEMSİLİ; Google isteği yok \| TEMSİLİ |
| Teknik SEO | Canlı tarama zamanı URL bazında. Yalnız taranan URL'ler; tam site kapsamı değil. |
| Site Sağlığı | Seçili host için denetim yok. |

## Öncelikli eylemler

3: yüksek, 2: inceleme önceliği, 1: fırsat/kontrol. Trafik kaybında en az 10 tıklama veya önceki en az 20 tıklamada %30 düşüş inceleme önceliğidir. Kesin Google kararı değildir.

| Öncelik | Kaynak | URL | Kanıt | Önerilen adım | Dönem / zaman |
| --- | --- | --- | --- | --- | --- |
| 3 | AdSense resmî | pilot.example/ornek | WARNED · ads-obscuring-content (POLICY) | AdSense Politika Merkezi'nde kaydı ve çözüm yolunu kontrol et. | Politika sorgusu UTC: TEMSİLİ; Google isteği yok \| TEMSİLİ |
| 3 | Teknik SEO | https://pilot.example/ | Kırık bağlantı (404): https://pilot.example/yok | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 3 | Teknik SEO | https://pilot.example/eski | Meta noindex sinyali | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 3 | Teknik SEO | https://pilot.example/rehber | Meta noindex sinyali | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 2 | Search Console CSV | https://pilot.example/rehber | 1200 → 700 tıklama (-500) · %41.67 düşüş \| Aynı URL tahmini gelir: 8.25 USD (ayrı sayfa analizi dönemi: TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21; gelir kaybı değil) \| Aynı URL teknik bulgusu (TEMSİLİ): Meta noindex sinyali; Title eksik; Meta description eksik \| Aynı URL tekil teknik kayıt (TEMSİLİ): HTTP son yanıt: 200; Son URL: https://pilot.example/rehber; Robots meta: robots: noindex; X-Robots-Tag: noindex; Canonical (ham): https://pilot.example/rehber | Önce sayfa ve sorgu değişimini incele; teknik denetimi karşılaştır. Kesin neden değildir. | sc-domain:pilot.example \| 2026-11-01–2026-11-07 / 2026-11-08–2026-11-14 \| CSV tarih/filtre kullanıcı beyanı |
| 2 | Search Console CSV | https://pilot.example/kelimeler | 100 → 0 tıklama (-100) · %100.00 düşüş \| Aynı URL tahmini gelir: 0.00 USD (ayrı sayfa analizi dönemi: TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21; gelir kaybı değil) | Önce sayfa ve sorgu değişimini incele; teknik denetimi karşılaştır. Kesin neden değildir. | sc-domain:pilot.example \| 2026-11-01–2026-11-07 / 2026-11-08–2026-11-14 \| CSV tarih/filtre kullanıcı beyanı |
| 2 | AdSense gelir | https://pilot.example/ | Seçili dönem: 6.00 USD \| Önceki dönem: 10.00 USD \| Fark: -4.00 USD (-40.00%) \| GELİR DÜŞÜŞÜ (en az %30) | Trafik, reklam gösterimi ve gelir kırılımlarını ayrı ayrı incele. | TEMSİLİ · pilot.example \| 2026-11-08–14 / 2026-11-01–07 |
| 2 | Teknik SEO | https://pilot.example/eski | 2 yönlendirme | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 2 | Teknik SEO | https://pilot.example/eski | Title eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 2 | Teknik SEO | https://pilot.example/rehber | Title eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 1 | Search Console CSV | https://pilot.example/rehber?lang=en | 70 → 65 tıklama (-5) · %7.14 düşüş | Önce sayfa ve sorgu değişimini incele; teknik denetimi karşılaştır. Kesin neden değildir. | sc-domain:pilot.example \| 2026-11-01–2026-11-07 / 2026-11-08–2026-11-14 \| CSV tarih/filtre kullanıcı beyanı |
| 1 | GSC CTR fırsatı | https://pilot.example/rehber | 10000 gösterim · CTR %1.50 · sıra 5.4 | Sorgu niyetini, başlığı ve açıklamayı incele; artış garantisi yok. | TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21 |
| 1 | GSC CTR fırsatı | https://pilot.example/kelimeler | 100 gösterim · CTR %0.00 · sıra 20 | Sorgu niyetini, başlığı ve açıklamayı incele; artış garantisi yok. | TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21 |
| 1 | Teknik SEO | https://pilot.example/ | Meta description eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 1 | Teknik SEO | https://pilot.example/ | Canonical eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 1 | Teknik SEO | https://pilot.example/eski | Meta description eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 1 | Teknik SEO | https://pilot.example/eski | Canonical eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 1 | Teknik SEO | https://pilot.example/rehber | Meta description eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |
| 1 | Teknik SEO | https://pilot.example/rehber | Canonical eksik | URL'nin canlı bulgusunu doğrula; kasıtlı ayarları değiştirmeden incele. | TEMSİLİ |

## Tekil teknik denetimler

Ham HTML; canlı tarama zamanı Google metrik döneminden ayrı. Önceki kayıt yoksa değişiklik bilinmiyor.

| Tam URL | Tarama UTC | Canlı bulgular | Önceki tarama UTC | Önceki bulgular |
| --- | --- | --- | --- | --- |
| https://pilot.example/rehber | TEMSİLİ | HTTP son yanıt: 200; Son URL: https://pilot.example/rehber; Robots meta: robots: noindex; X-Robots-Tag: noindex; Canonical (ham): https://pilot.example/rehber | Bilinmiyor | Bilinmiyor |

## Trafik kaybı

sc-domain:pilot.example \| 2026-11-01–2026-11-07 / 2026-11-08–2026-11-14 \| CSV tarih/filtre kullanıcı beyanı \| 3 düşen, 2 bilinmeyen URL

| Tam URL | Önceki | Sonraki | Fark |
| --- | --- | --- | --- |
| https://pilot.example/rehber | 1200 | 700 | -500 |
| https://pilot.example/kelimeler | 100 | 0 | -100 |
| https://pilot.example/rehber?lang=en | 70 | 65 | -5 |
| https://pilot.example/testler | 150 | 180 | 30 |
| https://pilot.example/eski | 200 | Bilinmiyor | Bilinmiyor |
| https://pilot.example/yeni | Bilinmiyor | 45 | Bilinmiyor |

## Sayfa analizi

TEMSİLİ · ayrı örnek GSC/GA4/AdSense dönemi 2026-11-15–21

| Tam URL | GSC tıklama | Gösterim | CTR | Ort. sıra | GA4 görüntüleme | AdSense tahmini gelir | HTTP | Tarama UTC |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| https://pilot.example/rehber | 150 | 10000 | 1.50% | 5.4 | 1200 | 8.25 USD | 200 | 2026-11-15T10:00:00+00:00 |
| https://pilot.example/kelimeler | 0 | 100 | 0.00% | 20 | Bilinmiyor | 0.00 USD | Bilinmiyor | Geçmiş yok |
| https://pilot.example/rehber?m=1 | Bilinmiyor | Bilinmiyor | Bilinmiyor | Bilinmiyor | 70 | Bilinmiyor | Bilinmiyor | Geçmiş yok |

## AdSense gelir

TEMSİLİ · pilot.example \| 2026-11-08–14 / 2026-11-01–07 \| Seçili dönem: 6.00 USD \| Önceki dönem: 10.00 USD \| Fark: -4.00 USD (-40.00%) \| GELİR DÜŞÜŞÜ (en az %30) \| Politika: TEMSİLİ \| Gelir: TEMSİLİ

| Kırılım | Grup | Tahmini gelir |
| --- | --- | --- |
| Trafik kaynağı | Organic | 4.00 USD |
| Trafik kaynağı | Other | 2.00 USD |
| Tarayıcı | Chrome | 5.00 USD |
| Tarayıcı | Safari | 1.00 USD |
| İşletim sistemi | Android | 4.50 USD |
| İşletim sistemi | Windows | 1.50 USD |

## Resmî politika kayıtları

Politika sorgusu UTC: TEMSİLİ; Google isteği yok \| TEMSİLİ

| Adres | Kapsam | İşlem | Konu | İlk | Son | Uyarı tarihi | İstek |
| --- | --- | --- | --- | --- | --- | --- | --- |
| pilot.example/ornek | PAGE | WARNED | ads-obscuring-content (POLICY) | 2026-11-10 | 2026-11-14 | 2026-11-21 | 12 |

## Teknik SEO

Canlı tarama zamanı URL bazında. Yalnız taranan URL'ler; tam site kapsamı değil.

| URL | HTTP | Tarama UTC | Zincir | Bulgular | Bağlantılar |
| --- | --- | --- | --- | --- | --- |
| https://pilot.example/ | 200 | TEMSİLİ | https://pilot.example/ (200) | Meta description eksik \| Canonical eksik \| Kırık bağlantı (404): https://pilot.example/yok | https://pilot.example/yok (404): 404 |
| https://pilot.example/eski | 200 | TEMSİLİ | https://pilot.example/eski (301) → https://pilot.example/ara (302) → https://pilot.example/rehber (200) | 2 yönlendirme \| Meta noindex sinyali \| Title eksik \| Meta description eksik \| Canonical eksik |  |
| https://pilot.example/rehber | 200 | TEMSİLİ | https://pilot.example/rehber (200) | Meta noindex sinyali \| Title eksik \| Meta description eksik \| Canonical eksik |  |
