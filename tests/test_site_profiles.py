"""Focused tests for site identity and explicit mappings."""
import tempfile
import unittest
from pathlib import Path

from analytics_tool.site_profiles import MANUAL, ProfileStore, make_profile, resolve_resources


class SiteProfileTests(unittest.TestCase):
    def test_saved_profiles_switch_rename_remove_and_reload(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "site_profiles.json"
            store = ProfileStore(path)
            store.put(make_profile("Bir", "https://one.example/"), activate=True)
            store.put(make_profile("İki", "https://two.example/"))
            self.assertEqual(ProfileStore(path).active, "Bir")
            store.select("İki")
            store.put(make_profile("Üç", "https://two.example/"), previous="İki")
            self.assertEqual(ProfileStore(path).active, "Üç")
            store.remove("Üç")
            self.assertIsNone(ProfileStore(path).active)
            self.assertEqual(list(ProfileStore(path).profiles), ["Bir"])

    def test_wrong_scope_rejected(self):
        for kwargs in (
            {"sc": "sc-domain:other.example"},
            {"sc": "https://one.example/other/"},
            {"ad_account": "accounts/pub-123", "ad_domain": "other.example"},
            {"ad_account": "accounts/pub-123"},
            {"ga": "example"},
        ):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                make_profile("Bir", "https://one.example/", **kwargs)

    def test_resolve_exact_ids_and_never_account_wide(self):
        profile = make_profile("Bir", "https://one.example/", "sc-domain:one.example",
                               "properties/123", "accounts/pub-123", "one.example")
        props = {"wrong site": "properties/456", "changed label": "properties/123"}
        sites = {"exact": "sc-domain:one.example", "similar": "https://one.example/"}
        accounts = {"publisher": "accounts/pub-123"}
        self.assertEqual(resolve_resources(profile, props, sites, accounts,
                                          {"accounts/pub-123": ["one.example"]}),
                         ("changed label", "exact", "publisher", "one.example"))
        self.assertEqual(resolve_resources(profile, props, sites, accounts,
                                          {"accounts/pub-123": ["two.example"]}),
                         ("changed label", "exact", None, None))
        self.assertEqual(resolve_resources(make_profile("Manuel", "https://one.example/"),
                                          props, sites, accounts, {}), (None, None, None, None))

    def test_duplicate_and_manual_name(self):
        with self.assertRaises(ValueError):
            make_profile(MANUAL, "https://one.example/")
        with tempfile.TemporaryDirectory() as d:
            store = ProfileStore(Path(d) / "profiles.json")
            store.put(make_profile("Site", "https://one.example/"))
            with self.assertRaises(ValueError):
                store.put(make_profile("site", "https://two.example/"))
            self.assertEqual(len(store.profiles), 1)

    def test_corrupt_store_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "profiles.json"
            path.write_text("not json")
            with self.assertRaises(ValueError):
                ProfileStore(path)
            self.assertEqual(path.read_text(), "not json")
