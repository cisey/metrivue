"""Local scheduling, exact-profile history, and conservative change detection."""
from contextlib import contextmanager
from datetime import date, datetime, timezone, timedelta
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3

from .technical import Crawl, scoped
from .traffic_loss import property_contains
from .site_profiles import legacy_identity

CATEGORIES = ("Reklam", "Tema", "İçerik", "Teknik", "Diğer")

NOTICE = ("Yalnız Metrivue açıkken teknik tarama planı çalışır. Google verileri kullanıcı yüklediğinde kaydedilir. "
          "Taranmayan veya erişilemeyen hedef düzelmiş kabul edilmez. Grafikler ayrı gerçek dönemleri gösterir; "
          "CSV sayfa tıklamaları site toplamı değildir.")


def utcnow():
    return datetime.now(timezone.utc)


def stamp(value):
    return value.astimezone(timezone.utc).isoformat(timespec="seconds")


def identity(profile):
    return profile.get("_id") or legacy_identity(profile)


def metric_identity(profile, source, legacy=False):
    scope = profile.get("_legacy_scope", [profile["sc"], profile["ad_account"], profile["ad_domain"]]) if legacy else [profile["sc"], profile["ad_account"], profile["ad_domain"]]
    keys = scope[:1] if source.startswith(("GSC CSV", "GSC API")) else scope[1:]
    return hashlib.sha256(json.dumps([identity(profile), *keys, "gsc" if source.startswith(("GSC CSV", "GSC API")) else "ads"], ensure_ascii=False).encode()).hexdigest()


def baseline(rows, new):
    """Last comparable observation, skipping failed/unknown scans explicitly."""
    if new.get("status") is None or new.get("error"):
        return rows[-1] if rows else None
    return next((r for r in reversed(rows) if r.get("status") is not None and not r.get("error")), None)


def comparable_changes(old, new):
    result = changes(old, new)
    if old and old.get("status") is not None and not old.get("error"):
        return [(kind, f"{msg} [Önceki geçerli: {old['scanned']}]") for kind, msg in result]
    return result


def settings(profile, urls, hours, budget, delay):
    urls = list(dict.fromkeys(url.strip() for url in urls if url.strip()))
    if not urls or any(scoped(profile["url"], url) != url for url in urls):
        raise ValueError("En az bir tam, parçasız URL ve seçili host gerekli.")
    if not 1 <= hours <= 8760 or budget < 1 or not 0.5 <= delay <= 60:
        raise ValueError("Aralık 1–8760 saat; pozitif bütçe ve 0,5–60 sn bekleme gerekli.")
    return dict(urls=urls, hours=hours, budget=budget, delay=delay)


