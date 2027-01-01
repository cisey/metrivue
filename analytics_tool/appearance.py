"""Application-wide presentation preferences; data/report identifiers stay stable."""
import json
import os
import re
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk, font as tkfont

# Brand palette shared with the public product preview.
PALETTES = {
    "light": dict(
        bg="#f4f0e7", surface="#fbf8f2", text="#1b211f",
        muted="#4f5c56", border="#d2ccbf", input_border="#85867d", accent="#0f6b7a",
        selected="#d9ece9", selected_text="#164e50", good="#1f6b44",
        bad="#9f2f27", warn="#8a5a1f", disabled="#64716a",
        primary="#0f6b7a", primary_hover="#0d5865", primary_pressed="#084650",
        on_primary="#ffffff", header="#fbf8f2",
    ),
    "dark": dict(
        bg="#121917", surface="#1b2623", text="#f0f3ee",
        muted="#a9b7b1", border="#35433e", input_border="#687b72", accent="#8fe0d8",
        selected="#173a38", selected_text="#d6f3ef", good="#99e2b4",
        bad="#ffb3a7", warn="#f0c07e", disabled="#8c9c95",
        primary="#1b6767", primary_hover="#237575", primary_pressed="#155555",
        on_primary="#ffffff", header="#202d29",
    ),
}

DEFAULTS = {"theme": "light", "language": "tr"}


def preferences(raw):
    if not isinstance(raw, dict):
        return DEFAULTS.copy()
    return {key: raw.get(key) if raw.get(key) in values else DEFAULTS[key]
            for key, values in (("theme", ("light", "dark")), ("language", ("tr", "en")))}


