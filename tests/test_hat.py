"""Ürün hattının kapıları: talep, fiyat, model (lisans sınıfı ve marka) ve tekrar sınırı."""
import json
import re
from datetime import date, datetime, timedelta, timezone

from urun_bulucu import config, kesif, lisans, maliyet, marka, ozet, puanlama, tr_kontrol
from urun_bulucu.db import SqliteDepo
from urun_bulucu.kaynaklar.makerworld import urune_cevir

from .ornek_veri import mw_tasarim, urun

BUGUN = date(2027, 1, 2)


def _gunler(*geri):
    return [(BUGUN - timedelta(days=g)).isoformat() for g in geri]


def _kayit(n, fiyatlar=()):
    t = datetime.now(timezone.utc).isoformat()
    sonuc = [{"kaynak": "metin", "site": "Trendyol", "birebir": False}] * n
    sonuc += [{"kaynak": "metin", "site": "Trendyol", "birebir": True, "price": f, "title": "x", "link": f"l{f}"}
              for f in fiyatlar]
    return {"checked_at": t, "found_count": len(sonuc), "results": sonuc}


def _p(id_, puan, kategori="Fidget ve oyuncak", **ek):
    return {**urun(id_, f"Ürün {id_}", 10, 100, kategori=kategori), "score": puan,
            "score_detail": {"populerlik": 0, "artis": 0, "sure": 0}, **ek}


# ------------------------------------------------------------------ talep kapısı
def test_talep_kapisi_butun_urunlere_uygulanir():
    var = urun(1, "Fidget A", 10, 100)
    yok = urun(2, "Fidget B", 10, 100)
    aranmadi = urun(3, "Fidget C", 10, 100)
    genel = urun(4, "Gnome", 10, 100, kategori="Diğer · Sanat", genel=True)
    urunler = [var, yok, aranmadi, genel]
    assert all(tr_kontrol.gerekli_mi(u) for u in urunler)
    tr_kontrol.isaretle(urunler, {1: _kayit(2), 2: _kayit(1)})
    assert (var["tr_satista"], yok["tr_satista"], aranmadi["tr_satista"], genel["tr_satista"]) == (True, False, None, None)
    assert "henüz aranmadı" in aranmadi["tr_kontrol"] and "kontrol edilemedi" in genel["tr_kontrol"]
    assert [ozet.kapi(u) for u in urunler] == [(ozet.GECTI, None), (ozet.ELENDI, "talep"), (ozet.BEKLIYOR, "talep"),
                                               (ozet.ELENDI, "talep")]
    puanli = puanlama.puanla(urunler, {}, BUGUN)
    assert {u["id"]: u["score_detail"]["talep"] for u in puanli} == {1: "var", 2: "yok", 3: "bekliyor", 4: "bekliyor"}
    secim = ozet.sec(puanli, bugun=BUGUN)
    # Kanıtlı ürün başta; aranmamış kategori ürünü yalnızca liste dolmadığı için girer; bulunamayan ve
    # kategori dışı aranmamış ürün hiç girmez.
    assert {s["product_id"] for s in secim} == {1, 3}
    s3 = next(s for s in secim if s["product_id"] == 3)
    assert "talep kanıtı henüz aranmadı" in s3["reason"]
    assert ozet.hat_ozeti(puanli, secim) == ("Ürün hattı: 4 aday → 1 kapılardan geçti, 1 talep kanıtı bekliyor, "
                                             "2 talep kapısında, 0 fiyat kapısında elendi → 2 öneri.")


def test_kanitli_urun_bekleyenden_once_secilir():
    kanitli = [_p(i, 80 - i, tr_satista=True) for i in range(1, 4)]
    bekleyen = [_p(10 + i, 99 - i, kategori="Hediyelik") for i in range(4)]
    secim = ozet.sec(kanitli + bekleyen, adet=5, bugun=BUGUN)
    ids = {s["product_id"] for s in secim}
    assert {1, 2, 3} <= ids and len(ids) == 5 and ids - {1, 2, 3} == {10, 11}   # kalan 2 yer en yüksek puanlı bekleyene
    assert [s["product_id"] for s in secim][:2] == [10, 11]                    # liste yine puan sırasıyla


def test_yeni_urun_kontenjani_kanitsiz_urunle_kanitliyi_degistirmez():
    kanitli = [_p(i, 99 - i, kategori=k, tr_satista=True) for i, k in enumerate(["Fidget ve oyuncak", "Hediyelik"], 1)]
    yeni_kanitsiz = _p(9, 90, kategori="Eklemli figür")
    yeni_kanitli = _p(8, 76, kategori="Eklemli figür", tr_satista=True)
    gecmis = {1: _gunler(1), 2: _gunler(1)}
    assert [s["product_id"] for s in ozet.sec(kanitli + [yeni_kanitsiz], adet=2, gecmis=gecmis, bugun=BUGUN)] == [1, 2]
    assert [s["product_id"] for s in ozet.sec(kanitli + [yeni_kanitli], adet=2, gecmis=gecmis, bugun=BUGUN)] == [1, 8]