class History:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as con:
            con.executescript("""
            CREATE TABLE IF NOT EXISTS plans (
              profile TEXT PRIMARY KEY, config TEXT NOT NULL, enabled INTEGER NOT NULL, due TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS observations (
              id INTEGER PRIMARY KEY AUTOINCREMENT, profile TEXT NOT NULL, observed TEXT NOT NULL,
              url TEXT NOT NULL, payload TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS observations_lookup ON observations(profile,url,id);
            CREATE TABLE IF NOT EXISTS change_log (
              id INTEGER PRIMARY KEY AUTOINCREMENT, profile TEXT NOT NULL, day TEXT NOT NULL,
              category TEXT NOT NULL, note TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS change_lookup ON change_log(profile, day, id);
            CREATE TABLE IF NOT EXISTS metrics (
              profile TEXT NOT NULL, source TEXT NOT NULL, url TEXT NOT NULL, start TEXT NOT NULL,
              end TEXT NOT NULL, unit TEXT NOT NULL, value TEXT NOT NULL, imported TEXT NOT NULL,
              PRIMARY KEY(profile,source,url,start,end,unit));
            """)

    @contextmanager
    def db(self):
        con = sqlite3.connect(str(self.path), timeout=5)
        try:
            with con:
                yield con
        finally:
            con.close()

    def notes(self, profile):
        with self.db() as con:
            return con.execute("SELECT id,day,category,note FROM change_log WHERE profile=? "
                               "ORDER BY day DESC,id DESC", (identity(profile),)).fetchall()

    def save_note(self, profile, day, category, note, record=None):
        parsed = date.fromisoformat(day)
        note = note.strip()
        if (day != parsed.isoformat() or parsed > date.today() or category not in CATEGORIES
                or not 1 <= len(note) <= 240 or not note.isprintable()):
            raise ValueError("Geçersiz günlük kaydı.")
        fields = (day, category, note, identity(profile))
        with self.db() as con:
            if record is None:
                return con.execute("INSERT INTO change_log(day,category,note,profile) VALUES(?,?,?,?)",
                                   fields).lastrowid
            updated = con.execute("UPDATE change_log SET day=?,category=?,note=? WHERE profile=? AND id=?",
                                  (*fields, record))
            if not updated.rowcount:
                raise ValueError("Kayıt bulunamadı.")
            return record

    def delete_note(self, profile, record):
        with self.db() as con:
            deleted = con.execute("DELETE FROM change_log WHERE profile=? AND id=?", (identity(profile), record))
            if not deleted.rowcount:
                raise ValueError("Kayıt bulunamadı.")

    def plan(self, profile):
        with self.db() as con:
            row = con.execute("SELECT config,enabled,due FROM plans WHERE profile=?", (identity(profile),)).fetchone()
        return dict(config=json.loads(row[0]), enabled=bool(row[1]), due=row[2]) if row else None

    def set_plan(self, profile, config, enabled, now=None):
        config = settings(profile, **config)
        now = now or utcnow()
        with self.db() as con:
            con.execute("INSERT OR REPLACE INTO plans VALUES (?,?,?,?)",
                        (identity(profile), json.dumps(config), int(enabled), stamp(now + timedelta(hours=config["hours"]))))

    def disable(self, profile):
        with self.db() as con:
            con.execute("UPDATE plans SET enabled=0 WHERE profile=?", (identity(profile),))

    def claim(self, profiles, now=None):
        """Atomically claim one due run. No queue of missed runs, no duplicate claim."""
        now = now or utcnow()
        by_key = {identity(p): p for p in profiles}
        if not by_key:
            return None
        with self.db() as con:
            con.execute("BEGIN IMMEDIATE")
            for key, config, due in con.execute("SELECT profile,config,due FROM plans WHERE enabled=1 AND due<=? ORDER BY due", (stamp(now),)):
                if key not in by_key:
                    continue
                p = by_key[key]
                cfg = settings(p, **json.loads(config))
                con.execute("UPDATE plans SET due=? WHERE profile=?", (stamp(now + timedelta(hours=cfg["hours"])), key))
                return p, cfg
        return None

    def add(self, profile, row):
        if not scoped(profile["url"], row["url"]):
            raise ValueError("Kapsam dışı gözlem")
        with self.db() as con:
            con.execute("INSERT INTO observations(profile,observed,url,payload) VALUES(?,?,?,?)",
                        (identity(profile), row["scanned"], row["url"], json.dumps(row, ensure_ascii=False)))

    def latest(self, profile, url):
        with self.db() as con:
            row = con.execute("SELECT payload FROM observations WHERE profile=? AND url=? ORDER BY id DESC LIMIT 1",
                              (identity(profile), url)).fetchone()
        return json.loads(row[0]) if row else None

    def observations(self, profile, url=None):
        sql = "SELECT payload FROM observations WHERE profile=?"
        params = [identity(profile)]
        if url is not None:
            sql += " AND url=?"
            params.append(url)
        with self.db() as con:
            return [json.loads(row[0]) for row in con.execute(sql + " ORDER BY id", params)]

    def migrate_legacy_metrics(self, profile, con):
        # Move old beta rows to their original mapping; never reinterpret as a new Google property.
        for (source,) in con.execute("SELECT DISTINCT source FROM metrics WHERE profile=?", (identity(profile),)).fetchall():
            key = metric_identity(profile, source, legacy=True)
            con.execute("UPDATE OR IGNORE metrics SET profile=? WHERE profile=? AND source=?", (key, identity(profile), source))
            con.execute("DELETE FROM metrics WHERE profile=? AND source=?", (identity(profile), source))

    def import_metrics(self, profile, traffic=None, publisher=None, now=None):
        """Only source-provided or user-confirmed periods and known metrics."""
        imported = stamp(now or utcnow())
        rows = []
        if traffic and profile["sc"] and traffic["property"] == profile["sc"] and traffic.get("filter_label", "").strip():
            dates = traffic["dates"]
            for url, old, new, _ in traffic["rows"]:
                if not property_contains(profile["sc"], url):
                    continue
                for start, end, value in ((dates[0], dates[1], old), (dates[2], dates[3], new)):
                    if value is not None:
                        rows.append((("GSC API · " if traffic.get("source") == "google" else "GSC CSV · ") + traffic["filter_label"].strip(), url, start, end, "tıklama", str(value)))
        if publisher and profile["ad_domain"] and publisher.get("site") == profile["ad_domain"] and publisher.get("account") == profile["ad_account"]:
            for start, end, (value, currency, incomplete) in publisher.get("periods", ()):
                if not incomplete and value is not None and currency:
                    rows.append(("AdSense", profile["ad_domain"], start, end, currency, str(value)))
        with self.db() as con:
            self.migrate_legacy_metrics(profile, con)
            con.executemany("INSERT OR REPLACE INTO metrics VALUES (?,?,?,?,?,?,?,?)",
                            [(metric_identity(profile, row[0]), *row, imported) for row in rows])
        return len(rows)

    def series(self, profile):
        with self.db() as con:
            self.migrate_legacy_metrics(profile, con)
            rows = con.execute("SELECT source,url,start,end,unit,value,imported FROM metrics WHERE profile IN (?,?) ORDER BY start,end", (metric_identity(profile, "GSC CSV"), metric_identity(profile, "AdSense")))
            out = {}
            for source, url, start, end, unit, value, imported in rows:
                out.setdefault((source, url, unit), []).append((start, end, Decimal(value), imported))
            return out


