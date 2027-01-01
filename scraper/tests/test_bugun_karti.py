"""Kaynak site bugünün kutusunu farklı işaretlediğinde menünün tam o gün kaybolmaması (24 Aralık 2026)."""
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from yemekhane import build
from yemekhane.universities import aku, karatekin, mku, trakya

FIXTURES = Path(__file__).parent / "fixtures"


def metin(ad):
    return (FIXTURES / ad).read_text(encoding="utf-8-sig")


def adlar(gun):
    return [o["name"] for o in gun["lunch"]["items"]]


class BugunKartiTesti(unittest.TestCase):
    def test_karatekin_is_today(self):
        s = metin("karatekin_liste.html")
        yeni = s.replace('class="food-menu-day-card"', 'class="food-menu-day-card is-today"')
        self.assertNotEqual(s, yeni)
        self.assertEqual(karatekin.sayfa_menu(yeni), karatekin.sayfa_menu(s))

    def test_mku_plt_today(self):
        s = metin("mku_aylik.html")
        yeni = s.replace('class="menu-card"', 'class="menu-card plt-today"')
        self.assertNotEqual(s, yeni)
        self.assertEqual(mku.sayfa_menu(yeni), mku.sayfa_menu(s))

    def test_trakya_bugun_basligi(self):
        s = metin("trakya_liste.html")
        tam = trakya.sayfa_menu(s)
        for gun in ("02.11.2026", "11.11.2026", "30.11.2026"):
            for yazi in ("BUGÜN", "BUG&#xDC;N"):
                with self.subTest(gun=gun, yazi=yazi):
                    yeni = re.sub(r"(<h4\b[^>]*>\s*)" + re.escape(gun), lambda m: m.group(1) + yazi, s)
                    self.assertNotEqual(s, yeni)
                    bugun = date(2026, 11, int(gun[:2]))
                    self.assertEqual(trakya.sayfa_menu(yeni, bugun), tam)

    def test_trakya_eski_sayfa_yanlis_gune_yazilmaz(self):
        s = re.sub(r"(<h4\b[^>]*>\s*)11\.11\.2026", r"\1BUGÜN", metin("trakya_liste.html"))
        for bugun in (date(2026, 11, 10), date(2026, 11, 12), date(2026, 12, 1)):
            menu = trakya.sayfa_menu(s, bugun)
            self.assertEqual(len(menu), 20)
            self.assertNotIn("2026-11-11", menu)
        self.assertEqual(trakya.sayfa_menu('<div class="mitem"><h4>BUGÜN</h4>ÇORBA</div>', date(2026, 11, 11)), {})


class AkuAralikTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.menu = aku.pdf_menu((FIXTURES / "aku_aralik.pdf").read_bytes())

    def test_ay_ve_yil_gecen_haftalar(self):
        self.assertEqual(len(self.menu), 24)
        self.assertEqual((min(self.menu), max(self.menu)), ("2026-11-30", "2026-12-31"))
        self.assertNotIn("2027-01-01", self.menu)  # PDF'te TATİL
        self.assertTrue(all(len(g["lunch"]["items"]) == 4 for g in self.menu.values()))
        self.assertEqual(adlar(self.menu["2026-12-24"]),
                         ["Şehriye Çorba", "Mantarlı Et Sote", "Bulgur Pilavı", "Fırın Sütlaç"])

    def test_iki_satira_bolunen_yemek(self):
        self.assertEqual(self.menu["2026-12-28"]["lunch"]["items"][1],
                         {"name": "Çıtır Patates Yatağında Tavuk Döner", "kcal": 355})


class BugunuEksikUyarisi(unittest.TestCase):
    def test_yalniz_bugunu_eksik_okul_bildirilir(self):
        gunler = {"atlayan": ["2026-12-23", "2026-12-25"], "tam": ["2026-12-23", "2026-12-24", "2026-12-25"],
                  "biten": ["2026-12-22", "2026-12-23"]}
        uniler = [SimpleNamespace(id=k) for k in [*gunler, "dosyasiz"]]
        with tempfile.TemporaryDirectory() as d:
            for k, g in gunler.items():
                (Path(d) / k).mkdir()
                ogun = {"lunch": {"items": [{"name": "Çorba"}]}}
                (Path(d) / k / "menu.json").write_text(json.dumps({"days": {t: ogun for t in g}}), encoding="utf-8")
            self.assertEqual(build.bugunu_eksikler(uniler, d, date(2026, 12, 24)), ["atlayan"])
            self.assertEqual(build.bugunu_eksikler(uniler, d, date(2026, 12, 26)), [])
            liste = [{"id": u.id, "lastDay": "2026-12-25"} for u in uniler]
            ozet, out = Path(d) / "ozet.md", io.StringIO()
            with patch.dict("os.environ", {"GITHUB_STEP_SUMMARY": str(ozet)}), redirect_stdout(out):
                build.raporla(uniler, liste, [], 4, datetime(2026, 12, 24, 12, tzinfo=build.TURKIYE), 1.0, d)
            self.assertIn("::warning::Önceki ve sonraki günleri olup yalnızca bugünü eksik okullar: atlayan", out.getvalue())
            self.assertIn("atlayan", ozet.read_text(encoding="utf-8"))

    def test_resmi_tatilde_uyari_yok(self):
        cevre = {"2026-12-31": {"lunch": {"items": [{"name": "Çorba"}]}}, "2027-01-04": {"lunch": {"items": [{"name": "Çorba"}]}}}
        tatil = dict(cevre, **{"2027-01-01": {"lunch": {"items": [], "note": "Resmi tatil"}}})
        uniler = [SimpleNamespace(id=k) for k in ("yazmayan", "tatil_yazan")]
        with tempfile.TemporaryDirectory() as d:
            for u, gunler in zip(uniler, (cevre, tatil)):
                (Path(d) / u.id).mkdir()
                (Path(d) / u.id / "menu.json").write_text(json.dumps({"days": gunler}), encoding="utf-8")
            self.assertEqual(build.bugunu_eksikler(uniler, d, date(2027, 1, 1)), [])


if __name__ == "__main__":
    unittest.main()
