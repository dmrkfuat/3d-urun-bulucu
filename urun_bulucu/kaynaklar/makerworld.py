"""MakerWorld (https://makerworld.com) — sitenin kendi kullandığı JSON uçları.

Resmi/belgelenmiş bir API değildir; anahtar gerektirmez. robots.txt tüm siteye
izin veriyor ve kullanım şartlarında otomatik erişimi yasaklayan bir madde yok
(Kasım 2026 kontrolü). Yine de kibar olmak için istekler arasında bekleme yapılır,
istek sayısı sınırlı tutulur ve program kendini User-Agent'ta tanıtır.
Uçlar haber verilmeden değişebilir; o durumda MakerWorldHatasi fırlatılır ve
analiz yalnızca diğer kaynaklarla devam eder.
"""
from __future__ import annotations

import re
import time
from typing import Any

import httpx

from .. import analiz, config, lisans, maliyet

API = "https://makerworld.com/api/v1"
SITE = "https://makerworld.com/en/models"
KAYNAK_ID = "makerworld"
YAZICI_MODELI = "P1S"  # baskı süresi bu yazıcı için hazırlanmış profilden alınır
AMS_ETIKETI = "çok renkli (AMS)"


class MakerWorldHatasi(RuntimeError):
    pass


class MakerWorldKaynak:
    def __init__(self, client: httpx.Client | None = None, bekleme_sn: float = 1.5) -> None:
        self._client = client or httpx.Client(timeout=30)
        self._headers = {
            "User-Agent": "3d-urun-bulucu/0.1 (kisisel arastirma)",
            "Accept": "application/json",
        }
        self._bekleme = bekleme_sn
        self.istek_sayisi = 0

    # --- düşük seviye ---
    def _get(self, yol: str, params: dict[str, Any] | None = None) -> Any:
        for deneme in range(3):
            if self.istek_sayisi:
                time.sleep(self._bekleme)
            self.istek_sayisi += 1
            yanit = self._client.get(f"{API}{yol}", params=params, headers=self._headers)
            if yanit.status_code == 429:
                time.sleep(min(float(yanit.headers.get("Retry-After", 30)), 120))
                continue
            if yanit.status_code == 403:
                raise MakerWorldHatasi("MakerWorld isteği engelledi (403, bot koruması olabilir).")
            if yanit.status_code >= 500 and deneme < 2:
                time.sleep(5)
                continue
            yanit.raise_for_status()
            try:
                return yanit.json()
            except ValueError as e:
                raise MakerWorldHatasi(f"MakerWorld beklenmeyen yanıt verdi: {yol}") from e
        raise MakerWorldHatasi(f"MakerWorld çok fazla istek uyarısı verdi: {yol}")

    # --- uçlar ---
    def ara(self, terim: str, adet: int = 30, gun: int | None = 30) -> list[dict]:
        params: dict[str, Any] = {"keyword": terim, "limit": adet, "offset": 0, "orderBy": "downloadCount"}
        if gun:
            params["designCreateSince"] = gun  # yalnızca son N günde yüklenenler
        veri = self._get("/search-service/select/design2", params)
        if not isinstance(veri, dict) or "hits" not in veri:
            raise MakerWorldHatasi("MakerWorld arama yanıtının biçimi değişmiş.")
        return list(veri.get("hits") or [])

    def trend(self, adet: int = 30) -> list[dict]:
        """MakerWorld ana sayfasındaki "Trending" listesi (sitenin kendi sıralaması)."""
        veri = self._get("/search-service/select/design/nav", {"navKey": "Trending", "offset": 0, "limit": adet})
        if not isinstance(veri, dict) or "hits" not in veri:
            raise MakerWorldHatasi("MakerWorld trend yanıtının biçimi değişmiş.")
        return list(veri.get("hits") or [])

    def detay(self, design_id: int | str) -> dict:
        return self._get(f"/design-service/design/{design_id}")

    def tasarimci_modelleri(self, uid: int | str, adet: int = 5) -> list[dict]:
        """Bir tasarımcının yayınladığı modeller, en yenisi önce."""
        veri = self._get(f"/design-service/published/{uid}/design", {"limit": adet, "offset": 0})
        if not isinstance(veri, dict) or "hits" not in veri:
            raise MakerWorldHatasi("MakerWorld tasarımcı yanıtının biçimi değişmiş.")
        return [h for h in veri.get("hits") or [] if h.get("id") and not _atlanacak(h)]

    # --- toplama ---
    def topla(
        self,
        kategoriler: dict[str, list[str]],
        arama_adet: int = 30,
        detay_limiti: int = 40,
        gun: int | None = 30,
        trend_adet: int = 0,
        genel_adet: int = 0,
        genel_detay: int = 0,
        arama: dict[str, list[str]] | None = None,
    ) -> list[dict]:
        """`arama` verilirse kelime araması yalnızca onun terimleriyle yapılır (günün terimleri,
        config.gunun_kategorileri); trend ve genel modeller yine `kategoriler`in bütün terimleriyle
        kategoriye yerleştirilir. `genel_adet` > 0 ise anahtar kelimesiz aramayla (tüm MakerWorld kategorileri) son günlerin en çok
        indirilenleri de alınır: bizim kategorilerimizden birine uyanlar o kategoriye girer, uymayanlardan
        en çok indirilen `genel_detay` tanesi MakerWorld'ün kendi kategorisiyle ("Diğer · …") eklenir.
        Bizim kategorilerimiz dışındaki ürünler (bunlar ve kategorisiz trend modelleri) "genel" işaretlenir;
        listeye girmeleri için Türkiye pazar kontrolünden geçmeleri gerekir (tr_kontrol.py)."""
        # 1) Trend listesi: sitenin kendi sıralaması; kelime aramasının kaçırdıklarını yakalar.
        trend_sira: dict[str, int] = {}
        trend_secilen: list[tuple[str, dict]] = []
        if trend_adet:
            for sira, hit in enumerate(self.trend(max(30, trend_adet * 2)), start=1):
                if not hit.get("id") or _atlanacak(hit):
                    continue
                trend_sira[str(hit["id"])] = sira
                if len(trend_secilen) < trend_adet:
                    trend_secilen.append((kategori_bul(hit, kategoriler), hit))

        # 2) Kategori kelimeleriyle arama.
        secilen_idler = {str(h["id"]) for _, h in trend_secilen}
        adaylar: dict[str, tuple[str, dict]] = {}
        for kategori, terimler in (arama if arama is not None else kategoriler).items():
            for terim in terimler:
                for hit in self.ara(terim, arama_adet, gun):
                    if not hit.get("id") or _atlanacak(hit) or str(hit["id"]) in secilen_idler:
                        continue
                    adaylar.setdefault(str(hit["id"]), (kategori, hit))

        # 3) Kategorisiz arama: tüm kategoriler. Bizimkilere uyanlar aday havuzuna, diğerleri genel listeye.
        genel: list[tuple[str, dict]] = []
        if genel_adet:
            for hit in self.ara("", genel_adet, gun):
                hid = str(hit.get("id") or "")
                if not hid or _atlanacak(hit) or hid in secilen_idler or hid in adaylar:
                    continue
                kategori = kategori_bul(hit, kategoriler)
                if kategori == TREND_KATEGORI:
                    genel.append((GENEL_KATEGORI, hit))
                else:
                    adaylar[hid] = (kategori, hit)
            genel.sort(key=lambda x: _sayi(x[1].get("downloadCount")), reverse=True)

        sirali = sorted(adaylar.values(), key=lambda x: _sayi(x[1].get("downloadCount")), reverse=True)
        sirali = trend_secilen + _kategoriye_dengeli(sirali, detay_limiti) + genel[:genel_detay]

        urunler = []
        for kategori, hit in sirali:
            try:
                tasarim = self.detay(hit["id"])
            except httpx.HTTPStatusError:
                continue
            if not isinstance(tasarim, dict) or not tasarim.get("id") or _atlanacak(tasarim):
                continue
            kendi = kategori not in (TREND_KATEGORI, GENEL_KATEGORI)
            if kategori == GENEL_KATEGORI:
                kategori = genel_kategori(tasarim)
            u = urune_cevir(tasarim, kategori, trend_sira.get(str(tasarim["id"])))
            if not kendi:
                u["genel"] = True   # bizim kategorilerimiz dışında: Türkiye pazar kontrolü gerekir
            urunler.append(u)
        return urunler