def test_talep_kapisi_kapaliyken_kategori_urunu_kontrolsuz_gecer(monkeypatch):
    monkeypatch.setattr(config, "TALEP_KAPISI_HEPSI", False)
    u = urun(1, "Fidget", 10, 100)
    assert not tr_kontrol.gerekli_mi(u) and ozet.kapi(u) == (ozet.GECTI, None)


def test_aranacaklar_kategori_disi_once_kesif_kanitli_aranmaz():
    a = urun(1, "A", 1, 900)
    b = urun(2, "B", 1, 100, genel=True, kategori="Diğer · Sanat")
    c = urun(3, "C", 1, 5000)
    d = urun(4, "D", 1, 300, trend_rank=2)
    kanit = {"3": {"ad": "kedi saksı", "ilan_sayisi": 5, "medyan": 300.0, "tarih": "2026-12-30"}}
    hedef = tr_kontrol.aranacaklar([a, b, c, d], {}, 10, kesif=kanit)
    assert [u["id"] for u in hedef] == [2, 4, 1]     # kategori dışı, trend, indirme; keşif kanıtlı (3) aranmaz


# ------------------------------------------------------------------ pazar keşfi: talep kanıtı ve fiyat
def test_kesif_kaniti_yalniz_gorsel_eslesme_ve_en_yeni(tmp_path):
    depo = SqliteDepo(tmp_path / "t.db")

    def satir(gun, anahtar, ad, ilan, medyan, eslesmeler):
        return {"kesif_tarihi": gun, "anahtar": anahtar, "ad": ad, "ilan_sayisi": ilan, "siteler": {},
                "fiyat_medyan": medyan, "ilanlar": [], "eslesmeler": eslesmeler, "diger_kaynaklar": []}

    depo.kesif_kaydet([satir("2026-11-01", "eski", "çok eski", 9, 999, [{"external_id": "7", "eslesme": "görsel"}])])
    depo.kesif_kaydet([satir("2026-12-20", "kedi", "kedi saksı", 4, 250, [{"external_id": "7", "eslesme": "görsel"},
                                                                          {"external_id": "8", "eslesme": "isim"}])])
    depo.kesif_kaydet([satir("2026-12-27", "kedi", "kedi saksı", 6, 300, [{"external_id": "7", "eslesme": "görsel"}])])
    en_erken = (BUGUN - timedelta(days=config.KESIF_KANIT_GUN)).isoformat()
    kanit = kesif.model_kanitlari(depo.kesif_satirlari(en_erken))
    assert kanit == {"7": {"ad": "kedi saksı", "ilan_sayisi": 6, "medyan": 300.0, "tarih": "2026-12-27"}}

    u = urun(7, "Cat Planter", 10, 100, print_time_min=120, weight_g=40, cost_tl=41.2, price_tl=125,
             hourly_profit_tl=41.9)
    tr_kontrol.isaretle([u], {}, None, kanit)
    assert u["tr_satista"] is True and "pazar keşfi" in u["tr_kontrol"] and "6 ilan" in u["tr_kontrol"]
    assert maliyet.piyasaya_uygula([u], {}, kanit) == [u]
    assert u["price_tl"] == 270 and u["maliyet_fiyati"] == 125              # 300 × 0,9
    assert u["piyasa"] == {"medyan": 300, "fiyatli": 6, "satis_sonucu": 6, "kaynak": "kesif", "ad": "kedi saksı",
                           "taban": 65, "tavan": 270}
    assert "pazar keşfindeki 6 ilanın ortancası 300 TL" in maliyet.yazi(u) and "taban 65 TL, tavan 270 TL" in maliyet.yazi(u)


def test_kendi_aramasinin_fiyati_kesiften_once_gelir():
    u = urun(7, "Cat Planter", 10, 100, print_time_min=120, weight_g=40, cost_tl=41.2, price_tl=125,
             hourly_profit_tl=41.9)
    kanit = {"7": {"ad": "kedi saksı", "ilan_sayisi": 6, "medyan": 300.0, "tarih": "2026-12-27"}}
    maliyet.piyasaya_uygula([u], {7: _kayit(0, [180, 200, 220])}, kanit)
    assert u["piyasa"]["medyan"] == 200 and "kaynak" not in u["piyasa"] and u["price_tl"] == 180


