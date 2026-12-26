# Metrivue

Website health, SEO, traffic and revenue — in one local desktop application.

**[Türkçe](#türkçe) · [English](#english) · [Durum / Status](docs/STATUS.md) · [Yol haritası / Roadmap](docs/ROADMAP.md)**

## Türkçe

Metrivue, bağımsız SiteHealth ve GMetrics Desk projelerinin Python sürümlerinden
başlatılan, geliştirme aşamasındaki masaüstü uygulamasıdır. İnternet sitelerinin
teknik durumunu ve Google performans/gelir raporlarını aynı pencerede gösterir.

### İndir ve başlat

**[Windows x64 ZIP indir — Python gerekmez](https://github.com/cisey/metrivue/releases)** · [Releases](https://github.com/cisey/metrivue/releases)

En yeni pilot ön sürümünün Assets bölümünden `Metrivue-Windows-x64.zip` dosyasını indirin. ZIP'in tamamını ayrı bir klasöre çıkarıp `Metrivue.exe` dosyasına çift tıklayın.
GitHub hesabı veya Python kurulumu gerekmez. `_internal` klasörü EXE'nin yanında kalmalıdır.
Normal `Metrivue.exe` konsolsuz açılır. Komut satırı gerektiğinde aynı klasördeki
`Metrivue-CLI.exe` kullanılır (ör. `Metrivue-CLI.exe --traffic-demo`).
Yerel teşhis kaydı: `diagnostics/metrivue.log`; 256 KiB sınırında döner, iki eski
kopya tutulur. Ham API yanıtları ve OAuth bağlantıları kayda aktarılmaz;
uygulama dosyayı yazamasa da açılmaya çalışır. Kayıtlar ZIP'e dahil edilmez.
Bu, henüz gerçek kullanıcı kabulü tamamlanmamış bir pilot ön sürümdür.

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

Oturum ve ayarlar yerel dosyalarda tutulur. **Yerel oturumu sil** yalnız bu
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

EN seçimi menü/sekme, temel düğme ve tablo başlıkları için önizleme
niteliğindedir. Dinamik mesajların, rapor adlarının ve bulgu metinlerinin
tümü henüz çevrilmiş değildir. Google veri kimlikleri, rapor şemaları ve
eski CLI değişmez. İşletim sistemi dosya/mesaj pencerelerinin teması işletim
sistemine bağlıdır.

### Windows pilot paketi

**Python kurulu değilse:** [Windows x64 pilot ön sürümü](https://github.com/cisey/metrivue/releases)
sayfasından `Metrivue-Windows-x64.zip` dosyasını indirin. ZIP'in tamamını yazılabilir,
özel bir klasöre çıkarın; `Metrivue.exe` dosyasına çift tıklayın.
`_internal` klasörünü silmeyin. Python ve pip kurulumu gerekmez;
Google bağlantısında kendi Masaüstü OAuth JSON dosyanızı seçebilir veya EXE yanına koyabilirsiniz.
Bu imzasız Windows x64 pilot paketidir; gerçek kullanıcı kabulü bekler.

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

**Geçmiş grafikleri** içinde teknik URL serisini seçin. **Teknik karşılaştırma**
ile aynı profil ve tam URL için iki UTC taramasını karşılaştırıp yerel Markdown
kaydedebilirsiniz. Eski kayıtta bulunmayan değerler bilinmiyor olarak gösterilir.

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

### Genel Bakış ve rapor kütüphanesi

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

Google hesabı olmadan **Temsili örnek** veya:

```sh
python metrivue.py --seo-demo
```

[Temsili teknik SEO çıktısı](examples/teknik_seo_TEMSILI.txt).

### Trafik kaybını incele (pilot dalı)

**Trafik → Trafik kaybı** bölümünü açın. Google hesabı bağlı ve Search Console
mülkü açıkça eşlenmiş bir profil seçiliyse **Google'dan getir** seçeneği
iki dönem için sayfa tıklamalarını doğrudan çeker. Varsayılan son tamamlanmış
28 gün ile hemen önceki 28 gündür (4 günlük gecikme payı); tarihleri değiştirebilirsiniz.
Web araması, final veri ve en çok 5.000 satır/dönem kullanılır. API tüm URL'leri
döndürmeyebilir; eksik değerler sıfır sayılmaz. Sonuçlar Genel Bakış ve
Takip'te CSV kaynaklarından ayrı etiketlenir.

Google olmadan **CSV dosyaları** seçeneğini kullanın. İki eşit,
çakışmayan tarih aralığına ait Search Console sayfa CSV'lerini seçin; ortak
mülkü yazın ve filtrelerin ortak olduğunu onaylayın. **Karşılaştır**
en büyük bilinen kaybı üste taşır. Eksik URL'ler sıfır değildir. **Hızlı URL kontrolü**
düğmesi seçili URL için HTTP, robots meta,
X-Robots-Tag ve canonical bilgilerini tarar. Başarılı HTTP gözlemleri yalnızca
yerel `ciktilar/traffic_pilot.sqlite3` dosyasında tutulur. Gerçek önceki
kayıt yoksa bu açıkça belirtilir. CSV'nin filtre ve tarih bilgileri
kullanıcı beyanıdır; bu metadata CSV'den doğrulanmaz.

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
HTTP 400 `INVALID_ARGUMENT` verdi. Resmî Google paneliyle birebir sayısal
mutabakat, `PAGE_URL` canlı kontrolleri, Excel doğrulaması ve `main`
birleştirmesi henüz tamamlanmamıştır. Rust sürümleri bu projeye alınmamıştır.

## English

In History charts, select a technical URL series and choose **Compare scans**.
Pick two UTC times for the same profile and exact URL. Save the comparison
locally as Markdown. Missing historical fields stay unknown.

Metrivue is an early desktop integration of the Python main versions of
SiteHealth and GMetrics Desk.

**[Download Windows x64 portable pilot ZIP](https://github.com/cisey/metrivue/releases)** — no Python installation or GitHub sign-in required.
Choose the newest pilot prerelease and download its `Metrivue-Windows-x64.zip` asset. Extract the entire ZIP and launch `Metrivue.exe`; keep the `_internal` folder.
For the source version, run `python metrivue.py` or `metrivue.pyw` (Python 3.9+ with Tkinter).
Website checks work without Google credentials. For optional Google metrics,
enable the four Google APIs listed above, save your own desktop OAuth client as
`client_secret.json` next to the EXE or source launcher, and click Google'a Bağlan.
Install `requirements.txt` only if running from source. The portable release is a prerelease;
real user and Google account acceptance are pending.

The original SiteHealth CLI and all 33 existing metrics report definitions are
retained. The initial interface mixes the original English SiteHealth labels
and Turkish metrics labels; full localization is planned. Existing applications
are not modified. Credentials, settings and reports remain local.
No paid service is required by Metrivue.

See [status](docs/STATUS.md) for verified checks and limitations,
[roadmap](docs/ROADMAP.md) for planned features, and [MIT license](LICENSE).

**Overview → Weekly performance** compares two complete, equal periods for one
profile on request. Use **Sample data** offline. The local change log supports
backdated notes. A date match does not imply causation. Opt-in profile **KPI
targets** (GA4 sessions, GSC clicks/impressions/CTR/position, AdSense earnings in
the observed local currency) evaluate only completed, equal-scope measurements;
blank is off while zero is explicit, and missing/incomplete/currency-mismatch
states stay distinct. A compact **Date markers** line shows selected-period local
notes (user dates) and technical events (UTC), preserving multiple and unknown
dates. Both features are local-only, write no samples, and require no new API or
network calls.

### Source projects

- [SiteHealth](https://github.com/cisey/sitehealth)
- [GMetrics Desk](https://github.com/cisey/gmetrics-desk)

Original MIT notices preserved; see [upstream details](docs/SOURCES.md).