TREND_KATEGORI = "Trend / sezonluk"
GENEL_KATEGORI = "Diğer"
# MakerWorld'ün ana kategorileri → panelde görünen Türkçe ad ("Diğer · Sanat"). Listede yoksa İngilizcesi.
MW_KATEGORILERI = {
    "Art": "Sanat", "Household": "Ev eşyası", "Home & Living": "Ev eşyası", "Toys & Games": "Oyuncak ve oyun",
    "Toys": "Oyuncak ve oyun", "Fashion": "Moda ve takı", "Tools": "Alet ve atölye",
    "Education": "Eğitim", "Hobby & DIY": "Hobi ve kendin yap", "Props & Cosplay": "Kostüm ve aksesuar",
    "Miniatures": "Minyatür", "Gadgets": "Gadget", "Sports & Outdoor": "Spor ve outdoor",
    "Sports & Outdoors": "Spor ve outdoor", "3D Printer": "Yazıcı parçası", "Tech": "Teknoloji",
    "Electronics": "Elektronik", "Pets": "Evcil hayvan", "Seasonal": "Sezonluk", "Holiday": "Sezonluk",
    "Automotive": "Otomotiv", "Garden": "Bahçe", "Kitchen": "Mutfak", "Office": "Ofis",
}


def genel_kategori(tasarim: dict) -> str:
    """Bizim kategorilerimize uymayan model için MakerWorld'ün ana kategorisi: "Diğer · Sanat"."""
    kategoriler = [k for k in tasarim.get("categories") or [] if isinstance(k, dict) and k.get("name")]
    if not kategoriler:
        return GENEL_KATEGORI
    ana = next((k for k in kategoriler if k.get("picUrl")), kategoriler[-1])  # ana kategorinin simgesi var
    ad = str(ana["name"]).strip()
    return f"{GENEL_KATEGORI} · {MW_KATEGORILERI.get(ad, ad)}"