def read_preferences(path):
    try:
        return preferences(json.loads(Path(path).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return DEFAULTS.copy()


def write_preferences(path, values):
    path = Path(path)
    temp = None
    try:
        with tempfile.NamedTemporaryFile("w", dir=path.parent, prefix=".ui_settings-", delete=False, encoding="utf-8") as stream:
            temp = Path(stream.name)
            json.dump(preferences(values), stream, ensure_ascii=False)
        os.replace(temp, path)
    finally:
        if temp and temp.exists():
            temp.unlink()


# UI text only. Existing exports, metric names, API keys, and dynamic evidence stay intact.
EN = {
    "AdSense for Content (AFC)": "AdSense for Content (AFC)",
    "Yalnızca AFC · hesap saati": "AFC only · account time zone",
    "Tüm reklam ürünlerinin toplamı değildir. Ayrı rapordur; takibe veya genel rapora eklenmez.": "Not an all-product total. Separate report; excluded from Monitor and the broader report.",
    "AFC kapsamı veya dönemleri doğrulanamadı; karşılaştırma gösterilmiyor.": "AFC scope or periods could not be verified; comparison not shown.",
    "AFC kapsamı ve iki dönem doğrulandı.": "AFC scope and both periods verified.",
    "AFC karşılaştırması için normal haftalık dönemleri seçin.": "Select ordinary weekly periods for the AFC comparison.",
    "Önce site profiline AdSense sitesi eşleyin.": "Map an AdSense site to the site profile first.",
    "Ne yapmak istiyorsunuz?": "What would you like to do?",
    "Diğer araçlar": "Other tools",
    "istek": "requests",
    "Bu URL'yi denetle": "Audit this URL",
    "Tara ve geçmişe kaydet": "Scan and save history",
    "Öncelik raporunu kaydet (MD + HTML)": "Save priority report (MD + HTML)",
    "Tarama ayarları": "Scan settings",
    "Bulguları görmek için satır seçin.": "Select a row to see findings.",
    "1. Dosyalar ve mülk": "1. Files and property",
    "2. Dönemler": "2. Periods",
    "3. Onayla ve karşılaştır": "3. Confirm and compare",
    "Dönemler": "Periods",
    "(Yok)": "(None)",
    "(Tüm hesap)": "(Entire account)",
    "Bugün": "Today",
    "Dün": "Yesterday",
    "Son 2 gün": "Last 2 days",
    "Son 7 gün": "Last 7 days",
    "Son 30 gün": "Last 30 days",
    "Bu ay": "This month",
    "Geçen ay": "Last month",
    "Son 3 ay": "Last 3 months",
    "Son 6 ay": "Last 6 months",
    "Son 1 yıl": "Last year",
    "Özel aralık": "Custom range",
    "Rapor dışa aktar": "Export report",
    "Metrikler ve denetim raporu (.md)": "Metrics and audit report (.md)",
    "Tam URL filtresi": "Exact URL filter",
    "Diğer URL kayıtları": "Other URL records",
    "Sonraki getirme dönemi": "Next fetch period",
    "Gösterilen: ": "Displaying: ",
    "Geçerli dönemleri yeniden seçin.": "Choose valid periods again.",
    "Gelir kırılımları · yalnız seçili dönem": "Revenue breakdown · selected period only",
    "Değişimi incele": "Examine change",
    "Kazanç değişimi için aynı dönemleri getirin.": "Fetch the same periods to analyze earnings change.",
    "Mevcut haftalık görünümü değiştirmek için dönemleri onaylayın.": "Confirm replacing the periods in the existing weekly view.",
    "Haftalık dönemleri değiştir": "Change weekly periods",
    "Örnek gelir değişimi · destekleyici metrikler temsili.": "Sample revenue change · supporting metrics are illustrative.",
    "Örnekle dene": "Try a sample",
    "Temsili veriler · ağ isteği yapılmaz.": "Sample data · no network requests.",
    "Sitemi denetle": "Audit my site",
    "Google bağlantısı gerekmez.": "No Google connection required.",
    "Trafiğim düştü": "My traffic declined",
    "Google veya iki CSV dosyası.": "Google or two CSV files.",
    "Gelirim düştü": "My revenue declined",
    "AdSense bağlantısı gerekir.": "AdSense connection required.",
    "Veriler yerelde saklanır. Ölçülmeyen değer bilinmiyor; sıfır değil.": "Data stays local. Unmeasured values are unknown, not zero.",
    "Özeti güncelle": "Refresh overview",
    "Özeti güncellemek için önce site profili kaydedin.": "Save a site profile before refreshing the overview.",
    "Eşleşen kaynak yok": "No matching source",
    "Bu temsili kaydın aynı kaynak ekranında karşılığı yok; kanıt burada gösteriliyor.": "No matching sample source row; the evidence is shown here.",
    "Google bağlantısı için bir kereye mahsus kurulum dosyası gerekir.": "Connecting Google requires a one-time setup file.",
    "Google Cloud projenizde Analytics Data, Analytics Admin, Search Console ve AdSense Management API'lerini etkinleştirin.": "Enable Analytics Data, Analytics Admin, Search Console and AdSense Management APIs in your Google Cloud project.",
    "OAuth istemci türü olarak Masaüstü uygulaması seçin ve JSON dosyasını indirin. Web istemcisi uygun değildir.": "Choose Desktop app as the OAuth client type and download its JSON. A web client is not suitable.",
    "Metrivue salt okunur Google erişimi ister; JSON ve oturum yerel olarak saklanır.": "Metrivue requests read-only Google access; JSON and session are stored locally.",
    "Google olmadan site denetimi ve CSV karşılaştırması yapabilirsiniz.": "Site audits and CSV comparisons work without Google.",
    "Adımları göster": "Show the setup steps",
    "Dosyam hazır": "My file is ready",
    "Şimdilik Google'sız devam et": "Continue without Google for now",
    "Yapay zekâ analiz dosyası": "AI analysis brief",
    ("Analiz dosyası yalnız yerelde kaydedilecek; yapay zekâya gönderilmeyecek. "
     "Profil kimlikleri, URL ve serbest metinler çıkarılır; trafik ve gelir toplamları yine de hassas olabilir. "
     "Paylaşmadan önce dosyayı inceleyin. Devam edilsin mi?"): "The brief will be saved locally; nothing will be sent to AI. Profile IDs, URLs and free text are excluded; traffic and revenue totals may still be sensitive. Review before sharing. Continue?",
    "Neyin değiştiğini gör. Nedenini anla.": "See what changed. Understand why.",
    "Temiz": "Clean", "Şüpheli (Direct/Unassigned)": "Suspect (Direct/Unassigned)",
    "Toplam": "Total", "Temiz (önceki dönem)": "Clean (previous period)", "Temiz değişim": "Clean change",
    "Temiz oturum (GA)": "Clean sessions (GA)", "Şüpheli oturum (GA)": "Suspect sessions (GA)",
    "Sayfa görüntüleme (AdSense)": "Page views (AdSense)", "Kazanç (AdSense)": "Earnings (AdSense)",
    "1000 temiz oturum başına kazanç": "Earnings per 1,000 clean sessions",
    "Google'a bağlanılıyor... (ilk seferde tarayıcı açılır, giriş yap ve izin ver)": "Connecting Google… (sign in and grant permission in your browser on first use)",

    'Özet': 'Summary',
    'Temiz / şüpheli özet': 'Clean / suspect summary',
    'Temiz / şüpheli günlük': 'Clean / suspect daily',
    'Sayfalar': 'Pages',
    'Giriş sayfaları': 'Landing pages',
    'Kanallar': 'Channels',
    'Kaynak / ortam': 'Source / medium',
    'Ülke': 'Country',
    'Şehir': 'City',
    'Cihaz': 'Device',
    'Tarayıcı': 'Browser',
    'İşletim sistemi': 'Operating system',
    'Yeni / dönen': 'New / returning',
    'Günlük trend': 'Daily trend',
    'Saat bazında': 'By hour',
    'Haftanın günü': 'Day of week',
    'Olaylar': 'Events',
    'Reklam geliri (sayfa)': 'Ad revenue (page)',
    'Reklam geliri (gün)': 'Ad revenue (daily)',
    'Sorgular': 'Queries',
    'Sorgu + sayfa': 'Query + page',
    'Günlük': 'Daily',
    'Reklam birimi': 'Ad unit',
    'Gelir ve trafik (günlük)': 'Revenue and traffic (daily)',
    'Kullanıcı': 'Users',
    'Yeni kullanıcı': 'New users',
    'Oturum': 'Sessions',
    'Etkileşimli oturum': 'Engaged sessions',
    'Görüntüleme': 'Views',
    'Oturum başı görüntüleme': 'Views per session',
    'Ort. oturum süresi': 'Avg session duration',
    'Etkileşim oranı': 'Engagement rate',
    'Hemen çıkma': 'Bounce rate',
    'Olay sayısı': 'Event count',
    'Reklam geliri': 'Ad revenue',
    'Reklam gösterimi': 'Ad impressions',
    'Reklam tıklaması': 'Ad clicks',
    'TO (CTR)': 'CTR',
    'Sayfa başlığı': 'Page title',
    'Sayfa yolu': 'Page path',
    'Giriş sayfası': 'Landing page',
    'Kanal': 'Channel',
    'Ortam': 'Medium',
    'Kullanıcı türü': 'User type',
    'Tarih': 'Date',
    'Saat': 'Hour',
    'Gün': 'Day',
    'Olay': 'Event',
    'Sayfa': 'Page',
    'Kazanç': 'Earnings',
    'Sayfa görüntüleme': 'Page views',
    'Sayfa RPM': 'Page RPM',
    'TBM': 'CPC',
    'Sayfa TO': 'Page CTR',
    'Temiz oturum': 'Clean sessions',
    'Şüpheli oturum': 'Suspect sessions',
    'Temiz etkileşimli': 'Clean engaged sessions',
    'Şüpheli etkileşimli': 'Suspect engaged sessions',
    'Temiz trafik': 'Clean traffic',
    'Tümü': 'All',
    'Hata': 'Error',
    "Henüz veri yok. Siteyi ve tarihi seçip 'Getir'e bas.": 'No data yet. Select a site and dates, then click Load.',
    'Google bağlı değil — bağlanmak için düğmeye basın.': 'Google not connected — click Connect Google.',
    'Yerel Google oturumu silindi. Rapor dosyaları yerinde kaldı.': 'Local Google login removed. Report files were retained.',
    'Site değişti. Raporları yeniden Getir ile yükleyin.': 'Site changed. Click Load to fetch the reports again.',
    'Google bağlantısı kurulmadı.': 'Google connection not established.',
    'Kütüphane hatası': 'Library error',
    'Kütüphaneler kuruluyor, bekle...': 'Installing libraries…',
    'Bağlantı hatası': 'Connection error',
    'İptal istendi. Devam eden API isteği tamamlanınca duracak.': 'Cancellation requested. Waiting for the current API request.',
    'AdSense kimlik kontrolü': 'AdSense identity check',
    'GSC sorgu çakışması': 'GSC query overlap',
    'Sorgu çakışması adayları': 'Query overlap candidates',
    'Sitemap / GSC farkları': 'Sitemap / GSC differences',

    'Henüz rapor yüklenmedi.': 'No report loaded yet.',
    'Site değişti; sonuçları yeniden birleştirin.': 'Site changed; combine the results again.',
    'Devam eden işlemin bitmesini bekleyin.': 'Wait for the current operation to finish.',
    'Gerçek sonuçları birleştirmek için site profili seçin. Temsili örnek bağımsızdır.': 'Select a site profile to combine real results. The sample is independent.',
    'Önce sonuçları birleştirin veya temsili örneği açın.': 'Combine results or open the sample first.',
    'AdSense eşleştirilmiş site seçin veya temsili örneği açın.': 'Select an AdSense-mapped site or open the sample.',
    'Site değişti; raporları yeniden getirin.': 'Site changed; load the reports again.',
    "Site profili seçin ve üst çubuktan Google'a bağlanın.": 'Select a site profile and connect Google from the top bar.',
    'Seçili site için AdSense hesabı ve alan adı eşleştirilmeli.': 'Map the AdSense account and domain for the selected site.',
    'Raporlar getiriliyor...': 'Loading reports...',
    "Site seçin ve Google'a bağlanın veya temsili örneği açın.": 'Select a site and connect Google, or open the sample.',
    'Site değişti. Yeni sayfa raporunu getirin veya temsili örneği açın.': 'Site changed. Load the page report or open the sample.',
    'TEMSİLİ · 2026-11-08 – 2026-11-14 · Google ve canlı tarama yok.': 'SAMPLE · 2026-11-08 – 2026-11-14 · No Google or live scan.',
    "Önce bir site profili seçin ve üst çubuktan Google'a bağlanın.": 'First select a site profile and connect Google from the top bar.',
    'Site profili seçin.': 'Select a site profile.',
    'İptal isteniyor; açık HTTP isteği bekleniyor.': 'Cancellation requested; waiting for the current HTTP request.',
    'TEMSİLİ · veri kaydedilmedi, ağ isteği yapılmadı.': 'SAMPLE · no data saved or network request made.',
    'CSV dosyalarını seçin veya temsili örneği açın.': 'Choose CSV files or open the sample.',
    "Seçili site profiliyle iki eşit dönemi Google'dan getirin.": 'Fetch two equal periods from Google for the selected site profile.',
    'İki CSV seçip tarih ve filtreleri onaylayın.': 'Choose two CSVs and confirm dates and filters.',
    "Önce Google'a bağlanıp Search Console mülkü eşlenmiş site profili seçin.": 'Connect Google and select a site profile mapped to Search Console first.',
    'Google: iki dönem alınıyor…': 'Google: fetching both periods…',
    "Site URL'sini girin ve sitemap'i keşfedin.": 'Enter the site URL and discover its sitemap.',
    "URL'leri keşfedin veya temsili örneği açın.": 'Discover URLs or open the sample.',
    'Teknik sonuçlar korunuyor; Google metrikleri temizlendi.': 'Technical results retained; Google metrics cleared.',
    'İptal isteniyor; devam eden HTTP isteğinin bitmesi bekleniyor.': 'Cancellation requested; waiting for the HTTP request to finish.',
    'Sitemap keşfi sürüyor...': 'Discovering sitemap...',
    'Canlı tarama için önce kendi sitenizin URL’lerini keşfedin.': "Discover your site's URLs before starting a live scan.",
    'URL değişti; önce yeniden keşfedin.': 'URL changed; discover again first.',
    "Önce taranacak URL'leri seçin.": 'Select URLs to audit first.',
    'Teknik denetim henüz yapılmadı.': 'No technical audit yet.',

    "Arama sorguları": "Search queries", "Sorgular alınamadı.": "Could not fetch queries.",
    "TEMSİLİ — CSV'den çıkarılmadı; Google isteği yok.": "SAMPLE — not derived from CSV; no Google request.",
    "Search Console · web": "Search Console · web",
    "Sorgu satırı dönmedi; sıfır varsayılmadı.": "No query rows returned; zero not assumed.",
    "Önceki → Sonraki (Fark)": "Previous → Current (Change)",
    "Sorgu": "Query", "Tıklama": "Clicks", "Bilinmiyor": "Unknown",
    "Yalnız web araması ve tamamlanmış veri; dönem başına en fazla 5.000 üst sorgu satırı. "
    "Anonim ve dönmeyen sorgular nedeniyle toplamlar sayfa raporuyla eşleşmeyebilir. "
    "— bilinmiyor, sıfır değildir; değişim tek başına kesin neden değildir.":
        "Final web search data; up to 5,000 top query rows per period. "
        "Anonymized and omitted queries can cause totals to differ from the page report. "
        "— means unknown, not zero; a change alone does not prove its cause.",
    "CSV filtre adı": "CSV filter label",
    "Plan kapalı. Şimdi tara veya planı etkinleştir.": "Schedule disabled. Scan now or enable the schedule.",

    "Eski sürümden veri al": "Import from previous version",
    "Eski Metrivue klasörünü seçin": "Select previous Metrivue folder",
    "Yerel verileri aktar": "Import local data",
    "Eski uygulama kapalı olmalı. Profiller, ayarlar, geçmiş ve desteklenen raporlar kopyalanır; "
    "Google oturumu aktarılmaz. Yeni klasörde veri varsa işlem durur. "
    "Aktarım başarılıysa Metrivue kapanır; yeniden açın. Devam edilsin mi?":
        "Close the old app first. Profiles, settings, history and supported reports are copied; "
        "Google login is not transferred. Existing destination data stops the import. "
        "After success, Metrivue closes; reopen it. Continue?",
    "Aktarım tamamlanamadı": "Import failed",
    "Yerel veriler aktarıldı": "Local data imported",
    "Aktarılan dosya sayısı: ": "Files copied: ",
    "Metrivue'yi yeniden açın. Eski klasör korunmuştur.": "Reopen Metrivue. The old folder is preserved.",

    "Bilgi": "Info", "Kapsam ve yorumlama": "Scope and interpretation",
    "Siteyi denetle": "Inspect site", "Karşılaştırma ayarları": "Comparison settings",
    "Search Console mülkü": "Search Console property", "Karşılaştır": "Compare",
    "Hızlı URL kontrolü": "Quick URL check", "Tek sayfada aç": "Open in single-page audit",
    "Metrikler + denetim (.md)": "Metrics + audit (.md)", "Tüm metrikler (.md)": "All metrics (.md)",
    "Tablo CSV": "Table CSV", "Takip ayarları": "Tracking settings",
    "Çoklu URL seçimlerini ekle": "Add selected URLs from multi-URL audit",
    "Metrik dönemlerini kaydet": "Save metric periods", "Kayıtlı profil": "Saved profile",
    "AdSense hesap kimliği (isteğe bağlı)": "AdSense account ID (optional)",
    "AdSense site alan adı (isteğe bağlı)": "AdSense site domain (optional)",
    "Kaynaklar: üstteki site profili": "Sources: selected site profile",
    "İki CSV aynı mülk, arama türü ve filtrelerle dışa aktarıldı.": "Both CSVs use the same property, search type and filters.",
    "Google olmadan Siteyi denetle; kendi metrikleriniz için üstten Google’a bağlanıp site seçin. Temsili örnekle başlayabilirsiniz.": "Inspect a site without Google, connect and select a site for your metrics, or start with the sample.",

    "Dönem grafikleri": "Period charts",
    "Rapor işlemleri": "Report actions",
    "1. Üstten site seçin · 2. Trafik kaybında iki dönemi getirin · 3. Kayıp URL’yi denetleyin · 4. Sonuçları birleştirin": "1. Select a site · 2. Compare traffic periods · 3. Inspect a lost URL · 4. Combine results",
    "Search Console · eşleşen URL'ler": "Search Console · matched URLs",
    "AdSense · site geliri": "AdSense · site earnings",
    "Seçili URL — teknik durum ve geçmiş": "Selected URL — technical status and history",
    "Google dizin durumu": "Google index status",
    "Trafik kaybı": "Traffic loss", "Google'dan getir": "Fetch from Google", "CSV dosyaları": "CSV files",
    "Google ile iki dönemi karşılaştırın veya CSV dosyalarınızı kullanın.": "Compare two periods using Google or your CSV files.",
    "Yerel oturumu sil": "Forget local login",
    "Trafik": "Traffic", "Sayfa performansı": "Page performance", "Trafik kaybı (CSV)": "Traffic loss (CSV)",
    "Ayrıntılı raporlar": "Detailed reports", "Site Denetimi": "Site audit", "Tek sayfa": "Single page",
    "Çoklu URL": "Multiple URLs", "Gelir": "Revenue", "Google kaynakları yükleniyor…": "Loading Google resources…",
    " · Üstteki Site listesinden Google mülkü seçin.": " · Select a Google property from the Site list.",
    "Trafik: ziyaret ve arama  ·  Site Denetimi: teknik sorunlar  ·  Gelir: AdSense  ·  Takip: değişimler": "Traffic: visits and search  ·  Site audit: technical issues  ·  Revenue: AdSense  ·  Monitor: changes",
    "Metrik": "Metric", "Bu dönem": "Current period", "Önceki dönem": "Previous period", "Değişim": "Change",
    "Site:": "Site:", "Siteleri yönet": "Manage sites", "Genel Bakış": "Overview",
    "Trafik Kaybı": "Traffic loss", "Trafik kaybını incele": "Investigate traffic loss",
    "Sayfa Analizi": "Pages", "Site Sağlığı": "Site health", "Teknik SEO": "Technical SEO",
    "AdSense Merkezi": "AdSense center", "Metrikler": "Reports", "Metrikler ve Gelir": "Metrics and revenue",
    "Takip": "Monitor", "Takip ve Geçmiş": "Monitoring & history", "Google'a Bağlan": "Connect Google",
    "Birleşik Markdown": "Combined Markdown", "Seçili URL'yi denetle": "Inspect selected URL",
    "Analytics sitesi:": "Analytics property:", "Search Console sitesi:": "Search Console property:",
    "AdSense sitesi:": "AdSense site:", "Tarih:": "Date:", "Trafik:": "Traffic:",
    "Önceki dönemle karşılaştır": "Compare previous period", "Getir": "Load",
    "Seçiliyi getir": "Load selected",
    "⏳ Çekiliyor...": "⏳ Loading...", "Hepsini tek dosyaya aktar (.md)": "Export all (.md)",
    "Bu tabloyu CSV kaydet": "Export table CSV", "Mesaj": "Message",
    "Bekleme (sn)": "Delay (s)", "Seçili URL'leri denetle": "Inspect selected URLs",
    "Temsili örnek": "Sample data", "Tümünü seç": "Select all", "URL'leri keşfet": "Discover URLs",
    "İptal": "Cancel", "İstek bütçesi": "Request budget", "Site URL": "Site URL",
    "Dosya seç": "Choose file", "En çok kayıp yaşayan URL — teknik durum ve geçmiş": "Largest loss — technical status and history",
    "En çok kayıp yaşayan URL'yi denetle": "Inspect URL with largest loss",
    "Ortak mülk (sc-domain:… veya URL öneki)": "Shared property (sc-domain:… or URL prefix)",
    "Tarih biçimi: YYYY-AA-GG · Eşit uzunluk, çakışma yok.": "Date format: YYYY-MM-DD · Equal periods, no overlap.",
    "Temsili CSV örneğini göster": "Show sample CSV", "Tıklamaları karşılaştır": "Compare clicks",
    "İki CSV'nin aynı Search Console mülkü, arama türü ve filtreleriyle dışa aktarıldığını onaylıyorum.": "I confirm both CSVs use the same Search Console property, search type and filters.",
    "İki Search Console sayfa dışa aktarımını Google hesabı olmadan karşılaştırın.": "Compare two Search Console page exports without a Google account.",
    "Önceki dönem CSV": "Previous CSV", "Sonraki dönem CSV": "Current CSV",
    "Önceki başlangıç": "Previous start", "Önceki bitiş": "Previous end",
    "Sonraki başlangıç": "Current start", "Sonraki bitiş": "Current end",
    "Başlangıç": "Start", "Bitiş": "End", "Birleşik sayfa analizi": "Combined page analysis",
    "Sayfaları getir": "Load pages", "Seçili URL'nin teknik kaydı": "Selected URL's technical record",
    "Seçili URL'yi teknik denetle": "Inspect selected page", "Raporları getir": "Load reports",
    "Resmî politika kayıtları": "Official policy records", "Gelir kırılımları": "Earnings breakdowns",
    "Haftalık performans": "Weekly performance", "Etkin kullanıcı": "Active users",
    "Sayfa gösterimi": "Page views", "Reklam gösterimi": "Ad impressions",
    "Sayfa RPM": "Page RPM", "Gösterim / sayfa": "Impressions / page",
    "Gelir farkı analizi": "Earnings change",
    "Gösterim RPM": "Impression RPM",
    "Gelire katkı": "Earnings contribution",
    "Toplam gelir farkı": "Total earnings difference",
    "Matematiksel katkılar kesin neden değildir. Üç etkenin tüm sıralamaları eşit ağırlıklıdır (Shapley); gösterilen değerler yuvarlanmıştır.":
        "Mathematical contributions do not prove causation. All factor orders have equal weight (Shapley); displayed values are rounded.",
    "Eksik veya uyarılı AdSense verisi; katkı hesaplanamadı.":
        "Incomplete or warned AdSense data; contribution unavailable.",
    "Site, para birimi veya dönem doğrulanamadı; katkı hesaplanamadı.":
        "Site, currency or period was not verified; contribution unavailable.",
    "Negatif veya tutarsız değer; katkı hesaplanamadı.":
        "Negative or inconsistent value; contribution unavailable.",
    "Sıfır sayfa veya reklam gösterimi; oran tanımsız, katkı hesaplanamadı.":
        "Zero page views or ad impressions; rate undefined, contribution unavailable.",
    "Reklam": "Ads", "Tema": "Theme", "İçerik": "Content", "Teknik": "Technical", "Diğer": "Other",
    "Tam": "Complete", "Eksik": "Incomplete", "Eşleşme yok": "Unmapped",
    "Sorgu hatası": "Query failed", "Kapsam belirsiz": "Unclear scope",
    "Uyarılı / doğrulanmadı": "Warning / unverified", "Para birimi farklı": "Currency mismatch",
    "Önceki": "Previous", "Güncel": "Current", "Dönem": "Period", "Tarih": "Date",
    "Metrik": "Metric", "Kategori": "Category", "Not": "Note", "Kaydet": "Save",
    "Değişiklik günlüğü": "Change log", "Seçili kayıt silinsin mi?": "Delete selected entry?",
    "Mülk · tüm trafik · mülk saati": "Property · all traffic · property time",
    "Mülk · web/final · Pasifik": "Property · web/final · Pacific",
    "Site · hesap saati": "Site · account time",
    "Google’dan getir": "Fetch from Google", "Yükleniyor…": "Loading…",
    "Profil seçip Google’a bağlanın.": "Select a profile and connect to Google.",
    "Profil seçin.": "Select a profile.",
    "Dönemler eşit ve çakışmasız olmalı. Son tarih en geç UTC bugün − 4 gün.":
        "Use equal, non-overlapping periods ending at least 4 days ago (UTC).",
    "Günlük açılamadı.": "Cannot open change log.",
    "Tarih bugün veya öncesi (YYYY-MM-DD), not 1–240 karakter olmalı.":
        "Use today or earlier (YYYY-MM-DD) and a note of 1–240 characters.",
    "Notlar gözlemdir, neden kanıtı değildir.": "Notes are observations and do not prove causation.",
    "— bilinmiyor · CTR farkı yüzde puan · kalite önceki / güncel":
        "— unknown · CTR change in percentage points · quality previous / current",
    "Sonuçları birleştir": "Combine results", "Markdown + HTML kaydet": "Save Markdown + HTML",
    "AI analiz sorusunu kopyala": "Copy AI analysis prompt", "Rapor klasörü": "Report folder",
    "Göster": "Show", "Kaynak sekmesine git": "Go to source", "Kaynaklar ve dönemler": "Sources and periods",
    "Listeyi yenile": "Refresh list", "Rapor kütüphanesi": "Report library",
    "URL / bulgu ara": "Search URL or finding", "Öncelikli eylemler": "Priority actions",
    "Şimdi tara": "Scan now", "Planı etkinleştir": "Enable schedule", "Planı durdur": "Disable schedule",
    "CSV filtre adı (aynı filtreler için aynı ad)": "CSV filter label (same label for same filters)",
    "Geçmiş grafikleri": "History charts", "Son değişimler": "Recent changes",
    "Teknik karşılaştırma": "Compare scans", "Önce": "Before", "Sonra": "After",
    "İstek zinciri": "Request chain", "Son URL": "Final URL", "Kelime sayısı": "Word count",
    "Değişti": "Changed", "Değişmedi": "Unchanged", "Boş": "Empty", "TEMSİLİ": "SAMPLE",
    "Tarama başarısız": "Scan failed", "HTML doğrulanamadı": "HTML unverified",
    "İki farklı geçerli tarama zamanı gerekli.": "Two distinct valid scan times are required.",
    "Yerel Markdown kaydet": "Save local Markdown", "Rapor kaydedilemedi": "Could not save report",
    "Yerel geçmiş açılamadı": "Could not open local history",
    "Yerel geçmiş açılamadı.": "Cannot open local history.",
    "Uyarılar ve olay geçmişi": "Alerts & event history",
    "Yerel eşik uyarıları": "Local threshold alerts",
    "Eşikleri kaydet": "Save thresholds",
    "Eşikler kaydedildi.": "Thresholds saved.",
    "Uyarılar zaten kayıtlı.": "Alerts already recorded.",
    "Eşik %0 ile %100 arasında olmalı (boş = kapalı).": "Threshold must be between 0% and 100% (blank = off).",
    "Yerel değerlendirme; yeni ağ isteği yok. Gözlemler kesin neden kanıtı değildir.":
        "Local evaluation only; no extra network requests. Observations do not prove causation.",
    "Zaman / Aralık": "Time / Range",
    "Tür": "Type",
    "Kaynak / URL": "Source / URL",
    "Ayrıntı": "Details",
    "Eşik uyarısı": "Threshold alert",
    "Teknik olay": "Technical event",
    "HTTP değişti": "HTTP changed",
    "Yeni bulgu": "New issue",
    "Artık gözlenmedi": "No longer observed",
    "GA4 · Oturum": "GA4 · Sessions",
    "GSC · Tıklama": "GSC · Clicks",
    "GSC · Gösterim": "GSC · Impressions",
    "GSC · CTR": "GSC · CTR",
    "GSC · Ort. sıra": "GSC · Avg position",
    "AdSense · Tahmini gelir": "AdSense · Estimated earnings",
    "KPI hedefleri": "KPI targets",
    "Yön": "Direction",
    "Hedef": "Target",
    "Güncel": "Current",
    "Hedefi kaydet": "Save target",
    "Hedefi kaldır": "Remove target",
    "Hedefler yalnız bu profilde tutulur; yeni ağ isteği yapılmaz.":
        "Targets are local to this profile; no extra network requests.",
    "Hedef sıfır veya pozitif, sonlu bir sayı olmalı.":
        "Target must be a finite non-negative number.",
    "Hedef çok büyük, çok küçük veya çok uzun.":
        "Target is too large, too small, or too long.",
    "Sayım hedefi tam sayı olmalı.": "Count target must be a whole number.",
    "Ortalama sıra hedefi en az 1 olmalı.": "Average position target must be at least 1.",
    "CTR hedefi %0 ile %100 arasında olmalı.": "CTR target must be between 0% and 100%.",
    "AdSense hedefi için güncel sonuçta bilinen para birimi gerekli.":
        "An AdSense target requires a known currency from loaded results.",
    "KPI hedefi kaydedildi.": "KPI target saved.",
    "KPI hedefi kaldırıldı.": "KPI target removed.",
    "Temsili hedef örneği; kaydedilmez.": "Sample targets only; nothing is saved.",
    "Hedefler bu profilde kapalı. Hedef değeri girip kaydedin.":
        "Targets are off for this profile. Enter and save a target.",
    "Dönem yüklenince hedef değerlendirilir.": "Targets are evaluated after a period is loaded.",
    "Hedefler yerel olarak değerlendirildi; yeni ağ isteği yok.":
        "Targets evaluated locally; no extra network requests.",
    "Hedefe ulaşıldı": "Target reached",
    "Hedefe ulaşılmadı": "Target not reached",
    "Para birimi bilinmiyor": "Currency unknown",
    "Para birimi uyuşmaz": "Currency mismatch",
    "Kapsam dışı": "Out of scope",
    "Hedef geçersiz": "Invalid target",
    "Dönem tamamlanmadı veya geçersiz": "Period incomplete or invalid",
    "Tarih işaretleri": "Date markers",
    "Tarih işareti yok.": "No date markers.",
    "Bu dönemde tarih işareti yok.": "No date markers in this period.",
    "Kullanıcı tarihi": "User date",
    "Tarihi bilinmeyen": "Date unknown",
    "Dönem dışı": "Outside period",
    "Toplu SEO denetimi": "Bulk SEO audit",
    "Önce URL'leri denetleyin veya temsili örneği açın.": "Audit URLs first or open the sample.",
    "URL seçili profilin hostunda olmalı.": "URL must match the active profile host.",
    "Yinelenmeler": "Duplicates",
    "İç bağlantılar": "Internal links",
    "Başlık / Meta / HTTPS": "Title / Meta / HTTPS",
    "JSON-LD / OG": "JSON-LD / OG",
    "Sayı": "Count",
    "Değer / Özet": "Value / Summary",
    "URL'ler": "URLs",
    "Benzersiz inlink": "Unique inlinks",
    "Derinlik": "Depth",
    "Sitemap": "Sitemap",
    "Title (kr/px)": "Title (chars/px)",
    "Meta (kr/px)": "Meta (chars/px)",
    "Meta refresh": "Meta refresh",
    "HTTP link": "HTTP links",
    "Karışık alt kaynak": "Mixed subresources",
    "HTTPS / Canonical": "HTTPS / Canonical",
    "JSON-LD": "JSON-LD",
    "Şema türleri": "Schema types",
    "Open Graph": "Open Graph",
    "Eksik temel OG": "Missing core OG",
    "Eksik OG": "Missing OG",
    "Sınır aşıldı; tam sayı bilinmiyor.": "Limit reached; exact total unknown.",
    "Canonical zinciri (hedef taranmadı / bilinmiyor)": "Canonical chain (target not scanned / unknown)",
    "Canonical zinciri (hedef bilinmiyor)": "Canonical chain (target unknown)",
    "Canonical zinciri hedefi erişilemedi (bilinmiyor)": "Canonical chain target unreachable (unknown)",
    "Canonical zincir sınırı aşıldı": "Canonical chain limit reached",
    "Canonical hedefi bilinmiyor": "Canonical target unknown",
    "Farklı canonical (hedef 200, canonical bilinmiyor)": "Different canonical (target 200, canonical unknown)",
    "Tam içerik (hash)": "Full content (hash)",
    "Yetim adayı (kısmi kapsam)": "Orphan candidate (partial scope)",
    "Taranmadı": "Not scanned",
    "Başlangıç": "Start",
    "Yönlendirme": "Redirect",
    "Bağlantılı": "Linked",
    "Var": "Yes",
    "Yok": "No",
    "Taranan URL": "Scanned URLs",
    "Doğrulanmış HTML": "Verified HTML",
    "Kısmi kapsam: bağlantılar, derinlik ve yetim adayları kesin değildir.":
        "Partial scope: links, depth, and orphan candidates are not definitive.",
    "Atlanan redirect alias": "Skipped redirect aliases",
    "Atlanan canonical grubu": "Skipped canonical groups",
    "Uygulanamaz (HTTP)": "Not applicable (HTTP)",
    "Uygun (danışma)": "OK (advisory)",
    "Kısa (danışma)": "Short (advisory)",
    "Uzun (danışma)": "Long (advisory)",
    "Meta refresh tespit edildi": "Meta refresh detected",
    "Öz-canonical": "Self-canonical",
    "Canonical eksik": "Missing canonical",
    "Birden çok canonical": "Multiple canonicals",
    "Geçersiz canonical URL": "Invalid canonical URL",
    "HTTPS sayfada HTTP canonical": "HTTP canonical on HTTPS page",
    "Farklı canonical (hedef taranmadı / bilinmiyor)": "Different canonical (target not scanned / unknown)",
    "Farklı canonical (hedef 200)": "Different canonical (target 200)",
    "Canonical → yönlendirme (zincir)": "Canonical → redirect (chain)",
    "Canonical → başka canonical (zincir)": "Canonical → another canonical (chain)",
    "Canonical döngüsü": "Canonical loop",
    "Canonical hedefi erişilemedi (bilinmiyor)": "Canonical target unreachable (unknown)",
    "HTTPS düşüşü (downgrade)": "HTTPS downgrade",
    "Son URL HTTP": "Final URL HTTP",
    "Tek yönlendirme → HTTPS": "Single redirect → HTTPS",
    "Uyarı (bozuk/sınır aşımı)": "Warning (invalid/limit reached)",
    "Gözlenmedi (0)": "Not observed (0)",
    "Yinelenme adayı gözlenmedi.": "No duplicate candidates observed.",
    "Danışma amaçlı yaklaşık piksel tahmini; Google sıralama veya kesin kesilme garantisi değildir.":
        "Advisory approximate pixel estimate; not a Google ranking or truncation guarantee.",
    "Yalnız statik HTML kanıtı; harici şema indirme veya Google zengin sonuç doğrulaması yapılmaz.":
        "Static HTML evidence only; no external schema fetching or Google rich result validation.",
    "Dil / Viewport": "Language / Viewport",
    "html lang": "html lang",
    "hreflang": "hreflang",
    "x-default": "x-default",
    "Viewport": "Viewport",
    "Dil etiketi geçerli": "Valid language tag",
    "Dil etiketi eksik": "Missing language tag",
    "Dil etiketi geçersiz": "Invalid language tag",
    "Dil etiketi çakışıyor": "Conflicting language tags",
    "hreflang geçerli": "Valid hreflang",
    "hreflang geçersiz": "Invalid hreflang",
    "hreflang çakışıyor": "Conflicting hreflang",
    "Kısmi (sınır aşıldı)": "Partial (limit reached)",
    "x-default çakışıyor": "Conflicting x-default",
    "x-default boş": "Empty x-default",
    "x-default geçersiz": "Invalid x-default",
    "Geçersiz href'ler": "Invalid hrefs",
    "Viewport yok": "No viewport",
    "Viewport: width=device-width": "Viewport: width=device-width",
    "Viewport: width=device-width yok": "Viewport: no width=device-width",
    "Viewport içeriği boş": "Viewport content empty",
    "Geçersiz etiketler": "Invalid tags",
    "Çakışan etiketler": "Conflicting tags",
    "Yalnız statik HTML dil etiketi ve viewport beyanı; dil etiketleri biçimsel kontrol edilir, gerçek mobil simülasyon, dil tespiti, kayıtlı kod veya dış URL doğrulaması yapılmaz. Eksik/doğrulanmamış veri bilinmiyor kalır.":
        "Static HTML language tag and viewport declarations only; tags are checked syntactically, not real mobile simulation, language detection, registry validation, or external URL validation. Missing/unverified data stays unknown.",
    "Takip URL'leri (bir satırda bir URL)": "Tracked URLs (one per line)",
    "Teknik SEO'da seçilen URL'leri ekle": "Add selected SEO URLs",
    "Yüklenen metrik dönemlerini kaydet": "Save loaded metric periods", "Aralık (saat)": "Interval (hours)",
    "Kapat": "Close", "Kaydet ve seç": "Save and select", "Sil": "Delete", "Yeni": "New",
    "Site adı": "Site name", "Başlangıç URL'si": "Starting URL",
    "Search Console mülkü (isteğe bağlı)": "Search Console property (optional)",
    "GA4 mülk kimliği (isteğe bağlı)": "GA4 property ID (optional)",
    "AdSense hesap kimliği": "AdSense account ID", "AdSense site alan adı": "AdSense domain",
    "Google kimlikleri isteğe bağlıdır; bağlandıktan sonra listeden seçebilirsiniz. Eşleştirmeler otomatik tahmin edilmez. AdSense için hesap ve alan adı birlikte gerekir.": "Google IDs are optional; select them after connecting. Mappings are never guessed. AdSense requires both account and domain.",
    "Tam URL": "Exact URL", "Önceki tıklama": "Previous clicks", "Sonraki tıklama": "Current clicks",
    "Fark": "Change", "GSC tıklama": "GSC clicks", "Gösterim": "Impressions", "Ort. sıra": "Avg position",
    "GA4 görüntüleme": "GA4 views", "AdSense tahmini gelir": "AdSense estimated earnings",
    "Tarama (UTC)": "Scan (UTC)", "Tarama UTC": "Scan UTC", "AdSense geliri": "AdSense earnings",
    "Adres": "Address", "Kapsam": "Scope", "İşlem": "Action", "Konu": "Topic",
    "İlk tespit": "First detected", "Son tespit": "Last detected", "Uyarı tarihi": "Warning date",
    "Etkilenen istek": "Affected requests", "Kırılım": "Breakdown", "Grup": "Group", "Tahmini gelir": "Estimated earnings",
    "Öncelik": "Priority", "Bulgu": "Finding", "Kırık": "Broken", "Kaynak": "Source", "Kanıt": "Evidence",
    "Durum ve dönem": "Status and period", "Rapor dosyası": "Report file", "Boyut (bayt)": "Size (bytes)",
    "Dönem başlangıcı / tarama UTC": "Period start / scan UTC", "Dönem bitişi": "Period end",
    "Değer": "Value", "Kayıt UTC": "Recorded UTC", "Son tarama UTC": "Last scan UTC", "Durum": "Status",
    "Açık tema": "Light theme", "Koyu tema": "Dark theme", "Dil": "Language",
    "Manuel site seçimi": "Manual selection", "Google bağlı": "Google connected", "Google bağlı değil": "Google not connected",
    "Yerel mod": "Local mode", ": seçili": ": selected", ": erişilemiyor": ": unavailable", ": eşlenmedi": ": unmapped",
    "Site profilleri açılamadı: ": "Could not open site profiles: ",
    "Bilinen veri yok": "No known data", "Son 30 gözlem · sıralı, zaman ölçekli değil": "Last 30 observations · ordered, not time-scaled",
    "URL listesi içe aktar": "Import URL list", "URL listesi seç": "Choose URL list",
    "URL listeleri": "URL lists", "Tüm dosyalar": "All files", "Liste içe aktar": "Import list",
    "Geçerli URL": "Valid URLs", "Atlanan satırlar": "Skipped rows",
    "Seçimi temizle": "Clear selection", "Seçilenleri içe aktar": "Import selected", "Satır": "Line",
    "En az bir URL seçin.": "Select at least one URL.",
    "Geçersiz veya kapsam dışı satır yok.": "No invalid or out-of-scope rows.",
    "Satır sınırı aşıldı; liste kısmi.": "Row limit reached; the list is partial.",
    "İlk 300 atlanan satır gösteriliyor.": "Showing the first 300 skipped rows.",
    "(ilk satır: {0})": "(first line: {0})",
    "Boş URL": "Empty URL", "Boşluk veya kontrol karakteri içeriyor": "Contains whitespace or control characters",
    "Yalnızca http/https desteklenir": "Only http/https URLs are supported",
    "Kimlik bilgisi içeren URL kabul edilmez": "URLs with credentials are not accepted",
    "Geçersiz URL": "Invalid URL",
    "Profil kapsamı dışında (farklı host veya port)": "Outside profile scope (different host or port)",
    "Tekrar eden URL": "Duplicate URL", "Liste sınırı aşıldı (en fazla 500 URL)": "List limit reached (at most 500 URLs)",
    "URL listesi içe aktarılamadı": "Could not import URL list",
    "Dosya boyutu sınırı aşıldı (en fazla 1 MiB).": "File size limit exceeded (at most 1 MiB).",
    "Dosya UTF-8 olarak okunamadı.": "The file could not be read as UTF-8.",
    "Dosya okunamadı.": "The file could not be read.", "URL listesi okunamadı.": "Could not read URL list.",
    "CSV biçimi geçersiz veya alan çok uzun.": "CSV format is invalid or a field is too long.",
    "Duraklat": "Pause", "Devam et": "Resume",
    "Duraklatıldı; aktif istek bittiğinde yeni istek başlatılmayacak.": "Paused; no new request will start after the active request finishes.",
    "Devam ediyor…": "Resuming…",
    "Duraklatılan işlem sona erdi; yeniden başlatmanız gerekiyor.": "The paused operation ended; restart the scan.",
    "Teknik tarama sürüyor...": "Technical scan running...", "Sitemap keşfi sürüyor...": "Discovering sitemap...",
    "Tamamlandı.": "Complete.", "Kısmi tarama; taranmayanlar bekliyor.": "Partial scan; some URLs were not scanned.",
    "İptal edildi; sonuçlar kısmi.": "Cancelled; results are partial.",
    "Kalite": "Quality", "Para birimi": "Currency", "Oluşturma UTC": "Generated UTC", "Profil": "Profile",
    "Kaydedildi: ": "Saved: ", "Haftalık raporu kaydet": "Save weekly report",
    "Önce iki dönemin verisini yükleyin.": "Load the two periods first.",
    "Yerel rapor": "Local report",
    "Haftalık rapor Markdown ve CSV olarak yerelde kaydedilecek. Profil, trafik ve gelir bilgilerini paylaşmadan önce kontrol edin. Devam edilsin mi?": "The weekly report will be saved locally as Markdown and CSV. Check profile, traffic and earnings details before sharing. Continue?",
    "Önceki / Güncel": "Previous / Current", "Kaynak özeti": "Source summary", "Notlar": "Notes",
    "Teknik olaylar": "Technical events", "Önceki kalite": "Previous quality", "Güncel kalite": "Current quality",
    "Kaynak kimliği": "Source ID", "Veri türü": "Data type", "Gerçek veri": "Real data", "TEMSİLİ veri": "SAMPLE data",
    "Güncel dönem": "Current period", "Mülk · tüm trafik · mülk saati": "Property · all traffic · property timezone",
    "Mülk · web/final · Pasifik": "Property · web/final · Pacific", "Site · hesap saati": "Site · account timezone",
    "Bu dönemlerde kayıtlı not yok.": "No saved notes in these periods.",
    "Bu dönemlerde teknik olay yok.": "No technical events in these periods.",
    "Eksik değer — olarak gösterilir ve sıfır sayılmaz; 0 gerçek sıfırdır. Kalite 'Tam' değilse, para birimleri farklıysa veya önceki değer sıfırsa yüzde değişim hesaplanmaz. Kaynaklar kendi saat dilimlerindedir; farklı tarih ve kapsam olabilir. Notlar ve teknik olaylar gözlemdir, kesin neden kanıtı değildir. * doğrulanmamış değeri gösterir. Profil, trafik ve gelir bilgilerini paylaşmadan önce kontrol edin.": "Missing values appear as — and are not zero; 0 is a real zero. Percentage change is omitted when quality is not Complete, currencies differ or the previous value is zero. Sources keep their own timezones and may cover different dates or scope. Notes and technical events are observations, not proof of cause. * marks unverified values. Check profile, traffic and earnings details before sharing."
}


EN.update({
    'Yüksek': 'High',
    'İncele': 'Review',
    'Fırsat / kontrol': 'Opportunity / check',
    'GSC CTR fırsatı': 'GSC CTR opportunity',
    'Analiz sorusu panoya kopyalandı. Raporu paylaşmadan önce özel bilgileri kontrol edin.': 'Analysis prompt copied. Review private information before sharing the report.',
    'Bu filtrede eylem yok; kaynak durumlarını kontrol edin.': 'No actions match this filter; check source status.',
    'Kaynak sekmesine geçmek için gerçek bir eylem seçin.': 'Select a real action to go to its source.',
    'İki dosya yerelde kaydedilecek. Trafik, gelir ve URL bilgilerini paylaşmadan önce kontrol edin. Devam edilsin mi?': 'Two files will be saved locally. Review traffic, revenue and URLs before sharing. Continue?',
    'Kaynakta temsili veri açık; gerçek sonuçları yeniden yükleyin.': 'The source displays sample data; reload real results.',
    'URL güncel kaynak tablosunda yok; kaynak dönemini kontrol edin.': 'The URL is not in the current source table; check the source period.',
    'Yerel rapor kütüphanesi okunamadı.': 'Could not read the local report library.',
    'Klasör açılamadı': 'Could not open folder',
    'Teknik bulgular kesin neden değildir.': 'Technical findings do not prove the cause.',
    'Önerilen adım': 'Suggested action',
    'Kaynak / dönem': 'Source / period',
    'Kaynak metinleri özgün dilinde kalabilir.': 'Source evidence may remain in its original language.',
    'yüksek': 'high',
    'inceleme': 'review',
    'fırsat/kontrol': 'opportunity/check',
    'eylem': 'actions',
    'seçili dönem': 'selected period',
    'önceki dönem': 'previous period',
    'İlk 300 ekranda, tümü raporda.': 'First 300 shown; all are in the report.',
    '(Manuel seçim)': '(Manual selection)',
})


EN.update({
    'Kapsam ve dönem': 'Scope and period',
    'Yerel takip': 'Local monitoring',
    'Orta': 'Medium',
    'Bekliyor': 'Pending',
    'Bulgu yok': 'No findings',
    'Politika': 'Policy',
    'Seçili gelir': 'Selected revenue',
    'Önceki gelir': 'Previous revenue',
    'Trafik kaynağı': 'Traffic source',
    'Geçmiş yok': 'No history',
    'Tüm dosyalar': 'All files',
    "Tam URL eşleşmesi; farklı host, yol, sorgu ve mobil URL'ler ayrı kalır. Bilinmiyor ≠ 0. En fazla 5.000 satır/kaynak alınır; Google tüm satırları döndürmeyebilir. Kaynakların saat dilimi ve güncelliği farklı olabilir. AdSense URL'si canonical olarak dönebilir. Teknik tarama tarihi, metrik döneminden bağımsızdır.": 'Exact URL matching; different hosts, paths, queries and mobile URLs remain separate. Unknown is not zero. Up to 5,000 rows per source; Google may not return every row. Source timezones and freshness may differ. AdSense URLs may be canonical. Technical scan date is independent of the metric period.',
    'Gelir tahminidir; dönemler hesap saat dilimindedir. Kırılımlar birbirine eklenmez. Resmî politika kayıtları seçili gelir döneminden bağımsızdır; boş liste güvence değildir. Gelir düşüşü tek başına neden veya politika ihlali göstermez.': 'Revenue is estimated; periods use account timezone. Do not add breakdowns together. Official policy records are independent of the selected revenue period; an empty list is not a guarantee. A revenue decline alone does not establish a cause or policy violation.',
    'Yalnız Metrivue açıkken teknik tarama planı çalışır. Google verileri kullanıcı yüklediğinde kaydedilir. Taranmayan veya erişilemeyen hedef düzelmiş kabul edilmez. Grafikler ayrı gerçek dönemleri gösterir; CSV sayfa tıklamaları site toplamı değildir.': 'The local technical scan schedule runs only while Metrivue is open. Google data is saved when the user loads it. Unscanned or unreachable targets are not considered fixed. Charts show separate actual periods; CSV page clicks are not site totals.',
    'Mülk ve tarih aralığı kullanıcı beyanıdır; URL kapsamı kontrol edildi. CSV sayfa raporlarında tarih, arama türü ve filtreler doğrulanamaz. İki dışa aktarım aynı mülk, arama türü ve filtrelerden olmalıdır. Eksik satırlar ve boş tıklamalar bilinmiyor; sıfır değildir.': 'Property and date range are declared by the user; URL scope was checked. CSV page reports cannot verify dates, search type or filters. Both exports must use the same property, search type and filters. Missing rows and blank clicks are unknown, not zero.',
})


EN.update({'Arama farkı analizi': 'Search clicks change', 'Matematiksel gösterim ve CTR katkıları neden kanıtı değildir; ortalama sıra yalnız gözlemdir. Gösterilen değerler yuvarlanmıştır.': 'Mathematical impression and CTR contributions are not proof of causation; average position is only an observation. Displayed values are rounded.', 'Eksik veya uyarılı Search Console verisi; katkı hesaplanamadı.': 'Incomplete or warned Search Console data; contribution unavailable.', 'Search Console mülkü veya dönem doğrulanamadı; katkı hesaplanamadı.': 'Search Console property or period unverified; contribution unavailable.', 'Tutarsız tıklama, gösterim veya CTR; katkı hesaplanamadı.': 'Inconsistent clicks, impressions or CTR; contribution unavailable.', 'Sıfır gösterim: CTR tanımsız; katkı hesaplanamadı.': 'Zero impressions: CTR undefined; contribution unavailable.', 'Ort. sıra (yalnız gözlem)': 'Avg. position (observation only)', 'Toplam tıklama farkı': 'Total clicks difference', 'Tıklamaya katkı': 'Clicks contribution', 'Aynı mülk/döneme ait seçili Google sayfa karşılaştırması yok.': 'No selected Google page comparison for the same property and periods.', 'Seçili sayfa (yalnız dönen satır; site toplamı değildir)': 'Selected page (returned row only; not site total)', 'Seçili sorgu (yalnız dönen satır; sayfa/site toplamı değildir)': 'Selected query (returned row only; not page/site total)'})


def translate(text, language):
    from .localized_status import LocalizedStatus
    if isinstance(text, LocalizedStatus):
        return text.english if language == "en" else str(text)
    if language != "en":
        return text
    if text in EN:
        return EN[text]
    ready = re.fullmatch(r"Hazır\. (\d+) Analytics sitesi, (\d+) Search Console sitesi, (\d+) AdSense hesabı bulundu\.(.*)", text, flags=re.S)
    if ready:
        ga, sc, ad, note = ready.groups()
        return f"Ready. Found {ga} Analytics properties, {sc} Search Console properties and {ad} AdSense accounts.{note}"
    saved_alerts = re.fullmatch(r"(\d+) yeni yerel uyarı kaydedildi\.", text)
    if saved_alerts:
        count = saved_alerts.group(1)
        return f"{count} new local alert recorded." if count == "1" else f"{count} new local alerts recorded."
    imported = re.fullmatch(r"(\d+) URL içe aktarıldı · (\d+) URL listede zaten vardı\.", text)
    if imported:
        added, already = imported.groups()
        noun = "URL" if added == "1" else "URLs"
        return f"{added} {noun} imported · {already} already in the list."
    scan_status = re.fullmatch(
        r"(\d+)/(\d+) URL işlendi · (\d+) istek\. (Tamamlandı\.|Kısmi tarama; taranmayanlar bekliyor\.|İptal edildi; sonuçlar kısmi\.)(.*)",
        text, flags=re.S)
    if scan_status:
        done, total, calls, suffix, note = scan_status.groups()
        return f"{done}/{total} URLs processed · {calls} requests. {translate(suffix, 'en')}{note}"
    scan_progress = re.fullmatch(r"Teknik tarama: (\d+)/(\d+) URL işlendi · (\d+)/(\d+) istek \(bütçe\)\.", text)
    if scan_progress:
        done, total, calls, budget = scan_progress.groups()
        return f"Technical scan: {done}/{total} URLs processed · {calls}/{budget} requests (budget)."
    discover_progress = re.fullmatch(r"Sitemap keşfi sürüyor… (\d+)/(\d+) istek \(bütçe\)\.", text)
    if discover_progress:
        calls, budget = discover_progress.groups()
        return f"Discovering sitemap… {calls}/{budget} requests (budget)."
    counts = re.fullmatch(r"(\d+) (not|teknik olay)", text)
    if counts:
        number, word = counts.groups()
        singular = number == "1"
        if word == "not":
            return f"{number} note" if singular else f"{number} notes"
        return f"{number} technical event" if singular else f"{number} technical events"
    for pattern, template in (
        (r"Gözlendi \((\d+)\)", "Observed ({0})"),
        (r"Temel OG mevcut \((\d+\+?)\)", "Core OG present ({0})"),
        (r"Eksik temel OG \((\d+\+?)\)", "Missing core OG ({0})"),
        (r"OG sınır aşıldı \((\d+\+?)\)", "OG limit reached ({0})"),
        (r"Doğrudan HTTPS \(([^)]+)\)", "Direct HTTPS ({0})"),
        (r"Yönlendirme zinciri \((\d+)\)", "Redirect chain ({0})"),
        (r"Canonical hedefi HTTP (\d+)", "Canonical target HTTP {0}"),
        (r"Hata: (.+)", "Error: {0}"),
    ):
        match = re.fullmatch(pattern, text)
        if match:
            return template.format(match.group(1))
    # Compound report headings are generated from stable Turkish identifiers.
    for prefix, label in (("Önceki ", "Previous "), ("Değişim ", "Change "),
                          ("GA · ", "GA · "), ("SC · ", "SC · "), ("AD · ", "AD · "),
                          ("AD+GA · ", "AD+GA · ")):
        if text.startswith(prefix) and text[len(prefix):] in EN:
            return label + EN[text[len(prefix):]]
    suffix = " (Yetki yok)"
    if text.endswith(suffix):
        base = text[:-len(suffix)]
        translated = translate(base, language)
        if translated != base:
            return translated + " (No access)"
    return text


def metric_count_text(count, notes=(), language="tr"):
    caption = (f"{count} rows · Blank means unknown (not zero)" if language == "en"
               else f"{count} satır · Boş değer bilinmiyor (sıfır değil)")
    # Provider notes remain unmodified evidence; only known UI labels translate.
    return caption + ("\n" + "\n".join(notes) if notes else "")


class CanonicalCombo(ttk.Combobox):
    """Translate display labels only; get/set and persisted choices remain canonical."""
    def __init__(self, parent, *, values, translate_indexes=None, **kwargs):
        self._canonical = tuple(values)
        self._translate_indexes = translate_indexes
        self._language = "tr"
        super().__init__(parent, values=self._display_values(), **kwargs)
        self._mv_relocalize = self.relocalize

    def _display_values(self):
        displays = list(self._canonical)
        indexes = range(len(displays)) if self._translate_indexes is None else self._translate_indexes
        for index in indexes:
            if index < len(displays):
                label = translate(self._canonical[index], self._language)
                # Never alter a provider label or confuse it with a translated sentinel.
                while label in displays[:index] + displays[index+1:]:
                    label += " ·"
                displays[index] = label
        return displays

    def get(self):
        index = self.current()
        return self._canonical[index] if 0 <= index < len(self._canonical) else super().get()

    def set(self, value):
        if value in self._canonical:
            self.current(self._canonical.index(value))
        else:
            super().set(value)

    def configure(self, cnf=None, **kwargs):
        if isinstance(cnf, dict):
            kwargs = {**cnf, **kwargs}
            cnf = None
        if "values" in kwargs:
            value = self.get()
            self._canonical = tuple(kwargs["values"])
            kwargs["values"] = self._display_values()
            result = super().configure(cnf, **kwargs)
            if value in self._canonical:
                self.set(value)
            return result
        return super().configure(cnf, **kwargs)

    config = configure

    def relocalize(self, language):
        index = self.current()
        self._language = language
        super().configure(values=self._display_values())
        if 0 <= index < len(self._canonical):
            self.current(index)


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def localize(root, language):
    """Remember original static display labels, never mutate combobox data or IDs."""
    for w in walk(root):
        if hasattr(w, "_mv_relocalize"):
            w._mv_relocalize(language)
        if isinstance(w, (tk.Label, tk.Button, ttk.Label, ttk.Button, ttk.Checkbutton, ttk.Radiobutton, ttk.Menubutton)):
            if "textvariable" in w.keys() and w.cget("textvariable"):
                continue
            raw = w.cget("text")
            original = getattr(w, "_mv_original_text", raw)
            if original in EN:
                w._mv_original_text = original
                w.configure(text=translate(original, language))
        elif isinstance(w, ttk.Notebook):
            for tab in w.tabs():
                originals = getattr(w, "_mv_tabs", {})
                original = originals.setdefault(tab, w.tab(tab, "text"))
                w._mv_tabs = originals
                w.tab(tab, text=translate(original, language))
        elif isinstance(w, ttk.Treeview):
            originals = getattr(w, "_mv_headings", {})
            for col in w["columns"]:
                current = w.heading(col, "text")
                # Dynamic legacy tables can reuse column names with new labels.
                original = originals.get(col, current)
                if current not in (original, translate(original, "en")):
                    original = current
                originals[col] = original
                w.heading(col, text=translate(original, language))
            w._mv_headings = originals


def window_geometry(screen_width, screen_height):
    """Fit the initial window within a small desktop, allowing for taskbar/title."""
    return f"{min(1440, max(640, screen_width - 32))}x{min(850, max(480, screen_height - 90))}"


def rounded_rows(size=18, radius=6):
    """Pixel spans for a rounded rectangle. Small image is stretched by ttk."""
    spans = []
    for y in range(size):
        distance = max(radius - y - 0.5, y - (size - radius - 0.5), 0)
        inset = max(0, round(radius - (max(0, radius * radius - distance * distance) ** 0.5)))
        spans.append((inset, size - inset))
    return spans


SURFACE_LAYOUT_SIZE = 24
SURFACE_BORDER = 10
CONTROL_TILE = (96, 40)
CARD_TILE = (128, 64)


def _rounded_image(root, fill, border, tile=CONTROL_TILE):
    """Same nine-slice pixels, with a larger repeatable fill/edge tile.

    Tk tiles rather than scales the centre and edges. A 24px source with
    a 10px border leaves only a 4px repeat in each axis: large surfaces
    require thousands of image blits during interactive resizing.
    Keep the original 24px corner pixels and enlarge only the flat spans.
    """
    size, radius = SURFACE_LAYOUT_SIZE, 9
    width, height = tile
    assert width >= size and height >= size
    image = tk.PhotoImage(master=root, width=width, height=height)
    spans = rounded_rows(size=size, radius=radius)
    for y in range(height):
        original_y = (y if y < SURFACE_BORDER else
                      size - (height-y) if y >= height-SURFACE_BORDER else SURFACE_BORDER)
        left, right = spans[original_y]
        image.put(border, to=(left, y, right + width-size, y + 1))
        if 0 < original_y < size - 1:
            inside_left = max(left + 1, spans[original_y-1][0], spans[original_y+1][0])
            inside_right = min(right - 1, spans[original_y-1][1], spans[original_y+1][1]) + width-size
            if inside_right > inside_left:
                image.put(fill, to=(inside_left, y, inside_right, y + 1))
    return image


def _modern_theme(root, style, theme, p):
    """Native ttk controls with stretchable custom surfaces, no new dependencies."""
    name = "Metrivue_" + theme
    if "clam" not in style.theme_names():
        return
    owner = root._root()
    images = getattr(owner, "_metrivue_theme_images", None)
    if images is None:
        images = owner._metrivue_theme_images = {}
    if name not in style.theme_names():
        style.theme_create(name, parent="clam")
        style.theme_use(name)
        keep = images[name] = []
        def surface(element, default, states, tile=CONTROL_TILE):
            def img(colors):
                value = _rounded_image(owner, *colors, tile=tile)
                keep.append(value)
                return value
            style.element_create(element, "image", img(default),
                                 *((state, img(colors)) for state, colors in states),
                                 # The actual source image is larger but its
                                 # requested element geometry is unchanged.
                                 width=SURFACE_LAYOUT_SIZE, height=SURFACE_LAYOUT_SIZE,
                                 border=SURFACE_BORDER, padding=3, sticky="nsew")
        def button_layout(element):
            return [(element, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [
                    ("Button.label", {"sticky": "nsew"})]})]})]
        surface("MV.Button", (p["surface"], p["border"]), [
            ("disabled", (p["bg"], p["border"])), ("pressed", (p["selected"], p["accent"])),
            ("focus", (p["surface"], p["accent"])), ("active", (p["selected"], p["border"]))])
        surface("MV.Primary", (p["primary"], p["primary"]), [
            ("disabled", (p["border"], p["border"])), ("pressed", (p["primary_pressed"], p["primary_pressed"])),
            ("focus", (p["primary"], p["accent"])), ("active", (p["primary_hover"], p["primary_hover"]))])
        surface("MV.Tab", (p["bg"], p["bg"]), [
            ("selected", (p["selected"], p["selected"])), ("active", (p["surface"], p["border"]))])
        surface("MV.Card", (p["surface"], p["border"]), [], tile=CARD_TILE)
        surface("MV.Field", (p["surface"], p["input_border"]), [
            ("disabled", (p["bg"], p["border"])),
            ("focus", (p["surface"], p["accent"]))])
        style.layout("TButton", button_layout("MV.Button"))
        style.layout("Primary.TButton", button_layout("MV.Primary"))
        style.layout("Card.TFrame", [("MV.Card", {"sticky": "nsew"})])
        # Keep native editable text areas and the combobox arrow, replacing only their outer fields.
        style.layout("TEntry", [("MV.Field", {"sticky": "nsew", "children": [
            ("Entry.padding", {"sticky": "nsew", "children": [
                ("Entry.textarea", {"sticky": "nsew"})]})]})])
        style.layout("TCombobox", [("MV.Field", {"sticky": "nsew", "children": [
            ("Combobox.downarrow", {"side": "right", "sticky": "ns"}),
            ("Combobox.padding", {"sticky": "nsew", "children": [
                ("Combobox.textarea", {"sticky": "nsew"})]})]})])
        style.layout("TNotebook.Tab", [("MV.Tab", {"sticky": "nsew", "children": [
            ("Notebook.padding", {"side": "top", "sticky": "nsew", "children": [
                ("Notebook.focus", {"side": "top", "sticky": "nsew", "children": [
                    ("Notebook.label", {"side": "top", "sticky": ""})]})]})]})])
    else:
        style.theme_use(name)


