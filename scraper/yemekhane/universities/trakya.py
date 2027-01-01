"""Trakya: Merkez Kampüsler aylık HTML kartları, tek öğün (öğle).
Kalori yemek başına değil, kartın sonundaki öğün toplamıdır. Hastanenin ve
ilçe kampüslerinin menüleri alınmaz; ana adres varsayılan merkez listesidir.
Site o günün kartına tarih yerine 'BUGÜN' yazar.
"""
import re
from datetime import date, datetime, timedelta, timezone

from ..model import baslik_yap_serbest, etiket_temizle, kisaltma_ac
from .base import Universite, indir

SAYFA_URL = "https://www.trakya.edu.tr/yemeklistesi"


BASLIK = re.compile(r"<h4\b[^>]*>\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*</h4>")
BUGUN = re.compile(r"<h4\b[^>]*>\s*BUG(?:Ü|&#xDC;|&#220;|&Uuml;)N\s*</h4>", re.I)


def bugun_karti(kartlar, i, bugun):
    """'BUGÜN' kartının tarihi: Türkiye'de bugün; komşu kartların tarihleriyle çelişiyorsa (eski sayfa) None."""
    def tarih(kart):
        h = BASLIK.search(kart)
        try:
            return date(int(h.group(3)), int(h.group(2)), int(h.group(1))) if h else None
        except ValueError:
            return None
    once = next((t for t in map(tarih, reversed(kartlar[:i])) if t), None)
    sonra = next((t for t in map(tarih, kartlar[i + 1:]) if t), None)
    if not (once or sonra) or (once and once >= bugun) or (sonra and sonra <= bugun):
        return None
    return bugun


def sayfa_menu(sayfa: str, bugun=None) -> dict:
    bugun = bugun or datetime.now(timezone(timedelta(hours=3))).date()
    sonuc = {}
    kartlar = re.split(r'<div\b[^>]*class="[^"]*\bmitem\b[^"]*"[^>]*>', sayfa)[1:]
    for i, kart in enumerate(kartlar):
        h = BASLIK.search(kart)
        if h:
            try:
                tarih = date(int(h.group(3)), int(h.group(2)), int(h.group(1)))
            except ValueError:
                continue
        else:
            h = BUGUN.search(kart)
            tarih = bugun_karti(kartlar, i, bugun) if h else None
            if not tarih:
                continue
        govde = re.split(r"<small\b|</div>", kart[h.end():], maxsplit=1)[0]
        adlar = [etiket_temizle(a).strip(" .-") for a in re.split(r"<br\s*/?>", govde)]
        ogeler = [{"name": baslik_yap_serbest(kisaltma_ac(a))} for a in adlar if a]
        if not ogeler:
            continue
        if all("tatil" in o["name"].lower() for o in ogeler):
            ogun = {"items": [], "note": "Resmi tatil"}
        else:
            ogun = {"items": ogeler}
            k = re.search(r"<small\b[^>]*>\s*(\d+)\s*Kal\s*</small>", kart, re.I)
            if k and int(k.group(1)) > 0:
                ogun["kcal"] = int(k.group(1))
        sonuc[tarih.isoformat()] = {"lunch": ogun}
    return sonuc


class TrakyaUniversitesi(Universite):
    id = "trakya"
    ad = "Trakya Üniversitesi"
    kisa = "TÜ"
    sehir = "Edirne"
    kaynak = SAYFA_URL

    def __init__(self, indirici=indir):
        self.indir = indirici

    def menuler(self) -> dict:
        try:
            sayfa = self.indir(SAYFA_URL).decode("utf-8")
        except Exception as e:
            raise RuntimeError("Trakya: merkez kampüs yemek listesi indirilemedi: %s" % e) from e
        sonuc = sayfa_menu(sayfa)
        if not sonuc:
            raise RuntimeError("Trakya: aylık merkez kampüs menüsü bulunamadı")
        return sonuc
