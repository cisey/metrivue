"""Equal, event-day-excluded periods; read-only comparisons, never causality."""
from dataclasses import dataclass
from datetime import date, timedelta
from collections.abc import Mapping
import hashlib
import re

from . import alerts, search_change, weekly
from .markers import _parse_day, _parse_utc
from .traffic_loss import property_contains
from .tracking import identity
from .formatting import valid_provider_timezone

LABEL = "Değişiklik öncesi / sonrası"
NOTICE = ("Olay günü hariçtir; bekleme yalnız sonraki döneme eklenir. Kullanıcı tarihi veya UTC günü, "
          "kaynakların kendi takvim günleriyle karşılaştırılır; saatler dönüştürülmez. "
          "Eşzamanlı değişim kesin neden veya düzeltme kanıtı değildir.")
PENDING = "Tarihli bir değişiklik seçin ve dönemleri ayarlayın."
INCOMPLETE = "Sonraki dönem henüz tamamlanmadı; Google isteği yapılmaz."
READY = "Dönemler hazır. Veriler için Google’dan getir düğmesini kullanın."
SAMPLE_READY = "Temsili karşılaştırma; Google isteği yok."
LOADED = "Karşılaştırma yüklendi; yalnız doğrulanmış kaynaklar gösterilir."
STALE = "Değişiklik veya tarihler değişti; dönemleri yeniden ayarlayın."
INVALID = "Geçersiz değişiklik tarihi veya karşılaştırma süresi."
DAYS = (7, 14, 28)
BUFFERS = (0, 1, 2, 3)
GA_SAMPLE_SCOPE = ("sample", "all", "property_time", "Etc/UTC", tuple(weekly.GA))

@dataclass(frozen=True)
class Event:
    key: tuple
    day: str
    basis: str
    category: str
    text: str
    instant: str = ""
    sample: bool = False
    profile_key: str = ""

@dataclass(frozen=True)
class Window:
    event: Event
    days: int
    buffer: int
    dates: tuple

    def ready(self, today=None):
        cutoff = (today or weekly.utc_day()) - timedelta(days=4)
        return date.fromisoformat(self.dates[-1]) <= cutoff

def event_options(records, events, profile, sample=False, today=None):
    out = []
    key_for_profile = "" if sample or not profile else identity(profile)
    if sample:
        day = (today or weekly.utc_day()) - timedelta(days=60)
        out.append(Event(("sample", "change"), day.isoformat(), "user", "Reklam", "TEMSİLİ", sample=True))
    for key, row in records.items():
        if not isinstance(row, (tuple, list)) or len(row) != 3:
            continue
        day, category, text = row
        if _parse_day(day) and isinstance(category, str) and isinstance(text, str):
            out.append(Event(("note", str(key)), day, "user", category, text,sample=sample,profile_key=key_for_profile))
    for event in events:
        if (not isinstance(event, Mapping) or event.get("kind") != "Teknik olay"
                or (not sample and not alerts.event_matches_profile(profile, event))):
            continue
        dt = _parse_utc(event.get("event_time"))
        key = event.get("dedup_key")
        if dt is None or not isinstance(key, str) or not key:
            continue
        out.append(Event(("utc", key), dt.date().isoformat(), "utc", "Teknik olay",
                         str(event.get("summary", "")), dt.isoformat(timespec="seconds"),sample,key_for_profile))
    # IDs, not translated display text, are the selectable identity.
    return tuple(out)

def window(event, days, buffer=0, today=None):
    if (not isinstance(event, Event) or not _parse_day(event.day) or event.basis not in ("user", "utc")
            or type(days) is not int or days not in DAYS or type(buffer) is not int or buffer not in BUFFERS):
        raise ValueError(INVALID)
    day = date.fromisoformat(event.day)
    if day > (today or weekly.utc_day()):
        raise ValueError(INVALID)
    if event.basis == "utc":
        instant = _parse_utc(event.instant)
        if instant is None or instant.date() != day:
            raise ValueError(INVALID)
    try:
        dates = (day-timedelta(days=days), day-timedelta(days=1),
                 day+timedelta(days=buffer+1), day+timedelta(days=buffer+days))
    except OverflowError as exc:
        raise ValueError(INVALID) from exc
    return Window(event, days, buffer, tuple(d.isoformat() for d in dates))

