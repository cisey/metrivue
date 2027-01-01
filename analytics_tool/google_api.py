# -*- coding: utf-8 -*-
"""Google OAuth kimlik doğrulaması ve GA4 / Search Console / AdSense veri istemcisi."""

import os
import math

from .config import (
    AD_METS,
    ALL_SITES,
    DEFAULT_EXCLUDED_CHANNELS,
    DIML,
    LOWER_IS_BETTER_LABELS,
    MS,
    SCOPES,
    SC_SPECS,
    SECRET,
    TOKEN,
)
from .formatting import (
    ReportRows, adsense_period_matches, compose, currency_code, delta, fix_dim, fmt,
    incomplete_report, report_notes, restricted_metrics, safe_api_error, sc_safe_range, valid_provider_timezone,
)

os.environ.setdefault("OAUTHLIB_RELAX_TOKEN_SCOPE", "1")


def read_desktop_secret(path):
    """Read a user-selected OAuth Desktop JSON without exposing its contents."""
    import json
    with open(path, "rb") as stream:
        raw = stream.read(65537)
    if len(raw) > 65536:
        raise ValueError("OAuth JSON dosyası beklenenden büyük.")
    try:
        config = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError("Geçerli OAuth JSON dosyası seçin.") from exc
    installed = config.get("installed") if isinstance(config, dict) else None
    if not isinstance(installed, dict):
        raise ValueError("Web istemcisi değil, Google Cloud Masaüstü uygulaması OAuth JSON dosyasını seçin.")
    if not all(isinstance(installed.get(key), str) and installed[key] for key in
               ("client_id", "client_secret", "auth_uri", "token_uri")):
        raise ValueError("Masaüstü OAuth JSON dosyasında gerekli alanlar eksik.")
    # Do not import a lookalike JSON that sends credentials to a non-Google endpoint.
    from urllib.parse import urlsplit
    for key, allowed in (("auth_uri", {"accounts.google.com"}),
                         ("token_uri", {"oauth2.googleapis.com", "accounts.google.com", "www.googleapis.com"})):
        uri = urlsplit(installed[key])
        if uri.scheme != "https" or uri.netloc not in allowed:
            raise ValueError("OAuth JSON Google dışı veya güvenli olmayan bir bağlantı adresi içeriyor.")
    return raw


def install_desktop_secret(source, destination=SECRET):
    """Validate first, then write atomically; caller confirms replacement."""
    from pathlib import Path
    import tempfile
    raw = read_desktop_secret(source)
    destination = Path(destination)
    temp = None
    try:
        with tempfile.NamedTemporaryFile("wb", prefix=".oauth-", dir=destination.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(raw)
        os.replace(temp, destination)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)


def forget_local_token(path=TOKEN):
    """Remove only this application's saved token, not Google consent or reports."""
    from pathlib import Path
    Path(path).unlink(missing_ok=True)


def get_creds(secret_path=SECRET, token_path=TOKEN):
    """Google OAuth 2.0 kullanıcı kimlik bilgilerini yükler veya yeniler."""
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from google_auth_oauthlib.flow import InstalledAppFlow
    from .token_store import load_token, save_token

    creds = None
    info, needs_rewrite = load_token(token_path)
    if info is not None:
        try:
            saved = info.get("scopes") or []
            if set(SCOPES) <= set(saved):
                creds = Credentials.from_authorized_user_info(info, SCOPES)
        except Exception:
            creds = None
    if creds and creds.valid:
        if needs_rewrite:
            # Migrate a verified legacy token; no fallback plaintext write.
            save_token(token_path, creds.to_json())
        return creds
    if creds and creds.expired and creds.refresh_token:
        try:
            transport = Request()
            def bounded_request(*args, **kwargs):
                kwargs["timeout"] = 30
                return transport(*args, **kwargs)
            creds.refresh(bounded_request)
        except Exception:
            creds = None
        else:
            # Persistence failures are distinct from refresh failures: do not
            # prompt relogin or overwrite a token when safe storage has failed.
            save_token(token_path, creds.to_json())
            return creds
    if not os.path.exists(secret_path):
        raise FileNotFoundError(
            "client_secret.json bulunamadı. Şu klasörde olmalı:\n"
            + os.path.dirname(secret_path)
        )
    flow = InstalledAppFlow.from_client_secrets_file(secret_path, SCOPES)
    try:
        creds = flow.run_local_server(port=0, prompt="consent", timeout_seconds=180)
    except (TimeoutError, AttributeError) as exc:
        # Older supported oauthlib releases can raise AttributeError after callback timeout.
        raise TimeoutError("Google giriş yanıtı alınamadı. Tarayıcı girişini tamamlayıp yeniden deneyin.") from exc
    save_token(token_path, creds.to_json())
    return creds


