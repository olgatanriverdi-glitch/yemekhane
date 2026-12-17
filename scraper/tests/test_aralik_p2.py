"""Aralık 2026 biçimleri: ESOGÜ (satır sınıfı/tarih span'ı/parantezsiz kalori), ÇOMÜ (PDF'te \\b \\f kaçışlı kodlar) ve GSÜ (PDF yerine haftalık HTML). Ağsız."""
import os
import unittest
from datetime import date

from yemekhane import pdf
from yemekhane.universities import comu, esogu, gsu

FIX = os.path.join(os.path.dirname(__file__), "fixtures")


def oku(ad, mod="r"):
    with open(os.path.join(FIX, ad), mod, **({"encoding": "utf-8"} if mod == "r" else {})) as f:
        return f.read()


class EsogAralikTesti(unittest.TestCase):
    def test_aralik_haftalari_ve_tatil(self):
        m = esogu.sayfa_menu(oku("esogu_aralik.html"))
        self.assertEqual(min(m), "2026-12-14")
        self.assertEqual(max(m), "2027-01-01")
        self.assertEqual(len(m), 15)
        self.assertEqual(m["2026-12-14"]["items"][0], {"name": "Tavuk Çorba", "kcal": 166})
        self.assertEqual(len(m["2026-12-14"]["items"]), 4)
        self.assertEqual(m["2026-12-14"]["kcal"], 796)
        self.assertEqual(m["2027-01-01"], {"items": [], "note": "Tatil: Yılbaşı Tatili"})

    def test_vejetaryen_aralik(self):
        m = esogu.sayfa_menu(oku("esogu_aralik_vejetaryen.html"))
        self.assertIn("2026-12-17", m)
        self.assertTrue(m["2026-12-17"]["items"])

    def test_eski_kasim_bicimi_bozulmadi(self):
        self.assertTrue(esogu.sayfa_menu(oku("esogu_menu1.html")))


class PdfKacisTesti(unittest.TestCase):
    def test_b_ve_f_kacislari_kod_olur(self):
        self.assertEqual(pdf._dizgi_baytlari(b"(\\000\\b\\000\\f)"), b"\x00\x08\x00\x0c")


class ComuAralikTesti(unittest.TestCase):
    def test_aralik_pdf(self):
        m, _ = comu.pdf_menu(oku("comu_aralik.pdf", "rb"))
        self.assertEqual(len(m), 23)
        self.assertEqual(min(m), "2026-12-01")
        self.assertEqual(max(m), "2026-12-31")
        g = m["2026-12-17"]
        self.assertEqual([o["name"] for o in g["items"]], ["Buğday Çorba", "Havuç Turp Salatası", "Tel Şehriyeli Pirinç Pilavı", "Ayran"])
        self.assertEqual(g["kcal"], 651)

    def test_aralik_vegan_pdf(self):
        m, _ = comu.pdf_menu(oku("comu_vegan_aralik.pdf", "rb"))
        self.assertEqual(len(m), 23)
        self.assertEqual(m["2026-12-17"]["items"][1], {"name": "Kuru Fasulye", "kcal": 272})

    def test_aralik_sayfa_baglantilari(self):
        b = comu.pdf_baglantilari(oku("comu_sayfa_aralik.html"))
        self.assertIn(("32096_aralik-2026-yemek-menusu.pdf", "ARALIK 2026 YEMEK MENÜSÜ.pdf"), b)
        self.assertIn(("02131_aralik-2026-vegan-yemek-menus.pdf", "ARALIK 2026 VEGAN YEMEK MENÜSÜ.pdf"), b)

    def test_menuler_aralikta_iki_pdf(self):
        def sahte(url):
            if url == comu.SAYFA_URL:
                return oku("comu_sayfa_aralik.html").encode("utf-8")
            return oku("comu_vegan_aralik.pdf" if "vegan" in url else "comu_aralik.pdf", "rb")
        m = comu.CanakkaleOnsekizMart(sahte, bugun=date(2026, 12, 17)).menuler()
        self.assertIn("lunch", m["2026-12-17"])
        self.assertIn("vegetarian", m["2026-12-17"])


class GsuAralikTesti(unittest.TestCase):
    def test_haftalik_html(self):
        m = gsu.html_menu(oku("gsu_aralik.html"))
        self.assertEqual(sorted(m), ["2026-12-14", "2026-12-15", "2026-12-16", "2026-12-17", "2026-12-18"])
        g = m["2026-12-17"]
        self.assertEqual([o["name"] for o in g["lunch"]["items"]], ["Yayla Çorba", "Rosto Köfte", "Fırın Makarna", "Tavuk Göğsü", "Mandalina"])
        self.assertEqual([o["name"] for o in g["dinner"]["items"]][:2], ["Tarhana Çorba", "Etli Nohut"])
        self.assertEqual(g["vegetarian"]["items"][0], {"name": "Brokoli Çorba"})
        self.assertNotIn("Diyet Sebze Graten", str(g))             # diyet grubu alınmaz

    def test_menuler_haftalari_gezer(self):
        istekler = []

        def sahte(url):
            istekler.append(url)
            if "tarih=2026-12-24" in url:
                return oku("gsu_aralik_hafta2.html").encode("utf-8")
            if url == gsu.SAYFA_URL:
                return oku("gsu_aralik.html").encode("utf-8")
            return b"<html></html>"                                   # diğer haftalar boş
        m = gsu.GalatasarayUniversitesi(sahte).menuler()
        self.assertIn("2026-12-17", m)
        self.assertIn("2026-12-24", m)
        self.assertEqual(min(m), "2026-12-14")

    def test_eski_pdf_sayfasi_hala_taninir(self):
        self.assertTrue(gsu.ogle_pdf_baglantisi(oku("gsu_sayfa.html")))
        self.assertIsNone(gsu.ogle_pdf_baglantisi(oku("gsu_aralik.html")))


if __name__ == "__main__":
    unittest.main()
