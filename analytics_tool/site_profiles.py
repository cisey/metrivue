"""Local site profiles, with explicit rather than guessed Google mappings."""
import json
import hashlib
import uuid
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from SiteHealth import validate_http_url
from .traffic_loss import property_contains

MANUAL = "(Manuel seçim)"
FIELDS = ("name", "url", "sc", "ga", "ad_account", "ad_domain")


def legacy_identity(profile):
    fields = [profile.get(k, "") for k in FIELDS]
    return hashlib.sha256(json.dumps(fields, ensure_ascii=False).encode()).hexdigest()


def persisted_profile(profile, previous=None, legacy=False):
    item = make_profile(**{k: profile[k] for k in FIELDS})
    if previous and previous["url"] == item["url"]:
        item["_id"] = previous["_id"]
        item["_legacy_scope"] = previous["_legacy_scope"]
    else:
        item["_id"] = legacy_identity(item) if legacy else uuid.uuid4().hex
        item["_legacy_scope"] = [item["sc"], item["ad_account"], item["ad_domain"]]
    return item


def make_profile(name, url, sc="", ga="", ad_account="", ad_domain=""):
    name, url, sc, ga, ad_account, ad_domain = (
        v.strip() for v in (name, url, sc, ga, ad_account, ad_domain)
    )
    if not name or any(ord(c) < 32 for c in name) or name.casefold() == MANUAL.casefold():
        raise ValueError("Geçerli bir site adı yazın.")
    validate_http_url(url)
    if sc and not property_contains(sc, url):
        raise ValueError("Search Console mülkü başlangıç URL'sini kapsamıyor.")
    if ga and not re.fullmatch(r"properties/[0-9]+", ga):
        raise ValueError("GA4 mülk kimliği properties/123 biçiminde olmalı.")
    if bool(ad_account) != bool(ad_domain):
        raise ValueError("AdSense hesabı ve site alan adı birlikte belirtilmeli.")
    if ad_account and not re.fullmatch(r"accounts/pub-[0-9]+", ad_account):
        raise ValueError("AdSense hesabı accounts/pub-123 biçiminde olmalı.")
    if ad_domain and not re.fullmatch(r"[a-zA-Z0-9.-]+", ad_domain):
        raise ValueError("AdSense sitesi düz alan adı olmalı.")
    if ad_domain:
        host = urlsplit(url).hostname.lower()
        domain = ad_domain.lower()
        if host != domain and not host.endswith("." + domain):
            raise ValueError("AdSense alan adı başlangıç URL'sini kapsamıyor.")
    return dict(zip(FIELDS, (name, url, sc, ga, ad_account, ad_domain)))


def resolve_resources(profile, props, sites, accounts, ad_sites):
    """Only exact IDs returned by the account; unavailable is not a wildcard."""
    def find(mapping, value):
        return next((label for label, ident in mapping.items() if value and ident == value), None)

    ga = find(props, profile["ga"])
    sc = find(sites, profile["sc"])
    ad = find(accounts, profile["ad_account"])
    domain = profile["ad_domain"]
    if not ad or not domain or domain not in ad_sites.get(profile["ad_account"], []):
        ad, domain = None, None
    return ga, sc, ad, domain


class ProfileStore:
    def __init__(self, path):
        self.path = Path(path)
        self.profiles = {}
        self.active = None
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(data, dict) or data.get("version") not in (1, 2) or not isinstance(data.get("profiles"), list):
                raise ValueError("Site profili dosyası tanınmıyor.")
            for raw in data["profiles"]:
                if not isinstance(raw, dict) or any(not isinstance(raw.get(k), str) for k in FIELDS):
                    raise ValueError("Site profili kaydı geçersiz.")
                profile = persisted_profile(raw, legacy=True)
                if data["version"] == 2:
                    key, scope = raw.get("_id"), raw.get("_legacy_scope")
                    if not isinstance(key, str) or not re.fullmatch(r"[a-f0-9]{32}|[a-f0-9]{64}", key) or not isinstance(scope, list) or len(scope) != 3 or not all(isinstance(v, str) for v in scope):
                        raise ValueError("Profil geçmiş kimliği geçersiz.")
                    profile["_id"], profile["_legacy_scope"] = key, scope
                if any(p["_id"] == profile["_id"] for p in self.profiles.values()):
                    raise ValueError("Profil geçmiş kimliği yineleniyor.")
                if any(n.casefold() == profile["name"].casefold() for n in self.profiles):
                    raise ValueError("Site adları yineleniyor.")
                self.profiles[profile["name"]] = profile
            self.active = data.get("active")
            if self.active is not None and (not isinstance(self.active, str) or self.active not in self.profiles):
                raise ValueError("Kayıtlı etkin site bulunamadı.")

    def _save(self, profiles, active):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 2, "active": active, "profiles": list(profiles.values())}
        tmp = None
        try:
            with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.path.parent,
                                             prefix=".site_profiles-", delete=False) as out:
                tmp = Path(out.name)
                json.dump(payload, out, ensure_ascii=False, indent=2)
            os.replace(tmp, self.path)
        finally:
            if tmp and tmp.exists():
                tmp.unlink()
        self.profiles, self.active = profiles, active

    def put(self, profile, previous=None, activate=False):
        if previous is not None and previous not in self.profiles:
            raise ValueError("Düzenlenecek kayıt bulunamadı.")
        item = persisted_profile(profile, self.profiles.get(previous))
        name = item["name"]
        if any(n != previous and n.casefold() == name.casefold() for n in self.profiles):
            raise ValueError("Bu site adı zaten kayıtlı.")
        profiles = dict(self.profiles)
        if previous is not None:
            profiles.pop(previous)
        profiles[name] = item
        self._save(profiles, name if activate or (self.active == previous and previous is not None) else self.active)

    def select(self, name):
        if name is not None and name not in self.profiles:
            raise ValueError("Site bulunamadı.")
        self._save(dict(self.profiles), name)

    def remove(self, name):
        profiles = dict(self.profiles)
        profiles.pop(name)
        self._save(profiles, None if self.active == name else self.active)