def apply_palette(root, theme):
    p = PALETTES[theme]
    style = ttk.Style(root)
    _modern_theme(root, style, theme, p)
    style.configure(".", background=p["bg"], foreground=p["text"], font=("Segoe UI", 10),
                    bordercolor=p["border"], lightcolor=p["border"], darkcolor=p["border"],
                    troughcolor=p["bg"], focuscolor=p["accent"], relief="flat")
    style.configure("Brand.TFrame", background=p["header"])
    style.configure("Brand.TLabel", background=p["header"], foreground=p["accent"],
                    font=("Segoe UI", 20, "bold"))
    style.configure("BrandMuted.TLabel", background=p["header"], foreground=p["muted"])
    style.configure("BrandTagline.TLabel", background=p["header"], foreground=p["muted"],
                    font=("Segoe UI", 10))
    style.configure("Card.TFrame", background=p["bg"])
    style.configure("CardInner.TFrame", background=p["surface"])
    style.configure("Card.TLabel", background=p["surface"], foreground=p["text"])
    style.configure("CardSummary.TLabel", background=p["surface"], foreground=p["text"],
                    font=("Segoe UI", 12, "bold"))
    style.configure("Primary.TButton", foreground=p["on_primary"], background=p["bg"],
                    font=("Segoe UI", 10, "bold"), padding=(12, 5))
    style.map("Primary.TButton", foreground=[("disabled", p["muted"]), ("!disabled", p["on_primary"])])
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabel", background=p["bg"], foreground=p["text"])
    style.configure("Muted.TLabel", foreground=p["muted"])
    style.configure("Alert.TLabel", foreground=p["warn"])
    style.configure("TButton", background=p["bg"], foreground=p["text"], padding=(10, 4))
    style.map("TButton", background=[("active", p["bg"])], foreground=[("disabled", p["disabled"]), ("active", p["selected_text"])])
    for name in ("TEntry", "TCombobox"):
        style.configure(name, fieldbackground=p["surface"], foreground=p["text"], insertcolor=p["text"],
                        bordercolor=p["input_border"], padding=(6, 3), insertwidth=2, selectbackground=p["selected"], selectforeground=p["selected_text"],
                        arrowcolor=p["muted"], arrowsize=12)
        style.map(name, fieldbackground=[("readonly", p["surface"]), ("disabled", p["bg"])],
                  foreground=[("disabled", p["disabled"]), ("readonly", p["text"])])
    style.configure("TNotebook", background=p["bg"], borderwidth=0, bordercolor=p["bg"],
                    lightcolor=p["bg"], darkcolor=p["bg"], tabmargins=(0, 2, 0, 3))
    style.configure("Compact.Shell.TNotebook.Tab", padding=(10, 1))
    style.configure("Compact.TNotebook.Tab", padding=(8, 1))
    style.configure("Compact.Treeview.Heading", padding=(8, 1))
    style.configure("TNotebook.Tab", padding=(14, 5), background=p["bg"], foreground=p["muted"])
    style.map("TNotebook.Tab", background=[("selected", p["selected"]), ("active", p["selected"])],
              foreground=[("selected", p["selected_text"]), ("active", p["selected_text"])])
    style.configure("Shell.TNotebook.Tab", font=("Segoe UI", 11, "bold"), padding=(20, 7))
    style.configure("Treeview", borderwidth=0, relief="flat", background=p["surface"], fieldbackground=p["surface"],
                    bordercolor=p["surface"], lightcolor=p["surface"], darkcolor=p["surface"], foreground=p["text"],
                     rowheight=max(26, tkfont.Font(root=root, family="Segoe UI", size=10).metrics("linespace")+6))
    style.map("Treeview", background=[("selected", p["selected"])], foreground=[("selected", p["selected_text"])])
    style.configure("Treeview.Heading", background=p["header"], foreground=p["muted"], relief="flat", padding=(8, 5), font=("Segoe UI", 10, "bold"))
    style.map("Treeview.Heading", background=[("active", p["selected"])])
    style.configure("TProgressbar", background=p["accent"], troughcolor=p["surface"], borderwidth=0, thickness=6)
    for orient in ("Vertical", "Horizontal"):
        style.configure(orient + ".TScrollbar", background=p["border"], troughcolor=p["bg"],
                        borderwidth=0, arrowsize=12, relief="flat")
        style.map(orient + ".TScrollbar", background=[("active", p["muted"])])
    style.configure("TLabelframe", borderwidth=1, relief="solid")
    style.configure("TLabelframe.Label", background=p["bg"], foreground=p["muted"],
                    font=("Segoe UI", 10, "bold"))
    for name in ("TCheckbutton", "TRadiobutton", "Health.TRadiobutton", "Card.TCheckbutton", "Card.TRadiobutton"):
        control_bg = p["surface"] if name.startswith("Card.") else p["bg"]
        style.configure(name, background=control_bg, foreground=p["text"], indicatorbackground=p["surface"], indicatorforeground=p["accent"])
        style.map(name, background=[("active", control_bg)], foreground=[("disabled", p["disabled"]), ("active", p["text"])], indicatorbackground=[("disabled", p["bg"]), ("selected", p["selected"]), ("!selected", p["surface"])], indicatorforeground=[("disabled", p["disabled"]), ("!disabled", p["accent"])])
    root.option_add("*TCombobox*Listbox.background", p["surface"])
    root.option_add("*TCombobox*Listbox.foreground", p["text"])
    root.option_add("*TCombobox*Listbox.selectBackground", p["selected"])
    root.option_add("*TCombobox*Listbox.selectForeground", p["selected_text"])
    for w in walk(root):
        # ttk.Entry/Combobox inherit tk.Entry methods but not its classic options.
        if isinstance(w, ttk.Treeview):
            for tag, color in (("up", p["good"]), ("down", p["bad"]), ("high", p["bad"]),
                               ("loss", p["bad"]), ("unknown", p["muted"])):
                w.tag_configure(tag, foreground=color)
            continue
        if isinstance(w, ttk.Widget):
            continue
        if isinstance(w, (tk.Tk, tk.Toplevel, tk.Frame, tk.Label)):
            w.configure(background=p["bg"])
            if isinstance(w, tk.Label):
                w.configure(foreground=p["text"])
        elif isinstance(w, (tk.Entry, tk.Text, tk.Listbox)):
            w.configure(background=p["surface"], foreground=p["text"], relief="flat", borderwidth=0, highlightthickness=1, highlightbackground=p["border"], highlightcolor=p["accent"], selectbackground=p["selected"],
                        selectforeground=p["selected_text"])
            if isinstance(w, (tk.Entry, tk.Text)):
                w.configure(insertbackground=p["text"])
        elif isinstance(w, tk.Button):
            w.configure(background=p["surface"], foreground=p["text"], relief="flat", borderwidth=0, highlightthickness=1, highlightbackground=p["border"], highlightcolor=p["accent"], padx=10, pady=5, activebackground=p["selected"],
                        activeforeground=p["selected_text"], disabledforeground=p["disabled"])
        elif isinstance(w, tk.Canvas):
            w.configure(background=p["surface"])
    return p

