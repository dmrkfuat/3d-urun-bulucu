import json
import re
from datetime import date
from pathlib import Path

import httpx

from urun_bulucu import config, maliyet, ozet, puanlama, video
from urun_bulucu.db import SqliteDepo
from urun_bulucu.kaynaklar.makerworld import TREND_KATEGORI, MakerWorldKaynak, kategori_bul, urune_cevir

from .ornek_veri import mw_tasarim, urun

BUGUN = date(2026, 11, 9)


# ---------------------------------------------------------------- maliyet
def test_maliyet_hesabi(monkeypatch):
    monkeypatch.setattr(config, "FILAMENT_TL_KG", 800)
    monkeypatch.setattr(config, "SAAT_MALIYETI_TL", 3)
    monkeypatch.setattr(config, "FIRE_ORANI", 0.10)
    monkeypatch.setattr(config, "FIYAT_KADEMELERI", ((0, 3.0), (50, 2.5)))
    monkeypatch.setattr(config, "SAAT_UCRETI_TL", 20)
    monkeypatch.setattr(config, "EN_DUSUK_FIYAT_TL", 50)
    for ad in ("AMORTISMAN_TL_SAAT", "ISCILIK_TL", "AMBALAJ_TL"):
        monkeypatch.setattr(config, ad, 0)
    # 100 g, 2 saat: filament 100*1.1*0.8 = 88 TL (50 TL üstü: × 2,5 = 220) + 2 × 20 = 260; maliyet 88 + 6 = 94
    s = maliyet.hesapla(100, 120)
    assert s == {"maliyet_tl": 94.0, "fiyat_tl": 260, "saatlik_kazanc_tl": 83.0}
    # 30 g, 1 saat: filament 26,4 TL (50 TL altı: × 3 = 79,2) + 20 = 99,2 → 100
    assert maliyet.hesapla(30, 60)["fiyat_tl"] == 100
    # Küçük parça: fiyat en düşük sınıra çekilir
    assert maliyet.hesapla(5, 20)["fiyat_tl"] == 50
    assert maliyet.hesapla(None, 60) is None
    assert maliyet.hesapla(20, None) is None


def test_saat_ucreti_iscilik_ve_ambalaj(monkeypatch):
    monkeypatch.setattr(config, "FILAMENT_TL_KG", 800)
    monkeypatch.setattr(config, "SAAT_MALIYETI_TL", 3)
    monkeypatch.setattr(config, "AMORTISMAN_TL_SAAT", 5)
    monkeypatch.setattr(config, "FIRE_ORANI", 0.10)
    monkeypatch.setattr(config, "ISCILIK_TL", 20)
    monkeypatch.setattr(config, "AMBALAJ_TL", 12)
    monkeypatch.setattr(config, "SAAT_UCRETI_TL", 31)
    monkeypatch.setattr(config, "FIYAT_KADEMELERI", ((0, 1.65),))
    monkeypatch.setattr(config, "EN_DUSUK_FIYAT_TL", 50)
    # 90 g, 6 saat: filament 79,2 × 1,65 = 130,68 + 6 × 31 + işçilik 20 + ambalaj 12 = 348,68 → 350;
    # maliyet 79,2 + 6 × (3 + 5) + 32 = 159,2
    assert maliyet.hesapla(90, 360) == {"maliyet_tl": 159.2, "fiyat_tl": 350, "saatlik_kazanc_tl": 31.8}
    # İşçilik ve ambalaj çarpanla büyümez: 10 TL fazla işçilik fiyatı tam 10 TL artırır
    monkeypatch.setattr(config, "ISCILIK_TL", 30)
    assert maliyet.hesapla(90, 360)["fiyat_tl"] == 360
    monkeypatch.setattr(config, "ISCILIK_TL", 20)
    # Küçük parça (6 g, 30 dk): 5,28 × 1,65 + 15,5 + 32 = 56,21 → 60
    assert maliyet.hesapla(6, 30)["fiyat_tl"] == 60
    # Uzun, az filamentli baskı süreden fiyatlanır (sipariş tablosu gibi saatte 31 TL): 10 g, 24 saat:
    # 8,8 × 1,65 + 744 + 32 = 790,52 → 795 (tablo: 24 × 31,125 = 747)
    assert maliyet.hesapla(10, 24 * 60)["fiyat_tl"] == 795
    # Amortisman yalnızca maliyeti (kârı) değiştirir, fiyatı değil
    monkeypatch.setattr(config, "AMORTISMAN_TL_SAAT", 10)
    assert maliyet.hesapla(90, 360) == {"maliyet_tl": 189.2, "fiyat_tl": 350, "saatlik_kazanc_tl": 26.8}