def kategori_bul(hit: dict, kategoriler: dict[str, list[str]]) -> str:
    """Trend listesinden gelen modeli başlık ve etiketlerine göre bizim kategorilerimize yerleştirir."""
    metin = " ".join([hit.get("title") or "", *[str(t) for t in hit.get("tags") or []]]).lower()
    for kategori, terimler in kategoriler.items():
        if any(terim.lower() in metin for terim in terimler):
            return kategori
    return TREND_KATEGORI


def _kategoriye_dengeli(sirali: list[tuple[str, dict]], limit: int) -> list[tuple[str, dict]]:
    """Her kategoriden sırayla alarak limit kadar aday seçer."""
    gruplar: dict[str, list[tuple[str, dict]]] = {}
    for oge in sirali:
        gruplar.setdefault(oge[0], []).append(oge)
    secilen: list[tuple[str, dict]] = []
    while len(secilen) < limit and any(gruplar.values()):
        for grup in gruplar.values():
            if grup and len(secilen) < limit:
                secilen.append(grup.pop(0))
    return secilen


def _sayi(deger: Any) -> int:
    try:
        return int(deger or 0)
    except (TypeError, ValueError):
        return 0


def _atlanacak(d: dict) -> bool:
    """NSFW, ücretli veya basılamayan modeller elenir."""
    if d.get("nsfw"):
        return True
    if (d.get("paidSetting") or {}).get("isPaid"):
        return True
    basilabilir = d.get("isPrintable", d.get("is_printable", True))
    return basilabilir is False


