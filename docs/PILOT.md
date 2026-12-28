# Windows / gerçek site pilotu

Bu belge güncel pilotun kabul planıdır. Önceki kaynak/sentetik ve gerçek hesap denemeleri aşağıda tarihsel olarak kayıtlıdır; güncel kaynak için fiziksel kullanıcı kabul kutuları açık kalır.
Python kaynak sürümü veya Windows taşınabilir EXE kullanılabilir. Rust dalları ve main değiştirilmeyecek.

## Haftalık performans kabulü

- [ ] Genel Bakış → Haftalık performans → Temsili örnek ile TR/EN, açık/koyu tema ve küçük ekranı kontrol edin.
- [ ] Her iki döneme not ekleyin, düzenleyin, silmeyi iptal edin ve onaylayın. Profil değişiminde eski not ve sonuç görünmemeli.
- [ ] Canlı kabulde eşit özel dönemleri GA4 tüm trafik, GSC web/final mülk toplamı ve AdSense eşlenmiş site ile kendi saat dilimlerinde karşılaştırın. Uyarılı tutarı ve para birimi farkında yüzde gizlemeyi kontrol edin.

## Güncel üç analiz paketi — kabul (PR #23–25)

Kaynak pilot `a582220d6d4d32d018dfdc40966f3c6bdb2db5c0` içinde üç paket birleştirilmiştir. Önce temsili veri, sonra kendi hesabınızla yalnız açıkça seçilen kaynaklarda kontrol edin. Sentetik testleri gerçek hesap veya kullanıcı kabulü saymayın.

- [ ] Haftalık → Gelir farkı: eşit, olgun AdSense site dönemleriyle üç katkının toplamının gelir farkına eşit olduğunu (görünüm yuvarlama payıyla) resmî toplamlarla kontrol edin. Farklı para birimi, uyarı, eksik ve tanımsız oranlarda katkı görünmemeli; neden/düzelme iddiası yok.
- [ ] Haftalık → Arama farkı: aynı GSC web/final/byProperty kapsamını resmî panelle kontrol edin; gösterim ve CTR katkıları tıklama farkına eşit olmalı. Ortalama sıra yalnız gözlem. Trafik kaybındaki seçili Google sayfası ve Arama sorguları penceresindeki dönen seçili sorguyu kontrol edin; CSV ve eksik üst satırlar sıfır veya mülk toplamı değildir.
- [ ] Haftalık → Değişiklik günlüğü: tarihli not veya yerel UTC teknik olayı seçin; 7/14/28 gün, 0–3 gün bekleme, olay günü hariç. Tamamlanmamış dönem için istek yapılmamalı; kullanıcı tarihi/UTC olay günü ve doğrulanmış GA4 IANA saat dilimi ayrı görünmeli.
- [ ] Özel karşılaştırmada eşik/KPI ayarları kaydedilse bile normal uyarı/KPI geçmişi oluşmamalı. Normal dönem seçimine dönünce yalnız normal veriyle değerlendirme yapılmalı. Not/olay değişiminde eski sonuç temizlenmeli; TR/EN ve dar/geniş görünümde seçim korunmalı.
- [ ] Yerel haftalık CSV/Markdown içinde kaynak, dönem, para birimi, kalite, olay tarihi/bekleme ve neden kanıtı olmadığı uyarısını doğrulayın. Türkçe Excel'de sayı/tarih ayrımını, başka bölge ayarında kaynak ondalık ayırıcıyla içe aktarımı kontrol edin. Temsili veri gerçek geçmişe yazılmamalı.

## Bilgisayara geçildiğinde öncelik sırası

- [ ] Kullanıcının talebi üzerine güncel pilot EXE ZIP'i üret ve sürüm/commit
  eşleşmesini kontrol et; eski yayımlanmış ZIP yeni geliştirmeleri içermez.
- [ ] Windows'ta açılış, CMD olmadan normal EXE, açık/koyu tema, TR/EN,
  1366×768 görünüm ve temsili Genel Bakış; sayısal sütunlar hizalı ve
  sıralama sonrası renk yorumu doğru olmalı.
- [ ] `https://mckahveci.blogspot.com/?m=1`: önce Google olmadan tekil/çoklu
  denetim, ardından kendi Google hesabıyla eşleştirilmiş gerçek veriler.
  İzinli Search Console, GA4 ve AdSense varsa aynı tamamlanmış dönem
  üzerinden resmî ekrandaki değerlerle karşılaştır.