def test_varsayilan_ayarlar():
    # Varsayılanları kullanıcı belirledi (2026-12-21): 90 g / 6 saat → 79,2 × 2 + 6 × 50 + 100 + 50 = 608,4 → 610.
    # Ayarlar değişirse bu test bilerek güncellenmeli.
    assert maliyet.hesapla(90, 360)["fiyat_tl"] == 610


def test_panel_fiyat_varsayilanlari_config_ile_ayni():
    # Panelin "Fiyat" sekmesi aynı formülü tarayıcıda hesaplar; varsayılanlar config.py'den kopyadır.
    js = (Path(__file__).resolve().parents[1] / "panel" / "uygulama.js").read_text(encoding="utf-8")
    eslesme = re.search(r"const FIYAT_VARSAYILAN = (\{.*?\});", js)
    assert eslesme, "panel/uygulama.js içinde FIYAT_VARSAYILAN bulunamadı"
    v = json.loads(eslesme.group(1))
    assert v["filamentKg"] == config.FILAMENT_TL_KG
    assert v["fire"] / 100 == config.FIRE_ORANI
    assert v["saatMaliyet"] == config.SAAT_MALIYETI_TL
    assert v["amortisman"] == config.AMORTISMAN_TL_SAAT
    assert v["iscilik"] == config.ISCILIK_TL
    assert v["ambalaj"] == config.AMBALAJ_TL
    assert v["saatUcreti"] == config.SAAT_UCRETI_TL
    assert ((0, v["carpan"]),) == tuple(sorted(config.FIYAT_KADEMELERI))
    assert v["enDusuk"] == config.EN_DUSUK_FIYAT_TL


def test_kademeli_carpan_esikte_fiyat_dusmez(monkeypatch):
    monkeypatch.setattr(config, "FIYAT_KADEMELERI", ((0, 3.0), (50, 2.5)))
    assert maliyet.carpanli_fiyat(40) == 120          # × 3
    assert maliyet.carpanli_fiyat(50) == 150
    assert maliyet.carpanli_fiyat(55) == 150          # 2,5 × 55 = 137,5 değil: eşikteki fiyat taban
    assert maliyet.carpanli_fiyat(60) == 150
    assert maliyet.carpanli_fiyat(100) == 250         # × 2,5
    fiyatlar = [maliyet.carpanli_fiyat(m / 2) for m in range(0, 801)]
    assert fiyatlar == sorted(fiyatlar)               # maliyet artınca fiyat hiç azalmaz
    # Üç kademe ve sırasız yazılmış ayar
    monkeypatch.setattr(config, "FIYAT_KADEMELERI", ((100, 2.0), (0, 3.0), (50, 2.5)))
    assert maliyet.carpanli_fiyat(110) == 250         # 2 × 110 = 220 değil: 2,5 × 100 taban
    assert maliyet.carpanli_fiyat(200) == 400


def test_urunde_gram_renk_ve_maliyet():
    t = mw_tasarim(1, "Vase", 1, 1, profiller=[{"id": 1, "sure_sn": 7200, "renk": 3}])
    t["instances"][0]["weight"] = 100
    u = urune_cevir(t, "Ev")
    assert (u["weight_g"], u["color_count"], u["print_time_min"]) == (100, 3, 120)
    assert u["cost_tl"] is not None and u["price_tl"] >= u["cost_tl"]
    assert "maliyet" in maliyet.yazi(u)
    # Profil yoksa maliyet hesaplanmaz
    bos = urune_cevir(mw_tasarim(2, "X", 1, 1, profiller=[]), "Ev")
    assert bos["cost_tl"] is None and "hesaplanamadı" in maliyet.yazi(bos)


# ---------------------------------------------------------------- trend
def test_trend_kategori_bulma():
    kategoriler = {"Fidget ve oyuncak": ["fidget"], "Ev": ["planter", "vase"]}
    assert kategori_bul({"title": "Spiral Vase", "tags": []}, kategoriler) == "Ev"
    assert kategori_bul({"title": "X", "tags": ["Fidget Toy"]}, kategoriler) == "Fidget ve oyuncak"
    assert kategori_bul({"title": "Christmas Train", "tags": []}, kategoriler) == TREND_KATEGORI


