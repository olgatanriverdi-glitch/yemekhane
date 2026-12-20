"""Galatasaray Üniversitesi: Aralık 2026'dan itibaren menü sayfada HTML olarak (haftalık pano, '?tarih=YYYY-AA-GG' ile hafta gezinmesi; kalori yok) yayınlanıyor, PDF bağlantısı kalmadı.
`html_menu` bunu okur: her gün için öğle/akşam 'Standart menü' ('Ana Yemek' + 'Tatlı / Meyve' grupları; 'Diyet' ve sabit 'Salata' grupları alınmaz) ve 'Vegan menü' (öğle -> vegetarian).
Sayfada PDF bağlantısı hâlâ varsa (Ekim-Kasım biçimi) aşağıdaki PDF yolu kullanılır.

Eski (PDF) biçim: aylık menüler gsu.edu.tr/tr/kesfet/kampuste-yasam/yemek-menusu sayfasında dört PDF olarak yayınlanıyor
(öğlen, akşam, öğlen vegan, akşam vegan). Bunlar Excel'den üretilmiş metin tabanlı PDF'lerdir ama düzenleri düzensizdir:
sayfa üzerinde haftalar kronolojik sırada değildir, her satır tek metin parçasında 'ADI 215 ADI 180 ...' biçiminde gelir ve uzun satırlar x ekseninde
birkaç parçaya bölünebilir. Yalnızca ÖĞLEN PDF'i alınır: akşam PDF'inde bazı harfler metne hiç çıkmıyor (örn. 'MATARÇRBA'), vegan PDF'lerinin düzeni farklıdır.

Öğlen PDF'inde her hafta bloğu 'tarih başlığı' (5.10.2026 6.10.2026 ...) ile başlar; satırlar başlığın y konumundan sabit uzaklıklarda sıralanır:
çorba +29.8, ana yemek +44.7, yan yemek +59.6, tatlı +89.3 (meyve satırı salata adlarıyla karıştığı için alınmaz). Bir satırın girdi sayısı o haftanın
gün sayısına eşit değilse (boş hücre, bölünmüş satır) o hafta güvenle eşleştirilemeyeceği için atlanır; yanlış güne yanlış yemek yazılmaz.
"""
import html
import re
from urllib.parse import urljoin
from datetime import date

from .. import pdf
from ..model import baslik_yap_serbest
from .base import Universite, indir

SAYFA_URL = "https://gsu.edu.tr/tr/kesfet/kampuste-yasam/yemek-menusu"
TARIHLER = re.compile(r"^\d{1,2}\.\d{1,2}\.\d{4}(?:\s+\d{1,2}\.\d{1,2}\.\d{4})*$")
SATIRLAR = (("çorba", 29.8), ("ana yemek", 44.7), ("yan yemek", 59.6), ("tatlı", 89.3))
Y_TOLERANS = 2.2
YEMEK_PUNTO_USTU = 11.5
ATLA = re.compile(r"^(DİYET|ZY)\b")               # diyet ve zeytinyağlı yemek listeleri aynı y konumuna basılıyor, normal menüde değil
KISALTMALAR = (("ŞEH.", "ŞEHRİYELİ "), ("DOM.SOS.", "DOMATES SOSLU "), ("KIR.", "KIRMIZI "), ("ZY.", "ZEYTİNYAĞLI "))


def _kucuk(metin: str) -> str:
    return metin.replace("İ", "i").replace("I", "ı").lower()


