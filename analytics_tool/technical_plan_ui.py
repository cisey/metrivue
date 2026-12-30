"""Transient, read-only technical plan. Navigation delegates to the existing diagnosis."""
import tkinter as tk
from tkinter import ttk

from . import diagnosis, technical_plan
from .appearance import apply_palette, localize

LABELS = {
    "missing": ("HTTP 404 / 410", "HTTP 404 / 410"),
    "server": ("HTTP 5xx", "HTTP 5xx"),
    "robots": ("Google metin araması · noindex / none", "Google text Search · noindex / none"),
    "title": ("Başlık yok veya boş", "Missing or empty title"),
    "absent": ("Canonical yok (0)", "No canonical (0)"),
    "multiple": ("Birden çok canonical", "Multiple canonicals"),
    "blank": ("Boş canonical", "Empty canonical"),
}


def snapshot(tab):
    items = tab.tree.get_children()
    urls = tuple(tab.tree.item(item, "values")[0] for item in items)
    profile = tab.app.active_profile()
    base = tab.base
    if tab.sample:
        base = "https://pilot.example/"
    elif (profile != tab.plan_profile or tab.url.get().strip() != base
          or (profile and not technical_plan._same_origin(profile.get("url"), base))):
        base = None
    plan = technical_plan.build(base, urls, tab.results, health=None if tab.sample else tab.app.health_snapshot)
    return items, urls, plan


