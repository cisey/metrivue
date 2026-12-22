"""Application-wide presentation preferences; data/report identifiers stay stable."""
import json
import os
from pathlib import Path
import tempfile
import tkinter as tk
from tkinter import ttk

PALETTES = {
    "light": dict(bg="#f3f5f7", surface="#ffffff", text="#162331", muted="#546575",
                  border="#ccd5dd", accent="#176b98", selected="#dbeaf4", selected_text="#123b55",
                  good="#16733b", bad="#b42318", warn="#935400", disabled="#778590"),
    "dark": dict(bg="#20262e", surface="#27313b", text="#edf2f6", muted="#acbac7",
                 border="#475460", accent="#70b9e5", selected="#36536c", selected_text="#ffffff",
                 good="#8fe2ae", bad="#ff9c9a", warn="#ffcc85", disabled="#98a4ad"),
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
    "Sonuçları birleştir": "Combine results", "Markdown + HTML kaydet": "Save Markdown + HTML",
    "AI analiz sorusunu kopyala": "Copy AI analysis prompt", "Rapor klasörü": "Report folder",
    "Göster": "Show", "Kaynak sekmesine git": "Go to source", "Kaynaklar ve dönemler": "Sources and periods",
    "Listeyi yenile": "Refresh list", "Rapor kütüphanesi": "Report library",
    "URL / bulgu ara": "Search URL or finding", "Öncelikli eylemler": "Priority actions",
    "Şimdi tara": "Scan now", "Planı etkinleştir": "Enable schedule", "Planı durdur": "Disable schedule",
    "CSV filtre adı (aynı filtreler için aynı ad)": "CSV filter label (same label for same filters)",
    "Geçmiş grafikleri": "History charts", "Son değişimler": "Recent changes",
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
    "Bilinen veri yok": "No known data", "Son 30 gözlem · sıralı, zaman ölçekli değil": "Last 30 observations · ordered, not time-scaled"
}


def translate(text, language):
    return EN.get(text, text) if language == "en" else text


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def localize(root, language):
    """Remember original static display labels, never mutate combobox data or IDs."""
    for w in walk(root):
        if isinstance(w, (tk.Label, tk.Button, ttk.Label, ttk.Button, ttk.Checkbutton, ttk.Radiobutton)):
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


def apply_palette(root, theme):
    p = PALETTES[theme]
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    style.configure(".", background=p["bg"], foreground=p["text"], font=("Segoe UI", 10))
    style.configure("TFrame", background=p["bg"])
    style.configure("TLabel", background=p["bg"], foreground=p["text"])
    style.configure("Muted.TLabel", foreground=p["muted"])
    style.configure("Alert.TLabel", foreground=p["warn"])
    style.configure("TButton", background=p["surface"], foreground=p["text"], padding=(8, 4))
    style.map("TButton", background=[("active", p["selected"])], foreground=[("disabled", p["disabled"]), ("active", p["selected_text"])])
    for name in ("TEntry", "TCombobox"):
        style.configure(name, fieldbackground=p["surface"], foreground=p["text"], insertcolor=p["text"],
                        bordercolor=p["border"], selectbackground=p["selected"], selectforeground=p["selected_text"])
        style.map(name, fieldbackground=[("readonly", p["surface"]), ("disabled", p["bg"])],
                  foreground=[("disabled", p["disabled"]), ("readonly", p["text"])])
    style.configure("TNotebook", background=p["bg"], borderwidth=0)
    style.configure("TNotebook.Tab", padding=(12, 7), background=p["bg"], foreground=p["muted"])
    style.map("TNotebook.Tab", background=[("selected", p["surface"]), ("active", p["selected"])],
              foreground=[("selected", p["accent"]), ("active", p["selected_text"])])
    style.configure("Treeview", background=p["surface"], fieldbackground=p["surface"], foreground=p["text"], rowheight=25)
    style.map("Treeview", background=[("selected", p["selected"])], foreground=[("selected", p["selected_text"])])
    style.configure("Treeview.Heading", background=p["bg"], foreground=p["text"], relief="flat", padding=4)
    style.map("Treeview.Heading", background=[("active", p["selected"])])
    style.configure("TProgressbar", background=p["accent"], troughcolor=p["surface"])
    for name in ("TCheckbutton", "TRadiobutton", "Health.TRadiobutton"):
        style.configure(name, background=p["bg"], foreground=p["text"])
        style.map(name, background=[("active", p["bg"])], foreground=[("disabled", p["disabled"]), ("active", p["text"])])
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
            w.configure(background=p["surface"], foreground=p["text"], selectbackground=p["selected"],
                        selectforeground=p["selected_text"])
            if isinstance(w, (tk.Entry, tk.Text)):
                w.configure(insertbackground=p["text"])
        elif isinstance(w, tk.Button):
            w.configure(background=p["surface"], foreground=p["text"], activebackground=p["selected"],
                        activeforeground=p["selected_text"], disabledforeground=p["disabled"])
        elif isinstance(w, tk.Canvas):
            w.configure(background=p["surface"])
    return p
