# Search clicks change (arama farkı analizi)

Haftalık GSC mülk toplamı: yalnızca aynı mülk, web/overall, final, byProperty ve Pasifik saatindeki eşit, sıralı, çakışmasız dönemler. Mevcut iki GSC isteği dışında yeni istek yok; dönen aggregation metadata yoksa katkı hesaplanmaz. CTR tıklama/gösterim sayılarından tam kesirle hesaplanır ve rapor CTR'siyle kontrol edilir. Gösterim katkısı = (I1−I0)×(CTR0+CTR1)/2, CTR katkısı = (CTR1−CTR0)×(I0+I1)/2. İki katkı toplam tıklama farkına tam eşittir. Ortalama sıra yalnız gözlemdir, matematiksel/gerçek neden kanıtı değildir. Sıfır gösterimler oranı tanımsız bırakır; eksik satırlar sıfır değildir.

Mevcut Trafik kaybı ekranında aynı kapsam ve dönemlere ait doğrulanmış Google sayfa karşılaştırmasında seçili satırın tıklama farkı ayrıca görüntülenir. CSV filtreleri mülk toplamıyla varsayımsal eşitlenmez. Mevcut, kullanıcı tetikli Arama sorguları penceresinde her iki dönemde dönen seçili sorgunun katkıları gösterilir; ek çağrı yok. Google sonuçları üst satırlarla sınırlıdır, anonim/eksik sorgular ve sayfalar nedeniyle toplamlar site/sayfa toplamı değildir. Sorgu çakışması analizi değişmez.

Yerel haftalık CSV/Markdown ek bir bölüm içerir; veri ve kullanıcı metni güvenlik kuralları değişmez. Temsili veri ayrı ve açıkça etiketlidir.

Kaynaklar: https://developers.google.com/search/docs/monitor-debug/debugging-search-traffic-drops ve https://developers.google.com/webmaster-tools/v1/searchanalytics/query
