"""Small local site management dialog; optional IDs are user-confirmed mappings."""
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from urllib.parse import urlsplit

from .site_profiles import FIELDS, make_profile
from .appearance import apply_palette, localize
from .config import BASE
from .local_transfer import transfer_local_data


def manage_profiles(app, google_site=None, manual_url=None):
    store = app.profile_store
    dialog = tk.Toplevel(app)
    dialog.title(app.tr("Siteleri yönet"))
    dialog.transient(app)
    dialog.grab_set()
    frame = ttk.Frame(dialog, padding=14)
    frame.pack(fill="both", expand=True)
    frame.columnconfigure(1, weight=1)
    selected = tk.StringVar(value="" if google_site or manual_url else store.active or "")
    chooser = ttk.Combobox(frame, textvariable=selected, values=sorted(store.profiles), state="readonly")
    ttk.Label(frame, text="Kayıtlı profil").grid(row=0, column=0, sticky="w")
    chooser.grid(row=0, column=1, sticky="ew", pady=(0, 10))
    fields = {key: tk.StringVar(value="") for key in FIELDS}
    labels = ("Site adı", "Başlangıç URL'si", "Search Console mülkü (isteğe bağlı)",
              "GA4 mülk kimliği (isteğe bağlı)", "AdSense hesap kimliği (isteğe bağlı)", "AdSense site alan adı (isteğe bağlı)")
    maps = {"sc": app.sites, "ga": app.props, "ad_account": app.accts}
    options = {**{k: sorted(v) for k, v in maps.items()},
               "ad_domain": sorted({d for domains in app.ad_sites.values() for d in domains})}
    for row, (key, label) in enumerate(zip(FIELDS, labels), start=1):
        ttk.Label(frame, text=label).grid(row=row, column=0, sticky="w", pady=4)
        if key in options:
            widget = ttk.Combobox(frame, textvariable=fields[key], values=options[key], width=45)
        else:
            widget = ttk.Entry(frame, textvariable=fields[key], width=48)
        widget.grid(row=row, column=1, sticky="ew", padx=(10, 0))
    ttk.Label(frame, wraplength=600, text="Google kimlikleri isteğe bağlıdır; bağlandıktan sonra listeden seçebilirsiniz. "
              "Eşleştirmeler otomatik tahmin edilmez. AdSense için hesap ve alan adı birlikte gerekir.").grid(
        row=7, column=0, columnspan=2, sticky="w", pady=8)

    def load(event=None):
        item = store.profiles.get(selected.get(), {})
        for key, var in fields.items():
            value = item.get(key, "")
            var.set(next((label for label, identifier in maps.get(key, {}).items() if identifier == value), value))

    def new():
        selected.set("")
        load()

    def save():
        if not app.profiles_available():
            return
        previous = selected.get() or None
        try:
            profile = make_profile(**{k: maps.get(k, {}).get(v.get(), v.get()) for k, v in fields.items()})
            if previous and store.profiles[previous]["url"] != profile["url"]:
                if not messagebox.askyesno(app.tr("Mevcut profili değiştir"),
                        app.tr("'{profile}' profilinin URL'si değişecek. Eski geçmiş silinmez, ancak yeni profil kimliğiyle görünmez. "
                        "Yeni bir site ekliyorsanız Hayır'a, ardından Yeni'ye basın. Mevcut profil değiştirilsin mi?").format(profile=previous),
                        parent=dialog):
                    return
            if not messagebox.askyesno(app.tr("Site profili"), app.tr("Girilen URL ve Google mülk/hesap eşleştirmeleri size mi ait ve doğru mu?"),
                                       parent=dialog):
                return
            store.put(profile, previous, activate=True)
            app.refresh_profile_selection(apply=True)
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror(app.tr("Site kaydedilemedi"), app.tr(str(exc)), parent=dialog)
            return
        dialog.destroy()

    def delete():
        name = selected.get()
        if not name or not app.profiles_available():
            return
        if not messagebox.askyesno(app.tr("Profili sil"), app.tr("{name} profili silinsin mi? Raporlar ve tarama geçmişi silinmez.").format(name=name), parent=dialog):
            return
        try:
            was_active = store.active == name
            store.remove(name)
            app.refresh_profile_selection(apply=was_active)
        except (OSError, ValueError) as exc:
            messagebox.showerror(app.tr("Profil silinemedi"), app.tr(str(exc)), parent=dialog)
            return
        chooser.config(values=sorted(store.profiles))
        new()

    def import_local():
        if not app.profiles_available():
            return
        source = filedialog.askdirectory(parent=dialog, title=app.tr("Eski Metrivue klasörünü seçin"), mustexist=True)
        if not source:
            return
        if not messagebox.askyesno(app.tr("Yerel verileri aktar"), app.tr(
                "Eski uygulama kapalı olmalı. Profiller, ayarlar, geçmiş ve desteklenen raporlar kopyalanır; "
                "Google oturumu aktarılmaz. Yeni klasörde veri varsa işlem durur. "
                "Aktarım başarılıysa Metrivue kapanır; yeniden açın. Devam edilsin mi?"), parent=dialog):
            return
        dialog.configure(cursor="watch")
        dialog.update_idletasks()
        try:
            count = transfer_local_data(source, BASE)
        except (OSError, ValueError, TypeError) as exc:
            messagebox.showerror(app.tr("Aktarım tamamlanamadı"), app.tr(str(exc)), parent=dialog)
            return
        finally:
            dialog.configure(cursor="")
        messagebox.showinfo(app.tr("Yerel veriler aktarıldı"),
                            app.tr("Aktarılan dosya sayısı: ") + str(count) + "\n" +
                            app.tr("Metrivue'yi yeniden açın. Eski klasör korunmuştur."), parent=dialog)
        app.destroy()

    actions = ttk.Frame(frame)
    actions.grid(row=8, column=0, columnspan=2, sticky="ew")
    ttk.Button(actions, text="Yeni", command=new).pack(side="left")
    ttk.Button(actions, text="Kaydet ve seç", style="Primary.TButton", command=save).pack(side="left", padx=6)
    ttk.Button(actions, text="Sil", command=delete).pack(side="left")
    ttk.Button(actions, text="Kapat", command=dialog.destroy).pack(side="right")
    ttk.Button(frame, text="Eski sürümden veri al", command=import_local).grid(
        row=9, column=0, columnspan=2, sticky="w", pady=(8, 0))
    chooser.bind("<<ComboboxSelected>>", load)
    load()
    if google_site:
        url = ("https://" + google_site.removeprefix("sc-domain:") + "/"
               if google_site.startswith("sc-domain:") else google_site)
        fields["url"].set(url)
        fields["name"].set(urlsplit(url).hostname or google_site)
        fields["sc"].set(next((label for label, value in app.sites.items() if value == google_site), google_site))
    if manual_url and not google_site:
        parsed = urlsplit(manual_url)
        if parsed.scheme in ("http", "https") and parsed.hostname:
            fields["url"].set(manual_url)
            fields["name"].set(parsed.hostname)
    apply_palette(dialog, app.ui_preferences["theme"])
    localize(dialog, app.ui_preferences["language"])