- [ ] `https://phrasalverb.org/`: erişim ve izinli kaynaklar mevcutsa ikinci
  profil, veri yok/sıfır ayrımı ve siteler arası verilerin karışmaması.
  Trafiği düşük siteyi gelir/performans kabulü için zorunlu tutma.
- [ ] Geçmiş, sorgu kırılımı, AdSense kimlik kontrolü, sitemap farkları ve
  birleşik raporu gerçek veri varsa doğrula. SSL doğrulama hatası yaşanan
  adresleri aynı Windows cihazının tarayıcı sonucuyla karşılaştır;
  doğrulamayı kapatma.
- [ ] Kullanıcı onayı gelmeden main ile birleştirme veya kararlı sürüm
  yayımlama. Kendi bilgisayarında oturum açmayı tercih et; başka cihazda
  kişisel token, OAuth dosyaları ve raporlar bırakma.

Bu liste yapılacak gerçek kabul işlerini toplar; hiçbir kutu otomatik test
veya temsili örnekle tamamlandı sayılmaz.

## 1. Google hesabı olmadan (ilk açılış)

1. Python yoksa [Releases — Windows x64 pilot](https://github.com/cisey/metrivue/releases)
   sayfasındaki yayımlanmış pilot ön sürümünün `Metrivue-Windows-x64.zip` dosyasını (GitHub girişi gerektirmez)
   indirin, tamamını özel bir klasöre çıkarın ve `Metrivue.exe` açın.
   `_internal` klasörü gereklidir; Python/pip kurulumu yoktur. Normal EXE
   CMD açmamalıdır. Ayrı `Metrivue-CLI.exe` komut satırı içindir.
   Gerektiğinde `diagnostics/metrivue.log` yerel teşhis kaydını kontrol edin.
   Bu dosya dağıtım ZIP'ine dahil edilmez.
   Kaynak sürüm için GitHub'da `pilot-onceligi` dalını seçin; Code → Download ZIP ile indirin.
   ZIP'i ayrı bir klasöre çıkarın (eski uygulamanın üzerine yazmayın).
2. Yalnız kaynak sürüm kullanıyorsanız Python 3.9+ ve Tkinter ile `baslat.bat` dosyasına çift tıklayın.
   Alternatif: `metrivue.pyw`. İlk açılış Google oturumu gerektirmemeli.
3. Açık/koyu tema ve TR/EN kontrol dilini değiştirin, yeniden açtığınızda
   tercihlerin hatırlandığını kontrol edin. EN çeviri önizlemesidir; 33 raporun adları ve metrik başlıkları çevrilir,
   bazı dinamik kanıt/rapor metinleri Türkçe kalır. Trafik → Trafik kaybı → CSV dosyaları ve Genel Bakış bölümlerinde
   temsili örneği açın.
   Temsili trafik farkı, politika kaydı ve gelir düşüşü görünmeli.
4. Genel Bakış → Rapor işlemleri → Markdown + HTML kaydet. Rapor kütüphanesinde iki dosya
   görünmeli; HTML tarayıcıda yerel olarak açılmalı, Markdown okunabilmeli.
5. Kendi Blogger sitenizin URL'sini Site Denetimi → Çoklu URL bölümüne girin; sitemap keşfi
   yapın ve önce yalnız birkaç URL seçin. Varsayılan istek bütçesini gerekirse
   azaltın. Tarama sonuçlarından bir HTTP durumu, canonical ve bağlantıyı
   elle kontrol edin. Gerçek siteye ait geçmiş yoksa önce/sonra iddiası yok.

## 2. Kendi Google hesabınızla (birincil pilot)

1. Kaynak sürümde Google API paketi gerekiyorsa `kur.bat` çalıştırın.
   EXE paketinde gerekmez; bağlantıda Masaüstü OAuth JSON dosyasını seçin.
   README'deki OAuth masaüstü istemci kurulumunu kullanın. Secret/token
   dosyaları yalnız kendi bilgisayarınızda kalmalı.
2. Üst çubuk → Google'a Bağlan. Kaynaklar yüklendikten sonra üstteki Site
   listesinden Google mülkünü seçin (veya Siteleri yönet ile profil açın), Google'ın döndürdüğü GA4 mülkü, Search Console URL/mülkü
   ve AdSense hesabı/alan adını açıkça eşleştirin. Olmayan kaynak boş kalır.
3. Trafik → Sayfa performansı ve Gelir sekmesinde güncel olmayan ama verisi tamamlanmış
   7 günlük bir dönem seçin. Bir sayfanın GSC tıklamasını ve önceki dönem
   AdSense gelirini aynı filtre ve tarih ile resmî panellerde karşılaştırın.
   Resmî politika kaydı yoksa bunun garanti olmadığını kontrol edin.
4. Trafik → Trafik kaybı → Google'dan getir ile iki eşit tamamlanmış
   dönemi karşılaştırın; resmî panelde aynı web araması ve sayfa bazındaki
   sayıları kontrol edin. İki gerçek CSV ile çevrimdışı yolu da deneyin. En büyük kayıp yaşayan URL'yi teknik denetleyin. Eksik
   satırların sıfır sayılmadığını ve teknik tarihin ayrı olduğunu kontrol edin.
5. Genel Bakış → Sonuçları birleştir → Rapor işlemleri → Markdown + HTML kaydet. Farklı tarihlerin ayrı
   etiketlendiğini, temsili kaydın karışmadığını, filtrelerin çalıştığını
   doğrulayın. İkinci site profiline geçin; önceki ekran verisinin
   temizlendiğini, yerel raporların silinmediğini kontrol edin.
6. Yerel oturumu sil ile token.json kaldırılmalı; Google kaynakları ve ekrandaki
   metrikler temizlenmeli. Kaydedilmiş raporlar ve geçmiş kalmalı. Tarayıcıdaki
   oturum ve Google izinleri ayrı yönetilir.

Trafiksiz site yalnız teknik kapsam, eksik veri ve sıfır ayrımı için uygundur;
gelir/performans kabulü mevcut gerçek ziyaretçili ve eşleştirilmiş sitede yapılır.

## 3. Yerel takip

**Temsili örnek → Geçmiş grafikleri → Teknik karşılaştırma** yoluyla ilk iki
taramadaki boş başlığı ve noindex değişimini kontrol edin. Son kayıtta HTML
alanları bilinmiyor görünmeli. TR/EN ve iki temada yerel Markdown çıktısını kontrol edin.

1. Takip ve Geçmiş'te kendi site profiliniz için bir URL'yi iki kez
   **Şimdi tara** ile denetleyin. Grafik ve son değişimler görünmeli.
   Değişiklik yoksa yeni sorun uydurulmamalı.
2. Planı etkinleştirip bir saat aralık verin, sonra planı durdurun.
   Uygulama açıkken gerçek plan süresi/durumunu kontrol edin. Kapalıyken
   çalışma beklemeyin. Test sonunda istemediğiniz planı kapatın.
3. Gerçek CSV ve AdSense Merkezi verileri yüklendiyse filtre adıyla
   metrik dönemlerini kaydedin. Tıklama ve gelir grafikleri ayrı görünmeli,
   dönem/para birimi ile rapor satırları uyuşmalı.

## 4. Sonuç kaydı

Sadece şu bilgileri paylaşmak yeterli: hangi adım geçti/kaldı, hata mesajı,
uygulama ekranı (kimlik, gelir ve kişisel URL sorgu bilgileri gizlenmiş).
Gerçek veriler ile `client_secret.json` / `token.json` depoya yüklenmemelidir.
Windows, gerçek Google ve gerçek geçmiş kabulünden önce main'e birleştirmeyin.

### Son denetim sonrası gerçek kabul

- Özel, bulutla senkronlanmayan bir klasörde çalıştır; token, rapor ve
  geçmiş dosyalarını paylaşma. AI'ya rapor vermeden önce içeriği incele.
- Windows'ta baslat.bat, site yönetimi, tema/dil ve temsili Genel Bakış.
  Arka arkaya iki Markdown raporunun ayrı dosyalar olduğunu doğrula.
- Google hesabı bağlanınca tek Blogger profili (mckahveci.blogspot.com):
  kapanmış, verili yedi günlük dönem seç (AdSense bitişi en az üç gün
  önce; GSC en az dört gün önce). Bir tam URL'nin GSC tıklaması, GA4
  görüntülemesi ve AdSense site toplamını aynı filtreli Google
  ekranlarıyla karşılaştır. Yetki yok veya eksik veri sıfır değildir.
- Gerçek CSV varsa trafik kaybı → aynı tam URL teknik kontrolü →
  Genel Bakış raporu. Önceden tarama yoksa eski teknik durum bilinmez.
- AD+GA gelir/oturum oranı doğrulanmış kapsam ve saat dilimi olmadan
  gösterilmez. İlk pilot kabul ölçütü değildir. Carbon'un dört geliştirmesi
  kaynak dalında tamamlandı. Sonraki pilot geliştirmeleri daha sonra birleştirildi; ana dala birleşim ve yayın gerçek kabul/onay bekler.

### İkinci bağımsız denetim sonrası tek kabul akışı

- 1366×768 ve mümkünse %125 ölçekli Windows ekranında açık/koyu görünümü,
  dar genişlikte grafik seçimini ve her ana eylemin görünürlüğünü kontrol edin.
- Aynı Blogger tam URL için kapanmış iki GSC dönemi, tekil teknik denetim
  ve Google dizin durumu → Genel Bakış → Markdown + HTML kaydet. Teknik
  bulguların ve zamanlarının yeniden toplu tarama olmadan taşındığını kontrol edin.
- Sayfa performansında son 3 günlük AdSense geliri bilinmiyor kalmalı.
  Olgun bir dönemdeki GSC tıklaması ve AdSense site toplamını Google
  panelleriyle karşılaştırın; reklam birimi alternatifini yalnız bir kez deneyin.

### Geliştirme sırasında Windows paketi ve sürüm değişimi

- Normal `pilot-onceligi` push'ları Windows EXE üretmez. Windows paketi kullanıcı
  bilgisayara geçtiğinde manuel iş akışı veya açık `[publish-pilot]` isteğiyle hazırlanır.
- Taşınabilir sürümler kendi klasörlerindeki verileri kullanır. Eski uygulamayı
  kapatın; yeni sürümü ayrı, temiz bir klasöre çıkarın. Tema veya dil
  değiştirmeden (`ui_settings.json` oluşmadan) ve başka ayar kaydetmeden
  **Siteleri yönet → Eski sürümden veri al** düğmesiyle eski uygulama klasörünü
  seçin. Onaydan sonra profiller (geçmiş kimlikleriyle), ayarlar, iki SQLite
  geçmiş dosyası ve `ciktilar/` içindeki CSV, Markdown, HTML, TXT raporları
  kopyalanır. Başarılı aktarımda yeni uygulama kapanır; yeniden açın.
  Yeni klasörde veri varsa aktarım durur; otomatik birleştirme yapılmaz.
  Google kimlik bilgileri, token, log, bilinmeyen JSON ve diğer dosyalar
  aktarılmaz. Başka biçimde veya başka konuma kaydedilen raporları gerektiğinde
  elle taşıyın. Eski klasörü özel bir yedek olarak saklayın ve paylaşmayın.
  Yeni sürümde OAuth istemci dosyanızı ayrı olarak seçip tekrar giriş yapın.
- Hürriyet/Wikipedia için önce aynı bilgisayarda tarih/saat, işletim sistemi
  sertifika deposu ve tarayıcı doğrulamasını karşılaştırın. TLS doğrulamasını
  kapatmayın. Gerçek kök neden henüz doğrulanmadı.

### Seçili URL için arama sorguları (geliştirme dalı)

- Trafik → Trafik kaybı içinde Google'dan iki dönemi karşılaştırın.
  Bir URL seçin ve detay başlığındaki **Arama sorguları** düğmesini kullanın.
  Açılan tablodaki tıklama, gösterim, CTR ve ortalama sıra değerleri önceki →
  sonraki (fark) biçiminde görünür. Pozitif sıra farkı daha gerideki konumu,
  CTR farkı yüzde puanı (pp) ifade eder. Her iki dönemde mevcut olmayan
  değerler — olarak gösterilir.
- Sadece yüklenen Google raporunun mülkü, tam URL'si ve tarih aralıkları
  kullanılır. Gerçek CSV'den sorgu verisi çıkarılmaz; düğme bu durumda kapalıdır.
  Temsili CSV örneğinde ayrı, açıkça işaretlenmiş sentetik sorgu tablosu açılır.
- En fazla iki Search Console isteği, dönem başına 5.000 üst sorgu satırı;
  anonim/eksik sorgular sıfır sayılmaz, toplamlar sayfa toplamına eşit olmayabilir.
  Yeni API izni gerekmez. Gerçek Google hesabıyla bu akış pilot sırasında
  doğrulanacak. API biçimi: https://developers.google.com/webmaster-tools/v1/searchanalytics/query

### Üç ek yerel analiz (geliştirme dalı)

- **AdSense kimlik kontrolü:** Site profilinde AdSense hesabı/alan adı
  eşlenmişken Site Denetimi → Tek sayfa denetimini yapıp Genel Bakış →
  Sonuçları birleştir. Ham HTML ve mevcut ads.txt taramasındaki kimlikler
  profil ile karşılaştırılır. AdSense modu ads.txt denetimi yapabilir;
  Blogger istisnası, başarısız istek, başka alana yönlendirme ve JS ile
  yüklenen etiketler kesin uyuşmazlık sayılmaz. Birden çok meşru yayıncı
  olabilir; öncelik uyarısı gelir kaybı veya resmî politika kararı değildir.
- **Sorgu çakışması adayları:** Aynı profilde Trafik → Ayrıntılı raporlar →
  Getir ile yüklenen SC · Sorgu + sayfa tablosunu Genel Bakış'ta birleştir.
  Dönem içinde iki farklı URL yolunun her biri en az 100 gösterim ve 4–20
  ortalama sıra almışsa fırsat/kontrol sinyali oluşur; sorgu parametresi veya
  mobil varyant tek başına aday değildir. Bunlar yerel sezgisel eşiklerdir;
  içerik birleştirme kararı değil. Kaynak rapora geri dönülebilir.
- **Sitemap / GSC farkı:** Site Denetimi → Çoklu URL → URL'leri keşfet ve
  Trafik → Ayrıntılı raporlar → Getir (SC · Sayfalar) — veya aynı profilin
  Trafik → Sayfa performansı ekranından yüklenen GSC verisi — adımlarının
  ardından Genel Bakış → Sonuçları birleştir. Yalnız XML içindeki gerçek URL
  kayıtları kullanılır; başlangıç URL'si otomatik sitemap üyesi sayılmaz.
  Eksik keşifte negatif bulgu yükseltilmez; dönmeyen Google satırı
  sıfır gösterim değildir. Keşif saati ve GSC dönemi ayrı gösterilir.
- Bu üç karşılaştırma ek Google/HTTP isteği veya yeni izin gerektirmez.
  Genel Bakış temsili örneği ve birleşik Markdown/HTML raporu üç örneği de
  içerir. Gerçek kullanıcı kabulü henüz yapılmadı.

### Dot gerçek Windows pilot bulguları ve PAGE_URL kontrolleri

- `pilot-onceligi` (`0caa329`) ile Windows üzerinde `mckahveci.blogspot.com`
  için 14–20 Aralık 2026 döneminde GA4 184 URL, GSC 812 URL döndürdü;
  site düzeyi AdSense raporları çalıştı. Resmî Google panelleriyle birebir
  sayısal mutabakat henüz doğrulanmadı.
- `PAGE_URL` + `ESTIMATED_EARNINGS` + `OWNED_SITE_DOMAIN_NAME` filtresi
  HTTP 400 `INVALID_ARGUMENT` verdi. Bu dönem son 30 gün içinde olduğundan
  tarih penceresi veya düşük gösterim (normalde HTTP 200 boş satır döner)
  tek başına kök neden olarak doğrulanamadı. Site filtresi kaldırılarak tüm
  hesap geliri tek siteye mal edilmez; gelir uydurulmaz veya sıfır gösterilmez.
- Canlı hesapla yapılacak güvenli, tek değişkenli en fazla 3 kontrol:
  1. `OWNED_SITE_DOMAIN_NAME==mckahveci.blogspot.com` yerine
     `DOMAIN_CODE==mckahveci.blogspot.com` filtresini dene.
  2. `OWNED_SITE_DOMAIN_NAME==mckahveci.blogspot.com` filtresine ek olarak
     `PRODUCT_CODE==AFC` filtresini ekle.
  3. Gelirsiz uyumluluk testi: `OWNED_SITE_DOMAIN_NAME==mckahveci.blogspot.com`
     filtresiyle `dimensions=["PAGE_URL"]`, `metrics=["IMPRESSIONS"]`,
     `LAST_7_DAYS` ve `limit=1` çalıştır.


## English — acceptance checklist (current source pilot)

Earlier test results above are historical context, not current acceptance. Current source base `a582220d` includes PRs #23–25. All real-user boxes remain open.

- [ ] Verify the Windows package commit/version. Public prerelease ZIPs may be older than this branch. Extract into a fresh private writable folder; keep _internal, launch normal GUI without CMD and check the separate CLI, light/dark, TR/EN, 1366×768 and small screen (including 125% scaling if possible). Check numeric column sorting, graph labels and sample exports. English is still a preview.
- [ ] Without Google: single/multi-URL audit on an allowed real site with bounded requests; verify HTTP/canonical/link by hand. Run offline samples; save two distinct Markdown/HTML exports, reopen from report library. Test note editing/deletion/cancel and profile isolation. Unknown historical data is not a fix. Never disable TLS verification.
- [ ] With your own account, manually confirm accessible profile/source mappings; compare GA4, GSC web/final property and mapped AdSense site totals and exact URLs with official panels for the same completed period, dates, scopes, filters and currencies. Use a site with actual traffic for earnings acceptance. Recent/unsupported/empty PAGE_URL is unknown, not zero. Compare two GSC equal periods and genuine page CSVs; selected query inspection uses the existing explicit request only. Missing top rows/anonymous queries are not totals.
- [ ] Earnings attribution: verify the three contributions sum to the observed earnings difference (display rounding allowed); warnings, negative/inconsistent measurements, different currency/scope and missing or undefined rates prevent attribution. Search attribution: impressions and CTR contributions equal click change for verified scope; position is observational. Check the selected returned page/query and do not equate CSV or missing rows with Google totals.
- [ ] Before/after: select a dated note or UTC technical event, 7/14/28 days and 0–3 after-only waiting; exclude event day; no fetch for incomplete windows. Verify source times/GA4 IANA zone, unknown vs zero, selection across TR/EN, stale-result clearing, no normal alert/KPI evaluation from special results; after clearing, ordinary evaluation uses only ordinary data. Date coincidence is not causation.
- [ ] Verify local weekly CSV and Markdown (event/context, scope, quality, currency and caveats); import UTF-8 BOM semicolon CSV using its original decimal locale when Excel differs. Confirm samples do not persist as real history. Test Monitor twice, plan start/stop/cancel while app runs, separate period graphs and source profiles; no invented changes or values.
- [ ] Before upgrading, close old app, retain its private backup, extract new version separately, use Manage sites → Import from previous version before creating settings/records. Import copies recognized profiles/settings/history/reports, not OAuth/token/log or unknown files; refuses a populated destination. Reopen and connect separately. Forget local login clears token and visible results, not past reports or Google-side consent.
- [ ] Record pass/fail and redact account IDs, personal URLs, query strings, credentials and earnings in evidence. Do not upload private reports or keys; inspect any AI sharing first. Do not merge main or publish a stable/current pilot without real acceptance and owner approval.


## AFC ayrı kapsam kabulü / AFC separate scope acceptance

- [ ] Normal haftalık raporun tüm ürün kapsamı ve Google API uyarısı değişmeden kalır.
- [ ] Gelir farkı analizi → AdSense for Content (AFC) yalnız kullanıcı seçimiyle iki rapor
  çağrısı yapar; site filtresi korunur, PRODUCT_CODE=AFC eklenir.
- [ ] Her iki dönem, site/ürün/hesap saati, metrik kimliği, para birimi ve tam satır
  kanıtı doğrulandığında karşılaştırma gösterilir. Uyarı veya belirsizlikte gösterilmez.
- [ ] Ayrı pencere TR/EN, açık/koyu tema; küçük ekranda erişilebilir kaydırma.
- [ ] AFC sonuçları normal rapor, AI dosyası, değişiklik karşılaştırması, KPI, uyarı
  veya Takip geçmişine katılmaz; yerel profil değişmez.
