# Kapsam / kalite / tutarlılık paneli — sınırlar

Yerel panel yalnızca uygulamada zaten yüklenmiş veriyi gösterir; yeni Google/API çağrısı, veri çekme veya tahmin yapmaz.

## Gösterilen kanıt

- **GA4:** mülk · tüm trafik · mülk saat dilimi. Yerel profil eşlemesi yalnız yereldir.
- **GSC:** mülk · web · final · byProperty · Pasifik Time.
- **AdSense:** site · hesap takvimi (ACCOUNT_TIME_ZONE; tam ad dönmez) · yanıttan para birimi.
- İstenen tarihler, isteğe bağlanan saklı dönem kanıtı ve sağlayıcının gerçekten döndürdüğü tarihler ayrı satırlarda gösterilir. GA4 tarih aralığı etiketleri ve GSC toplama kanıtı yanıtı isteğe bağlar; sağlayıcı başlangıç/bitiş tarihleri dönmediğinden dönüş alanı **Bilinmiyor** kalır. AdSense doğrulanmış tam yanıt başlangıç/bitiş tarihleri ayrı gösterilir. Temsili örnek sağlayıcı yanıtı değildir. Yanıttan saklanmayan metadata tahmin edilmez.
- Kalite, eski/doğrulanmamış işareti, kapsam/dönem/saat dilimi/para birimi uyuşmazlıkları ve kısmi/kırpılmış satır kanıtı gösterilir. Satır sınırı yalnız kanıtlanan yerlerde (ör. 5.000 istek sınırı ve durum notları) raporlanır; haftalık toplamlarda satır sınırı kanıtı saklanmaz.
- `0` ölçülmüş gerçek sıfırdır; `—`/Bilinmiyor/satır dönmedi sıfır değildir.
- Hesap/karşılaştırma kapsam, tarih, saat dilimi, para birimi, eksik/geçersiz temel ölçüm veya kısmi veri uyuşmazlığında kullanılamıyor olarak açıklamasıyla gösterilir. Sorgu karşılaştırması iki dönemde geçerli karşılaştırılabilir satır olmadığında da kullanılamaz. GA4, GSC ve AdSense toplamları farklı kapsam/takvim/saat dilimindedir; birbirine eklenmez veya eşitlenmez.
- Eski doğrulanmamış kapsam kayıtları doğrulanmış sayılmaz; fark/katkı üretmez.

## Yerleşim ve kapsam

- Haftalık pencerede **Kapsam / kalite** alt sekmesi; sayfa analizi, AdSense merkezi ve sorgu ayrıntısında yerel **Kapsam / kalite** düğmesi/paneli bulunur. Panel yalnız yüklenmiş snapshot'ı okur.
- Ayrıntılı sayfa/AdSense raporlarında sağlayıcı yanıtının ham tarih/saat dilimi metadata'sı yüklenen nesnede saklanmadığı için bu alanlar Bilinmiyor/yanıttan saklanmadı diye işaretlenir; uydurulmaz.
- Bu panel resmî Google paneli mutabakatı, canlı hesap kabulü veya veri tazeliği garantisi değildir. Temsili örnek gerçek veriden ayrıdır. Teknik tarama tarihi metrik döneminden bağımsızdır.