# ------------------------------------------------------------------ fiyat kapısı
def test_fiyat_kapisi_taban_tavani_asarsa_eler():
    pahali = urun(1, "Big Vase", 10, 100, print_time_min=600, weight_g=300, cost_tl=294.0, price_tl=735,
                  hourly_profit_tl=44.1)
    maliyet.piyasaya_uygula([pahali], {1: _kayit(2, [300, 350, 400])})
    # tavan 350 × 0,9 = 315 < taban 294 × 1,5 = 441: Türkiye'de kârla satılamaz
    assert pahali["fiyat_kapisi"] is False and pahali["piyasa"]["taban"] == 445 and pahali["piyasa"]["tavan"] == 315
    assert "fiyat kapısından geçmez" in maliyet.yazi(pahali)
    pahali["tr_satista"] = True
    assert ozet.kapi(pahali) == (ozet.ELENDI, "fiyat")
    uygun = urun(2, "Ring", 10, 100, print_time_min=60, weight_g=20, cost_tl=20.6, price_tl=65, hourly_profit_tl=44.4,
                 tr_satista=True)
    maliyet.piyasaya_uygula([uygun], {2: _kayit(0, [300, 380])})
    assert uygun["fiyat_kapisi"] is True
    puanli = puanlama.puanla([pahali, uygun], {}, BUGUN)
    assert {u["id"]: u["score_detail"]["fiyat_kapisi"] for u in puanli} == {1: False, 2: True}
    assert [s["product_id"] for s in ozet.sec(puanli, bugun=BUGUN)] == [2]


def test_fiyat_kapisi_kapatilabilir(monkeypatch):
    u = _p(1, 90, tr_satista=True, fiyat_kapisi=False)
    assert ozet.sec([u], bugun=BUGUN) == []
    monkeypatch.setattr(config, "FIYAT_KAPISI", False)
    assert [s["product_id"] for s in ozet.sec([u], bugun=BUGUN)] == [1]


# ------------------------------------------------------------------ tekrar sınırı
def test_tekrar_sinirini_asan_urun_listeden_cikar():
    urunler = [_p(i, 99 - i, kategori=k, tr_satista=True)
               for i, k in enumerate(["Fidget ve oyuncak", "Hediyelik", "Eklemli figür", "Fidget ve oyuncak"], start=1)]
    gecmis = {1: _gunler(1, 2, 3, 4), 2: _gunler(1, 2, 3), 3: _gunler(1, 2, 3, 4, 5, 20)}
    secim = ozet.sec(urunler, adet=2, gecmis=gecmis, bugun=BUGUN)
    assert [s["product_id"] for s in secim] == [2, 4]       # 1 ve 3 son 14 günde 3 günden fazla önerildi: dinlenir
    # Liste başka ürünle dolmuyorsa dinlenen ürün geri gelir (gerekçesinde yazar)
    secim = ozet.sec(urunler, adet=3, gecmis=gecmis, bugun=BUGUN)
    assert [s["product_id"] for s in secim] == [1, 2, 4]
    assert "Tekrar sınırını (3 gün) aştı" in secim[0]["reason"] and "Tekrar sınırı" not in secim[1]["reason"]


def test_tekrar_siniri_kapatilabilir(monkeypatch):
    monkeypatch.setattr(config, "TEKRAR_EN_FAZLA_GUN", None)
    urunler = [_p(1, 99, tr_satista=True), _p(2, 80, kategori="Hediyelik", tr_satista=True)]
    secim = ozet.sec(urunler, adet=1, gecmis={1: _gunler(1, 2, 3, 4), 2: _gunler(1)}, bugun=BUGUN)
    assert [s["product_id"] for s in secim] == [1]          # yalnızca 0,8 puanlık sıralama cezası


# ------------------------------------------------------------------ model kapısı: lisans sınıfı ve marka
def test_gercek_lisans_sinifi_ayardan_bagimsiz_saklanir():
    u = urune_cevir(mw_tasarim(5, "Jumping Frog", 100, 900), "Fidget ve oyuncak")
    assert config.MAKERWORLD_HEPSI_SATILABILIR and u["license_flag"] == lisans.TICARI_SERBEST   # kullanıcı tercihi
    assert u["lisans_sinifi"] == lisans.NC_SADECE_ICERIK                                        # gerçek sınıf
    serbest = urune_cevir(mw_tasarim(6, "Vase", 100, 900, lisans="BY"), "Ev dekorasyonu ve saksı")
    assert serbest["lisans_sinifi"] == lisans.TICARI_SERBEST
    u["id"], serbest["id"] = 5, 6
    puanli = puanlama.puanla([u, serbest], {}, BUGUN)
    assert {x["id"]: x["score_detail"]["lisans_sinifi"] for x in puanli} == {5: "nc_sadece_icerik", 6: "ticari_serbest"}
    secim = ozet.sec(puanli, bugun=BUGUN)
    md = ozet.markdown(BUGUN, secim, 2, "test")
    assert "gerçek lisans sınıfı: 🟡 Satılamaz (NC / kişisel kullanım)" in md


