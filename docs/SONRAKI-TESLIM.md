# Bir sonraki teslim: Trafik kaybını incele

Bu görev uzun vadeli ROADMAP'i değiştirmez. Şimdi yalnızca bir yayıncının “Google tıklamam nerede azaldı ve o sayfada ne değişti?” sorusunu uygulamada baştan sona cevaplayabildiği en küçük sürümü geliştir.

## Başlangıç noktası

`83dd5c2` ortak pencereyi, mevcut raporları, Search Console URL'sini Site Sağlığı'na aktarmayı ve birleşik Markdown'u içerir. Bunlar yeni teslim değildir. STATUS'ta kayıtlı 41 test geliştiricinin çevrimdışı sonucudur; fiziksel Windows kabulü değildir.

## Teslim

1. Google hesabı gerektirmeyen bir **Trafik kaybını incele** ekranı: kullanıcı aynı Search Console mülküne ait, eşit uzunlukta ve çakışmayan iki dönemin sayfa CSV'lerini ve tarih aralıklarını seçer. Tam URL'ye göre birleştir, tıklama farkını hesapla ve mutlak kayba göre sırala. Eksik satırı sıfır sayma; host, sorgu parametresi ve farklı URL'leri tahminle birleştirme. Ayrı yüklenen dönemlerin/filtrelerin uyumu, doğrulanabildiği ölçüde kontrol edilir; aksi halde kullanıcıya belirtilir.
2. En çok kayıp yaşayan URL'de mevcut SiteHealth kontrolünü kullan. Kapsam ilk turda HTTP durum kodu, robots meta / X-Robots-Tag ve canonical. Taranan URL ve zaman görünür olsun. Aynı URL için iki tarihli kayıt varsa önce/sonra farkı göster; yoksa “geçmiş kayıt yok, yalnız bugünkü durum” de. Zaman çakışması kesin neden değildir. Yeni örnek veri açıkça “temsili” adlandırılır.
3. Uygulama girişinden, bir örnek çift CSV ile bu akışı göster. Yeni düzenli tarama, Google OAuth doğrulaması, GA4 veya yeni AdSense raporları, çoklu site paneli, paketleme, Rust, LLM, alan adı ve ücretli servis bu işin dışında. Özel rapor veya kimlik bilgileri depoya yüklenmez.

## Test bütçesi ve durma noktası

- Geliştirme sırasında yalnız değişen akışın odaklı testlerini çalıştır: iki dönem eşleştirme, eksik/sıfır ayrımı ve geçmişin bulunmadığı durum. Aynı kodda aynı testi yeni kanıt olmadan tekrarlama; başarısızsa hatayı giderdikten sonra yeniden çalıştır.
- Teslim adayı hazır olunca AGENTS.md'deki iki çevrimdışı paketi **birer kez**, uygulamada örnek CSV akışını **bir kez** çalıştır. Ortam GUI açamıyorsa bunu kaydet; tekrar tekrar ortam kurmaya çalışma. Yerel kontrol için gereksiz CI çalıştırma veya ücretli servis açma.
- Bitiş: çalışan ekran, örnek çıktı, commit ve yalnızca doğrulanamayanların kısa listesi. Sonraki karar, bir gerçek site vakasıyla elle inceleme karşılaştırması. Gerçek geçmiş yoksa örnek çıktıyı gerçek vaka gibi sunma. İkinci denetim turu, bu kullanım akışı gösterilmeden açılmaz.