def ga_completeness_notes(resp):
    """Shared GA4 completeness signals for all report consumers."""
    meta = resp.get("metadata") or {}
    notes = []
    if meta.get("subjectToThresholding"):
        notes.append("GA4 eşikleme uygulayabilir; veri eksik olabilir.")
    if meta.get("dataLossFromOtherRow"):
        notes.append("GA4 satır gruplaması nedeniyle veri kaybı bildiriyor.")
    if meta.get("samplingMetadatas"):
        notes.append("GA4 örneklenmiş veri döndürdü.")
    if meta.get("dataTruncationReasons"):
        notes.append("GA4 veri kesintisi bildiriyor; tarih aralığı eksik olabilir.")
    if "rowCount" in resp and int(resp["rowCount"]) != len(resp.get("rows", [])):
        notes.append("GA4 satır sınırı veya tutarsız satır sayısı: sonuçlar eksik.")
    return notes


def _mark_partial(out, message):
    out.incomplete = True
    if message not in out.notes:
        out.notes += (message,)


def _add_unique(out, key, values, duplicates):
    # A second occurrence invalidates the first, including for the empty total key.
    if key in out or key in duplicates:
        duplicates.add(key)
        out.pop(key, None)
        _mark_partial(out, "Yinelenen rapor satırları çıkarıldı.")
    else:
        out[key] = values


def parse_ga_response(resp, dims, dual=False, metric_names=None):
    """GA4 runReport yanıtını tek veya çift tarih aralığı sözlüklerine ayrıştırır."""
    meta = resp.get("metadata") or {}
    restricted = {item["metricName"] for item in
                  meta.get("schemaRestrictionResponse", {}).get("activeMetricRestrictions", [])
                  if item.get("metricName")}
    names = [h.get("name") for h in resp.get("metricHeaders", [])] or (metric_names or [])
    notes = []
    if restricted:
        notes.append("Yetki yok: " + ", ".join(MS.get(m, (m,))[0] for m in sorted(restricted)))
    completeness = ga_completeness_notes(resp)
    notes.extend(completeness)
    incomplete = bool(completeness)
    def result():
        return ReportRows(notes, restricted, incomplete, currency=currency_code(meta.get("currencyCode")))
    cur, prev = result(), result()
    reports = (cur, prev) if dual else (cur,)
    duplicates = (set(), set())
    headers = [h.get("name") for h in resp.get("dimensionHeaders", [])]
    dr_idx = headers.index("dateRange") if dual and "dateRange" in headers else len(dims)
    expected = list(dims)
    if dual:
        expected.insert(dr_idx, "dateRange")
    bad_headers = ((headers and headers != expected) or (metric_names and names != list(metric_names)))
    for row in resp.get("rows", []):
        dimensions = row.get("dimensionValues", []) if isinstance(row, dict) else None
        values = row.get("metricValues") if isinstance(row, dict) else None
        if (bad_headers or not isinstance(dimensions, list) or len(dimensions) != len(expected)
                or not isinstance(values, list) or (names and len(values) != len(names))
                or any(not isinstance(v, dict) for v in values)
                or any(not isinstance(d, dict) or not isinstance(d.get("value"), str) for d in dimensions)):
            for report in reports:
                _mark_partial(report, "GA4 sütunları doğrulanamayan satırlar çıkarıldı.")
            continue
        raw = [d["value"] for d in dimensions]
        period = 0
        if dual:
            label = raw.pop(dr_idx)
            if label not in ("cur", "prev", "date_range_0", "date_range_1"):
                for report in reports:
                    _mark_partial(report, "GA4 dönemi doğrulanamayan satırlar çıkarıldı.")
                continue
            period = int(label in ("prev", "date_range_1"))
        key = tuple(fix_dim(d, v) for d, v in zip(dims, raw))
        metrics = [None if names and names[i] in restricted else GoogleClient.tofloat(v.get("value"))
                   for i, v in enumerate(values)]
        _add_unique(reports[period], key, metrics, duplicates[period])
    return reports if dual else cur