def run_scan(db, profile, cfg, stop, transport=None):
    opts = dict(budget=cfg["budget"], delay=cfg["delay"], stop=stop)
    if transport is not None:
        opts["transport"] = transport
    crawl = Crawl(profile["url"], **opts)
    count = 0
    alerts = {"Yeni bulgu": 0, "Artık gözlenmedi": 0, "HTTP değişti": 0, "Bilinmiyor": 0}
    for url in cfg["urls"]:
        if stop.is_set() or crawl.calls >= crawl.budget:
            break
        row = crawl.audit(url, check_links=False)
        for kind, _ in comparable_changes(baseline(db.observations(profile, url), row), row):
            if kind in alerts:
                alerts[kind] += 1
        db.add(profile, row)
        count += 1
    return count, len(cfg["urls"]), crawl.calls, alerts


def changes(old, new):
    """Compare only observations with compatible visibility; never resolve on failure."""
    if old is None:
        if new.get("status") is None or new.get("error"):
            return [("Bilinmiyor", "İlk gözleme erişilemedi.")]
        return [("Başlangıç", "Önceki gözlem yok.")]
    if old["url"] != new["url"]:
        raise ValueError("URL'ler aynı olmalı")
    if not all(r.get("status") is not None and not r.get("error") for r in (old, new)):
        return [("Bilinmiyor", "İki gözlemden biri erişilemedi; bulgu değişimi doğrulanamadı.")]
    out = []
    if old["status"] != new["status"]:
        out.append(("HTTP değişti", f"{old['status']} → {new['status']}"))
    def signals(row):
        return {msg for _, msg in row["issues"] if not msg.startswith(("HTTP ", "Kırık bağlantı"))}
    before, after = signals(old), signals(new)
    if not all(row.get("html_checked") and row.get("html_complete", True) for row in (old, new)):
        # HTTP is known but absence of HTML signals cannot be interpreted.
        out.append(("Bilinmiyor", "Her iki gözlemde HTML incelenmedi; SEO bulguları karşılaştırılmadı."))
        return out
    out.extend(("Yeni bulgu", msg) for msg in sorted(after - before))
    out.extend(("Artık gözlenmedi", msg) for msg in sorted(before - after))
    return out or [("Değişmedi", "Karşılaştırılabilir bulgularda fark yok.")]


def technical_points(rows):
    # Count only comparable HTML inspections. Unknown is a gap, not a zero.
    return [(row["scanned"], len(row["issues"])
             if row.get("html_checked") and row.get("html_complete", True) and not row.get("error")
             else None) for row in rows]


def demo():
    a = dict(url="https://pilot.example/rehber", scanned="2026-11-08T09:00:00+00:00", status=200,
             error="", html_checked=True, issues=[(2,"Title eksik"), (1,"Canonical eksik")])
    b = dict(a, scanned="2026-11-15T09:00:00+00:00", issues=[(1,"Canonical eksik"), (3,"Meta noindex sinyali")])
    c = dict(b, scanned="2026-11-22T09:00:00+00:00", status=None, error="Alınamadı", html_checked=False, issues=[])
    return [a, b, c]


def demo_output():
    rows = demo()
    lines = ["TEMSİLİ — yerel takip; ağ isteği veya veri kaydı yok", NOTICE]
    for old, new in zip(rows, rows[1:]):
        lines.append(f"{old['scanned']} → {new['scanned']} | {new['url']}")
        lines.extend(f"{kind}: {msg}" for kind, msg in changes(old, new))
    lines.append("Teknik bulgu sayısı (bilinmiyor ≠ 0):")
    lines.extend(f"{when}: {value if value is not None else 'Bilinmiyor'}" for when, value in technical_points(rows))
    return "\n".join(lines)