def _yazici(profil: dict) -> str | None:
    uyum = ((profil.get("extention") or {}).get("modelInfo") or {}).get("compatibility") or {}
    return uyum.get("devProductName")


def profil_sec(tasarim: dict) -> dict | None:
    """Baskı süresi için profil: P1S için hazırlanmış varsayılan > herhangi bir P1S > varsayılan > ilk."""
    profiller = [p for p in tasarim.get("instances") or [] if isinstance(p, dict)]
    if not profiller:
        return None
    varsayilan_id = tasarim.get("defaultInstanceId")

    def oncelik(p: dict) -> tuple[int, int]:
        varsayilan = p.get("id") == varsayilan_id or bool(p.get("isDefault"))
        return (0 if _yazici(p) == YAZICI_MODELI else 1, 0 if varsayilan else 1)

    return min(profiller, key=oncelik)


# Profil adındaki tabla adedi: "PIES ESTABLES X 60", "MONOCROMO X01", "4x", "10 pcs", "set of 6".
# Yazıcı adları ("X1C", "X2D") ve ölçüler ("256 x 256", "0.2mm") adet sayılmaz.
ADET_DESENLERI = [
    re.compile(r"(?<![a-z0-9])(?<!\d\s)x\s?0*(\d{1,3})(?![\w.])", re.I),
    re.compile(r"(?<![\w.])(\d{1,3})\s?x(?!\w)(?!\s*\d)", re.I),
    re.compile(r"(?<![\w.])(\d{1,3})\s?(?:pcs|pieces|piezas|pzas|pz|adet|copies|st[üu]ck|stk|pezzi|unidades|uds|units)\b",
               re.I),
    re.compile(r"\bset\s+of\s+(\d{1,3})\b", re.I),
]


def tabla_adedi(baslik: str | None) -> int:
    """Profilin bir tablada kaç adet bastığı (adından); bilinmiyorsa 1."""
    for desen in ADET_DESENLERI:
        m = desen.search(baslik or "")
        if m and 1 <= int(m.group(1)) <= 500:
            return int(m.group(1))
    return 1


def _malzeme(profil: dict | None) -> str | None:
    turler: list[str] = []
    for f in (profil or {}).get("instanceFilaments") or []:
        tur = (f.get("type") or "").strip()
        if tur and tur not in turler:
            turler.append(tur)
    return ", ".join(turler[:3]) or None


def filament_listesi(profil: dict | None, adet: int = 1) -> list[dict]:
    """Profildeki filamentler, bir parça için: [{"type": "PLA", "color": "#5E43B7", "grams": 21.0}]"""
    sonuc = []
    for f in (profil or {}).get("instanceFilaments") or []:
        try:
            gram = round(float(f.get("usedG") or 0) / max(1, adet), 1)
        except (TypeError, ValueError):
            gram = 0.0
        sonuc.append({"type": (f.get("type") or "?").strip(), "color": (f.get("color") or "").upper() or None,
                      "grams": gram})
    return sonuc


def _gif_mi(url: str | None) -> bool:
    return bool(url) and url.lower().split("?")[0].endswith(".gif")


def kapak_sec(tasarim: dict) -> str | None:
    """Kapak görseli. Hareketli GIF kapaklar Google Lens ve Telegram fotoğrafında sorun çıkarır;
    o durumda tasarımcının yüklediği ilk gerçek baskı fotoğrafı, yoksa ilk profil kapağı kullanılır."""
    kapak = tasarim.get("coverUrl") or tasarim.get("cover")
    if not _gif_mi(kapak):
        return kapak
    ek = tasarim.get("designExtension") or {}
    adaylar = [p.get("url") for p in (ek.get("real_pictures") or []) + (ek.get("design_pictures") or [])
               if isinstance(p, dict)]
    adaylar += [p.get("cover") for p in tasarim.get("instances") or [] if isinstance(p, dict)]
    return next((a for a in adaylar if a and not _gif_mi(a)), kapak)


