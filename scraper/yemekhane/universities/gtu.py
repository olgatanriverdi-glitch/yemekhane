"""GTÜ'nün aylık HTML tabloları otomatik okunur. Ayın son yedi gününde
gelecek aya da bakılır. Yayımlanan öğle menüleri elle girilenleri günceller.
Yan yemek seçenekleri ve SALATBAR yemekleri ayrı kalemlerdir.
"""
import re
from datetime import date, timedelta

from .. import elle
from ..model import AYLAR, TR_KUCUK, baslik_yap_serbest, bugun_tr, etiket_temizle
from .base import Universite, indir

KISA_AYLAR = {ad[:3]: no for ad, no in AYLAR.items()}
NOT = "Yan yemekler seçeneklidir; kalorileri toplanmaz."


def gun_ogeleri(hucreler):
    ogeler = []
    for hucre in hucreler:
        if not hucre or hucre == "SALATBAR" or hucre.startswith("Toplam"):
            continue
        for secenek in re.split(r"\s+veya\s+", hucre, flags=re.I):
            m = re.fullmatch(r"(.+?)\s*\(\s*(\d+)\s*Kcal\s*\)", secenek, re.I)
            if not m:
                # "Menü girilmemiştir" veya bozuk bir hücre varsa elle girilen günü koru.
                return []
            ogeler.append({"name": baslik_yap_serbest(m[1]), "kcal": int(m[2])})
    return ogeler


def sayfa_menu(sayfa: str) -> dict:
    """Haftalık tablolarda her sütun bir gündür. Yazdırma kopyasını atla."""
    sonuc = {}
    sayfa = sayfa.partition('id="meal-print"')[0]
    for tablo in re.findall(r"<table\b[^>]*>(.*?)</table>", sayfa, re.S):
        baslik, _, govde = tablo.partition("</thead>")
        tarihler = re.findall(r"\b(\d{1,2}) (\w+) (\d{4})\b", etiket_temizle(baslik))
        satirlar = []
        for satir in re.findall(r"<tr\b[^>]*>(.*?)</tr>", govde, re.S):
            hucreler = re.findall(r"<td\b[^>]*>(.*?)</td>", satir, re.S)
            satirlar.append([etiket_temizle(h) for h in hucreler])
        if not tarihler or any(len(s) != len(tarihler) for s in satirlar):
            continue  # Eksik sütun yemekleri yanlış güne kaydırmasın.
        for (gun, ay, yil), *sutun in zip(tarihler, *satirlar):
            try:
                ay_no = KISA_AYLAR[ay[:3].translate(TR_KUCUK).lower()]
                tarih = date(int(yil), ay_no, int(gun)).isoformat()
            except (KeyError, ValueError):
                continue
            ogeler = gun_ogeleri(sutun)
            if ogeler:
                sonuc[tarih] = {"lunch": {"items": ogeler, "note": NOT}}
    return sonuc


class GebzeTeknik(Universite):
    id = "gtu"
    ad = "Gebze Teknik Üniversitesi"
    kisa = "GTÜ"
    sehir = "Kocaeli"
    kaynak = "https://www.gtu.edu.tr/kategori/1296/0/display.aspx"
    birikimli = True

    def __init__(self, indirici=indir, bugun=None):
        self.indir = indirici
        self.bugun = bugun

    def menuler(self) -> dict:
        sonuc = elle.yukle(self.id)
        bugun = self.bugun or bugun_tr()
        aylar = [bugun]
        gelecek_hafta = bugun + timedelta(days=7)
        if gelecek_hafta.month != bugun.month:
            aylar.append(gelecek_hafta.replace(day=1))
        for tarih in aylar:
            try:
                url = f"{self.kaynak}?view=month&date={tarih.isoformat()}"
                sayfa = self.indir(url).decode("utf-8-sig")
                for t, gun in sayfa_menu(sayfa).items():
                    if t.startswith(tarih.strftime("%Y-%m-")):
                        sonuc.setdefault(t, {}).update(gun)
            except Exception as e:
                print(f"UYARI: GTÜ {tarih:%Y-%m} menüsü alınamadı: {e}")
        return sonuc
