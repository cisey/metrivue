# Durum / Status

## 2027-01-01 — M-01 Google OAuth yerel token koruması (geliştirme adayı)

Windows `token.json` dosyası artık geçerli kullanıcıya bağlı DPAPI ile korunur; eski geçerli düz JSON ilk kullanıldığında atomik olarak aynı dosyada taşınır. Windows şifreleme veya kayıt hatasında mevcut dosya korunur, düz metne dönüş veya otomatik yeniden giriş yoktur. Windows dışı sistemlerde atomik `0600` düz JSON kullanılır; şifreleme iddiası yoktur. Kullanıcı tarafından açıkça seçilen yerel oturumu unutma ve yeniden giriş davranışı korunur. Salt okunur Google OAuth kapsamları, istemci JSON’u, raporlar/profiller/geçmiş değiştirilmemiştir. Sentetik testler dışında gerçek Google hesabı veya token kullanılmamıştır. Bu aday yayın değildir; gerçek hesap kabulü ayrıca gereklidir.

## 2026-12-31 - Windows sürükleme: native callback kaldırıldı

PR #58'in ilk Windows CI çalıştırması [52971903964](https://github.com/cisey/metrivue/actions/runs/52971903964), `SendMessageW` testinden `PyEval_RestoreThread` çökmesi verdi. Önceki yerel kullanıcı kabulü tek başına güvenli yayın için yeterli sayılmadı. Tüm native subclass/callback kaldırıldı. Tk kendi olay döngüsünde yalnız kendi pencere GUI thread'inin `GetGUIThreadInfo` (`GUI_INMOVESIZE`, `hwndMoveSize`) ve dış pencere boyutunu okur; başlık çubuğuyla aynı boyutta taşıma görüntü yakalamaz. `PrintWindow` yalnız kendi istemci alanını bellekte kullanmaya devam ediyor; yakalama başarısızsa yerleşim bekletilir, son ölçüye dönülür. Hiçbir global hook/screen capture/disk kaydı veya hesap değişikliği yoktur. Yerel yeni aday: üç özel GUI entegrasyon testi (modal durum deterministik fixture; native normal durum gerçek), 630 uygulama testi (629 başarılı, bir atlama), 17 SiteHealth başarılı. Beş boyut adımı 7,6–9,3 ms ölçüldü. CI ve bu yeni mekanizmanın fiziksel köşe sürükleme denemesi ayrıca doğrulanacak; aşağıdaki kabul, önceki prototipin davranışına aittir.

## 2026-12-31 - Akıcı Windows köşe sürükleme (kullanıcı kabulü)

Windows'ta pencerenin kenarından/köşesinden sürüklenmesi sırasında native Tk widget ağacının yeniden yerleşimi ve tekrar çizimi gecikme oluşturuyordu. Çözüm yalnız uygulamanın kendi pencere boyutlandırma döngüsünü izler (`WM_ENTERSIZEMOVE`, `WM_SIZING`, `WM_EXITSIZEMOVE`); başlık çubuğuyla taşıma, normal büyütme/geri yükleme, Linux ve macOS davranışları değişmez. Native geri çağrı Tcl/Tk veya görüntü çizimine girmez; sadece durum kaydeder. Tk olay döngüsü yalnız uygulamanın kendi istemci alanını geçici olarak bellekte çizer; disk, ağ, ekranın geri kalanı veya başka pencereler yoktur. Sürükleme sırasında mevcut görünüm korunur, bırakınca canlı yerleşim ve kaydırma geri gelir. Bellek sınırı ve görüntü alınamazsa normal yerleşim bekletme yolu vardır. Tema, raporlar, Google erişimi, kullanıcı verileri ve dışa aktarımlar değişmedi.

Gerçek 1920×1080 Windows PC, Tk 8.6.12, temsili veriler: önceki güncel sürümde 17 boyut değişimi Genel Bakış 5.942 ms, Takip 4.235 ms, Trafik 4.085 ms. İlk prototip 106/128/115 ms elde etti ancak dayanıklılık testinde native geri çağrı içinden çizim çöktüğü için o kod kullanılmadı. Son güvenli adayda üç yeni native test (taşıma, snapshot/son kaydırma, yakalama hatası) başarılı; beş boyut adımı 8–11 ms civarında, 630 uygulama testi (629 başarılı, 1 atlama) ve 17/17 SiteHealth başarılı. Kullanıcı, gerçek masaüstünde iki fiziksel köşe sürüklemesi sonrası 16:18 TSİ'de “MÜKEMMEL” ve “TAMAMDIR” diyerek akıcılığı kabul etti. Bu onay ayrı kaynak prototipine aittir; bu commit'ten üretilen EXE'nin çevrimdışı ve gerçek pencere denemesi ayrıca yapılacaktır. Gerçek hesap verileri bu testte kullanılmadı.


## 2026-12-30 — Pencere boyutlandırma performansı · yayımlanmış Windows pilotu