class PlanWindow(tk.Toplevel):
    def __init__(self, tab):
        super().__init__(tab)
        self.tab = tab
        self.transient(tab.winfo_toplevel())
        self.geometry(f"{min(710, self.winfo_screenwidth()-40)}x{min(530, self.winfo_screenheight()-100)}")
        self.items, self.urls, self.plan = snapshot(tab)
        self.rows = tuple(tab.results.get(url) for url in self.urls)
        self.sample = tab.sample
        self.health = tab.app.health_snapshot
        frame = ttk.Frame(self, padding=10)
        frame.pack(fill="both", expand=True)
        self.heading = ttk.Label(frame, style="CardSummary.TLabel")
        self.heading.pack(fill="x")
        self.choice = ttk.Combobox(frame, state="readonly", width=30)
        self.choice.pack(fill="x", pady=6)
        self.choice.bind("<<ComboboxSelected>>", lambda _: self.render(reset=True))
        bar = ttk.Frame(frame)
        bar.pack(side="bottom", fill="x", pady=(6, 0))
        self.label = ttk.Label(bar)
        self.label.pack(side="left")
        self.number = ttk.Combobox(bar, state="readonly", width=6)
        self.number.pack(side="left", padx=6)
        self.open_button = ttk.Button(bar, command=self.navigate)
        self.open_button.pack(side="right")
        self.body = tk.Text(frame, width=30, height=8, wrap="word", padx=10, pady=8,
                            relief="flat", font=("Segoe UI", 10), spacing3=4)
        scroll = ttk.Scrollbar(frame, command=self.body.yview)
        self.body.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.body.pack(fill="both", expand=True)
        self._mv_relocalize = lambda lang: self.render()
        apply_palette(self, tab.app.ui_preferences["theme"])
        localize(self, tab.app.ui_preferences["language"])

    def render(self, reset=False):
        app = self.tab.app
        en = app.ui_preferences["language"] == "en"

        def t(tr, eng):
            return eng if en else tr

        plan = self.plan
        self.title(t("Teknik eylem planı", "Technical action plan"))
        source = t("TEMSİLİ", "SAMPLE") if self.sample else t("Yüklü", "Loaded")
        self.heading.config(text=source + t(" · Çoklu URL / Toplu SEO", " · Multi-URL / Bulk SEO"))
        self.label.config(text=t("Yerel satır", "Local row"))
        self.open_button.config(text=t("Satırı ve teşhisi aç", "Open row and diagnosis"))
        lines = [f"{t('İncelenen', 'Reviewed')} {plan.reviewed}/{plan.total} · "
                 f"{t('Dışarıda', 'Excluded')} {plan.total-plan.reviewed} · "
                 f"{t('Çelişki', 'Conflicts')} {plan.conflicts}"]
        if plan.compared_at:
            lines.append("SiteHealth · " + t("tam URL durum kontrolü", "exact URL status check")
                         + " · " + plan.compared_at)
        if plan.total > plan.reviewed:
            lines.append(t("Dışarıda kalanlar için kapsamı kontrol edin ve gerekirse aynı URL’yi yeniden tarayın.",
                           "For excluded rows, check scope and rescan the same URL if needed."))
        if plan.groups:
            index = max(0, self.choice.current())
            self.choice.configure(values=[f"{i}. {LABELS[g.kind][en]} · {len(g.rows)} URL"
                                          for i, g in enumerate(plan.groups, 1)])
            self.choice.current(index)
            group = plan.groups[index]
            selected = 0 if reset else max(0, self.number.current())
            self.number.configure(values=group.rows)
            self.number.current(selected)
            check = technical_plan.CHECKS[group.kind]
            if check == diagnosis.HTTP:
                confidence = t("Erişim · doğrudan HTTP", "Access · direct HTTP")
            elif check == diagnosis.ROBOTS:
                confidence = t("İncele · yayın amacı bilinmiyor", "Review · publishing intent unknown")
            else:
                confidence = t("Sayfa · tam statik HTML", "Page · complete static HTML")
            dates = " – ".join(dict.fromkeys((group.first, group.last)))
            _, action, verify = diagnosis.GUIDES[check]
            lines.extend([confidence + " · UTC " + dates, app.tr(action), app.tr(verify)])
            if not self.sample and self.tab.plan_profile:
                lines.extend([t("Takip’e eklemeyi teşhiste siz seçersiniz.", "Adding to Monitor is your choice in diagnosis."),
                              app.tr(diagnosis.RECHECK)])
            else:
                lines.append(t("Aynı satırı elle tekrar denetleyin. Takip için gerçek profil gerekir.",
                               "Recheck the same row manually. Monitor requires a real profile."))
        else:
            self.choice.set(t("Önceliklendirilecek grup yok", "No group to prioritize"))
            self.open_button.state(["disabled"])
            self.number.state(["disabled"])
        lines.extend([
            t("Sıra erişim, başlık/canonical, sonra amaç kontrolü. Eş düzeyde daha çok URL önce.",
              "Access first, then title/canonical, then intent. More URLs first within a tier."),
            t("Yalnız son 7 gündeki aynı kökenli doğrudan satırlar. Bekleyen, eski, eksik veya çelişkili kayıtlar dışarıda. Gruplar örtüşebilir. Site geneli, ortak neden veya dizin kararı çıkarılamaz.",
              "Only direct same-origin rows from the last 7 days. Pending, stale, incomplete or conflicting rows excluded. Groups may overlap. No site-wide, common cause or indexing conclusions.")])
        self.body.config(state="normal")
        self.body.delete("1.0", "end")
        self.body.insert("1.0", "\n\n".join(lines))
        self.body.config(state="disabled")
        self.body.yview_moveto(0)

    def navigate(self):
        tab = self.tab
        index, selected = self.choice.current(), self.number.current()
        if index < 0 or selected < 0:
            return
        pos = self.plan.groups[index].rows[selected] - 1
        if (tab.app.busy or tab.scan_button.instate(["disabled"]) or tab.sample != self.sample
                or tab.app.health_snapshot is not self.health or tab.results.get(self.urls[pos]) is not self.rows[pos]
                or snapshot(tab) != (self.items, self.urls, self.plan)):
            self.destroy()
            return
        item = self.items[pos]
        self.destroy()
        tab.app.open_section(tab)
        tab.tree.selection_set(item)
        tab.tree.focus(item)
        tab.tree.see(item)
        tab.diagnose()
