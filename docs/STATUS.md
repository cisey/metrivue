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