def test_marka_adi_puani_dusurur_ve_raporda_gorunur():
    assert marka.bul("GTA 6 Keychain") == ["gta"] and marka.bul("Pokémon Pikachu Stand") == ["pokemon", "pikachu"]
    assert marka.bul("Legolas Figure") == [] and marka.bul("Stitched Heart") == [] and marka.bul(None) == []
    sade = urun(1, "Dragon Keychain", 50, 500)
    markali = urun(2, "Grinch Keychain", 50, 500)
    puanli = {u["id"]: u for u in puanlama.puanla([sade, markali], {}, BUGUN)}
    assert puanli[1]["score"] - puanli[2]["score"] == config.MARKA_CEZA_PUAN
    assert puanli[2]["score_detail"]["marka"] == ["grinch"] and puanli[1]["score_detail"]["marka"] is None
    md = ozet.markdown(BUGUN, ozet.sec(list(puanli.values()), bugun=BUGUN), 2, "test")
    assert "Marka/karakter uyarısı:** adında grinch geçiyor" in md


def test_panel_ve_python_marka_listesi_ayni():
    js = (config.KOK / "panel" / "uygulama.js").read_text(encoding="utf-8")
    dizi = re.search(r"const MARKALAR = (\[.*?\]);", js, re.S).group(1)
    assert json.loads(dizi) == marka.MARKALAR


# ------------------------------------------------------------------ zamanlayıcı
def test_gece_geciken_calisma_onceki_gune_yazilir():
    utc = lambda *a: datetime(*a, tzinfo=timezone.utc)  # noqa: E731
    assert config.analiz_gunu(utc(2027, 1, 2, 16, 37)) == date(2027, 1, 2)     # 19:37 TR
    assert config.analiz_gunu(utc(2027, 1, 2, 20, 40)) == date(2027, 1, 2)     # 23:40 TR
    assert config.analiz_gunu(utc(2027, 1, 3, 0, 52)) == date(2027, 1, 2)      # 03:52 TR: gecikmiş, düne yazılır
    assert config.analiz_gunu(utc(2027, 1, 3, 3, 0)) == date(2027, 1, 3)       # 06:00 TR: yeni gün


def test_yoksa_bayragi_yapilmis_analizi_atlar(tmp_path, monkeypatch, capsys):
    from urun_bulucu import __main__ as ana
    depo = SqliteDepo(tmp_path / "t.db")
    u = urun(0, "X", 1, 1)
    u["id"] = depo.urunleri_kaydet([u])[("makerworld", "0")]
    assert depo.secim_sayisi(BUGUN) == 0
    depo.secimleri_kaydet(BUGUN, [{"rank": 1, "product_id": u["id"], "score": 90, "reason": "r", "video_idea": "v"}])
    assert depo.secim_sayisi(BUGUN) == 1 and depo.secim_sayisi(BUGUN - timedelta(days=1)) == 0
    monkeypatch.setattr(ana, "depo_olustur", lambda ayarlar: depo)

    class Kaynak:   # MakerWorld'e gidilirse test düşsün
        def __init__(self):
            raise AssertionError("analiz başlamamalıydı")
    monkeypatch.setattr(ana, "MakerWorldKaynak", Kaynak)
    assert ana.calistir(BUGUN, yoksa=True) == 0
    assert "zaten yapılmış (1 öneri)" in capsys.readouterr().out


def test_is_akislari_saat_basinda_calismaz_ve_yedekli():
    gunluk = (config.KOK / ".github/workflows/gunluk.yml").read_text(encoding="utf-8")
    cronlar = re.findall(r'cron: "(\S+) (\S+) \* \* \*"', gunluk)
    assert len(cronlar) == 3 and all(dk not in ("0", "30") for dk, _ in cronlar)
    assert "--yoksa" in gunluk and "inputs.yoksa" in gunluk
    ig = (config.KOK / ".github/workflows/instagram.yml").read_text(encoding="utf-8")
    assert 'cron: "7,22,37,52 * * * *"' in ig
    sql = (config.KOK / "supabase/guncelleme_2027-01-02_zamanlayici.sql").read_text(encoding="utf-8")
    assert "instagram.yml" in sql and "gunluk.yml" in sql and '"yoksa": "true"' in sql
    assert not re.search(r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}", sql)   # token dosyada olmamalı