Taban: `bb4e755a51ed7d3379f3d1dc66916cf63ba431e5`. [Başarısız önceki CI](https://github.com/cisey/metrivue/actions/runs/52575272115) 840×650'de sağ kenar taşmasını raporladı. DPI ölçekli viewport'ta gerçekten gerektiğinde yatay kaydırma vardır; kabul testi, kaydırma yoksa eski sınırı aynen korur, kaydırma varsa her etkileşimli kontrolün tamamının erişilebilir olduğunu sınar.

Önemli performans nedeni: Tk'nin [image element uygulaması](https://github.com/tcltk/tk/blob/core-8-6-branch/generic/ttk/ttkImage.c) orta/kenar parçalarını tekrarlar. Önceki 24×24 resimde 10px kenar 4×4 merkez bırakıyordu. Yeni 96×40 kontrol ve 128×64 kart resimleri aynı köşe, kenar, renk ve 24×24 istek boyutunu korur. 900×450 örnek kartın teorik merkez tekrar sayısı 23.760'tan 90'a iner; bu hesap ölçülmüş UI hızı değildir. Aynı geometri için gereksiz yerleşim, sütun ölçümü ve grafik çizimi engellenir; ölçü değişirse normal güncelleme sürer.

Bulut çevrimdışı test: 627 test çalıştırıldı (562 başarılı, X ekranı olmayan ortamda 65 atlandı), SiteHealth 17/17; eski/yeni tüm tile pikselleri (köşe, şeffaflık, kenar, merkez) eşleşti. [CI 52718428809](https://github.com/cisey/metrivue/actions/runs/52718428809) gerçek Linux/Tk ekranında tüm görsel kabulü (eski 840×650 hatası dahil) geçti. Aynı sanal makinede 17 gerçek ölçü değişiminin olay döngüsü: Genel Bakış 2.217,17→304,37 ms; Takip 637,29→196,14 ms; Trafik 645,40→203,73 ms. Genel Bakış sütun yazımları 114→6; grafik tam çizimleri 16→8. 20 yinelenen bildirimde takip edilen gereksiz yazım ve çizimler tümüyle sıfırlandı. Her iki temada düğme, giriş, açılır kutu ve kart istek boyutları önceki sürümle aynı. Windows çevrimdışı testler, mevcut iki istemci boyutu ve 100/125/150% DPI testleri de aynı CI'da geçti; [CI 52718826534](https://github.com/cisey/metrivue/actions/runs/52718826534) aynı Windows makinesinde Tk 8.6.12 ile eski-yeni eşdeğer ölçüyü geçti: Genel Bakış 48.594,55→4.712,01 ms (10,3 kat), Takip 19.740,71→2.921,88 ms (6,8 kat), Trafik 15.161,38→3.075,63 ms (4,9 kat). Eski 20 yinelenen olayda görülen gereksiz işlemler sıfırlandı, istek boyutları iki temada aynı, 627/627 Windows testleri (atlama yok), SiteHealth 17/17 ve 100/125/150% DPI kabulü başarılı. Ölçüm CI makinesine aittir, fiziksel Windows sürükleme hızı henüz doğrulanmadı. Opt-in `[portable-preview]` PR başlığı, testler başarılı olursa tam draft commit'ten dağıtım *önizlemesi* artifact üretir; yeni release açılmaz. [PR #56](https://github.com/cisey/metrivue/pull/56) pilot-onceligi dalına 23b6f7dd ile birleştirildi; birleşim ağacı tam test edilmiş efb3c5a ile birebir aynı. [Son CI 52719691695](https://github.com/cisey/metrivue/actions/runs/52719691695) 627/627, SiteHealth 17/17, DPI ve iki makine-önce/sonra ölçümü, paketlenmiş GUI/CLI offline smoke geçti; ikinci Windows ölçümü Genel Bakış 25.944,38→2.323,39 ms, Takip 10.399,95→1.646,33 ms, Trafik 7.519,95→1.589,91 ms. [Yayın CI 52757407704](https://github.com/cisey/metrivue/actions/runs/52757407704) test edilmiş ZIP'in SHA256, CRC, commit ve özel dosya yokluğu doğrulamasını geçti. [Yeni Windows ön sürümü](https://github.com/cisey/metrivue/releases/tag/pilot-windows-efb3c5a) 30 Aralık 2026 16:14:58 TSİ yayımlandı (44.709.794 bayt, SHA256 `8a3089c64a1d5450e6e20a53c8d69b9a9b853ad10c0e62212b4147b44fcd48f6`). Yayındaki asset'in GitHub SHA256'sı test paketine eşit. Main ve kullanıcı yerel verileri değişmedi; fiziksel Windows kabulü bekliyor. Google veri/rapor davranışı değişmedi.

## 2026-12-29 — Dar pencere / DPI pilot adayı

760×450 istemci alanında 100/125/150% Tk ölçeklerinde bazı veri tabloları okunamaz hale geliyordu. Var olan ekranlar ölçeğe göre yeterli yer sağlanan ve küçük pencerede yatay/dikey kaydırma açan ortak viewport içinde korunuyor. Normal boyutta kaydırma gerekmiyorsa gizlenir; klavyeyle odaklanan kontroller görünür alana gelir. Google bağlantısı, rapor içeriği, veri ve dışa aktarma değişmedi. Ölçek testi Windows Tk üzerinde sentetik veriyle yapılır; işletim sistemi DPI ayarı değiştirilmez.

## 2026-12-28 — UX paketleri 1–3 ve ayrı AFC karşılaştırması · geliştirme pilotu

PR #49–52 pilot-onceligi dalına alındı; son birleşim `afb66aeab73f055ac0dd712bc9ccfcb947cfa6fc`. İlk kullanım/kanıt akışı, rapor dönemlerinin açıklığı, kompakt denetim araçları, TR/EN metinleri ve ayrı AdSense for Content (AFC) karşılaştırması iyileştirildi. AFC tüm reklam ürünlerinin geliri değildir; varsayılan raporun kapsamı ve uyarıları korunur. 623 test başarılı, bir ortam atlaması; SiteHealth 17/17. Ayrı Windows EXE hazırlanıp bir bağlı gerçek hesapta AFC için iki karşılaştırma dönemi ve kapsamı doğrulandı; özel yayıncı verisi depoya eklenmedi. Main ve kamuya açık dağıtım değişmedi; genel kullanıcı kabulü ve bağımsız son UX raporu bekleniyor.

## 2026-12-28 — Kullanım akışı UX denetimi, paket 2 · pilot adayı

Taban: \`4e8a93cfaf21b9de56a1b1764101ae7f809487d5\` (PR #49).
Başlangıç ekranı yinelenen site yönetimi ve boş durum metninden arındırıldı.
Özeti güncelle yalnız kayıtlı profil veya rapor görünümünde bulunur. Gelir
ekranından mevcut haftalık gelir farkı analizine aynı dönemler ve aynı site
eşleştirmesiyle geçilir; Google isteğini kullanıcı ayrıca başlatır. Örnek
gelir tutarları aynı 10 → 6 USD'dir; destekleyici metrikler açıkça
temsili kalır. Tam URL'nin diğer kayıtları tek tıklamada birebir
URL filtresiyle gösterilir; sorgu değişkeni ve kaynak kapsamı korunur.
Sayfa ve gelir ekranlarında düzenlenebilir tarih, sonraki getirme dönemidir;
yüklenmiş raporun gösterilen dönemi ayrı ve açık etiketlenir. Gelir
kırılımları yalnız seçili döneme aittir. Yeni API/otomatik istek, şema veya
gerçek hesap kabulü yoktur.

## 2026-12-28 — Kullanım akışı UX denetimi, paket 1 · pilot adayı

Taban: \`81d9d50de0b4d742927e301e6282ad91385916d9\`. İlk açılışta boş tablo
yerine tek birincil **Örnekle dene** ve üç net iş hedefi vardır. Mevcut
manuel/gerçek veriler örnek verilerle ezilmez; boş, bağlantısız manuel
oturumda mevcut sentetik kaynaklar hazırlanır. Örnekte yalnız aynı
tam URL'li yüklü sentetik Trafik/Çoklu URL satırlarına gidilir; diğer
kaynak düğmeleri pasiftir. Kanıtın başında gözlenen noindex sinyali,
önerilen ilk kontrol ve nedensellik uyarısı bulunur. Ham kanıt korunur.
OAuth dosya seçicisinden önce bir defalık kurulum ve iptal seçeneği vardır;
profil olmadan Takip'te tarama/plan ve haftalık Google getirme pasiftir.
Beş ana sekme, Google API ve CLI/çıktı şemaları değişmez.
Gerçek hesap erişimi, yeni EXE, fiziksel kullanıcı kabulü ve yayın bu paketin dışındadır.

## 2026-12-28 — İngilizce canlı rapor uyarıları ve iletişim kutuları · pilot adayı

Gerçek Windows pilotu `d5ba78d` üzerinde GA4/GSC sayfa raporu ve AdSense site gelir toplamı/kırılımı başarıyla getirildi. Google kapsam uyarısı nedeniyle güvenilir gelir farkı gösterilmedi. Bu denemede İngilizce modunda Türkçe kalan uygulama kaynaklı rapor durumları ve site profili onayı görüldü.

Bu düzeltme sayfa/gelir raporları ve kapsam/kalite panelindeki uygulama üretimi uyarıları çevrilmiş görünümle sunar. Ham sağlayıcı mesajı, kullanıcı adı, tam URL, Türkçe kanonik durum, veri kalitesi, hesaplama ve çıktı formatları korunur; native düğme metinleri işletim sistemi diline bağlıdır. Ana pencere/site profili iletişim kutuları iki dilde kontrol edilir. Gerçek hesap yeni adayda ve Windows paketinde ayrıca denenecektir.

## 2026-12-28 — Teknik eylem planı · pilot adayı

Çoklu URL'nin yedi günlük doğrudan gözlemleri aynı kökende, etkin oturum ve profil içinde değerlendirilir. SiteHealth yalnız aynı tam adresin durumunu karşılaştırır. Çelişki, yönlendirme, eksik kanıt veya eski kayıt dışarıda kalır. Statik noindex için yayın amacı kullanıcıya bırakılır. Eş düzeyde daha çok farklı URL önce gelir. Gruplar örtüşebilir ve ortak neden kanıtlamaz. Teşhise geçiş, Takip'e ekleme ve yeniden tarama ayrı kullanıcı adımlarıdır.

Bu aday ve #46, `24e3dee` özel EXE'sinde yoktur. Gerçek Windows kullanıcı denemesi, Google kabulü, ana dal ve yayın ayrı kalır.

## 2026-12-28 — İlk SEO kontrolü · #46 pilotta (`5297da0`)

Tamamlayıcı 1 ve 2 birlikte. Genel Bakış yalnız oturumdaki uygun kanıtla tek manuel kontrol seçer. Sorgu ağırlığındaki değişim tek başına içerik önerisi üretmez. Yeni istek, çıktı veya kayıt yok.

## 2026-12-28 — Reklam istekleri · #45 pilotta

Sekiz özellikli özel Windows test paketi `24e3dee` üzerinden hazırlandı. Gerçek cihaz ve Google kabulü bekliyor.

Gelir ekranında kullanıcı beyanlı iki dönem toplamı elle veya iki satırlık CSV ile karşılaştırılır. Eşleşen istekler / toplam istekler ve yüzde puan farkı yalnız geçerli paydalarda gösterilir. AdSense API fiyatlandırması doğrulanmadı. Bu araç yeni istek ya da kayıt üretmez. Gerçek hesap kabulü yapılmadı.

## 2026-12-28 — Search / Discover · pilot adayı

Ayrıntılı raporlarda mülk ve iki dönem onayıyla en fazla dört GSC toplam sorgusu. Web ve Discover ayrı kalır. 33 rapor, varsayılan Getir, CLI ve dışa aktarmalar korunur. Testler sentetiktir. Gerçek hesapla yanıt biçimi, mülk erişimi ve veri kapsamı doğrulanmadı.

## 2026-12-28 — İç bağlantı kaldırma simülasyonu · pilot adayı

Toplu SEO penceresinde seçilen tek yönlü bağlantı için geçici, numaralı grafik önizlemesi. Erişim kaybı, derinlik artışı ve sıfır gelen ayrı gösterilir. Kısmi gözlem siteyi temsil etmez. Yeni istek, kalıcı kayıt veya dışa aktarım yok.

## 2026-12-28 — Sayfa içi hedefler · pilot adayı

Çoklu URL’de tam text/html gözleminin son belgesi için sınırlı yerel özet. En fazla 2.000 bağlantı, 4.000 hedef ve değer başına 4.096 karakter. Sınır aşımı veya eksik kanıt bilinmiyor kalır. Takip geçmişi, CLI ve dışa aktarma değişmez.

## 2026-12-28 — Noindex beklentisi · pilot adayı

Çoklu URL’de tek gözlem için geçici beklenti ve kapsamı ayrılmış meta / HTTP kanıtı. Yönlendirme hedefi kaynağa aktarılmaz. Genel teknik sinyaller, geçmiş, dışa aktarma ve CLI değişmez. Google dizin kararı bilinmiyor.

## 2026-12-28 — URL gizliliği · pilot adayı

Trafik kaybında yerel aday sayımı. En fazla 8.192 karakter ve iki yüzde çözme adımı. Bozuk veya uzun girdiler eksik sayılabilir. Ham veri yeni görünüme, kayda veya AI çıktısına taşınmaz.

## 2026-12-28 — CSV duyarlılığı · pilot adayı

Trafik kaybında ayrı varsayımsal görünüm yalnız dönmeyen satıra sıfır uygular. Örnekte ölçülen −575, varsayımsal −730 tıklama. Ana tablo, kayıtlar ve çıktılar değişmez.

## 2026-12-28 — Ortak sorgularda CTR ayrıştırması · pilot adayı

Arama sorguları penceresi aynı sayfanın yüklenmiş GSC web/final verisinde ağırlık ve sorgu içi etkileri yüzde puanla ayırır. Ayrı Simpson örneğinde −7,2 + 1,0 = −6,2 puan. Payda yalnız ortak sorguların gösterimleridir. Görünüm yeni istek, kayıt, AI veya rapor çıktısı üretmez. Gerçek hesap ve kullanıcı kabulü açık.

## 2026-12-28 — Yerel geçmişten sapma sinyalleri · pilot adayı

Taban `8c86382e1b91eda5c4c944d0b0257076965f17b8`. Takip’te seçili serinin son kayıtlı dönemi önceki dört karşılaştırılabilir dönemle değerlendirilir. Haftalık toplamların yerel kaydı kullanıcı seçimine bağlıdır. Şema, alarm kuralları ve rapor çıktıları değişmedi. On yedi odak testi çevrimdışı Windows’ta geçti. Temsili 700 tıklama, 1.165 medyana göre %39,9 düşüş gösterdi. Canlı Google ve kullanıcı kabulü kapsam dışı.

## 2026-12-28 — URL taşıma denetimi · pilot adayı

Taban `fb31bd8085e23b13835447df6761c17348e11dfb`. Çoklu URL’de yerel CSV planı ayrı incelenir. Tekrar, çakışma, ortak hedef, zincir ve döngüler satır numaralarıyla gösterilir. Eski adresin istek zinciri ile hedefin bağımsız kaydı kendi UTC zamanlarında değerlendirilir. Eksik ya da bozuk kayıt doğrulama sayılmaz. Sorgu değerleri gizlenir. Harita kaydedilmez, yeni istek veya AI çıktısı oluşturulmaz.

Windows’ta 15 yeni çevrimdışı test dahil 358 keşif testinde 357 başarı ve tabanla aynı sembolik bağlantı atlaması, ayrıca SiteHealth 17/17. Gerçek `metrivue.pyw` girişinde temsili CSV ve yerel yanıtlarla TR/EN, açık/koyu, 840×650, 1334×678 ve klavye geçişleri sınandı. Bu denetimler canlı siteyi, gerçek Google hesabını, EXE yayınını veya fiziksel kullanıcı kabulünü kapsamaz.

## 2026-12-27 — İçerik grubu kayıpları · pilot adayı

Taban `96ff6bc3b17e454a8ad05b1542a1626584fa56ce`. Trafik kaybında yüklü Search Console sayfa tıklamaları aynı mülk ve eşit dönemlerde yol kurallarına göre bölünür. Her tam URL tek gruba girer. Brüt kayıp, artış ve net değişim yalnız iki ölçümlü URL’lerde toplanır. Boş hücre, eksik satır ve sıfır ayrıdır. API sınırında veya doğrulanamayan API kapsamında katkı gösterilmez. Kurallar geçicidir. Ek istek, yeni izin, rapor veya AI dosyası değişikliği yoktur.

Çevrimdışı Windows doğrulaması, 11 yeni test dahil 343 keşif testinde 342 başarı ve tabanla aynı 1 sembolik bağlantı atlaması, ayrıca SiteHealth 17/17. Gerçek `metrivue.pyw` girişinde sentetik örnek, CSV ve sahte API yanıtlarıyla 840×650 ve 1334×678, TR/EN, açık/koyu ve artırılmış Tk yazı ölçeği sınandı. Altı demo, yardım ve sürüm çıktısı tabanla aynı. Canlı Google hesabı, gerçek yayıncı verisi, EXE ve kullanıcı kabulü kapsam dışı.

## 2026-12-27 — Akıllı teşhis ve düzeltme takibi · pilot adayı

Taban `47f7cceb89bfd59bdfd80b7839e008304d213010`. Çoklu URL ve Takip aynı yerel kuralları kullanır. Doğrudan HTTP hatası, noindex/none, boş başlık ve canonical sayısı için gözlem, olasılık, ilk kontrol ve yeniden doğrulama ayrılır. Takip listesine ekleme yalnız taslağı değiştirir. Aynı profil ve tam URL’deki UTC kayıtlarıyla karşılaştırma ve yerel Markdown mevcut geçmişi kullanır. Eksik kanıt düzelme sayılmaz. Google raporları ve AI analiz dosyası değişmedi.

Windows’ta sentetik, çevrimdışı denetimlerde keşif paketi 330 başarılı ve 1 sembolik bağlantı atlaması (331 test), SiteHealth 17/17 ve yeni teşhis testleri 10/10. Gerçek `metrivue.pyw` girişinde 840×650 ve 1334×678 boyutları, TR/EN ve açık/koyu tema sınandı. Altı CLI demosu, yardım ve sürüm çıktısı tabanla aynı. Canlı site, Google hesabı, EXE yayını ve fiziksel kullanıcı kabulü bu doğrulamaya dahil değildir.

## 2026-12-27 — Bağımsız güvenlik / doğruluk kontrolü (pilot adayı)

OpenCode / Evren DeepSeek V4.1 Flash yerel kapsam-önizleme paketi: `787d2d173eb6ed49f69f9602bb594f66f028912d`. Ayrı denetim dalında yeniden çalıştırılan tam set: 316 başarılı, 1 Windows symlink atlaması; SiteHealth 17/17. Ardından doğrulanan ve giderilen sorunlar:

- GA4/GSC isteğe bağlı dönem kanıtı yanıt başlangıç/bitiş tarihleri değildir; ayrı satırda tutulur. Yalnız gerçek, doğrulanmış AdSense yanıt dönemi dönüş tarihi olarak gösterilir. Temsili veri yanıt sayılmaz.
- Eksik/bozuk ölçüm, geçersiz para birimi, eşleşmeyen kapsam veya tarihler ve iki dönemde karşılaştırılabilir sorgu satırı yokluğu güvenilir karşılaştırma olarak sunulmaz. Ölçülmüş sıfır korunur.
- Önizleme seçili rapor/olay bağlamını sabitler; gizleme yeniden oluşturulamazsa önceki metin temizlenir, Kaydet / Ctrl-S kapanır. Gelir gizleme gelir eşiği uyarısının tarih/tür/sayısını da çıkarır. Kaydedilen dosya önizleme baytlarıyla birebir eşleşir.
- Sayfa analizi kapsamı yükleme anındaki profil eşlemesine bağlandı; dar pencere gizleme kontrolleri iki satırda, TR/EN statik etiketleri korunur.
- Nihai çevrimdışı Windows doğrulaması: `python -m unittest discover -s tests -v` **320 başarılı + 1 atlama / 321** (symlink yetkisi yok); `python -m unittest test_sitehealth -v` **17/17**; `tests.test_scope_preview` + `tests.test_ai_brief` **22/22**. Gerçek Tk uygulama giriş noktası yerleşim testi 840×650 ve 1334×678, açık/koyu tema, altı ana bölüm başarılı. Testler gerçek Google hesabı, gerçek veri, Windows paket yayını veya canlı kullanıcı kabulü değildir.

## 2026-12-27 — Yerel kapsam/kalite paneli + AI brief gizleme önizlemesi (yerel dal)

Dal: `opencode-scope-share-preview-20261227` (taban `d94b97c36a2976ff6c12097303a1926b0bd8b129`).
Yalnız yerel kaynak/test/doküman; push, PR, merge, deploy, Rust, yeni bağımlılık, ücretli servis veya
yeni Google/API çağrısı yoktur. Sağlayıcı katmanı ve 13 metrik/rapor/CLI tanımı değiştirilmedi.

- **Kapsam / kalite / tutarlılık paneli (`analytics_tool/report_scope.py`):** Haftalık pencerede
  **Kapsam / kalite** alt sekmesi; Sayfa analizi, AdSense merkezi ve sorgu ayrıntısında yerel
  `Kapsam / kalite` düğmesi/paneli. GA4 (mülk · tüm trafik · mülk saat dilimi), GSC
  (mülk · web · final · byProperty · Pasifik Time) ve AdSense (site · hesap takvimi ·
  ACCOUNT_TIME_ZONE adı dönmez · yanıttan para birimi) için istenen tarihler ile sağlayıcıdan
  gelen/doğrulanan tarih kanıtı ayrıdır; yerel profil eşlemesi yalnız yereldir. Eksik
  provenance/metadata `Bilinmiyor` kalır; `0` ölçülmüş sıfır, `—`/satır yok sıfır değildir.
  Kapsam/dönem/saat dilimi/para birimi/kısmi uyuşmazlığında karşılaştırma nedeniyle birlikte
  kullanılamaz gösterilir; farklı kaynak toplamları eklenmez/eşitlenmez. Eski doğrulanmamış
  kayıtlar doğrulanmamış kalır; haftalık toplamlarda satır sınırı kanıtı saklanmadığı belirtilir,
  ayrıntılı raporlarda 5.000 istek sınırı ve durum/uyarı kanıtı gösterilir. Yeni ağ çağrısı yok.
- **AI brief yerel önizleme (`analytics_tool/ai_brief_ui.py`, `ai_brief.py`):** Haftalık
  `Yapay zekâ analiz dosyası` artık `askyesno` yerine kaydırılabilir salt okunur önizleme açar.
  Önizleme metni **Kaydet** ile yazılan baytların aynısıdır; kaydetme yeniden hesaplama yapmaz.
  **İptal**/kapatma/Escape dosya, pano veya ağ yazmaz. Varsayılan güvenli **geliri gizle** modu
  gelir/RPM, AdSense faktör/katkı/fark/yüzde ve para birimi KPI hedef/güncel/durumunu
  `[redacted]` yapar; **tüm sayısal tutarları gizle** modu mutlak metrik/faktör/KPI/seçili sayfa
  ve zaman çizelgesi sayılarını da kaldırır, gelir dışı yalnız güvenli eğilim etiketi bırakır.
  **Göreli tarihler** dönem/olay/zaman çizelgesi/dışa aktarma tarihlerini tek `D+0` çapasına
  çevirir; mutlak tarih kalmaz. `[redacted]` bilinmiyor/sıfırdan ayrıdır; `metrivue-ai-brief/v1`
  ve varsayılan `build()` uyumluluğu korunur. Yerel dosya yine de hassas toplamlar içerebilir;
  tam anonimlik garantisi yoktur. TR/EN, açık/koyu tema, 840×650 ve 1334×678 ölçüleri, klavye
  odağı ve yerel `build()` parametreleri (`redact="none"|"money"|"amounts"`, `relative_dates`)
  korunur.
- **Dokümanlar:** Yeni sınırlar `docs/SCOPE_QUALITY.md` ve `docs/AI_BRIEF.md` içinde; paket
  izin listesine iki yeni modül ve doküman eklendi. `baslat.bat`/`kur.bat` CRLF yalnız-Git
  farklarına dokunulmadı/stage edilmedi.
- **Doğrulama (Windows, sentetik/çevrimdışı):** `python -m unittest discover -s tests -v`:
  **316 başarılı + 1 atlama (317 test, OK)**; `python -m unittest test_sitehealth -v`: **17/17 OK**;
  hedefli `tests.test_scope_preview` + `tests.test_ai_brief`: **18/18 OK**. Yeni panel/önizleme
  regresyonları yanlış kapsam/para birimi/dönem/eksik provenance, sıfır-unknown ayrımı, tüm
  gizleme modları iki dilde, göreli tarihler, anonimlik sızıntı kontrolleri, önizleme=saklanan
  bayt, iptal/Escape yazmama ve gerçek Tk giriş noktası ölçü/tema/dil kontrollerini kapsar.
  `git diff --check` temiz. Gerçek Google hesabı, canlı veri, resmi panel mutabakatı ve fiziksel
  Windows görsel kullanıcı kabulü yapılmadı; bu bir yayın/pilot kabulü değildir.

## Windows rapor sözleşmeleri — 307687d tabanlı denetim dalı

- AdSense toplamında eşleşmeyen tarih, çelişkili toplam ve sıfır eşleşme
  güvenilir gelir veya düşüş olarak kaydedilmez. Tarihi eksik eski haftalık
  tutarlar uyarıyla gösterilir. Geçerli sıfır karşılaştırılabilir.
- Ayrıntılı GA4, GSC ve AdSense tablolarında eksik boyut, yanlış dönem,
  yinelenen anahtar ve satır genişliği denetlenir. Belirsiz satırlar
  çıkarılır ve kısmi raporlarda değişim hesaplanmaz.
- Çevrimdışı regresyonlar `tests/test_windows_report_contracts.py` içinde.
  Google hesap kabulü ve resmî panellerle mutabakat açık. Bu dal bir
  Windows yayını değildir.

Güncel belgelenen kaynak pilotu: `a582220d6d4d32d018dfdc40966f3c6bdb2db5c0`. PR #23–25 kaynakta birleştirildi; güncel yayın veya fiziksel kullanıcı/canlı hesap kabulü iddiası yok. PR #23 aynı haftalık AdSense site dönemlerinden gelir farkı katkılarını hesaplar (sayfa görüntülemesi × gösterim/sayfa × gösterim RPM / 1000). Altı faktör sırasının ortalaması farkla eşleşir; eksik/uyarı/negatif/tutarsız değer veya kapsam/para birimi uyuşmazlığı katkıyı engeller. Matematiksel ayrım nedensellik kanıtı değildir. [Gelir farkı teknik notu](https://github.com/cisey/metrivue/blob/pilot-onceligi/docs/REVENUE_CHANGE.md).

## 2026-12-26 - Değişiklik öncesi / sonrası — pilot kaynakta (PR #25)
- Haftalık performans günlüğü üzerinden seçili kullanıcı notu veya UTC teknik olay için 7/14/28 eşit gün, olay günü hariç ve 0–3 gün bekleme tamponu. Henüz tamamlanmamış aralık için Google çağrısı engellenir.
- Mevcut kullanıcı tetikli haftalık veri isteği, net doğrulanmış kaynak/kalite/saat/para birimiyle karşılaştırılır. Arama/gelir katkısı korunur; özel olay çalışması otomatik eşik uyarısı oluşturmaz. Sonuç nedensellik veya düzelme kanıtı değildir. Yerel çıktı ve sentetik örnekler ayrı.
- 286 başarılı + 1 Windows symlink atlaması (287), SiteHealth 17/17, 7/7 odaklı; gerçek Tk iki boyut, TR/EN ve açık/koyu.
- Ayrıntılar: [CHANGE_COMPARISON.md](CHANGE_COMPARISON.md). Gerçek hesap kabulü yapılmadı.

## 2026-12-26 — Arama tıklama farkı teşhisi — pilot kaynakta (PR #24)

- Haftalık GSC mülk toplamlarından gösterim ve CTR katkıları tam kesirle ayrılır; ortalama sıra yalnız gözlem, kesin neden değildir.
- Aynı mülk/dönemde mevcut Google sayfa karşılaştırmasının seçili satırı ve mevcut sorgu penceresindeki dönen seçili sorgu için fark/katkı gösterilir. CSV farklı kapsamda tutulur, eksik satırlar sıfır değildir. Ek API çağrısı yok.
- TR/EN haftalık CSV/Markdown bölümü eklendi. Temsili veri ve gerçek veri kapsamı ayrı; kapsam/uyarı/tarih/CTR uyuşmazlığında katkı gösterilmez.
- 279 başarılı + 1 Windows symlink atlaması (280), SiteHealth 17/17. 7 yeni odaklı test, gerçek Tk üç boyut/iki dil/iki tema. Canlı Google verisi ve yeni ücretli servis kullanılmadı. Ayrıntılar: [SEARCH_CHANGE.md](SEARCH_CHANGE.md).


## 2026-12-26 - PR #20 evidence provenance correction

- Live multiline HTML evidence remains verbatim; only controlled sample and exact UI-only status text is translated.
- Page report presentation uses structured profile, dates and source labels; provider values are opaque, including delimiter-like text.
- Synthetic real-parser/Tk/temporary SQLite and provider-payload regressions passed. 25 targeted, SiteHealth 17/17, main suite 263 pass + one expected Windows symlink skip (264). No real Google account or release.

## 2026-12-26 — İngilizce arayüz, paket 2: Raporlar ve Takip

- Trafik kaybı / Sayfa performansı raporlarında yüklü dönem durumları,
  bilinen hata ve eksik değer etiketleri, temsili tarama başlıkları ve
  kapsam açıklamaları EN/TR gösterilir. Kaynak URL'ler, tarih ve kapsam
  verileri, yerel kayıtlar, sıfır/eksik ayrımı ve rapor çıktıları korunur.
- Gelir ekranında karşılaştırma, dönem/kalite durumları ve kırılım
  başlıkları çevrilir. Google politika metinleri, grup adları ve
  kullanıcı verileri özgün biçimde bırakılır.
- Takip grafik seçicisi alttaki sabit seri kimliğini korur; çevrilmiş
  etiket hiçbir işlem veya kayıt anahtarı olarak kullanılmaz. Seçili
  seri, grafik değerleri, ayarlar ve taslak filtre metni EN/TR geçişinde
  korunur. Yerel uyarı durumu ve temel temsili olay açıklamaları çevrilir.
- Çoklu URL denetiminin temel durum/öncelik/eksik ve temsili etiketleri
  çevrilir; seçili sonuç dil değişince tekrar çizilir. Ham teknik
  rapor ayrıntıları, sağlayıcı metinleri ve serbest metinler özgün
  dilinde kalabilir. EN beta ibaresi kaldırılmadı.
- Windows: SiteHealth 17/17 ve Metrivue 261 başarılı + 1 Windows
  symlink atlaması (262). Yeni gerçek Tk dil regresyonları 3/3.
  Hem TR hem EN'de 24 panel ve 4 Genel Bakış açık/kapalı kontrolü
  geçti (toplam 48 panel ve 8 Genel Bakış karşılaştırması).
  Sentetik Trafik, Sayfa, Gelir, Takip ve Çoklu URL ekranlarının
  İngilizce koyu tema görselleri gerçek Tk'de incelendi.
  Gerçek Google hesabı, kullanıcı verisi, yeni ücretli servis, Rust,
  birleştirme ve EXE yayını yok.

## 2026-12-26 — İngilizce arayüz, paket 1: Genel Bakış ve Haftalık

- Genel Bakış'ta sabit/dinamik başlıklar, filtre seçenekleri, öncelikler,
  temsili eylemlerin kanıtları/önerileri, dönem ve kaynak etiketleri,
  grafik metrikleri ve sayaçları EN/TR olarak yeniden gösterilir.
  Filtre ve kaynak/eylem seçimi sabit kimliklerle korunur; İngilizce
  veya Türkçe kanıt metni aranabilir. Gerçek profil isimleri ve URL'ler
  olduğu gibi kalır. Dar görünümde ilk üç sütun daha az yer kaplar.
- Haftalık pencerede yüklü ölçümler, kalite, tarihler, not kategorileri,
  olay/işaret başlıkları, KPI durumu yeniden gösterilir. Açık not/KPI
  taslağı, seçim ve sayısal değerler korunur. Dil/tema geçişi Google
  isteği, SQLite yazımı veya yeni uyarı değerlendirmesi başlatmaz.
- Elle site seçimi üst menüde çevrilir; aynı adlı gerçek profil
  yanlışlıkla seçilmez. Kaynak verisi, dışa aktarım ve hesaplamalar aynı.
- Bu paket bütün uygulamanın tam İngilizce çevirisi değildir: canlı site
  ve API kanıtları, kullanıcı notları, teknik detay/rapor metinleri özgün
  dilinde kalabilir. Temsili Genel Bakış ve Haftalık görselleri Windows
  Tk üzerinde sentetik verilerle kontrol edildi.
- Windows kaynak doğrulaması: SiteHealth 17/17, Metrivue 258 başarılı
  ve 1 Windows symlink atlaması (259); yeni dil regresyonları 4/4.
  24 panel yerleşimi ve 4 Genel Bakış karşılaştırması (1334×678,
  840×650, açık/koyu) başarılı. Canlı hesap, ücretli servis, EXE yayını
  ve ana dal birleştirmesi yapılmadı.

## 2026-12-26 - PR #13: Excel haftalık CSV ondalık biçimi

- Yalnız haftalık CSV metrik hücreleri Windows kullanıcısının ondalık
  ayırıcısına uyar; ayraç noktalı virgül, UTF-8 BOM ve formül
  enjeksiyonu koruması sürer. Markdown, hesaplamalar, para birimleri,
  gerçek sıfır/eksik ayrımı korunur. Farklı bölgede Excel'de CSV
  kaynak bölge ayarıyla içe aktarılabilir; README'de açıklandı.
- Windows Excel 16.0, tr-TR: salt okunur sentetik CSV'deki 7,86,
  7,12, -0,73, 3,71, 3,7 ve yüzdeler sayısal Double olarak
  açıldı; tarih veya formül değil. Noktalı dosya da açık kaynak
  ayırıcılarla Excel içe aktarımında aynı sayısal sonuçları verdi.
- Windows testleri: SiteHealth 17/17; Metrivue 254 başarılı,
  1 symlink atlaması (255 test). Haftalık rapor 10/10.
  Gerçek kullanıcı verisi, Google hesabı veya yayın kullanılmadı.

## 2026-12-26 - PR #13: tarama sonucu ve KPI dil değişimi

- Gerçek istek reddi tespit edildiğinde teknik tarama kısmi gösterilir.
  Bağlantı ve robots.txt yönlendirmelerinde bütçe kesintisi, kırık bağlantı
  veya tamamlanmış tarama olarak sayılmaz; açık iptal ayrı gösterilir.
- Haftalık KPI düzenleyicisi çeviri metni yerine sabit metrik sırasını kullanır.
  Açık pencerenin dili değiştiğinde hedef değeri ve yönü korunur; kaydetme ve
  silme seçili metriğe uygulanır.
- Windows: SiteHealth 17/17, Metrivue 253 başarılı ve 1 symlink atlaması
  (254 test). Gerçek Tk penceresi ile geçici SQLite kullanıldı; canlı Google
  hesabı, yayın ve paketleme yapılmadı.

## 2026-12-26 — PR #13 denetim düzeltmeleri: CSV sayısal hücre ve RCDATA kanıtı

Dal: `opencode-integration-5-9-merge` @
`7185dcddea2f3d2e3e66db4df5f0dfe285163283` (yalnız yerel; push/PR/merge yok).
`baslat.bat`/`kur.bat` CRLF farklarına ve UI night etiketine dokunulmadı.

- `analytics_tool/weekly_report.py`: `csv_cell` artık yalnız güvenli tam
  eşleşen imzalı sayıları (`+5`, `-5`, `0`, ondalık/üs, `%`) ve gerçek sayısal
  typed değerleri apostrofsuz bırakır; formül, `= + - @` ile başlayan metin,
  boşluk/CR/LF içeren veya sanitize gerektiren girdiler eski korumayla
  apostrofla metin kalır. `display` yüzde/para birimi/çok küçük değer
  biçimleri değişmedi.
- `analytics_tool/technical.py`: `TrackingPage` template dışında `<title>` ve
  `<textarea>` RCDATA içeriğini gerçek DOM etiketi saymaz; literal sahte
  meta/viewport/hreflang/html lang, kapanışlar, JSON-LD ve iç içe template
  etiketleri kanıta girmez. Kapanmamış RCDATA `html_complete` değerini
  düşürür; gerçek title, meta/link, dil kanıtı, H1, kelime sayısı ve tam HTML
  davranışı korunur. `SiteHealth.py` eski parser davranışı değişmedi.
- Hedefli testler: `tests.test_weekly_report` + `tests.test_technical_diff`
  22/22 OK. Çevrimdışı paketler: SiteHealth 17/17 OK; `discover -s tests`
  251 test (250 OK, 1 symlink testi atlandı). Layout gerekmedi; gerçek
  Google/Windows/ağ kabulü ve EXE/pilot/release yapılmadı.

## 2026-12-26 — Paket 5–9 entegrasyonu (yalnız yeni yerel dal)

Dal: `opencode-integration-5-9-merge` (taban: `opencode-integration-5-9` @
`1349e0c699e4cdd209da14246ebcf7c0ed59cbc7`, Paket 9/PR12 head'i). Kayıtlı
public kaynak `D:\Github\metrivue-opencode-report`, `origin`
`https://github.com/cisey/metrivue.git` üzerinden dört dal ayrı ayrı fetch
edildi ve gerçek SHA'ları doğrulandı; ardından yalnız bu yeni yerel dalda
sırayla `merge --no-ff` yapıldı. Push, PR, pilot/main/eski dal, release veya
EXE üretimi yapılmadı; gerçek Google/site taraması, kullanıcı profili, kimlik
bilgisi, Rust veya bağımlılık yükleme kullanılmadı. `baslat.bat`/`kur.bat`
CRLF farklarına dokunulmadı ve stage edilmedi.

- **Getirilen ve doğrulanan SHA'lar (her biri HEAD'in atası, `merge-base
  --is-ancestor` = 0):**
  - `1349e0c699e4cdd209da14246ebcf7c0ed59cbc7` — Paket 9/PR12 head (taban).
  - `43061d79dc2dc8a1cc0d1d7a7c787397caa1ac98` — PR8 `opencode-night-url-list`
    (Paket 5: URL listesi/duraklatma); merge `96f07ba`.
  - `18d63550c36b2ef7a2d174c5a5da252b4ec3f31b` — PR9 `opencode-night-kpi`
    (Paket 6: KPI hedefleri/tarih işaretleri); merge `dac5e70`.
  - `8521e90fff4f5d3260b8117f8e3d870fb91d1554` — PR10
    `opencode-night-language` (Paket 7: dil/viewport); merge `bf2dca1`.
  - `ea531551a1d545a540c90d9e19fd1530f16e6534` — PR11 `opencode-day-report`
    (Paket 8: haftalık CSV+MD rapor); merge `632c11e`.
  - Dört dal da `3b9b2ae` tabanından gelir; birleştirme sonu (doküman
    güncellemesi öncesi) `632c11e`.
- **Çakışmalar ve anlamlı çözümler (ours/theirs toptan seçilmedi):**
  - `docs/STATUS.md` (4 merge): tüm paket bölümleri korunarak P9, P5, P6,
    P7, P8 sırasıyla birleştirildi; hiçbir test/kanıt bölümü atılmadı.
  - `analytics_tool/appearance.py`: P5 URL listesi/durum çeviri blokları ile
    P6 KPI/işaret sayaç blokları ve P8 haftalık rapor EN anahtarları birlikte
    korundu; sözlük virgülü düzeltildi.
  - `analytics_tool/technical_ui.py`: `bulk_seo, language_audit, url_list`
    importları birleştirildi; P4 toplu SEO, P5 liste/duraklatma ve P7
    dil/viewport UI akışları aynı sekmede korundu.
  - `analytics_tool/weekly_ui.py`: `alerts, goals, weekly, weekly_report` ve
    `markers` importları birleştirildi; P6 KPI/tarih işaretleri ve P11 dışa
    aktarım düğmesi aynı pencerede, `resize` hem durum hem işaret etiketini
    saracak şekilde korundu.
  - `tools/build_pilot.py`: izin listesi tüm yeni modülleri içerecek şekilde
    birleştirildi (`goals.py`, `markers.py`, `language_audit.py`,
    `url_list.py`, `weekly_report.py`).
  - `docs/ROADMAP.md`: PR8 notu korunarak P5–P8 entegrasyon durumu güncellendi.
- **Korunan özellikler:** KPI hedefleri + haftalık güvenli CSV/Markdown
  raporu, TR/EN ve viewport/hreflang statik kanıtı, URL toplu liste
  içe aktarma/duraklat/devam/iptal, Windows SQLite bağlantı kapatma ve Tk
  `update()` düzeltmeleri, `TrackingPage` `<template>/<title>/<textarea>`
  kapanış regresyonu, temsili/gerçek veri ayrımı, TR/EN UI ve ZIP manifest
  güvenliği.
- **Doğrulama (Windows, Python 3.11.9, tek görev):**
  - `python -B -m unittest test_sitehealth -v`: **17/17 OK**.
  - `python -B -m unittest discover -s tests -v`: **246 OK + 1 atlama**
    (toplam 247 test; symlink ortamı yok). P9 tabanındaki 208 testin üzerine 39 yeni test:
    `test_url_list` 13, `test_goals_markers` 13, `test_language_audit` 6,
    `test_weekly_report` 7. ZIP manifest/güvenlik testi
    (`test_appearance.test_package_manifest_and_no_private_files`) bu pakette
    geçti: deterministik ZIP, SHA256SUMS, özel dosya yokluğu, izole içe aktarma.
  - `tools/check_pilot_layout.py` bu depoda yok; mevcut komut biçimi
    `.github/workflows/windows-portable.yml` içinden doğrulandı:
    `python -c "from analytics_tool.app import App; from metrivue import
    check_pilot_layout; app=App(); check_pilot_layout(app); app.destroy()"`.
    `1334x678` ve `840x650`, açık/koyu tema, Genel Bakış açık/kapalı ve tüm
    sekmeler (traffic, pages, technical, income, tracking, metrics):
    **LAYOUT_OK**.
- **Değişen dosyalar (`1349e0c..632c11e`, 21 dosya):** `README.md`,
  `analytics_tool/appearance.py`, `analytics_tool/bulk_seo.py`,
  `analytics_tool/goals.py` (yeni), `analytics_tool/language_audit.py`
  (yeni), `analytics_tool/markers.py` (yeni), `analytics_tool/overview_ui.py`,
  `analytics_tool/technical.py`, `analytics_tool/technical_ui.py`,
  `analytics_tool/tracking.py`, `analytics_tool/url_list.py` (yeni),
  `analytics_tool/weekly_report.py` (yeni), `analytics_tool/weekly_ui.py`,
  `docs/ROADMAP.md`, `docs/STATUS.md`, `tests/test_bulk_seo.py`,
  `tests/test_goals_markers.py` (yeni), `tests/test_language_audit.py` (yeni),
  `tests/test_url_list.py` (yeni), `tests/test_weekly_report.py` (yeni),
  `tools/build_pilot.py`.
- **Kalan sınırlar:** gerçek Google hesabı/API, canlı site taraması, gerçek
  Windows görsel kullanıcı kabulü ve Excel doğrulaması yapılmadı; entegrasyon
  yalnız sentetik çevrimdışı testlerle doğrulandı. Bu bölümün eklendiği
  doküman commit'i aynı yeni yerel dalın son commit'idir; nihai SHA raporda
  ayrıca bildirilir.

## 2026-12-26 — Paket 9: Windows pilot regresyonları

Dal: `opencode-day-regression` (taban: `3b9b2ae`). Gerçek Windows ortamında
temel pilotta gözlenen üç regresyon hedefli üretildi ve kök nedeni düzeltildi;
test beklentileri gevşetilmedi, yeni skip eklenmedi. Yeni ağ/API/bağımlılık,
gerçek Google verisi, kişisel veri veya Rust kullanılmadı.

- **SQLite geçici klasör kilidi (3 test):** `tests/test_local_transfer.py`
  (iki bağlantı), `tests/test_alerts.py` ve `tests/test_weekly.py` test
  bağlantılarında `with sqlite3.connect(...) as con:` yalnız işlem
  bağlamı sağlıyor, bağlantıyı kapatmıyordu; Windows `TemporaryDirectory`
  temizliğinde `WinError 32` oluşuyordu. Bağlantılar `closing(...)` + işlem
  bağlamı ile açıkça kapatıldı; üretim History bağlantı yaşam döngüsü
  (zaten kapatan `History.db`) değiştirilmedi.
- **Tk `winfo_ismapped`:** `tests/test_alerts.py` haftalık pencere testi
  Windows'ta `update_idletasks()` sonrası eşlenmiş pencere olayını işlemediği
  için sekme alt kontrolleri eşlenmemiş kalıyordu. Test `update()` ile harita
  olaylarını işler; eşlenme doğrulaması aynen korunur.
- **technical_diff bozuk `<template>/<title>`:** `TrackingPage` şablon içi
  başlık/ham metin açıkken `</template>` etiketinin şablonu kapattığını
  sanıyordu; gerçek HTML'de açık `<title>`/`<textarea>` içindeki
  `</template>` metindir ve şablon açık kalır. Şablon içi ham/rcdata durumu
  izlenerek yarım belge `html_complete=False` ve alanlar bilinmiyor kalır;
  eski `SiteHealth.Page` ve geçerli şablon davranışı korunur. Dar regresyon
  (`2678413`): açık `title`/`textarea` yalnız kendi eşleşen kapanışıyla çıkar;
  çapraz `</textarea>` / `</title>` kapanışları yok sayılır (iki yönlü sentetik
  test ve geçerli title/textarea kontrolü eklendi; hedefli `test_technical_diff`
  11/11 OK).
- Doğrulama (gerçek Windows, Python 3.11.9):
  - Hedefli `tests.test_tracking`, `tests.test_local_transfer`,
    `tests.test_technical_diff`, `tests.test_alerts`, `tests.test_weekly`:
    **48 test OK** (1 symlink testi ortam gereği atlandı).
  - Etkilenen hedefli `tests.test_technical`, `tests.test_bulk_seo`,
    `tests.test_pilot_completion`, `tests.test_appearance`: **35/35 OK**.
  - Tam çevrimdışı paket `unittest discover -s tests`: **208 test OK**
    (1 symlink testi atlandı); `test_sitehealth`: **17/17 OK**.
  - Gerçek Google hesabı, canlı site/API kabulü ve EXE paketi kapsam dışı;
    `baslat.bat`/`kur.bat` CRLF farkı commit edilmedi.

## 2026-12-26 — Paket 5: Yerel URL listesi içe aktarma ve duraklatılabilir tarama

Dal: `opencode-night-url-list` (taban: `3b9b2ae`). Ücretsiz ve tamamen yerel
TXT/CSV URL listesi içe aktarma ile çoklu URL teknik taramasında güvenli
duraklat/devam ettir eklendi; yeni ağ/Google çağrısı, ücretli servis veya Rust
yoktur.

- `analytics_tool/url_list.py`: 1 MiB dosya, 2.000 satır ve 500 seçili URL
  sınırıyla UTF-8 (BOM destekli) TXT/CSV okuma; CSV'de `url`/`adres` başlığı
  veya ilk http(s) hücresi. Yalnız doğrulanmış http/https mutlak URL'ler;
  şema/host küçük harf, parça (`#...`) atılır, boş yol `/` olur; farklı yol,
  sorgu ve hostlar birleştirilmez. Profil/başlangıç host-port kapsamı,
  giriş sırasını koruyan tekrar ayıklama; geçersiz, kapsam dışı, tekrar ve
  sınır aşımı satırları satır numarası ve nedeniyle ayrılır.
- `analytics_tool/technical.py`: `Crawl` için isteğe bağlı `pause` olayı.
  Duraklatma aktif HTTP isteğini güvenli bitirir, sonraki istekleri ve
  bekleme/robots/yönlendirme adımlarını yeni ağ çağrısı yapmadan bekletir;
  devam aynı taramayı kaldığı yerden sürdürür. İptal duraklatmayı uyandırır;
  mevcut robots, SSRF/host-port, yönlendirme, boyut ve bütçe korumaları
  korunur.
- `analytics_tool/technical_ui.py`: **Liste içe aktar** düğmesi ve seçimli
  `UrlListWindow` (geçerli URL seçimi, atlanan satırların nedeni; TR/EN,
  açık/koyu tema, iki pencere boyutu). İçe aktarma yalnız seçili URL'leri
  ekler; başlangıç/profil değişiminde eski sonuçlar temizlenir, açık liste
  penceresi kapatılır. Çoklu URL taramasında **Duraklat/Devam et** düğmesi ve
  tam/eksik/iptal durum ayrımı; işçi sona ermişse açık yeniden başlatma
  bildirimi gösterilir.
- `analytics_tool/appearance.py`: yeni liste/duraklatma/durum metinleri ve
  nedenleri için TR/EN karşılıkları; `tools/build_pilot.py` izin listesine
  `url_list.py` eklendi.
- Bağımsız denetim düzeltmeleri (Paket 5): `wait_if_paused` artık
  `pause.wait` busy-loop'u yerine `stop.wait(0.05)` ile gerçekten bekler;
  iptal hızlı, devam güvenli ve duraklatma sırasında yeni ağ isteği yok.
  CSV ayrıştırma `strict=True` ve `csv.Error` (bozuk CSV veya 131072
  karakteri aşan alan) `ListReadError("format")` olarak yakalanır; arayüz
  güvenli TR/EN mesajı gösterir. Son URL tarama bütçesini link kontrolünde
  tüketirse `İptal/istek sınırı` kanıtı veya `İstek sınırı` hatası durumu
  **eksik** sayar; tamamlandı iddiası üretilmez.
- Doğrulama: `tests.test_url_list`, `tests.test_technical`,
  `tests.test_bulk_seo`, `tests.test_appearance`: **39/39 OK** (sentetik
  yerel hedefler; gerçek dış ağ yok). `test_sitehealth`: **17/17 OK**.
  `check_pilot_layout`: **LAYOUT_OK** (1334x678 ve 840x650, açık/koyu tema).
  Tam `unittest discover -s tests`: 221 testte 215 geçti; Paket 5 dışı
  ortam sorunları 2 başarısız test, 3 hata (Windows SQLite dosya kilidi, Tk
  eşleme, Python 3.11 `<template>` ayrıştırma) ve 1 atlama olarak kaldı.
- Kalan risk/kabul: gerçek Windows görsel kullanıcı kabulü, canlı site
  taraması ve Google hesabı denenmedi; listeler yerel dosyadan okunur ve
  gerçek sitelere istek gönderilmedi. Duraklatma aktif istek süresini
   bekler; uygulama kapanınca tarama devam etmez.

## 2026-12-26 — Paket 6: Profil bazlı KPI hedefleri ve tarih işaretleri

Dal: `opencode-night-kpi` (taban: `3b9b2ae`). Yeni Google/ağ çağrısı, yeni
bağımlılık, ücretli servis, Rust veya teknik tarama değişikliği yoktur.

- `analytics_tool/goals.py` ve `analytics_tool/tracking.py`: yalnız kullanıcı
  kaydettiğinde etkinleşen, profil kimliğine bağlı `kpi_goals` SQLite tablosu
  (eklemeli; eski veriler ve yerel klasör aktarımı korunur). Kullanılabilir
  gerçek haftalık metriklerle sınırlı hedefler: GA4 oturum; GSC tıklama,
  gösterim, CTR ve ortalama sıra; AdSense tahmini gelir (güncel sonuçtan alınan
  yerel para birimi). Yön (≥ / ≤) ve dönem açık; boş hedef kapalı, `0` açık sıfır
  hedefidir. Değerlendirme yalnız eşit/çakışmasız ve tamamlanmış dönemde, profil
  kapsamı eşleşiyorsa ve önceki/güncel `Tam` kalitedeyse yapılır. Eksik değer,
  gerçek sıfır, kapsam dışı, bilinmeyen/uyuşmayan para birimi, uyarılı veya
  belirsiz kapsam ayrı durumlardır; hedefe ulaşıldı yalnız yukarıdaki koşullar
  sağlanınca raporlanır.
- `analytics_tool/markers.py`: yerel değişiklik notları (kullanıcı tarihi) ve
  teknik olaylar (UTC) için kompakt tarih işaretleri. Aynı takvim günündeki
  kullanıcı notu ve UTC olayı ayrı gruplarda kalır; aynı gündeki çoklu kayıt
  sayı ve ayrıntı olarak korunur; geçersiz/saat dilimsiz tarihler "Tarihi
  bilinmeyen" grubunda raporlanır; seçili dönem dışı kayıtlar varsayılan
  gösterilmez. Eşik uyarıları teknik olay sayılmaz.
- `analytics_tool/weekly_ui.py`: **KPI hedefleri** alt sekmesi (metrik, yön,
  hedef, para birimi, kaydet/kaldır, profil/örnek ayrımı, TR/EN, tema) ve
  haftalık pencerede ince **Tarih işaretleri** satırı. Temsili örnek hedefleri
  ve işaretleri ayrı etiketlidir, veritabanına yazılmaz. Yeni ağ isteği yoktur.
  `analytics_tool/appearance.py` TR/EN etiketleri ve çoğul sayaç çevirileri
  eklendi; `tools/build_pilot.py` izin listesine iki modül eklendi.
- `tests/test_goals_markers.py`: 10/10 OK (hedef doğrulama, opt-in/sıfır/kaldırma,
  profil izolasyonu, yerel aktarım, eksik/uyarılı/kapsam/para birimi/dönem
  durumları, yön ve örnek sentetik hedefler, kullanıcı/UTC çoklu/bilinmeyen
  işaretler, TR/EN etiketler, Tk hedef akışı ve örnek izolasyonu).
- Regresyon: `tests.test_weekly`, `tests.test_alerts`, `tests.test_appearance`,
  `tests.test_local_transfer` birlikte 33 başarılı, 1 atlandı; 3 hata ve 1
  başarısızlık bu Windows ortamında değişiklik öncesi tabanla aynıdır (eski
  testlerde kapatılmamış SQLite bağlantısı nedeniyle geçici klasör silme
  `WinError 32`; ekran eşlemesi isteyen mevcut Tk testi bu ortamda
  `winfo_ismapped` 0). Yeni testlerde bu hatalar yoktur.
- `tests.test_overview`, `tests.test_overview_comparisons`,
  `tests.test_pilot_completion`: 21/21 OK.
- Tam çevrimdışı turlar: SiteHealth 17/17 OK; `unittest discover -s tests`
  218 testte 212 OK, 2 başarısız, 3 hata, 1 atlandı. Hatalar/başarısızlıklar
  yeni KPI/işaret testlerinde değildir: üçü eski testlerde kapatılmayan SQLite
  bağlantısı yüzünden Windows geçici klasör silme `WinError 32`, biri mevcut Tk
  `winfo_ismapped` ekran testi, biri dokunulmayan teknik HTML karşılaştırma
  testi (`test_technical_diff`, `html_complete` beklentisi) bu ortamda başarısız.
- Bağımsız veri doğruluğu düzeltmesi: `format_target` artık `_fmt` kullanmıyor;
  kabul edilen hedefler sabit ondalıkla (bilimsel gösterim yok) kayıpsız
  serileştiriliyor. Sınırlar: en fazla 18 üs, 12 ondalık basamak ve 32 karakter;
  aşırı küçük/uzun veya bağlam yuvarlamasına yol açacak değerler açıkça
  reddediliyor. Sayım hedeflerinde küsurat reddedilir (`5.0` tam sayı kabul).
  0.000000000001 ve 123456789012345678.123456789012 dahil SQLite round-trip
  testleri eklendi. Haftalık pencere bizzat 840x650 TR/EN ve açık/koyu temada
  örnek + gerçek yüklü dönemle yerleşim kontrolünden geçti (taşma yok); bu
  sırada EN "1 notes" çoğulu ve yükleme sonrası hedef durum satırının eski
  kalması dar biçimde düzeltildi. `tests/test_goals_markers.py` 13/13 OK.
- Önceki 2 hata + 3 hatanın tabanda da olduğu doğrulandı: `git archive 3b9b2ae`
  ile geçici kopyada aynı 5 test çalıştırıldı, aynı sonuç (2 FAIL, 3 ERROR).
- Riskler/sınırlar: KPI değerlendirmesi Google'ın kendi hedef özelliği değildir;
  para birimi dönüşümü yapılmaz, hedef yalnız kaydedilen/yüklenen yerel birimle
  karşılaştırılır. Haftalık pencerede ayrı bir çizgi grafik olmadığından tarih
  işaretleri mevcut haftalık karşılaştırma tabanına eşlik eden kompakt satır
  olarak sunuldu; ayrıntılar mevcut not/olay sekmelerindedir. Gerçek Windows
  etkileşimli görsel kabul ve canlı Google hesabı bu ortamda yapılmadı.

## 2026-12-26 — Paket 7: Statik HTML dil/hreflang ve viewport kanıtı

Dal: `opencode-night-language` (taban: `3b9b2ae`). Mevcut teknik taramanın **aynı
alınmış statik HTML'inden** ek ağ isteği, dependency, gerçek mobil simülasyon,
dil tespiti veya dış URL doğrulaması olmadan yeni yerel kanıt alanları eklendi:

- `analytics_tool/language_audit.py`: `TrackingPage`'in doğrulanmış HTML
  etiketlerinden sınırlı `html lang`, `rel="alternate"` + `hreflang` beyanları
  ve `meta name="viewport"` içerikleri toplanır. BCP 47 benzeri biçimsel
  etiket kontrolü, eksik/geçersiz/çakışan (aynı etiket farklı hedef) `hreflang`
  ve `x-default` (yok/var/çakışıyor) analizi, `width=device-width` varlığı ve
  limit aşımı işaretlenir. Kısmi/başarısız HTML ve bu alanları taşımayan eski
  kayıtlar **Bilinmiyor** kalır; dış hedefler istenmez/doğrulanmaz.
- `analytics_tool/technical.py`: kanıt yalnız `html_complete` sayfalarda eklenir;
  `<template>` içi yok sayılır. `SiteHealth.Page` ve eski SiteHealth viewport
  kontrolü değiştirilmedi.
- `analytics_tool/bulk_seo.py` ve `analytics_tool/technical_ui.py`: toplu SEO
  analizine `Dil / Viewport` alanı, 5. sekme, TR/EN çeviriler, tekil denetim
  detayı ve yerel Markdown bölümü eklendi; uyarı gerçek mobil/dil/dış URL
  doğrulaması olmadığını belirtir.
- `tools/build_pilot.py`: yeni modül izin listesine eklendi.
- Bağımsız denetim düzeltmeleri (Paket 7): `hreflang` hedefleri çözümlenip
  güvenli mutlak HTTP(S) URL olarak doğrulanır (fetch yok); `javascript:`,
  `mailto:`, kimlik bilgili/bozuk URL'ler geçersiz sayılır, boş ve geçersiz
  `x-default` ayrı durumdur. Uzun `href`/`meta`/`lang` değerleri kesilmeden
  önce sınır aşımı işaretlenir; kesilmiş değerler geçerli/çatışmasız kesin
  kanıt sayılmaz. `technical.detail` ve `bulk_seo` aynı `final/link_base`
  çözümlemesini kullanır; tekil detay TR/EN yeni metni gösterir. Yeni hedefli
  sentetik regresyonlarla `tests.test_language_audit` **6/6** geçti.
- Hedefli sentetik testler (çevrimdışı ve Windows Tk):
  `tests.test_language_audit` **3/3**, `tests.test_bulk_seo` **12/12**,
  `tests.test_technical` **8/8**, `tests.test_appearance` **6/6**,
  `tests.test_tracking` **5/5** OK. Ayrıca `tests.test_technical_diff`
  **8/9** geçti; kalan `test_template_preserves_legacy_audit_and_isolates_diff_evidence`
  hatası bu değişikliklerin dokunmadığı template/title `html_complete`
  beklentisinde olup taban `3b9b2ae`'den bağımsız olarak raporlandı.
- Bilinen sınırlar: yalnız statik HTML beyanı (JS çalıştırılmaz), biçimsel etiket
  kontrolü kayıtlı dil kodu doğrulaması değildir, `hreflang` hedefleri taranmaz,
  gerçek mobil görünüm simülasyonu yapılmaz. Gerçek Windows/Google kabulü ve
  tam suite bu pakette tekrar çalıştırılmadı. `baslat.bat`/`kur.bat` CRLF
  farkları commit edilmedi.

## 2026-12-26 — Paket 8: Haftalık performans raporunu yerelde güvenli dışa aktarım

Dal: `opencode-day-report` (taban: HEAD `3b9b2ae`). Mevcut genel `exporters.py`
CSV/Markdown çıktıları ve haftalık hesaplama/API akışı değiştirilmedi; yeni ağ,
API, bağımlılık, kullanıcı verisi veya Rust kullanılmadı.

- `analytics_tool/weekly_report.py`: yüklenmiş haftalık karşılaştırmadan yerel
  Markdown + CSV çifti üretir. Profil, kaynak/kapsam kimliği, iki tarih dönemi,
  kalite (Tam/Eksik/Sorgu hatası/Eşleşme yok/Kapsam belirsiz/Uyarılı), eksik
  (`—`) ile gerçek sıfır (`0`) ayrımı, AdSense para birimi/farklı para birimi
  notu, `*` doğrulanmamış işareti ve mevcut dönem notları ile kapsamı doğrulanmış
  eşik/teknik olaylar aktarılır. Eşik olaylarında özel kaynak kimlikleri tabloda
  gösterilmez.
- Temsili çıktı `TEMSİLİ` başlığı, `TEMSİLİ veri` etiketi ve `TEMSILI_` dosya ön
  ekiyle gerçek veriden ayrılır; temsili mod gerçek veritabanına dokunmaz.
  Tarih veya profil kapsamı değiştiğinde eski `last_results` temizlendiği için
  stale veri dışa aktarılmaz; yüklü veri yoksa veya dönemler uyuşmuyorsa işlem
  reddedilir.
- Güvenlik: CSV hücrelerinde formül başlangıçları (`=`, `+`, `-`, `@`, sekme,
  satır sonu) kaçışlanır (güvenli sayısal değerler korunur); Markdown hücrelerinde
  HTML kaçışı, Markdown özel karakterleri, parantez/köşeli parantez ve otomatik
  bağlantıyı kıran `://` kaçışı uygulanır. Çıktılar `x` moduyla benzersiz
  `metrivue_haftalik_*` adıyla yazılır, üzerine yazılmaz, hata halinde kısmi
  dosyalar geri kaldırılır. UTF-8 BOM'lu `;` ayraçlı CSV mevcut dışa aktarım
  biçimiyle uyumludur.
- `analytics_tool/weekly_ui.py`: yalnız küçük bir `Haftalık raporu kaydet`
  düğmesi/`export_report` hook'u eklendi; onay ve bilgi pencereleri kullanılır,
  kayıttan sonra rapor kütüphanesi yenilenir. `overview_ui.py` rapor kütüphanesi
  artık `.csv` dosyalarını da listeler (`.md`/`.html` korunur).
  `tools/build_pilot.py` izin listesine `weekly_report.py` eklendi; TR/EN
  etiketleri `appearance.py` sözlüğüne eklendi.
- **P6 olası çakışma notu:** P6 da `weekly.py`/`weekly_ui.py` üzerinde çalışırsa
  çakışma yüzeyi yalnız `weekly_ui.py` içindeki import, üst bilgi satırındaki
  düğme/`export_report` eklemeleri ve `appearance.py` sonundaki yeni EN
  anahtarlarıdır; çekirdek haftalık karşılaştırma mantığı (`weekly.py`) ve
  `WeeklyWindow` tablo/olay/not akışı değiştirilmedi.
- Doğrulama (yalnız hedefli sentetik testler; tam paket çalıştırılmadı):
  - `python -m unittest tests.test_weekly_report -v`: **7/7 OK** (gerçek/temsili
    ayrımı, kalite/eksik/gerçek sıfır/para birimi, not/olay kapsamı, CSV formül
    ve Markdown HTML/link enjeksiyonu, benzersiz çıktı, TR/EN, stale guard ve
    rapor kütüphanesi `.csv` uyumu).
  - `WeeklyWindow` gerçek Tk yerleşimi aynı testte **1334x678** ve **840x650**,
    açık/koyu tema, TR/EN için düğme sınırı ve 13 metrik satırıyla doğrulandı.
  - Mevcut `tests.test_weekly`: 13/14 geçti; `NotesTests.test_edit_delete_and_transfer`
    bu değişiklikle ilgisiz Windows geçici klasör silme kilidi (`WinError 32`)
    nedeniyle hata verdi.
- Bilinen sınırlar: gerçek Windows masaüstü etkileşimi, gerçek Google hesabıyla
  uçtan uca dışa aktarım ve Excel'de açma kullanıcı kabulü bu ortamda
  **yapılmadı**; rapor içeriği yalnız yüklenmiş/temsili veriyle sınırlıdır.
  Paylaşılan dosyalar özel trafik/gelir bilgisi içerebilir.

## 2026-12-25 — Paket 4: Ücretsiz yerel toplu SEO denetimi

### PR #7 bağımsız denetim düzeltmeleri (P1–P4)
- P1: yönlendirme son hedefi iç bağlantı kaynağı sayılır; kök hatalı/kısmi/eski kayıtta derinlik bilinmiyor; tek doğrulanmış kaynak veya eksik/kırpılmış kanıtta inlink bilinmiyor; taranmamış sitemap düğümü yetim değil ("Taranmadı").
- P2: OG çekirdek etiketleri limitten bağımsız toplanır; HTTP bağlantı/karışık/refresh sınırında `200+`/`5+` ve belirsizlik notu; JSON-LD 50 tür sınırı, sınır aşan blok geçerli sayılmaz.
- P3: canonical zinciri gerçek HTTP durumu, eksik son URL bilinmiyor, sınırlı (10) döngü tespiti.
- P4: WHATWG srcset ayrıştırma; kapanmamış 21. JSON-LD bloğu html_complete=False; EN Markdown `Missing OG`.
- Kanıt: düzeltme öncesi 5 test başarısız (8be6375); sonrası test_bulk_seo 12/12, birleşik 42/42 OK, Tk yerleşim LAYOUT_OK.

Dal: `paket-4-yerel-seo` (taban: `pilot-onceligi` @ `2422dfe60a5cb214a524ff81ea95f4dd26d4ce40`,
PR #6 birleştirilmiş durum). Mevcut teknik taramanın **aynı alınmış statik
HTML'inden** ek ağ isteği, otomatik tekrar tarama, harici şema indirme veya
ücretli bağımlılık olmadan 5 yerel denetim alanı eklendi:

- `analytics_tool/technical.py` (`TrackingPage` ve `Crawl.audit`): `SiteHealth.Page`
  ve eski `<template>` davranışı korunarak, yalnız `html_complete == True`
  olduğunda sınırlandırılmış statik kanıt toplanır (`link_base`, `content_hash`
  SHA-256 — ham içerik saklanmaz, `internal_links`, `http_links`, yalnız HTTPS
  sayfalarda gerçek alt kaynaklardan `mixed_subresources`, `meta_refresh`,
  sınırlandırılmış JSON-LD ve Open Graph). Kapanmamış `<script type="application/ld+json">`
  bloğu da yarım HTML sayılır; eksik/eski kayıtlarda alanlar **Bilinmiyor** kalır.
- `analytics_tool/bulk_seo.py`: saf çevrimdışı analiz ve güvenli yerel Markdown
  dışa aktarımı (4 boşluk girintili kod bloğu, `TEMSILI_` ön eki):
  1. **Yinelenme adayları:** boş olmayan normalize `Title`, `Meta description`
     ve tam içerik SHA-256 hash; redirect alias'ları, tek canonical kümesine
     düşen alias'lar (`?m=1` dahil) ve yarım/başarısız HTML dışlanır.
  2. **İç bağlantı grafiği:** benzersiz inlink, 0-1 BFS ulaşılabilir derinlik
     (kök taranmadıysa bilinmiyor) ve **yetim sayfa adayı** (kısmi kapsam
     uyarısıyla). `?m=1`, `http`/`https`, `/a`/`/a/` ve büyük/küçük harf
     ayrımı korunur; güvenli `<base href>` çözümü uygulanır.
  3. **Başlık / Meta / Meta refresh:** karakter sayısı ve danışma amaçlı
     yaklaşık piksel tahmini (Google sıralama veya kesin kesilme garantisi
     değildir).
  4. **HTTP link / Karışık içerik / HTTPS ve canonical zinciri:** `<a href="http://...">`
     ile gerçek karışık içerik alt kaynakları ayrılır; zincir/hedef taranmadıysa
     yalnız mevcut gözlemlerden **Bilinmiyor** raporlanır.
  5. **Sınırlandırılmış JSON-LD ve Open Graph:** `@type` listesi, bozuk/sınır
     aşımı uyarısı, çekirdek OG kontrolü (`og:title`, `og:description`,
     `og:image`, `og:url`); harici `@context` indirme veya Google zengin sonuç
     doğrulaması yapılmaz.
- `analytics_tool/technical_ui.py` ve `analytics_tool/appearance.py`:
  **Çoklu URL** sekmesinde **Toplu SEO denetimi** düğmesi ve 4 sekmeli
  non-modal `BulkSeoWindow` (TR/EN, açık/koyu tema, profil kapsam izolasyonu,
  `sample=True` modunda `sitemap_evidence` kirletmeden ayrı sentetik veri).
- `tools/build_pilot.py`: `bulk_seo.py` izin listesine eklendi.
- Doğrulama (çevrimdışı ve Linux Xvfb Tk):
  - `tests.test_technical`, `tests.test_technical_diff`, `tests.test_tracking`,
    `tests.test_alerts`, `tests.test_local_transfer`, `tests.test_appearance`:
    **48/48 OK** (manifest, SHA256 ve izole ZIP içe aktarma testi dahil;
    ilk koşuda 2 yeni `test_bulk_seo` test beklentisi düzeltildi).
  - `tests.test_bulk_seo` (fixture düzeltmesi sonrası): **8/8 OK** (toplam
    **56/56 OK**; `BulkSeoWindow` `1334x678` ve `840x650`, açık/koyu tema,
    TR/EN ve `TEMSILI_` dışa aktarım dahil).
  - `check_pilot_layout`: **LAYOUT_OK** (`1334x678` ve `840x650`, açık/koyu
    tema, tüm sekmeler).
- Bilinen sınırlar ve kalan kabul: statik HTML (JS çalıştırılmaz), kısmi tarama
  kapsamı, danışma amaçlı yaklaşık px, harici şema/zengin sonuç doğrulaması
  yok; gerçek Windows masaüstü ve canlı site/Google kabulü bu bulut ortamında
  **yapılmadı**.

## 2026-12-25 — Paket 3: Haftalık yerel eşik uyarıları ve teknik olay geçmişi

Dal: `paket-3-esik-uyarilari` (taban: `pilot-onceligi` @ `433ce5b`). Haftalık
performans penceresine kullanıcı isteğine bağlı (**varsayılan kapalı**) yerel
düşüş eşiği kuralları (GA4 Oturum, GSC Tıklama, AdSense Tahmini gelir) ve
tekrarsız teknik olay geçmişi (`HTTP değişti`, `Yeni bulgu`, `Artık gözlenmedi`)
eklendi. Yeni ağ/Google API çağrısı, arka plan polling, dış bildirim veya
ücretli bağımlılık yoktur.

- `analytics_tool/alerts.py`: eşik doğrulama (`0 < % <= 100`, boş = kapalı),
  yalnız `quality == "Tam"`, eşit/tamamlanmış dönem, `old > 0`, geçerli/eşdeğer
  para birimi ve profil kapsamı doğrulanmış düşüşler için olay üretimi; kısmi
  HTML, başarısız tarama, `None`/`bool`, kapsam dışı URL ve saat dilimsiz
  zaman damgalarından yanlış alarm üretilmez.
- `analytics_tool/tracking.py`: mevcut tablolara dokunmadan eklemeli
  `alert_rules` ve `alert_events` (`UNIQUE(profile, dedup_key)`) tabloları;
  `run_scan` sonunda ve pencere yenilemesinde yerel olay senkronizasyonu.
  Eski SQLite verileri ve yerel klasör aktarımı korunur.
- `analytics_tool/weekly_ui.py` ve `analytics_tool/appearance.py`: alt alanda
  kompakt **Değişiklik günlüğü** / **Uyarılar ve olay geçmişi** sekmeleri;
  TR/EN etiketler, açık/koyu tema uyumu ve temsili örnekte veritabanına
  dokunmadan ayrı sentetik olaylar.
- `tools/build_pilot.py`: `alerts.py` izin listesine eklendi.
- Bağımsız denetim düzeltmeleri (B1–B5, PR #6):
  - **B1 (eşleme kapsam izolasyonu):** `event_matches_profile` ile yeniden
    eşleşen Google mülklerinde eski mülkün eşik uyarıları `alert_events` ve
    `WeeklyWindow` gösteriminden filtrelenir; SQLite geçmiş kayıtları
    silinmez ve özel hesap kimlikleri (`properties/...`, `accounts/pub-...`)
    tabloda gösterilmez.
  - **B2 (kronolojik UTC ve çakışma güvenliği):** `extract_technical_events`
    URL başına geçerli UTC anına göre sıralar; aynı UTC anına düşen çakışan
    taramaları `technical_diff.timeline` gibi güvenle dışlar.
  - **B3 (tutarlı eşik doğrulaması):** `parse_threshold` metin ve sayısal
    girdilerde (`Decimal`/`float`/`int`) en fazla iki ondalık kuralını eşit
    uygular (`0.125`, `0.001`, `0.1 + 0.2` → `ValueError`); geçerli eşikler
    DB round-trip sonrası sessizce `None` olmaz ve `_fmt_pct`/`_fmt_num`
    `-0`/`-0%` üretmez.
  - **B4 (`weekly_ui.py` / `overview_ui.py` / `appearance.py`):** kayıt
    durum mesajları EN çevrilir (`Uyarılar zaten kayıtlı.`,
    `<N> yeni yerel uyarı kaydedildi.`); tarih değişiminde ve düşüş yokken
    bayat `alert_status` temizlenir; `save_alert_rules` ikinci korumasız DB
    okuması yerine dönüş değerini kullanır; açık `WeeklyWindow`
    `show_weekly()` ile öne gelince yerel olayları ağ çağrısı olmadan
    yeniler; profil yokken veya temsili modda tüm kural kontrolleri pasiftir.
  - **B5 (doğrudan çağrı ve bozuk SQLite savunması):** `evaluate_weekly_alerts`
    doğrulanmış `Decimal` değerlerle hesaplar; `_parse_enabled` ile `"false"`
    ve `"0"` metinleri opt-in açmaz; bozuk `status=bool`, eksik/hatalı
    `issues` ve UTC `OverflowError` tarihleri güvenle atlanır; Google kaynak
    kimliği biçimi (`properties/[0-9]+`, `accounts/pub-[0-9]+`, alan adı/SC
    kapsamı ve HTTP URL) doğrulanır.
- Doğrulama (çevrimdışı ve Linux Xvfb Tk):
  - `tests.test_alerts`, `tests.test_weekly`, `tests.test_tracking`,
    `tests.test_technical_diff`, `tests.test_local_transfer`,
    `tests.test_appearance`: **54/54 OK** (4,821 sn; B1–B5 regresyonları,
    manifest, SHA256 ve izole ZIP içe aktarma testi dahil).
  - `check_pilot_layout`: **LAYOUT_OK** (`1334x678` ve `840x650`, açık/koyu
    tema, tüm sekmeler).
  - İlk Paket 3 koşusunda (`f43c362`) `WeeklyWindow` Tab 2 (`Uyarılar ve olay
    geçmişi`): **WEEKLY_ALL_OK** (`1334x678` ve `840x650`, açık/koyu tema).
- Gerçek Windows masaüstü ve canlı Google OAuth/API kabulü bu bulut ortamında
  **yapılmadı**.

Takip geçmişinde iki UTC kaydının teknik karşılaştırması ve yerel Markdown
çıktısı eklendi. Yeni gözlemler mevcut JSON içinde başlıkları, meta verileri,
canonical, robots ve kelime sayısını saklar. Eski teknik SEO denetimi
(`SiteHealth.Page`) `<template>` içi davranışıyla aynen korunur; karşılaştırma
kanıtı ise `<template>` dışında ayrı ayrıştırılır ve belge sınırı
doğrulanamıyorsa kısmi HTML alanları bilinmiyor bırakılır. Karşılaştırma raporu
eşdeğer boş temsilleri (`""`/`[]`/`()`) alan semantiğine göre eşit sayar,
`None` (bilinmiyor) ile gerçek boş/`0` değerlerini ayırır ve tuple/list
sıralarını normalize eder. Eski SQLite kayıtları korunur.

İlk koşuda SiteHealth 17/17, uygulama 178/179 geçti (izole paket alt süreci
geçici Tkinter yoluna erişemediği için). Bağımsız denetim düzeltmelerinden
sonra kalıcı sistem Tkinter ortamında hedefli paket (`test_technical_diff`,
`test_technical`, `test_tracking`, `test_pilot_completion`, `test_appearance`)
39/39 geçti (iki yeni regresyon testi, paket manifesti ve izole ZIP içe
aktarma testi dahil). Windows ve canlı servis kabulü henüz yapılmadı.

2026-12-21 — ilk Python birleşim adayı.

## Doğrulama

- Upstream çevrimdışı taban: SiteHealth 17, GMetrics Desk 12 test, tamamı geçti.
- Birleşik yerel test: 17 SiteHealth + 12 metrik + 12 yeni test = 41 başarılı.
- Python compileall ve CLI --version / --help başarılı.
- Görsel Tk penceresi burada doğrulanamadı: ekran sunucusu başlatılamadı.
- OAuth, gerçek Google verileri, gerçek Windows, Excel ve canlı internet sitesi
  testi yapılmadı; kullanıcı kabulü ve bağımsız denetim bekliyor.

## Bilinen sınırlar

- İlk sürüm ortak pencere, iki sekme ve temel köprüdür; birleşik URL tablosu,
  tarihçe, yeni API'ler, tam yerelleştirme ve genel tasarım sonraki aşamalardır.
- SC tam URL'leri aktarılır; GA göreli yolları için alan adı tahmin edilmez.
- Son teknik denetim ile Google raporları farklı sitelere/dönemlere ait olabilir;
  birleşik çıktı bunu belirtir.
- Sağlık motoru statik HTML değerlendirir, JS çalıştırmaz. Hız skoru gerçek
  kullanıcı metriği değildir. Policy Risk sezgiseldir.
- OAuth, yerel token depolama ve önceki Google rapor mantığı korunmuştur;
  güvenlik ve veri doğruluğu kapsamlı bağımsız denetimden geçmelidir.
- Metrivue etiketi bir sürüm/kabul iddiası değildir.


## 2026-12-21 — Trafik kaybını incele pilot teslimi

Dal: `pilot-onceligi`. Uzun vadeli ROADMAP değiştirilmedi.

- Kullanıcıya görünen yeni başlangıç sekmesi: iki Search Console sayfa CSV'si,
  beyan edilen mülk, eşit/çakışmayan tarih aralıkları ve filtre onayı.
- Tam URL karşılaştırması; bilinen kayıplar sıralı, eksik değerler bilinmiyor.
- En büyük bilinen kayıp için SiteHealth'in ağ ve indeks sinyalleri,
  yerel tam-URL tarama geçmişi ve önceki kayıt ile fark. HTTP kodu yönlendirme
  sonrası son yanıtı gösterir. Teknik bulgular neden-sonuç iddiası değildir.
- Temsili CSV örneği GUI düğmesinde ve `python metrivue.py --traffic-demo`
  girişinde aynı çekirdekten üretilir; temsili teknik yanıt ağ isteği yapmaz
  ve geçmişe yazılmaz.

### Bu teslimde gerçekten çalıştırılanlar

- Odaklı değişen akış: 5/5 başarılı.
- Teslimde iki paket birer kez: SiteHealth 17/17, metrik+köprü+pilot 29/29;
  toplam 46/46 başarılı.
- Uygulama girişinden `--traffic-demo` bir kez başarılı. Tam çıktı:
  [trafik_sonuc_TEMSILI.txt](../examples/trafik_sonuc_TEMSILI.txt).
  İlk URL 1200 → 700, -500; 100 → 0 kaybı -100; eksik kayıtlar bilinmiyor.
- GUI başlatma bir kez denendi: `TclError: no display name and no $DISPLAY
  environment variable`. Görsel ve etkileşimli Tk kabulü yapılamadı.
  Ekran ortamı kurma tekrarı veya CI başlatılmadı.

### Kalan gerçek engel

Gerçek Windows ekranında, gerçek Search Console sayfa CSV'leriyle ve gerçek
siteye ait teknik geçmiş varsa elle inceleme karşılaştırması yapılmadı.
Google hesabı bağlanmadı; gerçek site taraması ve geçmiş kayıt doğrulanmadı.
CSV'nin gerçek dönem/filtreleri dosyanın kendisinden doğrulanamaz; kullanıcı
onayı ve URL kapsamı kontrolü vardır. Bir sonraki karar bu gerçek vakaya bağlıdır.

## 2026-12-21 — Ortak site yönetimi (pilot kabulü bekliyor)

Kullanıcı bilgisayar başında olmadığı için gerçek trafik vakasının kabulü
ertelendi; uzun vadeli planın site yönetimi adımına geçildi.

- Üst site seçici; yerel profil ekle/düzenle/sil ve son seçimi hatırlama.
- Başlangıç URL'si, isteğe bağlı Search Console mülkü, GA4 ID, AdSense hesap ve
  alan adı açık kullanıcı eşleştirmesi. Yalnızca Google'ın döndürdüğü birebir
  kimliklere bağlanır; eşleşme yoksa ilgili kaynak seçilmez, tüm hesaba düşülmez.
- Site değişince Site Sağlığı URL'si ve pilot mülkü ayarlanır, ekrandaki eski
  veri temizlenir; kayıtlı geçmiş/rapor dosyaları silinmez. Manuel mod önceki
  kullanımı korur. Aktif tarama/rapor sırasında geçiş engellenir.
- Profil dosyası atomik olarak yerelde yazılır ve Git'ten hariç tutulur.
- Odaklı site profili testleri 5/5; teslimde iki paket birer kez:
  SiteHealth 17/17, metrik/pilot/profil 34/34, toplam 51/51.
- Yeni GUI ortamı, CI veya gerçek Google bağlantısı açılmadı; Windows'ta
  etkileşimli site seçimi ve gerçek kaynak listesinden eşleştirme doğrulanmadı.
  Gerçek trafik CSV vakası ve gerçek tarama geçmişi hâlâ kabul bekliyor.

Sıradaki geliştirme: ortak site profili üzerinde URL bazlı birleşik tablo;
kaynak ve dönem kapsamı açık etiketlenmeli, tahmini eşleştirme kullanılmamalı.

## 2026-12-21 — Birleşik sayfa analizi

- Yeni Sayfa Analizi sekmesi: seçili profil ve tarih aralığı için üç bağımsız
  Google kaynağı + tam URL'ye ait yerel teknik tarama. Kullanıcı açıkça
  "Sayfaları getir" demeden Google sorgusu yapılmaz.
- GA4: `pageLocation` / `screenPageViews` (tüm trafik); GSC: `page`, web araması
  tıklama/gösterim/CTR/sıra; AdSense: `PAGE_URL` / `ESTIMATED_EARNINGS`, yalnız
  seçili site filtresiyle. Para birimi yanıt başlığından gelir; AdSense
  tahmini geliri GA geliriyle toplanmaz. Mevcut 33 rapora dokunulmadı.
- Tam URL eşleşmesi; mobil/sorgulu adresler ve farklı hostlar ayrı,
  yinelenen veya kapsam dışı satırlar atılır. Eksik veri bilinmiyor olarak
  kalır; kaynak hataları diğer kaynakları engellemez. Sorgu başına 5.000
  satır; kapsamın tam olduğu veya farklı kaynakların aynı saat dilimiyle
  ölçtüğü iddia edilmez.
- Teknik sonuçlar önceki pilot geçmişinden okunur, zaman açık gösterilir;
  seçilen URL için isteğe bağlı tekil SiteHealth denetimi yapılabilir.
  Temsili örnek canlı istek yapmaz veya geçmişe kaydedilmez.
- Odaklı değişen akış: 5/5. Teslim paketleri birer kez: SiteHealth 17/17,
  metrik/pilot/profil/sayfa analizi 39/39, toplam 56/56.
- `python metrivue.py --page-demo` bir kez çalıştırıldı; çıktı:
  [sayfa_analizi_TEMSILI.txt](../examples/sayfa_analizi_TEMSILI.txt).
- Windows GUI, gerçek hesap izin/uyumlulukları, gerçek site ve geçmiş
  kabulü henüz yapılmadı. Yeni GUI ortamı veya CI açılmadı.

Resmi kaynaklar: [GA4 API şeması](https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema),
[GSC Search Analytics](https://developers.google.com/webmaster-tools/v1/searchanalytics),
[AdSense boyutları](https://developers.google.com/adsense/management/reference/rest/v2/Dimension),
[AdSense raporları](https://developers.google.com/adsense/management/reference/rest/v2/accounts.reports/generate).

Sonraki adım: AdSense resmi politika sorunları ve genişletilmiş yayıncı raporları;
gerçek Blogger kabulü ayrıca bekliyor.

## 2026-12-21 — AdSense Merkezi

- Yeni sekme, seçili siteye ait resmî politika kayıtlarını (Google işlemi,
  konu, ilk/son tespit, uyarı tarihi ve etkilenen istekler) yerel SiteHealth
  risk değerlendirmesinden ayrı gösterir. Hesap düzeyindeki liste yalnız
  başlangıç hostu veya AdSense alan adı tam eşleşen kayıtlara süzülür;
  en fazla 10 sayfa okunur. Boş liste güvence değildir.
- Trafik kaynağı, tarayıcı ve işletim sistemi için tahmini gelir raporları;
  tüm sorgularda seçili site filtresi. Her kaynak ayrı hata durumuna sahiptir.
  Mevcut 33 rapor değiştirilmedi.
- Önceki eşit uzunluktaki dönem ile doğrudan gelir toplamı karşılaştırması;
  en az %30 düşüşte ekranda uyarı. Farklı/eksik para birimi, eksik veri veya
  API uyarısı varsa karşılaştırma güvenilir kabul edilmez. Sıfır önceki değer
  yüzde değişim üretmez. Otomatik bildirim veya nedensellik iddiası yok.
- Temsili çıktı: [adsense_merkezi_TEMSILI.txt](../examples/adsense_merkezi_TEMSILI.txt).
  Odaklı test 5/5; iki teslim paketi birer kez (17/17 ve 44/44), toplam 61/61.
- Gerçek Google hesabı, rapor boyutu uyumluluğu, politika erişimi, Windows GUI,
  gerçek Blogger vakası ve teknik geçmiş kabulü henüz yapılmadı.
  CI çalıştırılmadı; yeni GUI ortamı kurulmadı.

Resmî kaynaklar: [Politika listesi](https://developers.google.com/adsense/management/reference/rest/v2/accounts.policyIssues/list),
[politika şeması](https://developers.google.com/adsense/management/reference/rest/v2/accounts.policyIssues),
[rapor boyutları](https://developers.google.com/adsense/management/reference/rest/v2/Dimension).

Sonraki geliştirme: sitemap ve teknik SEO önceliklendirme, kırık bağlantı ve
yönlendirme kontrolü; gerçek hesap kabulünden bağımsız olarak ilerlenebilir.

## 2026-12-21 — Teknik SEO

- Ayrı Teknik SEO sekmesi: seçili site profili veya manuel URL ile robots.txt
  sitemap bildirimi, /sitemap.xml, iç içe sitemap index ve gzip desteği.
  Başlangıç URL'si her zaman seçilebilir; farklı hostlar kapsam dışında.
- Kullanıcı seçimiyle toplu statik HTML denetimi: HTTP, yönlendirme zinciri
  ve döngüleri, canonical/title/description/H1/noindex sinyalleri, iç bağlantı
  sonuçları. 404/410 kırık olarak; engellenen, erişilemeyen veya taranmayan
  hedefler bilinmiyor olarak gösterilir. Dış bağlantılar ve JS kapsam dışı.
- Ayarlanabilir istek bütçesi (varsayılan 100), bekleme (varsayılan 0,5 sn),
  iptal, işlem içi URL önbelleği ve boyut sınırı. Robots değerlendirmesi
  stdlib robotparser ile yaklaşıktır; Googlebot davranışı iddia edilmez.
- Bulgular sezgisel önem düzeyine göre sıralanır; gerçek Sayfa Analizi
  yüklüyse aynı profil ve tam URL için tıklama/gelir değerleri de kullanılır.
  Teknik tarama zamanı ayrı, temsili metrikler kullanılmaz.
- Örnek: [teknik_seo_TEMSILI.txt](../examples/teknik_seo_TEMSILI.txt).
  Odaklı test 5/5. İlk çalıştırmada kapsam dışı sitemap sayısına ilişkin
  durum mesajı eksikti; giderildi. SiteHealth 17/17, etkilenen paket
  düzeltme sonrası 49/49; toplam 66/66. CI başlatılmadı.
- Gerçek Windows ekranı, canlı site taraması veya Google hesabı ile kabul
  yapılmadı. Önceki gerçek pilot/teknik geçmiş kabulü de açık.

Sonraki geliştirme: teknik bulgular, trafik ve gelir değişimlerini birleştiren
genel bakış ve paylaşılabilir yerel raporlama. Otomatik zamanlama ayrı adım.

## 2026-12-21 — Genel Bakış, iyileştirme fırsatları ve rapor kütüphanesi

- Seçili profilin yüklenmiş gerçek CSV, sayfa, AdSense, Teknik SEO ve
  SiteHealth sonuçları tek yerel görünümde. Ek ağ isteği yok; profil
  değişiminde temizlenir, temsili sonuçlar gerçek görünümün dışında tutulur.
  CSV kapsam/tarih ve sayfa dönemi yükleme anında saklanır, giriş alanlarının
  sonraki değişimi eski verinin dönemini değiştirmez.
- Öncelikli eylemler: resmî AdSense kayıtları, güvenilir en az %30 gelir
  düşüşü, tıklama kaybı, teknik sorunlar, düşük CTR fırsatları
  (>=100 gösterim, <=%2 CTR, ortalama sıra 4–20; sezgisel).
  Tam URL'deki mevcut teknik kanıt tarama zamanı ile gösterilir,
  kesin nedensellik kurulmaz. Öncelik/URL/bulgu filtresi ve kaynak sekmesine
  geçiş. İlk 300 filtre sonucu ekranda; tüm eylemler raporda.
- Yerel Markdown + bağımsız HTML dışa aktarımı, benzersiz dosya isimleri,
  kaynak dönemleri, mevcut satırlar ve eylem listesi; güvenilmeyen metinler
  HTML/Markdown için kaçışlanır. Rapor kütüphanesi klasörü ve AI analiz
  sorusunu panoya kopyalama. Otomatik gönderim veya ücretli servis yok.
  Eski 33 raporun ayrı dışa aktarımı korunur.
- Temsili [Markdown](../examples/genel_bakis_TEMSILI.md) ve
  [HTML](../examples/genel_bakis_TEMSILI.html). Odaklı 5/5; iki teslim
  paketi birer kez: SiteHealth 17/17, diğer 54/54, toplam 71/71.
- Windows GUI, gerçek Google hesabı, canlı Blogger ve gerçek teknik
  geçmiş kabulü yapılmadı. CI açılmadı.

- Windows için `baslat.bat` Python/Tkinter ön kontrolü ve hata mesajlı
  başlatma; `kur.bat` artık isteğe bağlı Google kurulum hatasında başarılı
  mesajı vermez. [Pilot adımları](PILOT.md) hazır. BAT dosyaları gerçek
  Windows'ta çalıştırılmadı; bu son değişiklik yalnız başlatıcı ve belge.

Sonraki adım: yerel zamanlama ve tarihsel rapor karşılaştırması;
gerçek Windows/Google kabulü kullanıcı bilgisayara geçtiğinde.

## 2026-12-21 — Takip ve Geçmiş

- Ayrı sekme: seçili profile ait aynı-host tam URL takibi. Manuel tarama veya
  kullanıcı onaylı, SQLite'ta saklanan plan (varsayılan 24 saat); uygulama
  açıkken tüm mevcut profillerin etkin planları sırayla çalışır. Gecikmiş
  plandan tek çalışma alınır, diğer kaçırılan çalışmalar kuyruğa eklenmez.
  İstek bütçesi, bekleme ve iptal; uygulama içi sonuç bildirimi.
- Planlı takip sayfa düzeyi HTTP/HTML kontrolüdür; bağlantı hedeflerine yeni
  istek yapmaz. Gerçek tam URL gözlemleri yerel profile göre ayrılır;
  son iki gözlemde HTTP değişimi, yeni ve artık gözlenmeyen bulgular veya
  bilinmiyor. Başarısız/HTML incelenmemiş sonuç çözüm kanıtı değildir.
- Gerçek GSC CSV'lerinden bilinen URL tıklamaları ve AdSense doğrudan site
  toplamları tarih aralığıyla açıkça kaydedilebilir; CSV filtre adı kullanıcı
  beyanı, para birimleri ayrı seriler. Temsili veri, eksik ve uyarılı AdSense
  değerleri saklanmaz. Aynı kaynak/URL/filtre/dönem/birim tekrar alınırsa
  son bilinen değer güncellenir. Grafikte son 30 ayrı gözlem sıralı gösterilir;
  takvim uzaklığı ölçeklenmez. Geçmiş tabloları da yereldir.
- [Temsili çıktı](../examples/takip_TEMSILI.txt) ve üç yerel grafik örneği;
  canlı istek veya kişisel veri kaydı yok.
- Odaklı 5/5. Önceki ilk çalıştırmada CLI demo metninin kaçış hatası
  giderildi; SiteHealth 17/17, etkilenen paket düzeltme sonrası 59/59;
  toplam 76/76. CI başlatılmadı. Son küçük UI değişikliği modal açıkken
  plan tetiklemeyi engeller; fiziksel GUI doğrulaması yapılmadı.
- Gerçek Windows, çalışma süresi/timer davranışı, Google/Blogspot ve gerçek
  geçmiş kabulü yapılmadı. Kapalı uygulama için servis veya işletim sistemi
  zamanlayıcısı eklenmedi. Ücretli servis yok.

Sıradaki adım: gerçek pilot kabulünü tamamlamak, arayüzü kullanım sırasında
sadeleştirmek ve yalnız gerekirse dağıtım paketi hazırlamak.

## 2026-12-21 — Ortak görünüm, dil önizlemesi ve Windows pilot paketi

- Üst çubukta site yönetimi, tek Google bağlantısı, TR/EN (beta) seçimi ve
  tek açık/koyu tema düğmesi. Sekmeler iş akışı sırasına göre kısaltıldı;
  önceki pilot açılışı korundu. Metrik kaynakları iki satıra ayrıldı,
  dışa aktarım düğmeleri ayrı sıraya taşındı.
- Ortak ttk/Tk renk paleti, metrik artış/azalış ve teknik uyarı renkleri,
  Site Sağlığı gömülü paneli ve takip grafikleri; yerel `ui_settings.json`
  ile seçimler hatırlanır. Standalone SiteHealth tema/CLI korunur.
  İşletim sistemi diyalogları kendi temasını kullanabilir.
- İngilizce önizleme: sekmeler, temel kontroller ve eşleşen tablo başlıkları;
  Türkçe Site Sağlığı kontrol metinleri. Dinamik mesajlar, özgün bulgular,
  rapor adları ve bazı seçim değerleri henüz tam çevrilmedi. API kimlikleri
  ve eski 33 raporun veri/çıktı şeması değiştirilmedi.
- `tools/build_pilot.py` açık dosya listesiyle deterministik kaynak ZIP
  oluşturur, SHA256 manifesti içerir. Gizli dosya/yerel veri dışarıda;
  EXE değil, Python/Tkinter gereklidir. Yerelde ZIP oluşturuldu ve
  test paketi içindeki manifest/tekrarlanabilirlik kontrolleri geçti.
  Git deposuna dağıtım ikilisi eklenmedi; CI veya ücretli servis açılmadı.
- Odaklı 4/4; SiteHealth 17/17, diğer paket 63/63 (son UI ayarlarına göre
  güncellendi), toplam 80/80. Gerçek Windows ekranı, koyu tema etkileşimi,
  İngilizce ekran, BAT başlatıcı ve Google/Blogger kabulü yapılmadı.

Sonraki adım: [gerçek kullanıcı pilotu](PILOT.md), ardından gözlemlenen
arayüz ve kullanım sorunlarını gidermek. Yeni kapsamı gerçek pilot olmadan
gereksiz genişletmeyin.

## 2026-12-21 — Claude pilot engelleri düzeltmesi

Bağımsız Claude incelemesi `b10834e` sürümünün Linux sanal ekranında
`unknown option "-selectbackground"` ile açılmadığını bildirdi.
Yeni kapsam açmak yerine somut engeller düzeltildi.

- ttk giriş bileşenleri klasik Tk renk ayarından ayrıldı; Treeview etiketleri
  özel durumda korunuyor. ttk.Entry/Combobox'ın klasik Entry'den türediği
  bu ortamda da doğrulandı. Gerçek pencere açan regresyon testi eklendi;
  bu ortamda DISPLAY/Xvfb bulunmadığı için atlandı. Claude'un gerçek Linux
  açılış testi yeni commit üzerinde tekrar yapılmalı; Windows kabulü açık.
- 33 raporda eksik dönem satırı/sayı bilinmiyor kalır, yüzde değişim
  hesaplanmaz. Gerçek açıkça dönmüş sıfır korunur. GA ayrımları/AD+GA
  birleşiminde eksik değer sıfır yapılmaz; tüm hesap AdSense ile birleşik
  site trafiği oranı engellenir. CSV'de formül başlangıçları kaçışlanır ve
  dosya yazma hatası gösterilir.
- Search Console seçiliyse "Son N gün" aralığı aynı uzunlukla dört gün
  geriden, "Bu ay" tamamlanmış günlerle biter; güncel özel/dün/bugün
  aralığı açık mesajla reddedilir. GA/AdSense ile ortak dönem değişmez,
  önceki dönem yeniden hesaplanır. GSC sorgusunda dataState=final açıkça
  belirtilir; dört gün güvenlik payıdır, tüm satırların mevcut olduğunun
  garantisi değildir. Sayfa Analizi'nde yakın günler için GSC verisi
  bilinmiyor kalır ve nedeni belirtilir.
- Profil dosyası v2: aynı başlangıç URL'sinde ad veya Google eşleşmesi
  düzenlendiğinde teknik geçmiş ve takip planı aynı kimlikle saklanır.
  Eski v1 profil kimliği korunur; önceki metrikler orijinal GSC/AdSense
  eşleşmesine göre bölünür. Farklı başlangıç URL'si yeni takip kimliği;
  eski dosyalar silinmez. Başarısız tarama, son geçerli gözlemle sonraki
  geçerli gözlemin karşılaştırmasını engellemez; kaynak zamanı gösterilir.
- OAuth tarayıcı dönüşü 180 saniye ile sınırlandırıldı, token yenileme
  isteğinde 30 saniye zaman aşımı. Gerçek Google oturumu denenmedi.
- Türkçe büyük İ içeren "En İyi Sayfalar" CSV başlığı, Windows CRLF BAT
  dosyaları ve checkout özniteliği düzeltildi. Blogger URL farkları bilinçli
  olarak birleştirilmedi; gerçek kullanımda canonical kapsamı doğrulanmalı.
- Odaklı 8 testten 7 geçti, gerçek Tk testi ekransız ortamda atlandı.
  İki teslim paketi birer kez: SiteHealth 17/17; diğer 70 başarılı + 1
  ekran testi atlandı. Son eklenen OAuth zaman aşımı regresyonu ayrıca geçti.
  Toplam 88 başarılı, 1 atlanan test. CI açılmadı.
- Küçük ekran yerleşiminin gerçek Windows kabulü ve sekmelerin yeniden
  gruplanması sonraki pilot geri bildirimine bırakıldı. Gerçek CSV, Google
  hesabı, canlı Blogger ve gerçek geçmiş sonuçları henüz doğrulanmadı.

Resmî GSC sorgu şeması:
https://developers.google.com/webmaster-tools/v1/searchanalytics/query
OAuth callback zaman aşımı:
https://googleapis.dev/python/google-auth-oauthlib/latest/reference/google_auth_oauthlib.flow.html

## 2026-12-21 — Dot son denetimi sonrası pilot engelleri

Dot, 41a8465 üzerinde çekirdek birleşim amacını doğruladı; gerçek
Windows/Google kabulü henüz yapılmadı. Claude aynı commit'i Linux
1366×768 sanal ekranda açtı; site yönetimi, TR/EN, açık/koyu tema ve
yeniden açılış başarılıydı. Bu yeni sürüm için görsel kabul iddiası yok.

- MV-01: GA4 kısıtlı metrikleri bilinmiyor olarak işaretler, yetki notunu
  gösterir, yapay sıfır ve buna dayalı yüzde üretmez. GA4 örnekleme,
  eşikleme ve satır kaybı ile AdSense API uyarıları/satır sınırı
  ekranda, Markdown ve notlu CSV'de belirtilir; eksik karşılaştırma
  yüzdesi bastırılır.
- MV-02/MV-07: Eski Markdown raporu çakışmada başka dosya oluşturur,
  dış metni HTML/Markdown kaçışlar; önceki raporu ezmez.
- MV-03: AdSense Merkezi bitiş tarihini UTC gününden en az üç gün
  önce ister; yakın günlerde sahte düşüş ve geçmiş kaydı oluşmaz.
  Bu güvenlik payı verinin kesinleştiğine dair garanti değildir.
  Eski AdSense raporlarında yakın dönem değerleri notlu, değişim boş.
- MV-04: AD+GA günlük ham metrikler korunur; doğrulanmış kapsam ve
  saat dilimi olmadan gelir/oturum oranı gösterilmez.
- MV-05/MV-06: Pilot dosyalarını özel, senkronlanmayan klasörde tut;
  sekme düzeni ve geçmiş kapsamı bir gerçek pilot sonrası değerlendirilecek.

Odaklı sentetik testler 6/6 geçti. Mevcut iki test paketi teslimde birer
kez: SiteHealth 17/17, diğer 77 başarılı + 1 gerçek Tk testi ekransız
ortamda atlandı; toplam 94 başarılı. Yeni CI veya tekrar denetim yok.
Gerçek Windows, OAuth/Google izinleri, canlı Blogger ve gerçek tarama
geçmişi doğrulanmadı. Sıradaki iş yalnız kullanıcının kendi Blogger
profilinde gerçek pilot kabulü; dış pilot ve main bekler.

Resmî kaynaklar:
https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/ResponseMetaData
https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/MetricMetadata
https://support.google.com/adsense/answer/88182?hl=tr

## Windows taşınabilir pilot paketi

Kullanıcı Python kurulu olmayan Windows bilgisayarda deneyecek. PyInstaller
Windows x64 tek klasör paketi: EXE ve _internal birlikte tutulmalı.
Gömülü örnekler ve Google istemci kütüphaneleri, ayrı yazılabilir yerel
ayar/token konumu (EXE'nin yanındaki klasör), eksik kütüphanede pip
çalıştırmama. Windows runner paket kontrolü çevrimdışı örnek CSV,
Google keşif belgeleri ve Tk başlangıcını sınar; gerçek Windows kullanıcı
kabulü ve OAuth/Google verileri hâlâ bekler. Ana dala birleşim yok.

Windows runner derlemesi fdfeab1 başarılı: temsili CSV, Google istemci keşif belgeleri ve Tk açılışı kontrol edildi. Artifact 17477744157; aynı ZIP SHA-256 doğrulamasıyla [GitHub Releases pilot ön sürümüne](https://github.com/cisey/metrivue/releases/tag/pilot-windows-fdfeab1) başarıyla aktarıldı. Ana dal ve gerçek Google/Windows kullanıcı kabulü değişmedi.

## 2026-12-22 — Kullanıcının gerçek Windows pilot geri bildirimi

Kullanıcı Windows x64 EXE'yi açtı, Blogger sitemap keşfini yaptı ve seçili
makale URL'sini denetledi (HTTP 200, iki bulgu, kırık bağlantı 0, 16 istek).
Ekran üstünde Google bağlı yazısı görüldü, ancak gerçek metrik sonuçlarının
Google panelleriyle karşılaştırıldığı doğrulanmadı. Hürriyet/Wikipedia için
yerel sertifika doğrulama hataları görüldü; sitelerin gerçekten sertifika
sorunu olduğu kanıtı değil. TLS doğrulaması korunuyor.

Teknik SEO'da gerçek ilerleme çubuğu: toplamı belirsiz keşif ve tek URL
denetiminde hareketli gösterge, çoklu URL'de işlenen/toplam URL; ağ
istek sayacı ve bütçe canlı güncellenir. Hata veya iptalde animasyon durur;
iptalde kısmi sonuç korunur. SiteHealth erişilemeyen sayfada hız puanını
0 ve AdSense'i yok göstermiyor, ikisini de ölçülemedi gösteriyor.

Değişen akış: 7 Teknik SEO testi ve 1 SiteHealth bağlantı hatası testi geçti.
İki teslim paketi birer kez: 17/17 SiteHealth; 79 başarılı + 1 ekran
testi atlandı (toplam 96 başarılı). Windows paketi yayınlanması için
tek derleme ve çevrimdışı paket kontrolü; gerçek Google metrik testi yok.


## 2026-12-22 — Gerçek pilot geri bildirimleri: kullanım ve raporlar

- Kullanıcı ekranında Google kaynak listesi (3 GA4, 3 Search Console, 1
  AdSense hesabı) ve gerçek Metrikler tablosu görüldü; pilot raporunda 32
  tablo sonuç, reklam birimi kırılımında Google boyut uyumsuzluğu vardı.
  Gerçek panel değerleriyle birebir karşılaştırma henüz yapılmadı.
- Beş ana sekme, varsayılan Genel Bakış ve önceki sekmelerin tüm işlevleri
  alt bölümlerde. Sayfa bağlantıları yeni sekme düzeninde doğru bölümü açar.
  Metrik/URL metinleri sola, dönem ve diğer sayısal değerler başlıklarıyla
  aynı hizada ortalanır. Google mülkleri üst site listesinde görünür;
  seçilen Search Console mülküyle yeni profil önerilir, GA4 ve AdSense
  adları gösterilir; kullanıcı onayı gerekir.
- Markdown'da 200 satır kesintisi kaldırıldı; API'den dönen satırlar
  korunur. Para birimi bilgisi ve gerçek API uyarısı rapora eklenir;
  parasal karşılaştırmada doğrulanamayan kur/birim eşleşmesi boş kalır.
  Reklam birimi boyutu hatasında aynı site filtresiyle AD_UNIT_ID denenir;
  başarısızsa hata açıkça belirtilir, tüm hesap kapsamına geçilmez.
  GA4 kanal ayrımı bot tespiti değildir; ayrı sorgu toplamı farkı notlanır.
  Mevcut erişilebilir HTTPS SC mülkü aynı önekte HTTP'ye tercih edilir;
  farklı mülk veya kaydedilmiş profil otomatik değiştirilmez.
- Odaklı 6/6, SiteHealth 17/17, diğer paket 85/86 (1 gerçek Tk testi
  ekransız ortamda atlandı). Bu revizyonun gerçek Windows ve Google
  hesabıyla kabulü, Google reklam birimi alternatifinin çalışması ve
  gerçek tarama geçmişi doğrulanmadı. Main dalına alınmadı.


## 2026-12-22 — Doğrudan Google trafik karşılaştırması ve yerel oturum

- Trafik kaybı bölümünde iki giriş yolu: Google API (onaylı profil mülkü)
  ve eski çevrimdışı CSV. Varsayılan ardışık iki 28 günlük tamamlanmış dönem,
  özelleştirilebilir; web/final, en fazla 5.000 satır/dönem, iki sorgu.
  Eksik satır sıfır değildir; ikinci sorgu başarısızsa karşılaştırma yok.
  API kaynak/dönem bilgisi Genel Bakış ve Takip'e ayrı kaynak olarak geçer.
- Eksik OAuth dosyasında dosya seçici; masaüstü JSON biçimi ve Google HTTPS
  uç noktaları kontrol edilir. Web JSON'u kabul edilmez. Yerel oturum silme
  yalnız token.json ve ekrandaki Google sonuçlarını temizler; OAuth istemci
  JSON'u, kaydedilmiş raporlar, tarama geçmişi, tarayıcı oturumu ve Google
  izinleri değişmez. Özel dosyalar pakete eklenmez.
- Odaklı 5/5, teslimde SiteHealth 17/17 ve diğer paket 90 başarılı + 1
  gerçek Tk testi ekransız ortamda atlandı. Eski temsili CSV komutu başarılı.
  Gerçek Google API karşılaştırması, gerçek Windows kullanıcı kabulü ve
  gerçek geçmiş henüz doğrulanmadı. Main dalına birleştirme yok.


## 2026-12-22 — Konsolsuz Windows açılışı

- Aynı PyInstaller koleksiyonunda grafik arayüz için konsolsuz
  Metrivue.exe ve komut satırı için Metrivue-CLI.exe; ortak _internal.
- Yerel, sınırlı dönen diagnostics/metrivue.log: başlangıç/kapanış,
  iş parçacığı/Tk hataları ve Google bağlantı/rapor hatalarının türü ile kod
  konumu; ham stdout/stderr, OAuth URL, API yanıtı ve istisna metni toplanmaz.
  Yazılamayan kayıt klasörü açılışı engellemez; kayıt dışa gönderilmez.
- CI her iki PE alt sistemini ve konsolsuz başlangıç kontrolü ile CLI
  temsili çıktısını sınar; oluşan kayıtlar ZIP'e konmaz.
- Odaklı 3/3, SiteHealth 17/17, diğer paket 93 başarılı + 1 ekran testi
  ekransız ortamda atlandı. Gerçek kullanıcının Windows açılışı ve canlı
  Google hesabı henüz doğrulanmadı. Main dalına birleştirme yok.

 
## 2026-12-22 — Google dizin sorgusu ve denetim görünümü
 
- Trafik kaybı ve sayfa performansında seçilen tam URL için tek tıklamayla
  Search Console URL Inspection; yalnız erişilebilir açık profil mülkü ve
  kapsam içi URL, mevcut readonly izni. Otomatik/toplu istek ve indeksleme
  talebi yok; yeniden deneme yok. Son tarama, kapsam, değerlendirme,
  canonical ve erişim durumları ayrı; eksik alan bilinmiyor.
- Aynı mülk/tam URL için son başarılı oturum içi dizin kaydı Genel Bakış
  Markdown/HTML ve trafik kaybı kanıtında gösterilir. Tarih ayrı, canlı
  test veya kesin nedensellik iddiası yok. Oturum silince ve yeniden
  bağlanınca kayıtlar temizlenir; diskte yeni dizin geçmişi yok.
- Trafik kaybında seçili satır denetlenebilir (en büyük kayıp varsayılan);
  sayfa performansında ilerleme göstergesi ve başlık/değer hizası.
- Tek sayfa SiteHealth'in yaygın bulgularına Türkçe ekran, pano ve TXT
  sunumu; dil değişince mevcut sonuç güncellenir. Ham CLI/JSON değişmez;
  nadir bulgular ve ham hata ayrıntıları İngilizce kalabilir.
- Odaklı 5/5; teslimde paketler birer kez: SiteHealth 17/17, diğer
  98 başarılı + 1 gerçek Tk testi ekransız ortamda atlandı. Gerçek Google
  indeks cevabı ve yeni Windows kullanıcı kabulü yapılmadı. Main değişmedi.
 
Resmî referanslar:
https://developers.google.com/webmaster-tools/v1/urlInspection.index/inspect
https://developers.google.com/webmaster-tools/v1/urlInspection.index/UrlInspectionResult
https://developers.google.com/webmaster-tools/limits


## 2026-12-22 — Genel Bakış dönem grafikleri ve öncelikler

- Mevcut Genel Bakış üzerinde ayrı Search Console ve AdSense karşılaştırma
  grafikleri. GSC yalnız iki dönemde de değer bulunan tam URL'leri toplar;
  brüt kayıp, artış, eksik URL sayısı, net fark ve yüzde açık; site toplamı
  değildir. Sıfır ile eksik ayrı, önceki sıfırda yüzde bilinmiyor.
- AdSense yalnız aynı para biriminde, uyarısız ve bilinen iki site toplamını
  karşılaştırır; negatif düzeltmeler sayı olarak görünür, pozitif çubuk
  çizilmez. Dönemler ayrı gösterilir. Yeni ağ sorgusu yok.
- 10+ tıklama kaybı veya en az 20 önceki tıklamada en az %30 düşüş
  inceleme önceliği; küçük kayıplar kontrol düzeyi, tüm satırlar raporda.
  Resmî politika kayıtları ayrı yüksek önceliğini korur. Tam URL sayfa
  geliri biliniyorsa ayrı dönemle ilişkilendirilir, gelir kaybı iddiası yok.
- Kaynak sekmesine geçerken tam URL satırını seçme; farklı URL veya
  temsili veriyle eşleştirme yok. HTML çubuk grafikleri ve MD karşılaştırma
  tablosu, temsili örnek güncellendi. Tema renkleri mevcut palete bağlı.
- Odaklı 6/6; teslim paketleri birer kez: SiteHealth 17/17,
  diğer 104 başarılı + 1 gerçek Tk testi ekransız ortamda atlandı.
  Gerçek Google sonuçları, fiziksel Windows ekranı ve yeni grafiklerin
  kullanıcı kabulü yapılmadı. Main dalına birleştirme yok.


## 2026-12-22 — Modern masaüstü görünümü

- Tkinter/ttk korunarak bağımsız açık/koyu tema, özel çizilmiş ölçeklenebilir
  yuvarlak düğme ve sekme yüzeyleri; ana eylem vurgusu, klavye odağı,
  nötr yüzeyler ve düz tablo/giriş/metin alanları. Yeni bağımlılık yok.
- Metrivue marka başlığı, site ve Google kontrolleri ayrı araç satırında;
  beş ana bölüm ve bütün alt işlevler aynı. Dar ekranlarda başlangıç
  pencere boyutu ekrandan hesaplanır (1366x768 için 1334x678).
  Tüm olası DPI ve küçük ekran kombinasyonlarının kabulü yapılmadı.
- Gömülü SiteHealth düğmeleri ortak ttk görünümüne geçti; bağımsız
  SiteHealth ve CLI/JSON, Google sorguları ve veriler değişmedi.
- Odaklı görünüm testleri 6/6. Teslim paketleri birer kez: SiteHealth
  17/17, diğer 106 başarılı + 1 ekran testi yerelde atlandı. Yerel
  sanal ekran sunucusu açılamadı. Windows paket kontrolüne iki tema
  geçişi, özel öğeler, temsili özet ve bütün sekmelere geçiş eklendi.
  Görsel kullanıcı kabulü / gerçek Google testi bekliyor; main değişmedi.

## 2026-12-22 — İkinci bağımsız denetim düzeltmeleri (ab0b728)

- MV-08: Ortak GA4 metadata denetimi `dataTruncationReasons` geldiğinde
  eksik dönem sayar. Ayrıntılı raporlarda fark/değişim bastırılır; sayfa
  analizi kaynak durumuna ve raporlara kesinti notu aktarılır.
- MV-09: Trafik kaybı ve Sayfa performansındaki tekil taramalar, aynı
  tam URL ve ayrı UTC zamanıyla Genel Bakış kanıtına ve HTML/Markdown
  kaynak tablosuna taşınır; bilinen önceki kayıt ayrı gösterilir.
  Çoklu URL SEO ve Google dizin kayıtlarının tarih/kapsamı bağımsızdır.
  Tarama başarısızlığı veya eski kayıt kesin neden kabul edilmez.
- MV-10: Son 3 günlük AdSense sayfa geliri (UTC) sorgulanmaz; bilinmiyor
  bırakılır. Kısmi gelirle sayfa önceliği üretilmez; kaynak notu rapordadır.
- MV-11: Çoklu URL taraması başlangıcında mevcut sayfa metrikleri ve
  dönem/kaynak uyarıları yeniden alınır; temsili/eksik kaynak eski
  metrikleri temizler. Metrik sütunları ve sıralama güncellenir.
- MV-12: Genel Bakış kısaltılmış araç çubuğu, Rapor işlemleri menüsü,
  ilk kullanım adımları, dar pencerede seçilebilir tek grafik; teknik
  SEO URL girişi ile seçenekler ve ayrıntılı rapor tarih/filtre satırları
  ayrıldı. Kaynak uyarıları seçili satırda okunabilir. Tkinter korunuyor.
- Hedefli regresyonlar geçti; teslim paketleri birer kez: SiteHealth
  17/17, diğer 110 başarılı + 1 gerçek ekran testi yerelde atlandı.
  Windows paket kontrolüne 840x650 grafik seçimi eklendi. Fiziksel Windows
  1366x768/%125 görsel kabul, gerçek Google değer karşılaştırması ve gerçek
  geçmiş akışı henüz doğrulanmadı. Main birleştirmesi yok.

## 2026-12-22 — MV-12: Genel Bakış yükseklik düzeltmesi

- Grafikler artık tabloyla aynı yatay satırda, ayrı açılıp kapanabilen
  bir panelde. Tablo satırı genişler, seçili bulgu ayrıntısı ve kaynak
  düğmesi bağımsız dikey satırlarda kalır; ayrıntı kaydırılabilir.
  Panel kısa olduğunda tek grafik seçilir, yüksek panelde ikisi görünür.
  Rapor verileri, hesaplamalar ve diğer ekranlar değiştirilmedi.
- Paket kabulü yalnız 1334×678 ve 840×650 pencerelerde, açık/koyu tema,
  grafik açık/kapalı, en az üç tam görünür tablo satırı, Tk satır seçimi,
  ayrıntı içeriği ve grafik seçimiyle yapılacak. CI görsel kanıtı 1600×900 Linux Xvfb ekranındaki tam istemci
  görüntülerinden ayrı PNG artifact olarak üretilir; Pillow yalnız görsel
  işte kullanılır, Windows paketine eklenmez.
  CI ekran yöneticisi sınır koyarsa aynı tam istemci ölçüsünde
  çerçevesiz test penceresi kullanılır; gerçek ölçü zorunlu doğrulanır.
- Yerel mevcut çevrimdışı paketler: SiteHealth 17/17; diğer 110 başarılı,
  1 Tk ekran testi atlandı. Windows CI iki boyutu işlevsel doğrulayacak, tam görsel kabul Xvfb üzerinde yapılacak;
  fiziksel kullanıcı ekranı ve Google hesabı bu teslimin kapsamı dışı.
  Main dalı değişmedi.

## 2026-12-22 — Carbon UX görevi, yerleşim önceliği

- Trafik kaybında iki satırlı tarih alanları, tekrar açılabilen karşılaştırma formu
  ve sonuç yüklenince tablonun önceliği; sayfa performansı ve çoklu URL
  ekranlarında bağımsız detay alanı.
- Takip ayarları açılır/kapanır; grafik ve geçmiş tablosuna alan ayrılır.
  Gelir ve diğer ekranların açıklamaları mevcut kapsam bilgisiyle birlikte
  erişilebilir bilgi düğmesine taşındı. Rapor kaynakları profil seçiliyken
  gizlenir; manuel kaynak seçimi korunur. Rapor URL sütunları artık sabit
  okunabilir genişlik ve yatay kaydırma kullanır.
- İki boyutta açık/koyu gerçek Tk kabulü CI'a genişletildi. Yerel 17 SiteHealth
  testi geçti; 111 diğer testten 110 geçti, 1 ekran sunucusu gerektiren test
  atlandı. Fiziksel Windows/Google hesabı kabulü yapılmadı.
- P0 görsel kabulü tamamlanmadan yeni pilot sürümü yayımlanmayacak.
  Carbon'un kalan dönem uyarısı, iş iptali, tema göstergeleri, çeviri ve
  Claude'un teknik bulguları sonraki dar kapsamlı düzeltmeler olarak açık.

## Carbon + Claude pilot kapanış işlerinin devamı

- Windows EXE üretimi normal push'larda durduruldu; açık kullanıcı isteğiyle
  manuel/işaretli pilot derlemesi yapılacak. Mevcut sürüm değiştirilmedi.
- Claude Ö1: önceki dönemde tıklaması olup sonraki değeri bilinmeyen URL'ler
  kontrol eylemi olarak gösterilir; sıfır veya kesin kayıp kabul edilmez.
- Ö2: tamamlanmamış tarih aralığında ham dönem değerleri korunur, değişim
  yüzdesi bastırılır; Markdown uyarısı eklenir.
- Ö3: HTTP istek hedefinin yol ve sorgusu yüzde kodlanır; önceki kaçışlar,
  sorgu ayırıcıları ve URL kapsamı korunur. Ö4: mevcut profilin URL'si
  değişirken ayrı onayla üzerine yazma ve geçmiş kimliği sonucu açıklanır.
- E1/E2: çoklu URL'de robots none ve origin boş yol canonical karşılaştırması.
  E3/E4: AdSense site listesi hatası görünür; ayarlar atomik yazılır.
- Carbon: kaynak dönemleri farklıysa Genel Bakış'ta uyarı; ayrıntılı rapor
  çekiminde devam eden isteği bitirip güvenle iptal ve tamamlanmış tabloları
  koruma; kısmi Markdown açıkça işaretlenir. Tek sayfa ve Google bağlantısında
  ilerleme, tema uyumlu kaydırma ve belirtilen TR çevirileri; sayısal başlıklar
  ve hücreler sağa hizalanır, çok metrikli satır renklendirilmez.
- Ö5 TLS sorununun nedeni fiziksel Windows'ta doğrulanmadı; doğrulama
  kapatılmadı. E5 taşınabilir klasör için veri taşıma talimatı eklendi;
  otomatik göç yok. EN beta dinamik sonuçların tamamını çevirmiyor.
- 9 hedefli test geçti; yerel SiteHealth 17/17, diğer paket 120 test
  (119 başarılı, 1 ekran gerektirdiği için atlandı). Gerçek Tk kabulü CI'da
  iki pencere boyutuyla yapılacak; gerçek Windows/Google pilotu bekliyor.

## Yerel pilot verilerini güvenli taşıma

- Claude E5 için Siteleri yönet içinde açık kullanıcı onaylı eski sürümden
  aktarım eklendi. Profil kimliği, ayarlar, iki yerel SQLite geçmişi ve
  desteklenen raporlar ayrı, temiz uygulama klasörüne kopyalanır.
- Mevcut veri üzerine yazılmaz; bağlantılı dosya/klasörler ve açık veritabanı
  yan dosyaları reddedilir. Normal kopyalama hatasında oluşturulan dosyalar
  geri kaldırılır. OAuth kimlik bilgileri, token, log ve bilinmeyen JSON
  kopyalanmaz. Eski uygulama kapalı olmalı; başarılı işlemin ardından
  yeni uygulama yeniden açılmalıdır. Otomatik göç veya geçmiş birleştirme yok.
- Altı hedefli aktarım testi başarılı; SiteHealth 17/17, diğer paket 126 test
  (125 başarılı, bir Tk ekran testi yerelde atlandı). Fiziksel Windows'ta
  aktarım ve gerçek Google raporları henüz doğrulanmadı.
- Windows paketi üretilmedi; main değişmedi.

## Carbon: seçili URL sorgu kırılımı ve EN durum etiketleri

- Trafik kaybındaki seçili URL için mevcut Search Console izniyle iki
  tamamlanmış web dönemi arasında arama sorgusu kırılımı. Tam URL filtresi,
  değişmez yüklenmiş dönem ve mülk kapsamı; tıklama/gösterim/CTR/sıra ve
  bilinen farklar tek ayrı detay penceresinde. Eksik sorgu sıfır değildir;
  anonim/üst satır sınırlaması açıklanır. Gerçek CSV için mevcut olmayan sorgu
  verisi türetilmez; ayrı temsili sorgu örneği ağ isteği yapmaz.
- Ana sekme eklenmedi. Var olan durum etiketlerinde bilinen statik iletiler
  İngilizce görüntülenir; kaynak StringVar değerleri, raporlar ve kimlikler
  değişmez. Dinamik kanıt ve rapor içeriklerinin tamamı çevrilmedi; EN beta.
- Dört hedefli sorgu testi geçti. SiteHealth 17/17 ve diğer paket 130 test
  (129 başarılı, bir ekran testi yerelde atlandı). İki boyutlu Linux CI
  kabulüne temsili sorgu penceresi ve tersine çevrilebilir durum çevirisi
  eklendi. Gerçek Windows/Google doğrulaması bekliyor.
- Ana dal ve yayınlanmış paket değişmedi.

## Carbon: kalan üç çapraz kaynak özelliği

- AdSense: SiteHealth taramasının mevcut HTML ve ads.txt yanıtlarından
  yapılandırılmış kimlik kanıtı alınır; profil hesabı/alan adı ile
  Genel Bakış'ta karşılaştırılır. Mevcut CLI ve bulgu listesi korunur;
  ek ağ isteği yok. Başarısız/başka alana yönlenen yanıt, Blogger ve
  JS ile yüklenebilen kimlikler bilinmiyor olarak ele alınır.
- Sorgu çakışması: yüklenen SC · Sorgu + sayfa tablosundan profil mülküyle
  eşleşen ve her biri ≥100 gösterim, sıra 4–20 olan farklı URL yolu adayları.
  Mobil/parametre varyantları tek başına sinyal değildir; sezgisel inceleme.
- Sitemap/GSC: gerçek XML loc kayıtları ve yüklenen SC · Sayfalar
  karşılaştırılır; seed URL sitemap üyeliği sayılmaz; kısmi keşiften
  olumsuz eylem çıkarılmaz. Eksik GSC satırı sıfır olarak gösterilmez.
  Kaynak tarihleri ayrı; ek API çağrısı veya yeni ana sekme yok.
- Üç özellik Genel Bakış, kaynak/eylemler ve birleşik Markdown/HTML
  raporlarına, ayrıca temsili örneğe eklendi.
- Altı hedefli test başarılı; SiteHealth 17/17 ve diğer paket 136 test
  (135 başarılı, bir Tk ekran testi atlandı). Temsili Genel Bakış için
  12 mevcut hedefli test de geçti. Gerçek Google/Windows ve canlı
  site kabulü henüz yok; Windows paketi üretilmedi, main değişmedi.

## Pilot öncesi rapor sunumu ve TLS açıklaması

- 33 yerleşik raporun adları, metrik/sütun başlıkları, karşılaştırma
  başlıkları, sayaç ve temel bağlantı durumları EN görünümde genişletildi.
  Çeviri yalnız gösterim katmanında; rapor kimlikleri, CSV/Markdown,
  Google kaynak metinleri ve dinamik kanıtlar değişmedi. EN beta sürer.
- Sıralama, özet satırının ters yorum bayrağını (ör. hemen çıkma oranı)
  beraber taşır; eksik değerler her iki sıralama yönünde son sırada kalır.
- SiteHealth, gerçek SSL doğrulama istisnası veya doğrudan sertifika
  doğrulama hatasında aynı cihazda teşhis açıklaması gösterir.
  TLS kontrolü atlanmaz; hız/politika ölçülmediyse bilinmiyor kalır.
  Gerçek Windows'taki sertifika hatasının kök nedeni hâlâ doğrulanmadı.
- Önceki c0827bb kaynak derlemesinin Linux görsel kabulü başarılı.
  Bu turda 4 hedefli test geçti; SiteHealth 17/17, diğer paket 140 test
  (139 başarılı, bir ekran testi yerelde atlandı). Yeni gerçek Tk CI
  kabulüne sıralama rengi ve İngilizce rapor gösterimi eklendi.
- PILOT.md başına gerçek cihazda izlenecek, henüz tamamlanmamış
  öncelik listesi eklendi. Windows paketi üretilmedi, main değişmedi.

## Dot son paketleme denetimi / MV-13

- Bağımsız Dot raporu, f676f5c üzerinde paketlemeyi engelleyen doğrulanmış
  hata bulmadı. 14 odaklı testi ve gerçek Linux Tk kontrollerini bildirdi;
  CI 51158023690 Linux görsel kabulü başarılı, Windows derleme atlandı.
- MV-13 için ayrı TLS sorgusundaki kesin "SSL certificate invalid" ifadesi
  bağlantıya özgü doğrulama başarısızlığına çevrildi. Genel Bakış eylem
  ayrıntısında yerel güven deposu/ağ/site zinciri olasılığı ve doğrulamanın
  atlanmadığı belirtilir. TLS ayarları değiştirilmedi.
- Hedefli paket öncesi testler 5/5; SiteHealth 17/17; diğer paket 141 test
  (140 başarılı, 1 yerel ekran gerektiren test atlandı).
- Kullanıcının isteğiyle Windows pilot derlemesi ve prerelease tetiklenecek;
  gerçek Windows cihazı, Google hesabı ve geçmiş kabulü hâlâ bekliyor.
  Main birleştirilmedi. Yeni genel denetim veya özellik eklenmedi.

## Pilot — Sayfa geliri ve ortalama sıra

- PAGE_URL sorgusu yalnız profil hostuyla birebir eşleşen AdSense alanında
  `DOMAIN_CODE==` filtresini kullanır. Diğer hostlardan gelen satırlar elenir.
  Pilot denemesinde bu filtre HTTP 200 ve boş sonuç verdi. Düşük gösterimli
  sayfalar filtrelenebilir. Gelir bu durumda bilinmiyor. Dolu canlı yanıt
  doğrulanmadı. [Google boyut tanımları](https://developers.google.com/adsense/management/reference/rest/v2/Dimension)

- [Google'ın PAGE_URL koşulları](https://support.google.com/adsense/answer/11988478?hl=tr)
  gereği 30 günden eski başlangıçlarda sayfa geliri sorgulanmaz. 14–20 Aralık
  pilotu bu sınır içindeydi. [Filtre belgelerinde](https://developers.google.com/adsense/management/reporting/filtering)
  `PRODUCT_CODE==AFC` zorunluluğu doğrulanamadı. HTTP 400'ün kesin nedeni
  bilinmiyor. Tanıda yalnız HTTP kodu ve tanınan hata kodlarının sabit
  açıklamaları gösterilir. Sayfa geliri bilinmiyor kalır.
- Search Console ortalama sırası en fazla iki ondalıkla gösterilir.
  Sayısal sıralama ham değerleri kullanır.
- 8 hedefli test ve iki çevrimdışı paket (17 + 143) geçti.
- Takip düzeltmesinde sorgu parametreleri, güvenli hata tanısı ve
  sorgu çakışması tablosu için 4 hedefli test geçti.

## 2026-12-25 — Pilot sonrası bağımsız denetim düzeltmeleri

Dal: `pilot-audit-fixes` (taban: `pilot-onceligi` @ `0caa329`). Ana dal, uzak
depo ve Windows paketi değiştirilmedi; canlı Google API çağrısı yapılmadı.

- `MV-PK-01`: `tools/build_pilot.py` izin listesine eksik 5 modül eklendi
  (`cross_signals.py`, `layout.py`, `local_transfer.py`, `query_analysis.py`,
  `query_analysis_ui.py`). Paket testi manifesti `analytics_tool/*.py` ile
  birebir karşılaştırıyor ve ZIP'ten yalıtılmış içe aktarma kontrolü yapıyor.
- `MV-AD-01` / `MV-SEC-01`: `google_api_error_reason` ve `safe_api_error`
  ortak yardımcıları eklendi; bilinen hata kodları, sabit boyut/filtre
  kombinasyonu kalıbı ve izinli alan adları dışında ham mesaj/URL/token
  yazdırılmaz. `page_analysis.py`, `google_api.py` ve `app.py` akışları bu
  yardımcıyı kullanıyor (`AD_UNIT_NAME` -> `AD_UNIT_ID` geri dönüşü korundu).
- `MV-DATA-01`: Yerelde atlanan GSC ve AdSense kontrolleri `Sorgulanmadı`
  olarak ayrıldı. `PAGE_URL` 30 günlük pencere kontrolüne saat dilimi payı
  (29 gün UTC) eklendi. GSC 5.000 satır sınır uyarısı `page_analysis.py` ve
  `query_analysis_ui.py` içine eklendi. `export_table_csv` içinde `pos`
  sütunu en fazla iki ondalık ve Türkçe virgülle biçimlendiriliyor.
- `MV-UI-01`: Sayfa performansı ayrıntı paneli önceki teknik tarama kaydını
  (`previous`) iletiyor. Trafik kaybı sekmesi satır seçimine göre yerel
  SQLite geçmişini/tarama kaydını veya kaydın bulunmadığını gösteriyor.
- `MV-QT-01`: Genel Bakış sitemap/GSC farkı, `SC · Sayfalar` yoksa aynı
  profilde yüklü ve geçerli Sayfa performansı GSC satırlarından yararlanıyor.
  Ayrıntılı raporlara tek rapor için **Seçiliyi getir** eklendi.
- `MV-DESK-01` / `MV-DOC-01`: Yerel aktarım boş `ciktilar/` alt klasörlerine
  izin veriyor, dosya/bağlantı/mevcut ayar dosyalarını reddetmeye devam ediyor.
  `.gitignore` dosyasına `.ayarlar-*` eklendi; `README.md` ve `docs/PILOT.md`
  güncel arayüz adları ve Dot Windows pilot bulgularıyla güncellendi.

### Doğrulama (çevrimdışı ve Linux Xvfb Tk)

- `python3 -m unittest test_sitehealth -v`: 17/17 OK (0,219 sn).
- `python3 -m unittest discover -s tests -v`: 155/155 OK (2,461 sn; gerçek Tk
  açılış testi ve yalıtılmış kaynak ZIP testi dahil). Toplam: 172/172 OK.
- `check_pilot_layout`: `1334x678` ve `840x650`, açık/koyu tema, Genel Bakış
  açık/kapalı ve tüm sekmeler OK.

### Hâlâ açık canlı kabul adımları

- Windows'ta `mckahveci.blogspot.com` ile `PAGE_URL` için belgelenen 3 tek
  değişkenli kontrol (`DOMAIN_CODE==...`, `+ PRODUCT_CODE==AFC`, gelirsiz
  `IMPRESSIONS` uyumluluk testi).
- Resmî Google panelleriyle (GA4, GSC, AdSense site toplamı) birebir sayısal
  mutabakat.
- Kullanıcı onayından sonra uzak dala aktarım, PR/birleştirme ve istenirse
  Windows EXE üretimi.


## 2026-12-25 — Haftalık performans ve değişiklik günlüğü

- Taban `pilot-onceligi` @ `3e46c58`. Genel Bakış’taki TR/EN penceresinde
  varsayılan 7 + 7 gün, dört gün UTC gecikme payı, özel eşit dönemler ve ağsız örnek.
- Kullanıcı isteğiyle tek profil için en fazla beş rapor çağrısı.
  GA4 mülkü tek çift dönem sorgusu, GSC web/final mülkü ve AdSense eşlenmiş
  sitesi dönem başına birer sorgu. Kapsam, kalite ve zaman dilimleri ayrı.
  Uyarı, eksik veri veya farklı para biriminde farklar bastırılır.
- Değişiklik günlüğü mevcut Takip kimliğiyle yerel SQLite içinde eklemeli
  tablo kullanır. Kapalı uygulamadan yerel aktarıma dahildir. Günlük
  Google sorgularına ve raporlara eklenmez.
- Linux ve Tk 8.6, çevrimdışı paketler birer kez: SiteHealth 17/17,
  tests 168/168 (9 yeni test dahil). Tk testleri birlikte çalışırken önceki
  zamanlayıcılardan Tcl uyarıları çıktı. Yeni pencere testinin geri çağrıları
  yalıtıldı ve yalnız bu test ayrı süreçte uyarısız geçti.
- Gerçek Google hesabı, resmî panel mutabakatı, ağ taraması, Windows görsel
  kabulü ve EXE doğrulaması yapılmadı.
- İnceleme düzeltmesi: Haftalık pencere ve örneği açıkken Tk girdi kilidi
  tutulmaz, böylece Takip planının kilit kontrolü engellenmez. Pencereyi
  yeniden açma ve profil sıfırlama kontrolü hedefli Tk testinde geçti.

## 2026-12-28 - UX audit implementation (three scoped packages)

- F01-F05: PR #49 merged to pilot `4e8a93cf`. Clear first-open action, explicit Google Desktop OAuth preparation, prerequisites for missing site/profile, a coherent offline example and visible technical evidence/actions without causality claims.
- F06-F08: PR #50 merged to pilot `bba5c19e`. Same-URL records, linked earnings comparison for the same profile and requested periods, displayed versus next-request period labels; example data remains separate and cannot trigger real scans.
- F09-F12: Third candidate compacts the site-audit tool bar into primary actions and Other tools, retains editable request settings and shows pause/cancel/progress only during a job. Export actions share a secondary menu. CSV comparison has a three-step form and hides empty results before comparison; errors reopen the form (field-specific inline error messages remain a possible refinement).
- Canonical report IDs, property/site names and raw provider values are retained while selected controls and actions display in English; explicit-zone tracking timestamps display UTC without changing stored data. Input borders meet 3:1 contrast in both palettes. Font-sized rows, measured chart labels and keyboard operation improve scaling.
- Actual isolated Windows Tk synthetic acceptance: all six panels at 1334x678 / 840x650 in light and dark, selected URL row visible, evidence three lines, simulated Tk scaling 1.33/1.67/2.0; not a physical Windows DPI or actual Google account acceptance. No network requests during sample checks. No new feature, new provider call, external transmission, data schema or release.


## 2026-12-28 - Separate AFC site comparison candidate

Actual pilot account diagnostics on the exact prior source found exact dates,
complete rows and consistent totals, but the AdSense API warned that requested
dimensions did not apply to some ad clients. The account has AFC and other
product clients. A read-only test keeping the same site filter and adding
PRODUCT_CODE=AFC returned no API warnings for both periods and verified all
metadata. No amounts, account identifiers or credentials were retained in
these notes. Official [filter semantics](https://developers.google.com/adsense/management/reporting/filtering),
[dimension compatibility](https://developers.google.com/adsense/management/reporting/dimensions_metrics)
and [ReportResult](https://developers.google.com/adsense/management/reference/rest/v2/ReportResult).

Candidate: explicit AFC-only comparison within Weekly performance → Revenue
change analysis. Exact product and metric identity, dates, currency and
warnings checked; no automatic fallback, persistence, export or broad
all-product result change. Review and merge are separate; no live calls
needed for candidate regression tests.

## Küçük pencere ve haftalık rapor · pilot adayı

`afb66ae` üzerinde 760×450 ve 1366×768 istemci alanları için tablo, kaydırılabilir ayar ve odak kontrolleri eklendi. Haftalık getirme profil ve bağlantıya, dışa aktarım seçili dönem için yüklenen rapora bağlı. AFC ayrı kalır. Bu kontroller gerçek kullanıcı DPI ve Google kabulünü kapsamaz.