def urune_cevir(tasarim: dict, kategori: str, trend_sirasi: int | None = None) -> dict:
    etiketler = [str(t) for t in tasarim.get("tags") or [] if t][:30]
    metin = analiz.temiz_metin(tasarim.get("summary"))
    profil = profil_sec(tasarim)
    # Profil tablaya birden çok kopya yerleştirmişse ("X 60") süre, gram ve filament BİR parça içindir:
    # tablanın tamamı tek ürün sayılırsa maliyet ve fiyat adet kadar şişer.
    adet = tabla_adedi((profil or {}).get("title"))

    sure_sn = _sayi((profil or {}).get("prediction"))
    sure_dk = max(1, round(sure_sn / 60 / adet)) if sure_sn else analiz.baski_suresi_dk(metin)

    ozellikler = analiz.gorsel_ozellikler(tasarim.get("title"), " ".join(etiketler), metin)
    if profil is not None:
        # Çok renklilik metinden tahmin edilmek yerine profilin kendisinden okunur.
        cok_renk = _sayi(profil.get("materialColorCnt")) >= 2 or bool(profil.get("needAms"))
        ozellikler = [o for o in ozellikler if o != AMS_ETIKETI]
        if cok_renk:
            ozellikler.append(AMS_ETIKETI)

    lisans_metni = tasarim.get("license") or None
    tid = tasarim["id"]
    tabla_gram = _sayi((profil or {}).get("weight")) or None
    gram = max(1, round(tabla_gram / adet)) if tabla_gram else None
    tahmin = maliyet.hesapla(gram, sure_dk) or {}
    return {
        "source_id": KAYNAK_ID,
        "external_id": str(tid),
        "name": (tasarim.get("title") or "").strip(),
        "url": f"{SITE}/{tid}",
        "category": kategori,
        "creator": (tasarim.get("designCreator") or {}).get("name"),
        "downloads": _sayi(tasarim.get("downloadCount")),
        "likes": _sayi(tasarim.get("likeCount")),
        "makes": _sayi(tasarim.get("printCount")),
        "views": _sayi(tasarim.get("readCount")),
        "published_at": tasarim.get("createTime"),
        "license": lisans_metni,
        "license_flag": (lisans.TICARI_SERBEST if config.MAKERWORLD_HEPSI_SATILABILIR
                         else lisans.siniflandir(lisans_metni)),
        # Gerçek lisans sınıfı: ayar hepsini satılabilir saysa da kartta ve raporda görünür.
        "lisans_sinifi": lisans.siniflandir(lisans_metni),
        "print_time_min": sure_dk,
        "material": _malzeme(profil) or analiz.malzeme_bul(metin),
        "image_url": kapak_sec(tasarim),
        "tags": etiketler,
        "features": ozellikler,
        "weight_g": gram,
        "color_count": _sayi((profil or {}).get("materialColorCnt")) or None,
        "cost_tl": tahmin.get("maliyet_tl"),
        "price_tl": tahmin.get("fiyat_tl"),
        "hourly_profit_tl": tahmin.get("saatlik_kazanc_tl"),
        "trend_rank": trend_sirasi,
        "creator_uid": _sayi((tasarim.get("designCreator") or {}).get("uid")) or None,
        "creator_handle": (tasarim.get("designCreator") or {}).get("handle") or None,
        "filaments": filament_listesi(profil, adet),
        # veritabanına yazılmaz; raporda "60'lık tablada basılır" bilgisi için
        "tabla_adedi": adet,
        "tabla_suresi_dk": round(sure_sn / 60) if sure_sn else None,
        "tabla_gram": tabla_gram,
    }