EN.update({
    "Değişiklik öncesi / sonrası":"Change before / after",
    "Olay günü hariçtir; bekleme yalnız sonraki döneme eklenir. Kullanıcı tarihi veya UTC günü, kaynakların kendi takvim günleriyle karşılaştırılır; saatler dönüştürülmez. Eşzamanlı değişim kesin neden veya düzeltme kanıtı değildir.":"Event day is excluded; waiting days apply only after the event. User or UTC calendar dates are compared with each source's calendar dates, without time-zone conversion. A simultaneous change is not proof of cause or a fix.",
    "Tarihli bir değişiklik seçin ve dönemleri ayarlayın.":"Select a dated change and set the periods.",
    "Sonraki dönem henüz tamamlanmadı; Google isteği yapılmaz.":"The after period is not complete yet; no Google request will be made.",
    "Dönemler hazır. Veriler için Google’dan getir düğmesini kullanın.":"Periods ready. Use Fetch from Google to load data.",
    "Temsili karşılaştırma; Google isteği yok.":"Sample comparison; no Google request.",
    "Karşılaştırma yüklendi; yalnız doğrulanmış kaynaklar gösterilir.":"Comparison loaded; only verified sources are shown.",
    "Değişiklik veya tarihler değişti; dönemleri yeniden ayarlayın.":"Change or dates updated; set periods again.",
    "Geçersiz değişiklik tarihi veya karşılaştırma süresi.":"Invalid change date or comparison duration.",
    "Gün":"Days","gün":"days","Bekleme":"Wait","Önce / sonra":"Before / after",
    "Değişiklik tarihi":"Change date","Tarih kaynağı":"Date basis",
})

