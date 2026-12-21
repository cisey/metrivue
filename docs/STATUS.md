# Durum / Status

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