def test_topla_trend_ve_arama_birlikte():
    trend = {21: mw_tasarim(21, "Christmas Train", 10, 500), 22: {**mw_tasarim(22, "Gizli", 1, 1), "nsfw": True},
             23: mw_tasarim(23, "Flexi Fidget Snake", 10, 400)}
    arama = {23: trend[23], 24: mw_tasarim(24, "Fidget Cube", 5, 300)}
    detaylar = {**trend, **arama}
    istekler = []

    def handler(request: httpx.Request) -> httpx.Response:
        istekler.append(request.url.path)
        yol = request.url.path
        if yol.endswith("/select/design/nav"):
            assert request.url.params["navKey"] == "Trending"
            return httpx.Response(200, json={"hits": [{k: v for k, v in trend[i].items() if k != "instances"}
                                                      for i in (21, 22, 23)]})
        if yol.endswith("/select/design2"):
            return httpx.Response(200, json={"hits": [{"id": i, "downloadCount": arama[i]["downloadCount"]}
                                                      for i in arama]})
        return httpx.Response(200, json=detaylar[int(yol.rsplit("/", 1)[1])])

    kaynak = MakerWorldKaynak(httpx.Client(transport=httpx.MockTransport(handler)), bekleme_sn=0)
    urunler = kaynak.topla({"Fidget ve oyuncak": ["fidget"]}, detay_limiti=10, gun=30, trend_adet=5)

    sonuc = {u["external_id"]: u for u in urunler}
    assert set(sonuc) == {"21", "23", "24"}           # NSFW elendi, 23 iki kez çekilmedi
    assert sonuc["21"]["trend_rank"] == 1 and sonuc["21"]["category"] == TREND_KATEGORI
    assert sonuc["23"]["trend_rank"] == 3 and sonuc["23"]["category"] == "Fidget ve oyuncak"
    assert sonuc["24"]["trend_rank"] is None
    assert sum("/design-service/design/" in y for y in istekler) == 3


def test_trend_bonusu_ve_nedeni():
    a = urun(1, "A", 100, 1000)
    b = urun(2, "B", 100, 1000, trend_rank=4)
    puanli = {u["id"]: u for u in puanlama.puanla([a, b], {}, BUGUN)}
    assert puanli[2]["score"] - puanli[1]["score"] == config.TREND_BONUS
    assert "trend listesinde #4" in ozet.neden(puanli[2])


# ---------------------------------------------------------------- video
def test_video_fikri_modele_ozel():
    u = urun(1, "Flexi Gecko", 10, 100, features=["hareketli parça", "çok renkli (AMS)"],
             tags=["print in place", "Gecko Toy"], print_time_min=45, color_count=3, weight_g=30,
             creator="Ayse", category="Eklemli figür")
    f = video.fikir(u)
    assert f["kanca"] == "Tek parça basıldı, hiç montaj yok 🤯"
    assert f["alternatif_kanca"] == "Sadece 45 dakikada bastım ⏱️"
    assert f["sure"] == "7-12 sn (loop)"
    assert "Renk geçişlerini" in f["plan"][1]
    assert "loop" in f["plan"][2]
    assert "30 g filament" in f["aciklama"] and "Tasarım: Ayse" in f["aciklama"]
    assert f["etiketler"][:4] == video.TEMEL_ETIKETLER
    assert "#printinplace" in f["etiketler"] and "#geckotoy" in f["etiketler"]
    assert len(f["etiketler"]) <= 8

    metin = video.metin(f)
    assert metin.startswith("Kanca:") and "\n1) " in metin and "Etiketler: #3dbaskı" in metin


def test_video_fikri_uzun_baski_ve_varsayilan():
    u = urun(1, "Big Lamp", 1, 1, print_time_min=9 * 60, category="Bilinmeyen")
    f = video.fikir(u)
    assert f["kanca"] == "3D yazıcıda böyle basılıyor 👀"
    assert "4-5 sn" in f["plan"][1]
    assert f["plan"][2] == video.VARSAYILAN_KAPANIS


def test_raporda_video_ve_maliyet():
    u = urun(1, "Ring", 10, 100, print_time_min=60, weight_g=20, cost_tl=20.6, price_tl=65,
             hourly_profit_tl=44.4, features=["satisfying"])
    secimler = ozet.sec(puanlama.puanla([u], {}, BUGUN))
    md = ozet.markdown(BUGUN, secimler, 1, "SQLite")
    assert "~21 → 65 TL" in md
    assert "- **Maliyet:** ~21 TL maliyet (20 g filament)" in md
    assert "  - Kanca: " in md and "  - Etiketler: " in md