EN.update({"Eşikler kaydedildi; değişiklik dönemi değerlendirilmez.":"Thresholds saved; change window is not evaluated.", "Değişiklik dönemi KPI hedeflerini değerlendirmez.":"Change windows do not evaluate KPI goals."})

EN.update({"GA4 saat dilimi":"GA4 time zone"})

EN.update({"KPI hedefi kaldırıldı; değişiklik dönemi değerlendirilmez.":"KPI goal removed; change window is not evaluated.", "KPI hedefi kaydedildi; değişiklik dönemi değerlendirilmez.":"KPI goal saved; change window is not evaluated."})

EN.update({
    "Kapsam / kalite": "Scope / quality",
    "TEMSİLİ · Kapsam ve kalite": "SAMPLE · Scope and quality",
    "Kapsam ve kalite": "Scope and quality",
    "yerel eşleme (yalnız yerel)": "local mapping (local only)",
    "İstenen kapsam": "Requested scope",
    "İstenen tarihler": "Requested dates",
    "Uygulanamaz": "Not applicable",
    "Sağlayıcının döndürdüğü tarihler": "Provider-returned dates",
    "İstekle ilişkilendirilen dönem kanıtı": "Retained request-bound period evidence",
    "Değer var; kapsam veya dönem doğrulanmadı": "Values present; scope or period unverified",
    "Değer var; geçerli ölçüm olarak yorumlanamaz": "Values present; not valid measurements",
    "GA4 ve GSC istek tarihleriyle ilişkilendirilen kanıt dönen tarih değildir; AdSense tam yanıt tarihleri ayrıca doğrulanır.": "GA4 and GSC evidence is bound to request dates, not returned dates; AdSense exact response dates are separately verified.",
    "Saklanan dönem kanıtı istenen tarihle aynı değil": "Retained period evidence does not match requested dates",
    "Geçerli karşılaştırılabilir değerler eksik veya tutarsız": "Valid comparable values missing or inconsistent",
    "Önizleme oluşturulamadı; kaydetme devre dışı. Seçimi değiştirin veya iptal edin.": "Preview could not be generated; saving is disabled. Change the selection or cancel.",
    "Kalite": "Quality",
    "Saat dilimi": "Time zone",
    "Para birimi": "Currency",
    "Bilinmiyor": "Unknown",
    "Önceki dönem yok": "No previous period",
    "Hesap takvimi (ACCOUNT_TIME_ZONE; tam ad dönmez)": "Account calendar (ACCOUNT_TIME_ZONE; exact name not returned)",
    "Yalnız toplam satırı; satır sınırı kanıtı saklanmadı": "Totals row only; row-limit evidence not retained",
    "İstenen satır sınırı 5000; dönen satır sayısı ayrı kanıt olarak saklanmadı": "Requested row limit 5000; returned row count not retained as separate evidence",
    "Ölçülmüş sıfır (0 gerçek sıfırdır)": "Measured zero (0 is a real zero)",
    "Eksik/satır yok; sıfır varsayılmadı": "Missing/no rows; zero was not assumed",
    "Satır dönmedi; sıfır varsayılmadı": "No rows returned; zero was not assumed",
    "Eski/uyarılı değer doğrulanmadı; fark verilmez": "Legacy/warned value unverified; no delta",
    "Eksik değer bilinmiyor; sıfır değildir": "Missing value is unknown, not zero",
    "Kapsam belirsiz; karşılaştırma güvenilir değil": "Scope uncertain; comparison is not reliable",
    "Uyarılar": "Warnings",
    "Uyarı yok": "None",
    "Satır sınırı": "Row limit",
    "Karşılaştırma": "Comparison",
    "Hesaplanabilir": "Available",
    "Hesaplanamadı": "Unavailable",
    "Sağlayıcı/rapor durumu": "Provider/report status",
    "Dönen satırlar": "Returned rows",
    "Doğrulandı": "Verified",
    "Kapsam uyuşmazlığı": "Scope mismatch",
    "Dönem uyuşmazlığı": "Period mismatch",
    "Eski / doğrulanmamış": "Legacy / unverified",
    "Doğrulanmadı": "Not verified",
    "Kanıt yok": "Missing provenance",
    "Yanıttan saklanmadı": "Not retained from response",
    "Kapsam/tarih kanıtı doğrulanmadı": "Scope/date provenance not verified",
    "Sağlayıcının döndürdüğü tarih istenen tarihle aynı değil": "Provider-returned date does not match requested date",
    "Kalite Tam değil": "Quality not Complete",
    "Saat dilimi uyuşmuyor": "Time zone mismatch",
    "Saat dilimi bilinmiyor": "Time zone unknown",
    "Para birimi uyuşmuyor": "Currency mismatch",
    "Para birimi bilinmiyor": "Currency unknown",
    "Kısmi/kırpılmış satırlar": "Partial/truncated rows",
    "Sağlayıcı uyarısı": "Provider warning",
    "Şablon/hesap kullanılamıyor": "Template/calculation unavailable",
    "Kaynak yüklenemedi": "Source unavailable",
    "Eksik veya uyarılı sonuç": "Incomplete or warned result",
    "Temsili örnek; gerçek karşılaştırma yok": "Sample; no real comparison",
    "Durum doğrulanamadı": "Status not verified",
    "Kanıt doğrulanmadı": "Provenance not verified",
    "Mülk · tüm trafik · mülk saat dilimi": "Property · all traffic · property time zone",
    "Mülk · web · final · byProperty · Pasifik Time": "Property · web · final · byProperty · Pacific Time",
    "Site · hesap takvimi · hesap saat dilimi (ad dönmez) · para birimi": "Site · account calendar · account time zone (name not returned) · currency",
    "Mülk · tüm trafik · mülk saat dilimi · pageLocation satırları": "Property · all traffic · property time zone · pageLocation rows",
    "Mülk · web · final · page boyutu · Pasifik Time": "Property · web · final · page dimension · Pacific Time",
    "Site · PAGE_URL · hesap takvimi · hesap saat dilimi (ad dönmez) · para birimi": "Site · PAGE_URL · account calendar · account time zone (name not returned) · currency",
    "Mülk · web · final · sorgu boyutu · otomatik toplama · Pasifik Time": "Property · web · final · query dimension · auto aggregation · Pacific Time",
    "GA4 mülk, GSC web/final mülk ve AdSense site toplamları farklı kapsam, takvim ve saat dilimindedir; birbirine eklenmez veya eşitlenmez.": "GA4 property, GSC web/final property and AdSense site totals have different scope, calendar and time zone; do not add or equate them.",
    "Sayfa raporu yalnız tam URL eşleşmesiyle birleştirilir; farklı host/yol/sorgu ayrıdır ve kaynak değerleri toplanmaz.": "The page report joins only exact URL matches; different hosts/paths/queries stay separate and source values are not added.",
    "Sorgu tablosu yalnız dönen üst satırlardır; sayfa/site toplamı değildir.": "The query table contains only returned top rows; it is not a page/site total.",
    "AdSense geliri tahminidir; dönemler hesap takvimindedir; kırılımlar birbirine eklenmez.": "AdSense revenue is estimated; periods use the account calendar; do not add breakdowns together.",
    "Teknik tarama tarihi ve kapsamı metrik döneminden bağımsızdır.": "Technical scan date and scope are independent of the metric period.",
    "Yanıttan saklanmayan sağlayıcı tarih/saat dilimi bilgisi Bilinmiyor kalır; tahmin edilmez.": "Provider date/time zone metadata not retained from the response stays Unknown and is never guessed.",
    "— / Bilinmiyor / satır yok sıfır değildir; 0 ölçülmüş gerçek sıfırdır.": "— / Unknown / no rows is not zero; 0 is a measured real zero.",
    "Resmî politika kayıtları seçili gelir döneminden bağımsızdır; boş liste güvence değildir.": "Official policy records are independent of the selected revenue period; an empty list is not a guarantee.",
    "Geliri gizle (varsayılan güvenli)": "Hide revenue (default-safe)",
    "Tüm sayısal tutarları gizle": "Hide all amounts",
    "Tam dosya (gizleme yok)": "Full brief (no redaction)",
    "Gizleme": "Redaction",
    "Göreli tarihler (mutlak tarih yok)": "Relative dates (no absolute dates)",
    "Önizleme (kaydedilecek tam metin)": "Preview (exact text to save)",
    "Önizleme yalnız yerelde kaydedilir; hiçbir yapay zekâ API'sine veri gönderilmez. Gizleme tam anonimlik garantisi değildir; kalan toplamlar hassas olabilir. Kaydetmeden önce tam metni inceleyin.": "The preview is saved locally only; nothing is sent to any AI API. Redaction is not a guarantee of anonymity; remaining aggregates may be sensitive. Review the exact text before saving.",
    "Yerel analiz dosyası önizlemesi": "Local analysis brief preview",
})