def temiz(h: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", h)).replace("\xa0", " ")).strip()


def ogle_pdf_baglantisi(sayfa: str):
    """'Ekim Ayı Öğlen Yemek Menüsü' (vegan olmayan) PDF bağlantısı."""
    for m in re.finditer(r'<a [^>]*href="([^"]+\.pdf)"[^>]*>(.*?)</a>', sayfa, flags=re.S | re.I):
        ad = _kucuk(temiz(m.group(2)))
        if "öğlen" in ad and "vegan" not in ad:
            return m.group(1)
    return None


def girdiler(metin: str) -> list:
    """'MERCİMEK ÇORBA 215 KAZDAĞI ÇORBASI  180' -> [('MERCİMEK ÇORBA', 215), ('KAZDAĞI ÇORBASI', 180)]; diyet/zeytinyağlı girdileri atılır."""
    sonuc = []
    for ad, kcal in re.findall(r"([^\d]+?)\s*(\d{2,4})(?=\s|$)", metin):
        ad = re.sub(r"\s+", " ", ad).strip(" .")
        if ad and not ATLA.match(ad):
            sonuc.append((ad, int(kcal)))
    return sonuc


def yemek_adi(ad: str) -> str:
    for kisa, uzun in KISALTMALAR:
        ad = ad.replace(kisa, uzun)
    return re.sub(r"\s+", " ", baslik_yap_serbest(ad)).strip()


def _bant(kelimeler, y: float) -> str:
    """y konumundaki satırın metni; yemek satırları 10.9 punto, başlık/imza/sabit garnitür yazıları farklı boydadır ve karışmasın diye alınmaz."""
    parca = [k for k in kelimeler if abs(k[1] - y) <= Y_TOLERANS and k[2] < YEMEK_PUNTO_USTU]
    return " ".join(k[3].strip() for k in sorted(parca, key=lambda k: k[0]))


def sayfa_menu(kelimeler) -> dict:
    """PDF'in konumlu metninden {'2026-10-05': {'lunch': {'items': [...], 'kcal': n}}, ...}"""
    sonuc = {}
    for x, y, _, metin in kelimeler:
        if not TARIHLER.match(metin.strip()):
            continue
        gunler = [date(int(a[2]), int(a[1]), int(a[0])) for a in (t.split(".") for t in metin.split())]
        satirlar = [girdiler(_bant(kelimeler, y + uzaklik)) for _, uzaklik in SATIRLAR]
        if any(len(s) != len(gunler) for s in satirlar):
            continue                                            # güvenle eşleştirilemeyen hafta
        for sira, gun in enumerate(gunler):
            ogeler = [{"name": yemek_adi(s[sira][0]), "kcal": s[sira][1]} for s in satirlar]
            sonuc[gun.isoformat()] = {"lunch": {"items": ogeler, "kcal": sum(o["kcal"] for o in ogeler)}}
    return sonuc


def _kalemler(blok: str) -> list:
    """'Ana Yemek' ve 'Tatlı / Meyve' gruplarındaki kalemler (Diyet ve Salata grupları atılır)."""
    ogeler = []
    for grup in re.findall(r'<div class="ym-grup[^"]*">(.*?)</ul>', blok, re.S):
        ad = re.search(r'ym-grup-ad">(.*?)</p>', grup, re.S)
        if not ad or _kucuk(temiz(ad.group(1))) not in ("ana yemek", "tatlı / meyve"):
            continue
        for li in re.findall(r"<li>(.*?)</li>", grup, re.S):
            if temiz(li):
                ogeler.append({"name": yemek_adi(temiz(li))})
    return ogeler


def html_menu(sayfa: str) -> dict:
    """Haftalık HTML panosundan {'2026-12-14': {'lunch': {...}, 'dinner': {...}, 'vegetarian': {...}}, ...} (kalori yayınlanmıyor)."""
    sonuc = {}
    for gun in re.split(r'(?=<section class="ym-pano-gun)', sayfa)[1:]:
        tarih = re.search(r'<time[^>]*datetime="(\d{4}-\d{2}-\d{2})"', gun)
        if not tarih:
            continue
        kayit = {}
        for ogun in re.split(r'(?=<div class="ym-pano-ogun">)', gun)[1:]:
            baslik = re.search(r'ym-pano-ogun-baslik">(.*?)</h4>', ogun, re.S)
            ad = _kucuk(temiz(baslik.group(1))) if baslik else ""
            anahtar = "lunch" if ad.startswith("öğle") else "dinner" if ad.startswith("akşam") else None
            if not anahtar:
                continue
            standart, _, vegan = ogun.partition('ym-h-menu--vegan')
            ogeler = _kalemler(standart)
            if ogeler:
                kayit[anahtar] = {"items": ogeler}
            if anahtar == "lunch" and _kalemler(vegan):
                kayit["vegetarian"] = {"items": _kalemler(vegan)}
        if kayit:
            sonuc[tarih.group(1)] = kayit
    return sonuc


HAFTA_SAYISI = 5                      # bugünkü sayfadan sonra kaç hafta ileri bakılır (boş hafta gelince durulur)


class GalatasarayUniversitesi(Universite):
    id = "gsu"
    ad = "Galatasaray Üniversitesi"
    kisa = "GSÜ"
    sehir = "İstanbul"
    kaynak = SAYFA_URL

    def __init__(self, indirici=indir):
        self.indir = indirici

    def menuler(self) -> dict:
        sayfa = self.indir(SAYFA_URL).decode("utf-8", "ignore")
        baglanti = ogle_pdf_baglantisi(sayfa)
        if baglanti:
            # sayfanın parçaları birkaç içerik akışına bölünmüş olabilir (tarih başlığı bir akışta, satırlar öbüründe): hepsi birlikte işlenir
            kelimeler = [k for akis in pdf.sayfa_metinleri(self.indir(baglanti)) for k in akis]
            return sayfa_menu(kelimeler)
        sonuc = html_menu(sayfa)
        if not sonuc:
            raise RuntimeError("GSÜ yemek menüsü sayfasında ne PDF ne de haftalık menü bulunamadı")
        for yon, sayi in (("onceki", 1), ("sonraki", HAFTA_SAYISI)):
            mevcut = sayfa
            for _ in range(sayi):
                m = re.search(r'data-ym-%s="([^"]+)"' % yon, mevcut)
                if not m:
                    break
                try:
                    mevcut = self.indir(urljoin(SAYFA_URL, html.unescape(m.group(1)))).decode("utf-8", "ignore")
                except Exception as e:
                    print("UYARI: GSÜ hafta sayfası alınamadı:", e)
                    break
                hafta = html_menu(mevcut)
                if not hafta:
                    break
                sonuc.update(hafta)
        return sonuc
