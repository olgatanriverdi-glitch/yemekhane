"""17 Aralık 2026'da resmî sitelerden alınan HTML bölümleri ve PDF ile ağsız testler."""
import json
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from yemekhane.universities import alparslan, siirt

FIX = Path(__file__).parent / "fixtures"


class SiirtAralikTesti(unittest.TestCase):
    URL = "https://siirt.edu.tr/tr/yemek-listesi"
    BUGUN = date(2026, 12, 17)

    @classmethod
    def setUpClass(cls):
        # Ana sayfa bu haftayı, ?hafta= ile açılan sayfalar diğer dört haftayı verir.
        cls.kaynaklar = {cls.URL: (FIX / "siirt_aralik.html").read_bytes()}
        haftalar = json.loads((FIX / "siirt_aralik.json").read_text(encoding="utf-8"))
        for pazartesi, liste in haftalar.items():
            cls.kaynaklar[cls.URL + "?hafta=" + pazartesi] = liste.encode("utf-8")
        cls.okul = siirt.SiirtUniversitesi(cls.kaynaklar.__getitem__, bugun=cls.BUGUN)
        cls.menu = cls.okul.menuler()

    def test_ay_sinirinda_yalniz_yayimlanmis_aralik_gunleri(self):
        self.assertEqual(self.okul.kaynak, self.URL)
        self.assertTrue(self.okul.birikimli)
        self.assertEqual(len(self.menu), 20)
        self.assertEqual((min(self.menu), max(self.menu)), ("2026-12-04", "2026-12-31"))
        self.assertTrue(all(date.fromisoformat(t).weekday() < 5 for t in self.menu))
        self.assertTrue(all(len(g["lunch"]["items"]) == 4 for g in self.menu.values()))

    def test_gramaj_ve_hacim_kaloriye_karismaz(self):
        self.assertEqual(self.menu["2026-12-16"]["lunch"], {
            "items": [
                {"name": "Rosto Köfte", "kcal": 380},
                {"name": "Makarna", "kcal": 250},
                {"name": "Yayla Çorbası", "kcal": 180},
                {"name": "Salata", "kcal": 90},
            ],
            "kcal": 900,
        })

    def test_yeni_yil_tatili_dogru_tarihte(self):
        son_hafta = self.kaynaklar[self.URL + "?hafta=2026-12-28"].decode("utf-8")
        menu = siirt.sayfa_menu(son_hafta)
        self.assertEqual(menu["2027-01-01"], {"lunch": {"items": [], "note": "Tatil"}})
        self.assertNotIn("2027-01-01", self.menu)

    def test_ogrenci_ucreti_ve_servis_saati(self):
        self.assertEqual(self.okul.fiyatlar(), [{"label": "Öğrenci", "tl": 45.0}])
        self.assertEqual(self.okul.saatler(), {"lunch": "10:45–13:15"})

    def test_ek_hafta_indirilemezse_diger_haftalar_korunur(self):
        def indir(url):
            if url == self.URL + "?hafta=2026-12-07":
                raise OSError("bağlantı kesildi")
            return self.kaynaklar[url]

        with patch("builtins.print") as uyari:
            menu = siirt.SiirtUniversitesi(indir, bugun=self.BUGUN).menuler()
        self.assertIn("2026-12-07", uyari.call_args.args[0])
        self.assertEqual(len(menu), 15)
        self.assertNotIn("2026-12-07", menu)
        self.assertIn("2026-12-31", menu)


class MusAlparslanAralikTesti(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        kaynaklar = {
            "https://sks.alparslan.edu.tr/page/5183": (FIX / "alparslan_aralik.html").read_bytes(),
            "https://sks.alparslan.edu.tr/document/10266": (FIX / "alparslan_aralik.pdf").read_bytes(),
            "https://sks.alparslan.edu.tr/page/5395": (FIX / "alparslan_aralik.fiyat.html").read_bytes(),
        }
        cls.okul = alparslan.MusAlparslan(kaynaklar.__getitem__)
        cls.menu = cls.okul.menuler()

    def test_uzantisiz_belgeden_bes_gun(self):
        self.assertEqual(self.okul.kaynak, "https://sks.alparslan.edu.tr/page/5183")
        self.assertEqual(len(self.menu), 5)
        self.assertEqual((min(self.menu), max(self.menu)), ("2026-12-14", "2026-12-18"))
        self.assertEqual(self.menu["2026-12-15"]["lunch"]["items"][-1], {"name": "Turşu"})

    def test_vejetaryen_etiketi_ait_oldugu_yemekte_kalir(self):
        self.assertEqual(self.menu["2026-12-14"]["lunch"], {
            "items": [
                {"name": "Çoban Kavurma", "kcal": 340},
                {"name": "Tavuk Kapama", "kcal": 320},
                {"name": "Karnabahar Kızartma (Vejetaryen)", "kcal": 240},
                {"name": "Pirinç Pilavı", "kcal": 300},
                {"name": "Ezogelin Çorbası", "kcal": 130},
                {"name": "Cacık", "kcal": 50},
            ],
            "note": "Ana yemek seçmelidir.",
        })

    def test_belge_numarasi_sabit_degil(self):
        sayfa = (FIX / "alparslan_aralik.html").read_text(encoding="utf-8")
        self.assertEqual(alparslan.pdf_baglantisi(sayfa.replace("10266", "10267")),
                         "https://sks.alparslan.edu.tr/document/10267")
        self.assertIsNone(alparslan.pdf_baglantisi(sayfa.replace("YEMEK", "FİYAT")))

    def test_sks_ogrenci_ucreti(self):
        self.assertEqual(self.okul.fiyatlar(), [{"label": "Öğrenci", "tl": 39.0}])