EN.update({
    "Akıllı teşhis ve düzeltme takibi": "Smart diagnosis and fix tracking",
    "Teşhis ve karşılaştırma": "Diagnose and compare",
    "Seçili URL’de HTTP 404/410 ve 5xx, robots, title ve canonical sayısı incelenir. Statik HTML ve HTTP, Google’ın dizin kararını veya trafik ve gelir değişiminin nedenini göstermez.":
        "Checks for this URL cover HTTP 404/410 and 5xx, robots, title and canonical count. Static HTML and HTTP cannot establish Google's indexing decision or the cause of a traffic or earnings change.",
    "Değişiklikten sonra Takip’te aynı tam URL’yi Şimdi tara ile kontrol edin. Teşhis ve karşılaştırma ekranında iki UTC kaydını seçin.":
        "After your change, use Scan now in Monitor for the same exact URL. Select both UTC scans in Diagnose and compare.",
    "Akıllı teşhis": "Smart diagnosis",
    "Takip listesine ekle": "Add to monitor list",
    "Takip listesi değişmedi. Profili ve takip durumunu kontrol edin.": "Monitor list unchanged. Check the profile and monitor status.",
    "Bu kayıt Takip geçmişine otomatik eklenmez. Profildeki URL listesini gözden geçirin. Değişiklikten önce ve sonra Şimdi tara ile kayıt alın.":
        "This scan is not stored in Monitor history automatically. Review the URL list in your profile. Use Scan now before and after the change.",
    "Henüz denetlenmedi.": "Not checked yet.",
    "İkinci tarama kaydı yok": "No second scan recorded",
    "Canonical hedefi ayrıca doğrulanmalı.": "Verify the canonical target separately.",
    "Geçerli ve benzersiz tarama zamanı bulunamadı.": "No valid, unique scan time was found.",
    "Geçersiz veya çakışan zamanlar dışarıda bırakıldı.": "Invalid or duplicate scan times were excluded.",
    "HTTP erişimi": "HTTP access",
    "Robots yönergesi": "Robots directive",
    "Canonical sayısı": "Canonical count",
    "Yönlendirme veya doğrulanamayan istek zinciri": "Redirect or unverified request chain",
    "Alan kaydı eksik": "Field evidence missing",
    "noindex/none sinyali yok": "noindex/none absent",
    "Yönerge belirsiz": "Ambiguous directive",
    "title dolu": "non-empty title",
    "title eksik veya boş": "empty or missing title",
    "boş href": "empty href",
    "İlk gözlem": "First observation",
    "Önceki durum bilinmiyor": "Previous state unknown",
    "Sürüyor": "Still present",
    "Olasılık": "Possible explanation",
    "Önce kontrol edin": "Check first",
    "Yeniden doğrulama": "How to recheck",
    "Kanıt yetersiz": "Insufficient evidence",
    "İstek zincirini ve HTML kapsamını kontrol edin.": "Check the request chain and HTML coverage.",
    "Bu bulguların giderildiği doğrulanamadı.": "The evidence cannot establish that these issues were fixed.",
    "Bu taramada incelenen dört kontrolde bulgu yok.": "No findings in these four checks on this scan.",
    "Sayfa kaldırılmış veya sunucu isteği karşılayamamış olabilir.":
        "The page may have been removed or the server may have failed to serve the request.",
    "404/410 için yayın durumunu ve adresi, 5xx için sunucu kayıtlarını kontrol edin.":
        "For 404/410, check publication status and the URL. For 5xx, check server logs.",
    "Sayfa yayında kalacaksa aynı URL’de doğrudan HTTP 200 ve tam HTML arayın.":
        "If the page should remain live, look for a direct HTTP 200 and complete HTML at the same URL.",
    "Bu kural ilgili tarayıcının sayfayı dizine eklemesini engelleyebilir.":
        "This directive may prevent the target crawler from indexing the page.",
    "Hedef tarayıcıyı ve yayın amacını kontrol edin. Meta için şablona, X-Robots-Tag için sunucuya bakın.":
        "Check the target crawler and publishing intent. Inspect the template for meta tags and the server for X-Robots-Tag.",
    "Dizine eklenmesi isteniyorsa hem meta hem HTTP başlığında noindex/none sinyalini yeniden kontrol edin.":
        "If indexing is intended, recheck both the meta tags and HTTP header for noindex/none.",
    "Şablon boş bir başlık üretiyor veya başlığı yalnız JavaScript ekliyor olabilir.":
        "The template may emit an empty title, or JavaScript may be adding the title later.",
    "Yayınlanan HTML’deki title alanını ve sayfanın başlık ayarını kontrol edin.":
        "Check the title element in the published HTML and the page title setting.",
    "Tam HTML’de boş olmayan bir title arayın.": "Look for a non-empty title in the complete HTML.",
    "Şablon ve SEO eklentisi canonical etiketini atlıyor veya ikisi de ekliyor olabilir.":
        "The template and SEO plugin may be omitting or duplicating the canonical tag.",
    "Tercih edilen URL’yi belirleyin ve şablon ile eklenti çıktısını karşılaştırın.":
        "Identify the preferred URL and compare the template and plugin output.",
    "Tek dolu canonical beklenir. Hedefin doğru olduğunu ayrıca kontrol edin.":
        "Look for one non-empty canonical. Check the intended target separately.",
})