# ---------------------------------------------------------------- db
def test_sqlite_yeni_sutunlar_ve_eski_dosya(tmp_path):
    import sqlite3
    yol = tmp_path / "eski.db"
    # Yeni sütunları olmayan eski bir veritabanı
    con = sqlite3.connect(yol)
    con.executescript("create table products (id integer primary key autoincrement, source_id text, "
                      "external_id text, name text, url text, first_seen text, last_seen text, "
                      "unique (source_id, external_id));")
    con.close()
    depo = SqliteDepo(yol)
    sutunlar = {r["name"] for r in depo.con.execute("pragma table_info(products)")}
    assert {"weight_g", "cost_tl", "price_tl", "trend_rank"} <= sutunlar


# ---------------------------------------------------------------- piyasaya göre fiyat ve satış puanı
def _pazar_kaydi(fiyatlar, satis=None, birebir=True):
    return {"found_count": satis if satis is not None else len(fiyatlar),
            "results": [{"site": "Trendyol", "price": f, "kaynak": "metin", "birebir": birebir} for f in fiyatlar]}


def test_benzer_urun_fiyatlari_fiyata_katilmaz():
    """9 Aralık 2026 (kullanıcı kararı): aynı ürün Türkiye'de satılmıyorsa fiyat maliyetten (gram ve süre)
    kalır; aynı tipteki farklı ürünlerin fiyatı katılmaz. 38 dakikada basılan 21 gramlık fidget, çok parçalı
    setlerin fiyatına göre 65 yerine 290 TL çıkıyordu."""
    def u(fiyat, maliyet_tl=20.0):
        return urun(1, "Roly Poly", 10, 100, print_time_min=60, weight_g=20, cost_tl=maliyet_tl, price_tl=fiyat,
                    hourly_profit_tl=1.0)

    benzer = _pazar_kaydi([145, 149, 227, 289, 336, 339, 369, 369, 569, 599, 5200], birebir=False)
    # maliyete göre fiyat benzerlerin çok altında da olsa değişmez
    a = u(65)
    assert maliyet.piyasaya_uygula([a], {1: benzer}) == [] and a["price_tl"] == 65 and "piyasa" not in a
    assert puanlama.fiyat_ayrintisi(a) == {"fiyat_kaynagi": "maliyet", "maliyet_fiyati": None, "piyasa_bilgisi": None}
    assert "önerilen fiyat ~65 TL · saat" in maliyet.yazi(a)
    # benzerlerin ortancasının üstündeki pahalı ürün de indirilmez
    c = u(600, 150.0)
    assert maliyet.piyasaya_uygula([c], {1: benzer}) == [] and c["price_tl"] == 600
    # aynı ürünün yeterli fiyatı varsa o kullanılır (benzerler karışmaz)
    f = u(65)
    karisik = {"found_count": 3, "results": _pazar_kaydi([300, 380, 400])["results"] + benzer["results"]}
    maliyet.piyasaya_uygula([f], {1: karisik})
    assert f["price_tl"] == 345 and f["piyasa"] == {"medyan": 380, "fiyatli": 3, "satis_sonucu": 3}
    # eski kayıtlarda kalmış benzer ürün bilgisi, aynı ürünün fiyatıymış gibi yazılmaz
    eski = u(220)
    eski["score_detail"] = {"maliyet_fiyati": 65, "piyasa_bilgisi": {"medyan": 338, "ceyrek": 242, "fiyatli": 10,
                                                                    "satis_sonucu": 11, "benzer": True}}
    assert "ortancası" not in maliyet.yazi(eski) and "önerilen fiyat ~220 TL · saat" in maliyet.yazi(eski)


def test_kaydi_zayiflayan_urun_maliyet_fiyatina_doner():
    """30 Kasım 2026: fiyat eski kayda göre 120 → 300 oldu, aynı çalışmada ürün yeniden arandı ve yeni
    kayıtta tek fiyatlı ilan kaldı; fiyat 300'de asılı kaldı."""
    u = urun(1, "Puppy", 10, 100, print_time_min=60, weight_g=20, cost_tl=40.0, price_tl=120, hourly_profit_tl=80.0)
    maliyet.piyasaya_uygula([u], {1: _pazar_kaydi([330, 340, 350, 400, 500, 600])})
    assert u["price_tl"] == 340 and u["piyasa"]["medyan"] == 375       # ortanca 375 × 0,9 → 340
    assert maliyet.piyasaya_uygula([u], {1: _pazar_kaydi([234])}) == [u]
    assert u["price_tl"] == 120 and u["hourly_profit_tl"] == 80.0 and "piyasa" not in u
    assert puanlama.fiyat_ayrintisi(u) == {"fiyat_kaynagi": "maliyet", "maliyet_fiyati": 120, "piyasa_bilgisi": None}
    assert maliyet.piyasaya_uygula([u], {1: _pazar_kaydi([234])}) == []   # zaten maliyet fiyatında
    # kaydı hiç okunamayan ürün olduğu gibi kalır
    v = urun(2, "X", 10, 100, print_time_min=60, weight_g=20, cost_tl=40.0, price_tl=120, hourly_profit_tl=80.0)
    maliyet.piyasaya_uygula([v], {2: _pazar_kaydi([330, 340, 350, 400, 500, 600])})
    assert maliyet.piyasaya_uygula([v], {}) == [] and v["price_tl"] == 340


