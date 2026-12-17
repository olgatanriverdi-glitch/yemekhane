"""Siirt: haftalık HTML sayfalarından ayın öğle menüsü.

Yeni sitede her günün tam tarihi var. Eski ay seçicili listede yıl
yazmadığı için seçili ay ve gün numarasına en yakın yıl atanır.
"""
import re
from calendar import Calendar
from datetime import date
from html.parser import HTMLParser

from ..model import TR_KUCUK, baslik_yap_serbest, bugun_tr, etiket_temizle, gun_icerigi, kisaltma_ac, yil_sec
from .base import Universite, indir, saat_duzenle

SAYFA_URL = "https://siirt.edu.tr/tr/yemek-listesi"
HAFTA = 'class="mp__hafta"'


def _haftalik_menu(sayfa: str) -> dict:
    sonuc = {}
    gunler = re.findall(r'<li\b[^>]*data-date="([^"]+)"[^>]*>(.*?)(?=<li\b[^>]*data-date=|</ol>)', sayfa, re.S)
    for tarih, blok in gunler:
        try:
            tarih = date.fromisoformat(tarih).isoformat()
        except ValueError:
            continue
        ogle = re.search(r'<section\b[^>]*data-meal="Lunch"[^>]*>(.*?)</section>', blok, re.S)
        if not ogle:
            continue
        ogeler = []
        for ad, detay in re.findall(r'<span class="mp__kalemyazi">\s*<b>(.*?)</b>(.*?)</span>', ogle[1], re.S):
            ad = etiket_temizle(ad)
            if not ad:
                continue
            oge = {"name": baslik_yap_serbest(kisaltma_ac(ad))}
            # Aynı açıklamada önce gramaj ya da hacim yazabilir.
            k = re.search(r"(\d+)\s*kcal\b", etiket_temizle(detay), re.I)
            if k and int(k[1]) > 0:
                oge["kcal"] = int(k[1])
            ogeler.append(oge)
        if not ogeler:
            continue
        if all(o["name"] == "Tatil" for o in ogeler):
            ogun = {"items": [], "note": "Tatil"}
        else:
            ogun = gun_icerigi(ogeler)
            toplam = re.search(r'data-total="(\d+)"', ogle[1])
            if toplam and int(toplam[1]) > 0:
                ogun["kcal"] = int(toplam[1])
        sonuc[tarih] = {"lunch": ogun}
    return sonuc


class _ListeOkuyucu(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ay = None
        self.secici = False
        self.derinlik = 0
        self.satirlar = []
        self.satir = None
        self.hucre = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "select" and a.get("id", "").endswith("_ddl_ay"):
            self.secici = True
        elif tag == "option" and self.secici and "selected" in a:
            deger = a.get("value", "")
            if deger.isdigit() and 1 <= int(deger) <= 12:
                self.ay = int(deger)
        if tag != "div":
            return
        if not self.derinlik:
            if a.get("id", "").endswith("_div_yemeklist_"):
                self.derinlik = 1
            return
        self.derinlik += 1
        if self.derinlik == 2 and "border-bottom" in a.get("style", ""):
            self.satir = []
        elif self.derinlik == 3 and self.satir is not None:
            self.hucre = []

    def handle_endtag(self, tag):
        if tag == "select":
            self.secici = False
        if tag != "div" or not self.derinlik:
            return
        if self.derinlik == 3 and self.hucre is not None:
            self.satir.append(re.sub(r"\s+", " ", "".join(self.hucre)).strip())
            self.hucre = None
        elif self.derinlik == 2 and self.satir is not None:
            self.satirlar.append(self.satir)
            self.satir = None
        self.derinlik -= 1

    def handle_data(self, data):
        if self.hucre is not None:
            self.hucre.append(data)


def sayfa_menu(sayfa: str, bugun=None) -> dict:
    if HAFTA in sayfa:
        return _haftalik_menu(sayfa)
    okuyucu = _ListeOkuyucu()
    okuyucu.feed(sayfa)
    if okuyucu.ay is None:
        return {}
    sonuc = {}
    for h in okuyucu.satirlar:
        if not h or not h[0].isdigit():
            continue
        tarih = yil_sec(int(h[0]), okuyucu.ay, bugun or bugun_tr())
        adlar = [a for a in h[1:] if a.strip(" .-–")]
        if tarih is None or not adlar:
            continue
        if all("tatil" in a.translate(TR_KUCUK).lower() for a in adlar):
            ogun = {"items": [], "note": "Tatil"}
        else:
            ogeler = []
            for metin in adlar:
                k = re.search(r"\s+(\d+)\s*Kalori\s*$", metin, re.I)
                ad = (metin[:k.start()] if k else metin).strip(" .-–")
                if not ad:
                    continue
                oge = {"name": baslik_yap_serbest(kisaltma_ac(ad))}
                if k and int(k.group(1)) > 0:
                    oge["kcal"] = int(k.group(1))
                ogeler.append(oge)
            if not ogeler:
                continue
            ogun = gun_icerigi(ogeler)
        anahtar = tarih.isoformat()
        if anahtar in sonuc and sonuc[anahtar] != {"lunch": ogun}:
            raise ValueError("Siirt: %s için çelişen menüler var" % anahtar)
        sonuc[anahtar] = {"lunch": ogun}
    return sonuc


class SiirtUniversitesi(Universite):
    id = "siirt"
    ad = "Siirt Üniversitesi"
    kisa = "SİÜ"
    sehir = "Siirt"
    kaynak = SAYFA_URL

    def __init__(self, indirici=indir, bugun=None):
        self.indir = indirici
        self.bugun = bugun
        self.sayfa = ""

    def menuler(self) -> dict:
        try:
            self.sayfa = self.indir(SAYFA_URL).decode("utf-8-sig")
        except Exception as e:
            raise RuntimeError("Siirt: yemek listesi indirilemedi: %s" % e) from e
        bugun = self.bugun or bugun_tr()
        sonuc = sayfa_menu(self.sayfa, bugun)
        # Yeni sitede ayın ilk günleri eksik olabiliyor. Önceki kayıtları koru.
        self.birikimli = HAFTA in self.sayfa
        if self.birikimli:
            for hafta in Calendar().monthdatescalendar(bugun.year, bugun.month):
                if bugun in hafta:
                    continue
                url = SAYFA_URL + "?hafta=" + hafta[0].isoformat()
                try:
                    sayfa = self.indir(url).decode("utf-8-sig")
                except (OSError, UnicodeError) as e:
                    print("UYARI: Siirt: %s haftası indirilemedi: %s" % (hafta[0], e))
                    continue
                sonuc.update(_haftalik_menu(sayfa))
            ay = bugun.isoformat()[:7]
            sonuc = {t: g for t, g in sonuc.items() if t.startswith(ay)}
        if not sonuc:
            raise RuntimeError("Siirt: seçili ayda tarihli yemek menüsü bulunamadı")
        return sonuc

    def fiyatlar(self) -> list:
        m = re.search(r'<b>(\d+(?:[,.]\d+)?)\s*₺</b>\s*<span>Öğrenci</span>', self.sayfa)
        return [{"label": "Öğrenci", "tl": float(m[1].replace(",", "."))}] if m else []

    def saatler(self) -> dict:
        m = re.search(r'data-servis="Lunch" data-kitle="Student">\s*<b>([^<]+)</b>', self.sayfa)
        saat = saat_duzenle(m[1]) if m else None
        return {"lunch": saat} if saat else {}