def event_label(event, tr):
    basis = "UTC" if event.basis == "utc" else tr("Kullanıcı tarihi")
    # Opaque short label makes identical phrases selectable without leaking a raw
    # technical dedup key or depending on localized category text.
    token=event.key[1] if event.key[0]=="note" and event.key[1].isdigit() else hashlib.sha256(
        repr(event.key).encode("utf-8")).hexdigest()[:8]
    return f"{event.day} [#{token}] ({basis}) · {tr(event.category)} · {event.text[:72]}"

def _pair(source, pair, profile, dates, sample):
    unavailable = (weekly.Total(quality="Kapsam belirsiz"),)*2
    if not isinstance(pair,(tuple,list)) or len(pair)!=2 or not all(isinstance(t,weekly.Total) for t in pair):
        return unavailable
    if any(t.quality!="Tam" for t in pair):
        return tuple(weekly.Total(quality=t.quality if t.quality!="Tam" else "Kapsam belirsiz") for t in pair)
    expected=(tuple(dates[:2]),tuple(dates[2:]))
    if tuple(t.period for t in pair)!=expected:
        return unavailable
    a,b=pair
    normalized=[]
    try:
        if source=="GA4":
            if not sample and (not isinstance(profile.get("ga"),str) or not profile["ga"]): return unavailable
            expected_scope = GA_SAMPLE_SCOPE if sample else (
                profile["ga"],"all","property_time",a.scope[3],tuple(weekly.GA))
            if (not isinstance(a.scope,tuple) or len(a.scope)!=5 or
                    not valid_provider_timezone(a.scope[3])): return unavailable
            if any(t.scope!=expected_scope or t.currency or len(t.values)!=3 or
                   any(weekly.count(v) is None for v in t.values) for t in pair): return unavailable
            normalized=[tuple(weekly.count(v) for v in t.values) for t in pair]
        elif source=="GSC":
            r=search_change.evaluate(pair,profile,dates,sample=sample)
            if r.status not in ("Tam",search_change.ZERO) or any(len(t.values)!=4 for t in pair): return unavailable
            for t in pair:
                values=tuple(weekly.count(v) if i<2 else weekly.metric(v) for i,v in enumerate(t.values))
                if values[3] is None or values[3]<1: return unavailable
                normalized.append(values)
        elif source=="AdSense":
            expected_scope=("sample","sample","ACCOUNT_TIME_ZONE") if sample else (
                profile["ad_account"],profile["ad_domain"],"ACCOUNT_TIME_ZONE")
            if not sample and (not profile["ad_account"] or not profile["ad_domain"] or
                    not property_contains("sc-domain:"+profile["ad_domain"],profile["url"])): return unavailable
            if not isinstance(a.currency,str) or not re.fullmatch("[A-Z]{3}",a.currency): return unavailable
            for t in pair:
                if t.scope!=expected_scope or t.currency!=a.currency or len(t.values)!=6: return unavailable
                revenue=weekly.metric(t.value(0)); counts=[weekly.count(t.value(i)) for i in (1,2,3)]
                if revenue is None or any(v is None for v in counts): return unavailable
                pages,impressions,clicks=counts
                if (not pages and impressions) or clicks>impressions: return unavailable
                rpm = revenue*1000/pages if pages else None
                per = impressions/pages if pages else None
                if weekly.metric(t.value(4))!=rpm or weekly.metric(t.value(5))!=per: return unavailable
                normalized.append((revenue,pages,impressions,clicks,rpm,per))
        else:
            return unavailable
    except (IndexError,KeyError,ValueError,TypeError,AttributeError,ArithmeticError):
        return unavailable
    return tuple(weekly.Total(v,t.quality,t.currency,t.scope,t.period) for v,t in zip(normalized,pair))

def ga_timezone(results):
    pair=(results or {}).get("GA4",())
    if (isinstance(pair,(tuple,list)) and len(pair)==2 and
            all(isinstance(t,weekly.Total) and t.quality=="Tam" and isinstance(t.scope,tuple)
                and len(t.scope)==5 for t in pair) and pair[0].scope==pair[1].scope and valid_provider_timezone(pair[0].scope[3])):
        return pair[0].scope[3]
    return None

def project_results(results, profile, dates, sample=False):
    """Retain values only with exact, same-source period/scope/quality evidence."""
    try:
        weekly.periods(tuple(dates))
    except (ValueError,TypeError):
        return {source:(weekly.Total(quality="Kapsam belirsiz"),)*2 for source in weekly.LABELS}
    if not isinstance(results,Mapping): results={}
    return {source:_pair(source,results.get(source),profile,dates,sample) for source in weekly.LABELS}