class GoogleClient:
    """GA4, Search Console ve AdSense API çağrılarını yöneten istemci."""

    def __init__(self, data=None, admin=None, sc=None, ads=None):
        self.data = data
        self.admin = admin
        self.sc = sc
        self.ads = ads

    def connect(self, secret_path=SECRET, token_path=TOKEN):
        """OAuth girişini yapar ve Google API servis istemcilerini başlatır."""
        from googleapiclient.discovery import build

        creds = get_creds(secret_path=secret_path, token_path=token_path)
        self.data = build("analyticsdata", "v1beta", credentials=creds, cache_discovery=False)
        self.admin = build("analyticsadmin", "v1beta", credentials=creds, cache_discovery=False)
        self.sc = build("searchconsole", "v1", credentials=creds, cache_discovery=False)
        self.ads = build("adsense", "v2", credentials=creds, cache_discovery=False)

    def list_resources(self):
        """Erişilebilir GA4 mülklerini, Search Console sitelerini ve AdSense hesap/sitelerini listeler."""
        props = {}
        sites = {}
        accts = {}
        ad_sites = {}
        notes = []
        errors = 0

        try:
            tok = None
            while True:
                kw = {"pageSize": 200}
                if tok:
                    kw["pageToken"] = tok
                r = self.admin.accountSummaries().list(**kw).execute()
                for a in r.get("accountSummaries", []):
                    for p in a.get("propertySummaries", []):
                        props[f'{p["displayName"]} ({p["property"].split("/")[-1]})'] = p["property"]
                tok = r.get("nextPageToken")
                if not tok:
                    break
        except Exception as ex:
            errors += 1
            notes.append("Analytics listesi alınamadı: " + safe_api_error(ex))

        try:
            for s in self.sc.sites().list().execute().get("siteEntry", []):
                if s.get("permissionLevel") != "siteUnverifiedUser":
                    sites[s["siteUrl"]] = s["siteUrl"]
        except Exception as ex:
            errors += 1
            notes.append("Search Console listesi alınamadı: " + safe_api_error(ex))

        try:
            for a in self.ads.accounts().list().execute().get("accounts", []):
                acct_name = a["name"]
                label = f'{a.get("displayName", "AdSense")} ({acct_name.split("/")[-1]})'
                accts[label] = acct_name
                try:
                    ad_sites[acct_name] = self._list_ad_sites(acct_name)
                except Exception as exc:
                    ad_sites[acct_name] = []
                    code = getattr(getattr(exc, "resp", None), "status", None)
                    notes.append("AdSense site listesi alınamadı (" +
                                 (f"HTTP {code}" if code else type(exc).__name__) + ").")
        except Exception as ex:
            errors += 1
            notes.append("AdSense hesabı alınamadı: " + safe_api_error(ex))

        if errors == 3 and not (props or sites or accts):
            raise RuntimeError("Google kaynakları listelenemedi:\n" + "\n".join(notes))

        note_str = (" (" + "; ".join(notes) + ")") if notes else ""
        return props, sites, accts, ad_sites, note_str

    def _list_ad_sites(self, acct_name):
        domains = set()
        tok = None
        while True:
            kw = {"parent": acct_name, "pageSize": 10000}
            if tok:
                kw["pageToken"] = tok
            resp = self.ads.accounts().sites().list(**kw).execute()
            for site in resp.get("sites", []):
                dom = site.get("domain")
                if dom:
                    domains.add(dom)
            tok = resp.get("nextPageToken")
            if not tok:
                break
        return sorted(domains)

    @staticmethod
    def mode_filter(mode, excluded_channels=None):
        """Trafik modu için GA4 kanal filtresi üretir."""
        channels = list(excluded_channels or DEFAULT_EXCLUDED_CHANNELS)
        if not channels:
            return None
        flt = {
            "filter": {
                "fieldName": "sessionDefaultChannelGroup",
                "inListFilter": {"values": channels},
            }
        }
        if mode == 1:
            return {"notExpression": flt}
        if mode == 2:
            return flt
        return None

    @staticmethod
    def tofloat(x):
        if isinstance(x, bool):
            return None
        try:
            v = float(x)
            return v if math.isfinite(v) else None
        except (ValueError, TypeError):
            return None

    def ga_rows(self, prop, rep, rng, prev=None, mode=0, excluded_channels=None):
        """GA4 verisini tek veya çift dönemli runReport çağrısıyla çeker."""
        dims, mets = rep["dims"], rep["mets"]
        s, e = rng
        date_ranges = [{"startDate": s.isoformat(), "endDate": e.isoformat(), "name": "cur"}]
        dual = prev is not None
        if dual:
            ps, pe = prev
            date_ranges.append({"startDate": ps.isoformat(), "endDate": pe.isoformat(), "name": "prev"})

        body = {
            "dateRanges": date_ranges,
            "dimensions": [{"name": d} for d in dims],
            "metrics": [{"name": m} for m in mets],
            "limit": 10000 if dual else 5000,
        }
        flt = self.mode_filter(mode, excluded_channels=excluded_channels)
        if flt:
            body["dimensionFilter"] = flt
        if dims:
            if rep.get("order_dim"):
                body["orderBys"] = [{"dimension": {"dimensionName": dims[0]}}]
            else:
                body["orderBys"] = [{"metric": {"metricName": mets[0]}, "desc": True}]

        resp = self.data.properties().runReport(property=prop, body=body).execute()
        if rep.get("strict_totals"):
            headers = [h["name"] for h in resp.get("metricHeaders", [])]
            ranges = [row.get("dimensionValues", []) for row in resp.get("rows", [])]
            dimensions = [h["name"] for h in resp.get("dimensionHeaders", [])]
            if dimensions != ["dateRange"] or headers != mets or any(len(r) != 1 for r in ranges):
                raise ValueError("GA4 toplam kapsamı belirsiz.")
            for row in resp.get("rows", []):
                values = row.get("metricValues", [])
                if len(values) != len(headers) or any(isinstance(v.get("value"), bool) for v in values):
                    raise ValueError("GA4 metrik satırı geçersiz.")
            labels = [r[0]["value"] for r in ranges]
            valid = set(labels) <= {"cur", "prev"} or set(labels) <= {"date_range_0", "date_range_1"}
            if len(labels) != len(set(labels)) or not valid:
                raise ValueError("GA4 dönemleri belirsiz.")
        parsed = parse_ga_response(resp, dims, dual=dual, metric_names=mets)
        if rep.get("strict_totals") and dual and not dims and not flt:
            meta = resp.get("metadata")
            tz = meta.get("timeZone") if isinstance(meta,dict) else None
            exact_values = {}
            for row in resp.get("rows",[]):
                raw=[cell.get("value") for cell in row.get("metricValues",[])]
                if not all(isinstance(v,str) and v.isascii() and v.isdigit() and len(v)<=19
                           and int(v)<=9223372036854775807 for v in raw):
                    exact_values={};break
                exact_values[row["dimensionValues"][0]["value"]]=[int(v) for v in raw]
            if (len(exact_values)==2 and valid_provider_timezone(tz)
                    and type(resp.get("rowCount")) is int and resp["rowCount"]==len(resp.get("rows",[]))
                    and all(h.get("type")=="TYPE_INTEGER" for h in resp.get("metricHeaders",[]))
                    and all(not part.incomplete and not part.notes for part in parsed)
                    and all(key not in meta or meta[key] is False for key in ("subjectToThresholding","dataLossFromOtherRow"))
                    and all(key not in meta or isinstance(meta[key],list) and not meta[key]
                            for key in ("samplingMetadatas","dataTruncationReasons"))):
                for part,span,labels in zip(parsed,(rng,prev),(("cur","date_range_0"),("prev","date_range_1"))):
                    part[()]=next(exact_values[label] for label in labels if label in exact_values)
                    part.diagnosis_scope=(prop,"all","property_time",tz,tuple(mets))
                    part.diagnosis_period=tuple(day.isoformat() for day in span)
        return parsed if dual else (parsed, None)

    def make_ga(self, rep, prop, rng, prev, mode=0, excluded_channels=None, cache=None):
        """GA4 rapor tanımından tablo üretir."""
        if rep.get("special") == "split_summary":
            return self.ga_split_summary(rep, prop, rng, prev, excluded_channels=excluded_channels)
        if rep.get("special") == "split_daily":
            return self.ga_split_daily(prop, rng, excluded_channels=excluded_channels, cache=cache)
        labels = [DIML[d] for d in rep["dims"]]
        specs = [MS[m] for m in rep["mets"]]
        cur, pv = self.ga_rows(prop, rep, rng, prev=prev, mode=mode, excluded_channels=excluded_channels)
        return compose(rep, labels, specs, cur, pv)

    def ga_split_summary(self, rep, prop, rng, prev, excluded_channels=None):
        """Temiz ve şüpheli trafik özet tablosunu üretir."""
        specs = [MS[m] for m in rep["mets"]]
        z = [None] * len(specs)
        all_cur, _ = self.ga_rows(prop, rep, rng, mode=0, excluded_channels=excluded_channels)
        cl_cur, cl_prev = self.ga_rows(prop, rep, rng, prev=prev, mode=1, excluded_channels=excluded_channels)
        bot_cur, _ = self.ga_rows(prop, rep, rng, mode=2, excluded_channels=excluded_channels)

        sources = (all_cur, cl_cur, cl_prev, bot_cur)
        restricted = restricted_metrics(*sources)
        allr = all_cur.get((), z)
        cl = cl_cur.get((), z)
        bot = bot_cur.get((), z)
        pcl = cl_prev.get((), z) if cl_prev is not None else None

        cols = [
            ("Metrik", "text"),
            ("Temiz", "text"),
            ("Şüpheli (Direct/Unassigned)", "text"),
            ("Toplam", "text"),
        ]
        if pcl is not None:
            cols += [("Temiz (önceki dönem)", "text"), ("Temiz değişim", "delta")]

        rows = []
        row_invert = []
        for i, (lab, kind) in enumerate(specs):
            row = [lab + " (Yetki yok)" if rep["mets"][i] in restricted else lab, fmt(kind, cl[i]), fmt(kind, bot[i]), fmt(kind, allr[i])]
            if pcl is not None:
                row += [fmt(kind, pcl[i]), None if incomplete_report(*sources) else delta(cl[i], pcl[i])]
            rows.append(row)
            row_invert.append(lab in LOWER_IS_BETTER_LABELS)
        notes = report_notes(*sources)
        notes.append("Kanal ayrımı sezgiseldir; bot tespiti değildir. Ayrı GA4 sorguları ve tekil kullanıcılar toplanarak toplam üretilmez.")
        if "sessions" in rep["mets"]:
            i = rep["mets"].index("sessions")
            if all(v[i] is not None for v in (allr, cl, bot)) and cl[i] + bot[i] != allr[i]:
                notes.append("Filtreli oturum toplamı genel oturumla farklı; ayrı sonuçlar korunuyor, fark zorla düzeltilmedi.")
        return {"cols": cols, "rows": rows, "summary": True, "row_invert": row_invert, "notes": notes}

    def ga_split_daily(self, prop, rng, excluded_channels=None, cache=None):
        """Günlük temiz ve şüpheli oturum tablosunu üretir."""
        rep = {"dims": ["date"], "mets": ["sessions", "engagedSessions"], "order_dim": True}
        cl, _ = self.ga_rows(prop, rep, rng, mode=1, excluded_channels=excluded_channels)
        bot, _ = self.ga_rows(prop, rep, rng, mode=2, excluded_channels=excluded_channels)
        if cache is not None:
            cache["ga_split_daily"] = (cl, bot)
        rows = []
        for k in sorted(set(cl) | set(bot)):
            c = cl.get(k, [None, None])
            b = bot.get(k, [None, None])
            rows.append([k[0], c[0], c[1], b[0], b[1]])
        cols = [
            ("Tarih", "text"),
            ("Temiz oturum", "int"),
            ("Temiz etkileşimli", "int"),
            ("Şüpheli oturum", "int"),
            ("Şüpheli etkileşimli", "int"),
        ]
        return {"cols": cols, "rows": rows, "notes": report_notes(cl, bot) + ["Kanal ayrımı sezgiseldir; bot tespiti değildir."]}

    def sc_rows(self, site, rep, s, e):
        """Search Console verisini çeker."""
        sc_safe_range("Özel aralık", s, e)
        body = {"startDate": s.isoformat(), "endDate": e.isoformat(), "rowLimit": 5000, "dataState": "final"}
        if rep["dims"]:
            body["dimensions"] = rep["dims"]
        resp = self.sc.searchanalytics().query(siteUrl=site, body=body).execute()
        out = ReportRows(["Search Console satır sınırına ulaşıldı; sonuçlar eksik olabilir."] if len(resp.get("rows", [])) >= 5000 else [], incomplete=len(resp.get("rows", [])) >= 5000)
        duplicates = set()
        for r in resp.get("rows", []):
            keys = r.get("keys", []) if isinstance(r, dict) else None
            if (not isinstance(keys, list) or len(keys) != len(rep["dims"])
                    or any(not isinstance(key, str) for key in keys)):
                _mark_partial(out, "Search Console boyutları doğrulanamayan satırlar çıkarıldı.")
                continue
            key = tuple(k.upper() if d == "country" else k for d, k in zip(rep["dims"], keys))
            values = [r.get(name) for name in ("clicks", "impressions", "ctr", "position")]
            for i, value in enumerate(values):
                if value is None:
                    continue
                if (type(value) not in (int, float) or not math.isfinite(value)
                        or (i < 2 and (value < 0 or not float(value).is_integer()))
                        or (i == 2 and not 0 <= value <= 1) or (i == 3 and value < 1)):
                    values[i] = None
                    _mark_partial(out, "Search Console geçersiz metrik döndürdü.")
            _add_unique(out, key, values, duplicates)
        return out

    def make_sc(self, rep, site, rng, prev):
        """Search Console rapor tanımından tablo üretir."""
        labels = [DIML[d] for d in rep["dims"]]
        cur = self.sc_rows(site, rep, *rng)
        pv = self.sc_rows(site, rep, *prev) if prev else None
        return compose(rep, labels, SC_SPECS, cur, pv)

    def ad_rows(self, acct, rep, s, e, ad_site=None):
        """AdSense verisini çeker; site seçiliyse OWNED_SITE_DOMAIN_NAME ile filtreler."""
        mets = rep.get("mets", AD_METS)
        kw = dict(
            account=acct,
            dateRange="CUSTOM",
            startDate_year=s.year,
            startDate_month=s.month,
            startDate_day=s.day,
            endDate_year=e.year,
            endDate_month=e.month,
            endDate_day=e.day,
            metrics=[m[0] for m in mets],
            reportingTimeZone="ACCOUNT_TIME_ZONE",
        )
        if ad_site and ad_site != ALL_SITES:
            kw["filters"] = [f"OWNED_SITE_DOMAIN_NAME=={ad_site}"]
        if rep["dims"]:
            kw["dimensions"] = rep["dims"]
            kw["orderBy"] = ["+" + rep["dims"][0]] if rep.get("order_dim") else ["-ESTIMATED_EARNINGS"]
        resp = self.ads.accounts().reports().generate(**kw).execute()
        notes = []
        warnings = resp.get("warnings") or []
        if warnings:
            notes.extend("AdSense API uyarısı: " + " ".join(str(w).split())[:500] for w in warnings)
        from .publisher import conflicting_total, recent_period
        headers = resp.get("headers", [])
        currencies = {currency_code(h.get("currencyCode")) for h in headers if h.get("currencyCode")}
        currency = next(iter(currencies)) if len(currencies) == 1 else None
        rows = resp.get("rows", [])
        matched = int(resp.get("totalMatchedRows", len(rows)))
        if matched > len(rows):
            notes.append("AdSense satır sınırı: sonuçlar eksik.")
        if recent_period(e):
            notes.append("AdSense dönemi henüz tamamlanmamış olabilir; değişim gösterilmez.")
        out = ReportRows(notes, incomplete=bool(notes), currency=currency)
        nd = len(rep["dims"])
        expected = list(rep["dims"]) + kw["metrics"]
        if not adsense_period_matches(resp, s, e):
            _mark_partial(out, "AdSense dönemi doğrulanamadı.")
            return out
        if matched < len(rows) or (not nd and len(rows) > 1) or ("totalMatchedRows" in resp and matched == 0):
            _mark_partial(out, "AdSense eşleşen satır yok veya satır sayısı doğrulanamadı.")
            return out
        if [h.get("name") for h in headers] != expected:
            _mark_partial(out, "AdSense sütunları doğrulanamadı.")
            return out
        if not nd and conflicting_total(resp):
            _mark_partial(out, "AdSense toplamı satırla uyuşmuyor.")
            return out
        if not nd and resp.get("totals", {}).get("cells"):
            rows = [resp["totals"]]
        duplicates = set()
        for r in rows:
            cells = [c.get("value") for c in r.get("cells", [])]
            if len(cells) != len(expected) or any(not isinstance(k, str) for k in cells[:nd]):
                _mark_partial(out, "AdSense sütunları doğrulanamayan satırlar çıkarıldı.")
                continue
            _add_unique(out, tuple(cells[:nd]), [self.tofloat(x) for x in cells[nd:]], duplicates)
        return out

    def make_ad(self, rep, acct, rng, prev, ad_site=None, cache=None):
        """AdSense rapor tanımından tablo üretir."""
        mets = rep.get("mets", AD_METS)
        specs = [(m[1], m[2]) for m in mets]
        labels = [DIML[d] for d in rep["dims"]]
        def query(definition):
            cur = self.ad_rows(acct, definition, *rng, ad_site=ad_site)
            pv = self.ad_rows(acct, definition, *prev, ad_site=ad_site) if prev else None
            return cur, pv
        try:
            cur, pv = query(rep)
        except Exception as exc:
            # Keep site filter intact. Try the documented stable ID dimension only
            # for the actual unsupported-dimensions response observed in the pilot.
            if rep["dims"] != ["AD_UNIT_NAME"] or getattr(getattr(exc, "resp", None), "status", None) != 400 or "combination" not in str(exc).lower() or "dimension" not in str(exc).lower():
                raise
            alternate = dict(rep, dims=["AD_UNIT_ID"])
            try:
                cur, pv = query(alternate)
            except Exception as second:
                return {"cols": [("Durum", "text")], "rows": [["Reklam birimi kırılımı seçili kapsamda alınamadı; site filtresi kaldırılmadı. " + safe_api_error(second)]], "error": True}
            labels = ["Reklam birimi kimliği"]
            cur.notes += ("Ad birimi adı desteklenmedi; aynı site filtresiyle birim kimliği denendi.",)
        if cache is not None and rep["dims"] == ["DATE"]:
            cache["ad_daily"] = cur
        return compose(rep, labels, specs, cur, pv)

    def make_combo(self, prop, acct, rng, ad_site=None, excluded_channels=None, cache=None, comparable_scope=False):
        """GA4 günlük oturumları ile AdSense günlük kazancını birleştirir (önbellekten yararlanır)."""
        if not ad_site or ad_site == ALL_SITES:
            return {"cols": [("Hata", "text")], "rows": [["Bu birleşik rapor için AdSense site filtresi gerekli; tüm hesap geliri site trafiğine bölünmez."]], "error": True}
        if cache and "ga_split_daily" in cache:
            cl_full, bot_full = cache["ga_split_daily"]
            cl, bot = cl_full, bot_full
        else:
            rep = {"dims": ["date"], "mets": ["sessions"], "order_dim": True}
            cl, _ = self.ga_rows(prop, rep, rng, mode=1, excluded_channels=excluded_channels)
            bot, _ = self.ga_rows(prop, rep, rng, mode=2, excluded_channels=excluded_channels)

        if cache and "ad_daily" in cache:
            ad = cache["ad_daily"]
        else:
            ad = self.ad_rows(acct, {"dims": ["DATE"], "order_dim": True}, *rng, ad_site=ad_site)

        rows = []
        for k in sorted(set(cl) | set(bot) | set(ad)):
            c = cl.get(k, [None])[0]
            b = bot.get(k, [None])[0]
            a = ad.get(k, [None] * len(AD_METS))
            earn, pv = a[0], a[1]
            rows.append([k[0], c, b, pv, earn, (earn / c * 1000) if comparable_scope and not incomplete_report(cl, bot, ad) and c and earn is not None else None])
        cols = [
            ("Tarih", "text"),
            ("Temiz oturum (GA)", "int"),
            ("Şüpheli oturum (GA)", "int"),
            ("Sayfa görüntüleme (AdSense)", "int"),
            ("Kazanç (AdSense)", "money"),
            ("1000 temiz oturum başına kazanç", "money"),
        ]
        return {"cols": cols, "rows": rows, "notes": report_notes(cl, bot, ad) + ([] if comparable_scope else ["Site kapsamı ve saat dilimi doğrulanmadı; gelir/oturum oranı gösterilmez."]) + ["AdSense para birimi: " + (getattr(ad, "currency", None) or "Bilinmiyor"), "Kanal ayrımı sezgiseldir; bot tespiti değildir."]}
