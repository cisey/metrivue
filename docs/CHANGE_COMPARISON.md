# Değişiklik öncesi / sonrası

Haftalık performans → Değişiklik günlüğü: bir tarihli not veya doğrulanmış yerel UTC teknik olay seçin. 7/14/28 gün, 0–3 gün bekleme ve Önce / sonra ile iki eşit tarih aralığı hazırlanır. Olay günü her iki dönemden çıkar; bekleme yalnız sonradan eklenir. Kullanıcı tarihi ve UTC olay günü ayrı etiketlenir; sağlayıcının takvim saat dilimine dönüştürülmez. Tarih çakışması neden/düzelme kanıtı değildir.

Google’dan getir tek bilinçli ağ işlemi; önceki/sonraki aralıklar eşit ve dolu olmalıdır. UTC bugün − 4 günlük güvenlik tamponuna göre son dönem henüz bitmemişse istek yapılmaz. Manuel tarih veya olay seçimi değişince önceki sonuç iptal edilir. Örnekler sentetik ve ayrı; gerçek veriye karışmaz.

GA4 tarih karşılığı ayrıştırması, aynı mülk, ölçü türü ve gerçek IANA rapor saat dilimi (Windows için açık kaynak tzdata; doğrulanamazsa kapsam bilinmiyor); GSC web/final/byProperty, AdSense site/hesap/tarih/para birimi doğrulanmalıdır. Kapsam veya kalite eksikse karşılaştırma bilinmiyor; gerçek sıfır ayrı. RPM sıfır payda ile tanımsızdır. Değişiklik çalışması özel sonuç önbelleği kullanır; eşik/KPI ayarları kaydedilebilir ancak bu dönemde otomatik uyarı veya normal KPI değerlendirmesi üretilmez; mevcut haftalık rapor, arama ve gelir katkı analizi korunur. Yerel CSV/Markdown çıktısında olay notu, takvim temeli, bekleme ve neden kanıtı olmadığı uyarısı bulunur. Dosya paylaşılmaz.

Canlı Google hesaplarıyla kabul ayrı iş; ücretli servis yoktur.

Teknik-only çalıştırma mevcut baslat.bat ile ağ bağlantısı/kurulum gerektirmez. Windows Google kütüphanelerini isteğe bağlı kurarken tzdata paketi de gelir; PyInstaller spec ilgili bölge paket ve verilerini dahil eder. Sistem veya paket verisi yoksa UTC/GMT dışındaki doğrulanamayan saat dilimleri bilinmiyor, GA4 katkısı gösterilmez.