# ------------------------------------------------------------------ Trendyol kanıtı
def _ty(tarih, urun_id, fiyat, degerlendirme, eslesmeler=None, ad="3D Baskı Kedi Saksı"):
    return {"tarih": tarih, "urun_id": urun_id, "ad": ad, "fiyat": fiyat, "degerlendirme": degerlendirme,
            "eslesmeler": eslesmeler}


def test_trendyol_kaniti_gorsel_eslesmeden_cikar():
    from urun_bulucu import kesif
    satirlar = [
        _ty("2026-12-20", 1, 200, 10, [{"external_id": "555", "eslesme": "görsel"}]),
        _ty("2026-12-27", 1, 220, 18),                       # sonraki okumada eşleşme yok: eskisi geçerli
        _ty("2026-12-27", 2, 180, 5, [{"external_id": "555", "eslesme": "görsel"}]),
        _ty("2026-12-27", 3, 90, 40, [{"external_id": "777", "eslesme": "isim"}]),   # isimle eşleşme sayılmaz
    ]
    k = kesif.trendyol_kanitlari(satirlar)
    assert set(k) == {"555"}
    assert k["555"]["ilan_sayisi"] == 2 and k["555"]["medyan"] == 200 and k["555"]["artan"] == 8
    assert k["555"]["kaynak"] == "trendyol"


def test_trendyol_kaniti_talep_ve_fiyata_girer():
    from urun_bulucu import kesif, maliyet, tr_kontrol
    tek = {"555": {"ad": "Kedi Saksı", "ilan_sayisi": 1, "medyan": 300.0, "artan": 6, "kaynak": "trendyol"}}
    u = {"id": 1, "external_id": "555", "name": "Cat Planter", "cost_tl": 40.0, "price_tl": 120, "print_time_min": 120}
    tr_kontrol.isaretle([u], {}, None, tek)
    assert u["tr_satista"] is True and "Trendyol" in u["tr_kontrol"]      # tek ilan ama değerlendirmesi artıyor
    assert maliyet.piyasaya_uygula([u], {}, tek) == []                    # tek fiyat fiyatı değiştirmez
    iki = {"555": {**tek["555"], "ilan_sayisi": 2}}
    assert maliyet.piyasaya_uygula([u], {}, iki) and u["piyasa"]["kaynak"] == "trendyol"
    assert u["price_tl"] == 270
    # keşif ve Trendyol birleşince çok ilanlı olan kalır, artış taşınır
    b = kesif.kanit_birlestir({"555": {"ad": "k", "ilan_sayisi": 4, "medyan": 250.0}}, tek)
    assert b["555"]["ilan_sayisi"] == 4 and b["555"]["artan"] == 6


def test_trendyol_eslesmesi_sqlite_saklanir(tmp_path):
    from urun_bulucu import db
    depo = db.SqliteDepo(tmp_path / "t.db")
    depo.ty_kaydet([{**_ty("2026-12-27", 1, 200, 10, [{"external_id": "555", "eslesme": "görsel"}]), "url": "u"},
                    {**_ty("2026-12-27", 2, 100, 1), "url": "u"}])
    satirlar = depo.ty_gecmis("2026-12-01")
    assert satirlar[0]["eslesmeler"] == [{"external_id": "555", "eslesme": "görsel"}]
    assert satirlar[1]["eslesmeler"] is None


def test_uc_olcu_ayri_yazilir():
    from datetime import date
    from urun_bulucu import puanlama
    temel = {"source_id": "makerworld", "likes": 100, "downloads": 500, "features": [], "name": "Vase",
             "cost_tl": 30.0, "price_tl": 90, "hourly_profit_tl": 60.0, "print_time_min": 60}
    satilan = {**temel, "id": 1, "tr_satista": True, "piyasa": {"medyan": 200, "satis_sonucu": 3}}
    bilinmeyen = {**temel, "id": 2, "tr_satista": None}
    satilmayan = {**temel, "id": 3, "tr_satista": False}
    puanlama.puanla([satilan, bilinmeyen, satilmayan], {}, date(2027, 1, 2))
    assert satilan["score_detail"]["olculer"]["talep"] == 80
    assert bilinmeyen["score_detail"]["olculer"]["talep"] is None
    assert satilmayan["score_detail"]["olculer"]["talep"] == 0
    o = satilan["score_detail"]["olculer"]
    assert 0 <= o["kar"] <= 100 and 0 <= o["icerik"] <= 100
