# -*- coding: utf-8 -*-
"""Yapılandırma, sabitler ve rapor tanımları."""

import json
import os
import sys
import tempfile
from pathlib import Path

BASE = (os.path.dirname(os.path.abspath(sys.executable)) if getattr(sys, "frozen", False)
        else os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SECRET = os.path.join(BASE, "client_secret.json")
TOKEN = os.path.join(BASE, "token.json")
CFG = os.path.join(BASE, "ayarlar.json")
OUT = os.path.join(BASE, "ciktilar")
REQ = os.path.join(BASE, "requirements.txt")

SCOPES = [
    "https://www.googleapis.com/auth/analytics.readonly",
    "https://www.googleapis.com/auth/webmasters.readonly",
    "https://www.googleapis.com/auth/adsense.readonly",
]

NONE = "(Yok)"
ALL_SITES = "(Tüm hesap)"
DEFAULT_EXCLUDED_CHANNELS = ["Direct", "Unassigned"]
MODES = ["Tümü", "Temiz trafik", "Direct / Unassigned"]
MODE_SLUGS = ["", "temiz", "direct_unassigned"]

MS = {  # GA4 metrikleri: ad -> (etiket, tur)
    "activeUsers": ("Kullanıcı", "int"),
    "newUsers": ("Yeni kullanıcı", "int"),
    "sessions": ("Oturum", "int"),
    "engagedSessions": ("Etkileşimli oturum", "int"),
    "screenPageViews": ("Görüntüleme", "int"),
    "screenPageViewsPerSession": ("Oturum başı görüntüleme", "float"),
    "averageSessionDuration": ("Ort. oturum süresi", "dur"),
    "engagementRate": ("Etkileşim oranı", "pct"),
    "bounceRate": ("Hemen çıkma", "pct"),
    "eventCount": ("Olay sayısı", "int"),
    "totalAdRevenue": ("Reklam geliri", "money"),
    "publisherAdImpressions": ("Reklam gösterimi", "int"),
    "publisherAdClicks": ("Reklam tıklaması", "int"),
}

SC_SPECS = [
    ("Tıklama", "int"),
    ("Gösterim", "int"),
    ("TO (CTR)", "pct"),
    ("Ort. sıra", "pos"),
]

DIML = {
    "pageTitle": "Sayfa başlığı",
    "pagePath": "Sayfa yolu",
    "landingPage": "Giriş sayfası",
    "sessionDefaultChannelGroup": "Kanal",
    "sessionSource": "Kaynak",
    "sessionMedium": "Ortam",
    "country": "Ülke",
    "city": "Şehir",
    "deviceCategory": "Cihaz",
    "browser": "Tarayıcı",
    "operatingSystem": "İşletim sistemi",
    "newVsReturning": "Kullanıcı türü",
    "date": "Tarih",
    "hour": "Saat",
    "dayOfWeekName": "Gün",
    "eventName": "Olay",
    "query": "Sorgu",
    "page": "Sayfa",
    "device": "Cihaz",
    "DATE": "Tarih",
    "COUNTRY_NAME": "Ülke",
    "PLATFORM_TYPE_NAME": "Platform",
    "AD_UNIT_NAME": "Reklam birimi",
    "OWNED_SITE_DOMAIN_NAME": "Site",
}

TRAF = ["sessions", "activeUsers", "newUsers", "engagementRate", "averageSessionDuration"]
AD = ["totalAdRevenue", "publisherAdImpressions", "publisherAdClicks"]

GA_REPORTS = [
    {
        "name": "Özet",
        "dims": [],
        "mets": [
            "activeUsers", "newUsers", "sessions", "engagedSessions",
            "screenPageViews", "screenPageViewsPerSession", "averageSessionDuration",
            "engagementRate", "bounceRate", "eventCount",
        ],
    },
    {
        "name": "Temiz / şüpheli özet",
        "special": "split_summary",
        "dims": [],
        "mets": [
            "sessions", "activeUsers", "newUsers", "engagedSessions",
            "screenPageViews", "engagementRate", "averageSessionDuration",
        ],
    },
    {
        "name": "Temiz / şüpheli günlük",
        "special": "split_daily",
        "dims": ["date"],
        "compare": False,
        "mets": ["sessions"],
        "order_dim": True,
    },
    {
        "name": "Sayfalar",
        "dims": ["pageTitle", "pagePath"],
        "mets": ["screenPageViews", "activeUsers", "averageSessionDuration", "engagementRate", "bounceRate"],
    },
    {"name": "Giriş sayfaları", "dims": ["landingPage"], "mets": TRAF},
    {"name": "Kanallar", "dims": ["sessionDefaultChannelGroup"], "mets": TRAF},
    {"name": "Kaynak / ortam", "dims": ["sessionSource", "sessionMedium"], "mets": TRAF},
    {"name": "Ülke", "dims": ["country"], "mets": TRAF},
    {"name": "Şehir", "dims": ["country", "city"], "mets": TRAF},
    {"name": "Cihaz", "dims": ["deviceCategory"], "mets": TRAF},
    {"name": "Tarayıcı", "dims": ["browser"], "mets": TRAF},
    {"name": "İşletim sistemi", "dims": ["operatingSystem"], "mets": TRAF},
    {"name": "Yeni / dönen", "dims": ["newVsReturning"], "mets": TRAF},
    {
        "name": "Günlük trend",
        "dims": ["date"],
        "order_dim": True,
        "compare": False,
        "mets": ["activeUsers", "sessions", "screenPageViews", "newUsers", "engagementRate"],
    },
    {"name": "Saat bazında", "dims": ["hour"], "order_dim": True, "mets": ["sessions", "activeUsers"]},
    {"name": "Haftanın günü", "dims": ["dayOfWeekName"], "mets": ["sessions", "activeUsers", "screenPageViews"]},
    {"name": "Olaylar", "dims": ["eventName"], "mets": ["eventCount", "activeUsers"]},
    {"name": "Reklam geliri (sayfa)", "dims": ["pagePath"], "mets": AD},
    {"name": "Reklam geliri (gün)", "dims": ["date"], "order_dim": True, "compare": False, "mets": AD},
]

SC_REPORTS = [
    {"name": "Özet", "dims": []},
    {"name": "Sorgular", "dims": ["query"]},
    {"name": "Sayfalar", "dims": ["page"]},
    {"name": "Sorgu + sayfa", "dims": ["query", "page"]},
    {"name": "Ülke", "dims": ["country"]},
    {"name": "Cihaz", "dims": ["device"]},
    {"name": "Günlük", "dims": ["date"], "order_dim": True, "compare": False},
]

AD_METS = [
    ("ESTIMATED_EARNINGS", "Kazanç", "money"),
    ("PAGE_VIEWS", "Sayfa görüntüleme", "int"),
    ("IMPRESSIONS", "Gösterim", "int"),
    ("CLICKS", "Tıklama", "int"),
    ("PAGE_VIEWS_RPM", "Sayfa RPM", "money"),
    ("COST_PER_CLICK", "TBM", "money"),
    ("PAGE_VIEWS_CTR", "Sayfa TO", "pct"),
]

AD_UNIT_METS = [
    ("ESTIMATED_EARNINGS", "Kazanç", "money"),
    ("IMPRESSIONS", "Gösterim", "int"),
    ("CLICKS", "Tıklama", "int"),
]

AD_REPORTS = [
    {"name": "Özet", "dims": []},
    {"name": "Site", "dims": ["OWNED_SITE_DOMAIN_NAME"]},
    {"name": "Günlük", "dims": ["DATE"], "order_dim": True, "compare": False},
    {"name": "Ülke", "dims": ["COUNTRY_NAME"]},
    {"name": "Platform", "dims": ["PLATFORM_TYPE_NAME"]},
    {"name": "Reklam birimi", "dims": ["AD_UNIT_NAME"], "mets": AD_UNIT_METS},
]

COMBO_NAME = "AD+GA · Gelir ve trafik (günlük)"

RANGES = [
    "Bugün", "Dün", "Son 2 gün", "Son 7 gün", "Son 30 gün",
    "Bu ay", "Geçen ay", "Son 3 ay", "Son 6 ay", "Son 1 yıl", "Özel aralık",
]

LOWER_IS_BETTER_LABELS = {"Hemen çıkma", "Ort. sıra"}


def load_config(path=CFG):
    """Ayar dosyasını güvenli biçimde okur; yoksa veya bozuksa boş sözlük döner."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def save_config(cfg, path=CFG):
    """Ayarları JSON dosyasına yazar."""
    target = Path(path)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                         prefix=".ayarlar-", delete=False) as f:
            temporary = Path(f.name)
            json.dump(cfg, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, target)
    finally:
        if temporary and temporary.exists():
            temporary.unlink()