EN.update({
    "İçerik grupları": "Content groups", "İçerik grubu kayıpları": "Content group losses",
    "Kural bilgisi": "Rule guide", "Hesapla": "Calculate", "CSV · örnek dönemler": "CSV · sample periods",
    "Her satır bir kural · Grup adı = /yol · Örnek: Rehber = /rehber":
        "One rule per line · Group name = /path · Example: Guide = /guide",
    "Rehber = /rehber\nTest = /testler": "Guide = /rehber\nTest = /testler",
    "Çift / URL": "Pairs / URLs", "Kayıp": "Loss", "Artış": "Gain", "Net": "Net",
    "Kayıp payı": "Loss share", "Atanmamış": "Unassigned", "Çakışan": "Overlapping",
    "Satır yok": "No row", "Boş hücre": "Blank cell",
    "Bu kurala uyan URL yok.": "No URLs match this rule.",
    "API · web · final · istenen dönemler (PT)": "API · web · final · requested periods (PT)",
    "CSV · mülk, tarihler ve filtreler kullanıcı beyanı": "CSV · user-declared property, dates and filters",
    "Kapsam veya satırlar uyuşmuyor. Yeniden karşılaştırın.": "Scope or row mismatch. Compare again.",
    "En çok 100 satır ve 32.768 karakter girin.": "Enter up to 100 lines and 32,768 characters.",
    "En az bir grup kuralı girin.": "Enter at least one group rule.",
    "Geçersiz kural. Satır {line}": "Invalid rule on line {line}",
    "Karşılaştırmayı gruplamak için Hesapla’yı seçin.": "Select Calculate to group this comparison.",
    "Satır {0} → {1} · Satır yok {2} → {3} · Boş tıklama {4} → {5}":
        "Rows {0} → {1} · Missing rows {2} → {3} · Blank clicks {4} → {5}",
    "API satır sınırına ulaşıldı. Kısmi kapsam, katkı hesaplanmadı.":
        "API row limit reached. Partial coverage, contributions unavailable.",
    "API kapsamı doğrulanamadı. Yalnız URL sayıları gösterilir.":
        "API scope unverified. Only URL counts are shown.",
    "İki dönemde de satır yok.": "No rows in either period.",
    "Karşılaştırılabilir URL çifti yok.": "No comparable URL pairs.",
    "{0}/{1} URL · Tıklama {2} → {3} · Kayıp {4} · Artış {5} · Net {6:+}":
        "{0}/{1} URLs · Clicks {2} → {3} · Loss {4} · Gain {5} · Net {6:+}",
    "CSV’nin kırpılıp kırpılmadığı bilinmiyor.": "CSV truncation unknown.",
    "API yalnız üst satırları döndürebilir.": "The API may return only top rows.",
    "Yalnız yüklü çiftler. Site toplamı gösterilmez.": "Loaded pairs only. No site total.",
    ("Her satıra bir kural yazın. Aynı grup adıyla birden çok yol kullanılabilir.\n\n"
        "Rehber = /rehber\nRehber = /ipuclari\n\n"
        "/rehber kendi yolunu ve alt yolları, /rehber/ yalnız bu dizini, / yalnız ana sayfayı seçer. "
        "Büyük ve küçük harfler farklıdır. Kural mülk içindeki tüm hostlara uygulanır. "
        "Sorgu parametreleri kurala girmez. Tam URL’ler ayrı kalır.\n\n"
        "Birden çok gruba uyan URL yalnız Çakışan satırında sayılır. "
        "Eksik satır ve boş hücre hesap dışı kalır. Ölçülen sıfır hesaba katılır. "
        "Kayıp payı, iki dönemde de ölçülmüş URL’lerdeki brüt tıklama kaybı üzerinden hesaplanır. "
        "Brüt kayıp yoksa pay tanımsızdır. Kurallar diske kaydedilmez."):
        ("Enter one rule per line. Repeat a group name to include several paths.\n\n"
         "Guide = /guide\nGuide = /tips\n\n"
         "/guide matches itself and its descendants, /guide/ only that directory, / only the homepage. "
         "Paths are case-sensitive and apply to all hosts in the property. "
         "Rules ignore query parameters. Each exact URL stays separate.\n\n"
         "URLs matching multiple groups count only in Overlapping. "
         "Missing rows and blank cells are excluded. Measured zeros count. "
         "Loss share uses gross clicks lost across comparable pairs. "
         "With no gross loss the share is undefined. Rules are never written to disk."),
})

EN.update({
    "Takibe kaydet": "Save to Monitor",
    "Önce normal haftalık karşılaştırmayı yükleyin.": "Load a regular weekly comparison first.",
    "Yerel kayıt başarısız.": "Local save failed.",
    "Doğrulanmış dönem çifti yok. Geçmiş değişmedi.": "No verified pair of periods. History is unchanged.",
    "Kaydedildi. Takip görünümü yenilenemedi.": "Saved. Could not refresh Monitor.",
    "Kaydedilen kaynaklar": "Saved sources",
    "Yalnız doğrulanmış dönem çiftleri kaydedildi. Takip → Geçmiş grafikleri içinde metrik seçin.": "Only verified pairs of periods were saved. Choose a metric in Monitor → History charts.",
    "Yerel sapma": "Local deviation",
    "Son kayıtlı ölçüm": "Last saved measurement",
    "Daha yeni eksik dönemler bilinmiyor.": "Later missing periods are unknown.",
    "CSV dışa aktarım zamanı ve filtreleri doğrulanamaz.": "CSV export time and filters cannot be verified.",
    "Eşik altında": "Below threshold",
    "Düşüş sinyali": "Drop signal",
    "Artış sinyali": "Rise signal",
    "4 dönem medyanı": "4-period median",
    "Mutlak eşik": "Absolute threshold",
    "oturum": "sessions",
    "tıklama": "clicks",
    "Eşik bu üç değerin en büyüğüdür": "Threshold is the largest of these three values",
    "Medyanın %30’u": "30% of median",
    "Sinyal nedeni açıklamaz.": "A signal does not identify a cause.",
    "Son dönem ve öncesinde dört ardışık, eşit uzunlukta tam hafta dönemi gerekir.": "Requires the latest period and four preceding consecutive periods of equal length in whole weeks.",
    "Dönemler çakışıyor veya arada boşluk var.": "Periods overlap or have a gap.",
    "Dönem, kayıt zamanı veya değer doğrulanamadı.": "Could not verify the period, save time or value.",
    "Dönem henüz tamamlanmamış veya çok erken kaydedilmiş.": "Period still open or recorded too early.",
    "Dört dönemin en az üçü pozitif olmalı. Medyan en az 20 sayım veya 5 para birimi olmalı.": "At least three of four values must be positive. Minimum median is 20 counts or 5 currency units.",
    "Sayfa kaydının API kalitesi bilinmiyor. Doğrulanmış haftalık mülk toplamını kullanın.": "Page-level API quality is unknown. Use a verified weekly property total.",
    "Sapma yöntemi": "Deviation method",
    ("Geçmiş grafikleri içinden metrik seçin. Son değeri önceki dört eşit ve ardışık dönemin "
                 "medyanıyla karşılaştırırız. MAD, medyandan mutlak uzaklıkların medyanıdır. Eşik medyanın "
                 "%30’u, MAD’in üç katı ve 10 sayım veya 1 para birimi arasındaki en büyük değerdir. CSV "
                 "kapsamını siz tanımlarsınız. Haftalık performans → Takibe kaydet ile yüklü ve doğrulanmış "
                 "oturum, tıklama ve gelir çiftlerini ekleyebilirsiniz."):
        ("Select a metric in History charts. The latest value is compared with the median of four "
                 "preceding equal, consecutive periods. MAD is the median absolute deviation from that "
                 "median. The threshold is the largest of 30% of the median, three times MAD and 10 counts "
                 "or one currency unit. CSV scope is user-defined. Weekly performance → Save to Monitor "
                 "adds loaded, verified pairs of sessions, clicks and earnings."),
})