def test_piyasaya_gore_fiyat():
    u = urun(1, "Ring", 10, 100, print_time_min=60, weight_g=20, cost_tl=20.6, price_tl=65, hourly_profit_tl=44.4)
    guncel = maliyet.piyasaya_uygula([u], {1: _pazar_kaydi([300, 380, 400, 450])})
    assert guncel == [u]
    assert u["price_tl"] == 355 and u["maliyet_fiyati"] == 65          # ortanca 390 × 0,9 = 351 → 5'e yukarı 355
    assert u["piyasa"] == {"medyan": 390, "fiyatli": 4, "satis_sonucu": 4}
    assert u["hourly_profit_tl"] == round(355 - 20.6, 1)
    assert "ortancası 390 TL'ye göre; maliyete göre 65 TL olurdu" in maliyet.yazi(u)
    # İki kez uygulanınca maliyet fiyatı korunur
    maliyet.piyasaya_uygula([u], {1: _pazar_kaydi([300, 380, 400, 450])})
    assert u["maliyet_fiyati"] == 65


def test_piyasa_fiyati_maliyetin_altina_inmez_ve_az_veride_uygulanmaz():
    u = urun(1, "Vazo", 10, 100, print_time_min=600, weight_g=400, cost_tl=380.0, price_tl=1140, hourly_profit_tl=76)
    maliyet.piyasaya_uygula([u], {1: _pazar_kaydi([200, 250, 300])})
    assert u["price_tl"] == 570                                          # 380 × 1,5
    v = urun(2, "X", 10, 100, print_time_min=60, weight_g=20, cost_tl=20.6, price_tl=65, hourly_profit_tl=44.4)
    assert maliyet.piyasaya_uygula([v], {2: _pazar_kaydi([300])}) == [] and v["price_tl"] == 65   # tek fiyat yetmez
    w = urun(3, "Y", 10, 100, print_time_min=60, weight_g=20, cost_tl=20.6, price_tl=65, hourly_profit_tl=44.4)
    maliyet.piyasaya_uygula([w], {3: _pazar_kaydi([300, 400])})
    assert w["price_tl"] == 315 and w["piyasa"]["fiyatli"] == 2          # 2 fiyat yeter: ortanca 350 × 0,9


def test_satis_puani_ve_piyasa_bonusu():
    hizli = urun(1, "A", 10, 100, cost_tl=20, price_tl=200, hourly_profit_tl=120)
    agir = urun(2, "B", 10, 100, cost_tl=380, price_tl=1150, hourly_profit_tl=80)
    assert puanlama.satis_puani(hizli) == 1.0
    assert puanlama.satis_puani(agir) < 0.75                            # pahalı: zor satar
    assert puanlama.satis_puani(urun(3, "C", 10, 100)) == 0.5           # maliyet bilinmiyor
    assert puanlama.piyasa_bonusu(hizli) == (0, None)
    hizli["piyasa"] = {"medyan": 380, "fiyatli": 5, "satis_sonucu": 13}
    bonus, metin = puanlama.piyasa_bonusu(hizli)
    assert bonus == 3 and "ortanca 380 TL (maliyetin 19 katı); pazar kalabalık" in metin
    agir["piyasa"] = {"medyan": 450, "fiyatli": 4, "satis_sonucu": 4}
    assert puanlama.piyasa_bonusu(agir)[0] == -3                        # piyasa maliyeti karşılamıyor


def test_piyasa_bonusu_puana_ve_nedene_yansir():
    a = urun(1, "A", 100, 1000, print_time_min=60, weight_g=20, cost_tl=20, price_tl=60, hourly_profit_tl=40)
    b = urun(2, "B", 100, 1000, print_time_min=60, weight_g=20, cost_tl=20, price_tl=60, hourly_profit_tl=40,
             piyasa={"medyan": 300, "fiyatli": 5, "satis_sonucu": 5})
    puanli = {u["id"]: u for u in puanlama.puanla([a, b], {}, BUGUN)}
    assert puanli[2]["score"] - puanli[1]["score"] == 5
    assert puanli[2]["score_detail"]["fiyat_kaynagi"] == "piyasa"
    assert "ortanca 300 TL" in ozet.neden(puanli[2])