EN.update({
    "Yerel denetim": "Local check",
    "URL taşıma": "URL migration",
    "URL taşıma denetimi": "URL migration check",
    "CSV aç": "Open CSV",
    "Tüm satırlar": "All rows",
    "Kanıt eksik": "Evidence missing",
    "Tutarlı": "Consistent",
    "Boş satır": "Blank row",
    "Sütun sayısı": "Column count",
    "Eski URL geçersiz": "Invalid old URL",
    "Yeni URL geçersiz": "Invalid new URL",
    "Eski URL boş": "Missing old URL",
    "Yeni URL boş": "Missing new URL",
    "Tekrar": "Duplicate",
    "Hedef çakışması": "Conflicting targets",
    "Ortak hedef": "Shared target",
    "Aynı adres": "Same URL",
    "Planda döngü": "Planned loop",
    "Planda zincir": "Planned chain",
    "Değerlendirilmedi": "Not evaluated",
    "Kayıt yok": "No record",
    "Kısmi tarama": "Partial scan",
    "Doğrulanamadı": "Unverified",
    "Taramada döngü": "Observed loop",
    "Gözlenen yanıt": "Observed response",
    "Yönlendirme yok": "No redirect",
    "Yanlış son URL": "Wrong final URL",
    "Hedef 200 değil": "Target not 200",
    "Çok adımlı": "Multiple hops",
    "Kalıcı · hedef 200": "Permanent · 200",
    "Geçici · hedef 200": "Temporary · 200",
    "Eksik veya boş": "Missing or blank",
    "Son URL ile aynı": "Matches final URL",
    "Son URL’den farklı": "Differs from final URL",
    "Adres çözülemedi": "Unresolved URL",
    "İlk satırda old_url ve new_url başlıkları olmalı.": "Use old_url and new_url in the header row.",
    "2.000 satır sınırı aşıldı. Dosya değerlendirilmedi.":
        "More than 2,000 rows. The file was not evaluated.",
    "CSV planı": "CSV plan",
    "Eski URL’den geçiş": "From old URL",
    "Eski URL": "Old URL",
    "Yeni URL": "New URL",
    "İlk satırı inceleyin. Tekrarı plandan çıkarın.": "Check the first occurrence and remove the duplicate.",
    "İki tam HTTP(S) adresi girin. Kullanıcı bilgisi ve # bölümü kullanmayın.":
        "Enter two absolute HTTP(S) URLs without credentials or # fragments.",
    "Her eski adres için tek ve farklı bir hedef seçin.":
        "Choose one distinct destination for each old URL.",
    "Tarama döngüde durdu. Yönlendirme kurallarını iki uçta da kontrol edin.":
        "The scan stopped in a loop. Check both redirect rules.",
    "Kalıcı taşıma için eski adresi tek adımda beklenen 200 sayfasına yönlendirmeyi kontrol edin.":
        "For a permanent move, check for a single redirect to the expected page returning HTTP 200.",
    "Birden çok sayfanın aynı hedefte birleştirilmesi amaçlandı mı kontrol edin.":
        "Check whether these pages were meant to be consolidated.",
    "Hedefin kendi HTTP yanıtını, canonical adresini ve tarayıcıya özel robots kurallarını inceleyin.":
        "Review the target response, canonical URL and crawler-specific robots directives.",
    "Tek kalıcı adım ve iki ayrı 200 kaydı tutarlı. Bu gözlem Google’ın dizin kararını göstermez.":
        "One permanent hop and two 200 records agree. This does not establish Google indexing.",
    "Çoklu URL’de her iki adresin kayıtlarını ayrı ayrı kontrol edip CSV’yi yeniden açın.":
        "Check both URLs separately in Multi-URL and reopen the CSV.",
    "Tek hedef": "Single target",
    "Yalnız CSV planı": "CSV plan only",
    "Çoklu URL kayıtları": "Multi-URL records",
    "Ağ isteği yok. Sorgular karşılaştırılır, değerleri gizlenir.":
        "No requests. Queries are compared with their values hidden.",
    "CSV seçin veya temsili örneği açın.": "Choose a CSV or open the sample.",
    "CSV’de veri satırı yok.": "No data rows in this CSV.",
    "{0} satır · İncele {1} · Kanıt eksik {2} · Tutarlı {3}":
        "Rows {0} · Review {1} · Missing evidence {2} · Consistent {3}",
    "Sinyal yok": "No signal",
    "Son yanıtta canonical": "Final response canonical",
    "UTF-8 CSV · En çok 1 MiB ve 2.000 veri satırı": "UTF-8 CSV · Up to 1 MiB and 2,000 data rows",
    "Virgül, noktalı virgül veya sekme kullanın. Başlıklar eski_url ve yeni_url da olabilir.":
        "Use commas, semicolons or tabs. The headers eski_url and yeni_url also work.",
    "Yüklenmiş tarama yoksa yalnız eşlemeler incelenir. Kaynak dosya değiştirilmez.":
        "With no loaded scan, only the plan is checked. The file is read-only.",
    "Bu filtreye uyan satır yok.": "No rows match this filter.",
    "Eski URL kaydı": "Old URL record",
    "Hedefin ayrı kaydı": "Independent target record",
    "Her kayıt kendi zamanına ve son yanıtına aittir. Robots sinyali tarayıcıya özel olabilir.":
        "Each record reflects its own time and final response. Robots signals may be crawler-specific.",
})

# Native prompt titles and app-owned messages (Windows button labels follow OS locale).
EN.update({
    "İşlem tamamlanamadı. Teşhis kaydı için diagnostics/metrivue.log dosyasını kontrol edin.": "Could not complete the operation. Check diagnostics/metrivue.log for diagnostic information.",
    "Google bağlantısı": "Google connection",
    "Google Cloud'dan indirdiğiniz Masaüstü uygulaması OAuth JSON dosyasını seçin. Dosya bu uygulamanın klasörüne client_secret.json olarak kaydedilecek. Web istemcisi uygun değildir.": "Select the Desktop app OAuth JSON file you downloaded from Google Cloud. It will be saved as client_secret.json in this application's folder. A web client is not supported.",
    "Google Masaüstü OAuth JSON dosyası": "Google Desktop OAuth JSON file",
    "Kaydedildi": "Saved",
    "İşlem sürüyor": "Operation in progress",
    "Siteyi değiştirmeden önce mevcut işlemin tamamlanmasını bekleyin.": "Wait for the current operation to finish before changing the site.",
    "Bu klasördeki Google oturumu (token.json) silinsin mi? Kaydedilmiş raporlar, profiller ve geçmiş kalır. Tarayıcıdaki Google oturumu ve Google izinleri kapanmaz.": "Remove the Google session (token.json) in this folder? Saved reports, profiles and history remain. This does not sign out of Google in the browser or revoke Google permissions.",
    "URL yok": "No URL",
    "Tam URL içeren Search Console sayfa raporunu seçin.": "Select a Search Console page report containing full URLs.",
    "Denetim sürüyor": "Audit in progress",
    "Mevcut denetimin bitmesini bekleyin.": "Wait for the current audit to finish.",
    "Veri eksik": "Missing data",
    "Önce metrikleri ve bir site denetimini tamamlayın.": "Complete the metrics report and a site audit first.",
    "Birleşik rapor": "Combined report",
    "Rapor farklı site ve dönem bilgileri içerebilir. Gelir ve URL verilerini paylaşmadan önce kontrol edin. Kaydedilsin mi?": "The report may contain information from different sites and periods. Review revenue and URL data before sharing. Save the report?",
    "Site seç": "Select site",
    "En az bir kaynak seçmelisin (Analytics, Search Console veya AdSense).": "Select at least one source (Analytics, Search Console or AdSense).",
    "Veri yok": "No data",
    "Önce 'Getir'e bas ve soldan geçerli bir tablo seç.": "First click Fetch and select a valid table on the left.",
    "Önce 'Getir'e bas.": "Click Fetch first.",
    "\n\nBu dosyayı bir yapay zeka aracına yükleyip soru sorabilirsin.": "\n\nYou can upload this file to an AI tool and ask questions.",
    "Görünüm": "Appearance",
    "Görünüm ayarları kaydedilemedi; bu oturumda uygulanır.": "Appearance preferences could not be saved; they apply to this session.",
    "Site seçilemedi": "Could not select site",
    "Mevcut client_secret.json değiştirilsin mi?": "Replace the existing client_secret.json?",
    "Oturum silinemedi": "Could not remove session",
    "token.json silinemedi. Dosya izinlerini kontrol edin.": "Could not remove token.json. Check file permissions.",
    "Yerel Google oturumu okunamadı. Dosya izinlerini kontrol edin.": "Could not read the local Google session. Check file permissions.",
    "Yerel Google oturumu beklenenden büyük; dosya değiştirilmedi.": "Local Google session is too large; the file was not changed.",
    "Google oturumu Windows kullanıcısına bağlı; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.": "The Google session is tied to a Windows user; the file was not changed. Forget the local login to sign in again.",
    "Şifreli Google oturumu açılamadı; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.": "Could not decrypt the Google session; the file was not changed. Forget the local login to sign in again.",
    "Yerel Google oturumu biçimi tanınmadı; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.": "Unrecognized local Google session format; the file was not changed. Forget the local login to sign in again.",
    "Şifreli Google oturumu geçersiz; dosya değiştirilmedi. Yeniden giriş için yerel oturumu unutun.": "Invalid encrypted Google session; the file was not changed. Forget the local login to sign in again.",
    "Yerel Google oturumu güvenli biçimde kaydedilemedi; mevcut dosya değiştirilmedi.": "Could not save the local Google session securely; the existing file was not changed.",
    "Rapor seç": "Select report",
    "Önce soldaki listeden bir rapor seç.": "Select a report from the list on the left first.",
    "Kaynak eşleşmesi": "Source mapping",
    "Site eşleşmesi değişti. Siteyi yeniden seçin.": "The site mapping changed. Select the site again.",
    "Kaynak seç": "Select source",
    "Analytics ve AdSense": "Analytics and AdSense",
    "Bu rapor için {source} kaynağı seçili olmalı.": "Select {source} for this report.",
    "Tarih hatası": "Date error",
    "Tarih okunamadı: {error}\nBiçim: 2026-10-19": "Could not read date: {error}\nFormat: 2026-10-19",
    "CSV kaydedilemedi": "Could not save CSV",
    "Markdown kaydedilemedi": "Could not save Markdown",
    "Rapor şuraya kaydedildi:\n": "Report saved to:\n",
    "Dosya okunamadı veya uygulama klasörüne yazılamadı.": "Could not read the file or write to the application folder.",
    "Kayıt hatası": "Save error",
    "Paket hatası": "Package error",
    "Taşınabilir paketin Google bileşenleri eksik. ZIP dosyasını yeniden çıkarın.\n": "The portable package is missing Google components. Extract the ZIP again.\n",
    "Kütüphane eksik": "Missing library",
    "\n\nŞimdi otomatik kurulsun mu? (1-2 dakika sürebilir)": "\n\nInstall automatically now? (This may take 1–2 minutes.)",
    "\n\nKullanılan Python:\n": "\n\nPython in use:\n",
    "Kurulumdan sonra da yüklenemedi:\n": "Still could not load after installation:\n",
    "Bu uygulamanın kullandığı Python'da gerekli kütüphane yüklenemedi:\n": "The required library could not be loaded in the Python used by this application:\n",
    "Site profili": "Site profile",
    "Mevcut profili değiştir": "Change existing profile",
    "'{profile}' profilinin URL'si değişecek. Eski geçmiş silinmez, ancak yeni profil kimliğiyle görünmez. Yeni bir site ekliyorsanız Hayır'a, ardından Yeni'ye basın. Mevcut profil değiştirilsin mi?": "The URL for profile '{profile}' will change. The previous history is not deleted, but it will not appear under the new profile identity. If adding a new site, click No, then New. Change the existing profile?",
    "Girilen URL ve Google mülk/hesap eşleştirmeleri size mi ait ve doğru mu?": "Do you own the entered URL and Google property/account mappings, and are they correct?",
    "Site kaydedilemedi": "Could not save site",
    "Profili sil": "Delete profile",
    "{name} profili silinsin mi? Raporlar ve tarama geçmişi silinmez.": "Delete profile {name}? Reports and scan history are not deleted.",
    "Profil silinemedi": "Could not delete profile",
    "Geçerli bir site adı yazın.": "Enter a valid site name.",
    "Search Console mülkü başlangıç URL'sini kapsamıyor.": "The Search Console property does not cover the starting URL.",
    "GA4 mülk kimliği properties/123 biçiminde olmalı.": "The GA4 property ID must use the properties/123 format.",
    "AdSense hesabı ve site alan adı birlikte belirtilmeli.": "Specify both the AdSense account and site domain.",
    "AdSense hesabı accounts/pub-123 biçiminde olmalı.": "The AdSense account must use the accounts/pub-123 format.",
    "AdSense sitesi düz alan adı olmalı.": "The AdSense site must be a plain domain name.",
    "AdSense alan adı başlangıç URL'sini kapsamıyor.": "The AdSense domain does not cover the starting URL.",
    "Düzenlenecek kayıt bulunamadı.": "Could not find the record to edit.",
    "Bu site adı zaten kayıtlı.": "This site name is already saved.",
    "Site bulunamadı.": "Site not found.",
})
