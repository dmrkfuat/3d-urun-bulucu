"""Her gün aynı ürünler gelmesin: dönen arama terimleri, tekrar cezası, yeni ürün kontenjanı."""
from datetime import date, timedelta

import httpx

from urun_bulucu import config, ozet
from urun_bulucu.db import SqliteDepo
from urun_bulucu.kaynaklar.makerworld import MakerWorldKaynak

from .ornek_veri import mw_tasarim, urun

BUGUN = date(2026, 12, 1)


def _gunler(*geri):
    return [(BUGUN - timedelta(days=g)).isoformat() for g in geri]


def test_gunun_terimleri_ilk_terim_sabit_digerleri_doner():
    kat = {"A": ["a0", "a1", "a2", "a3"], "B": ["b0"]}
    gunler = [config.gunun_kategorileri(BUGUN + timedelta(days=i), kat, 1) for i in range(3)]
    assert all(g["A"][0] == "a0" and len(g["A"]) == 2 for g in gunler)
    assert {g["A"][1] for g in gunler} == {"a1", "a2", "a3"}      # üç günde dönen terimlerin hepsi
    assert all(g["B"] == ["b0"] for g in gunler)                   # tek terimli kategori
    assert config.gunun_kategorileri(BUGUN, kat, 1) == config.gunun_kategorileri(BUGUN, kat, 1)  # aynı gün aynı
    assert config.gunun_kategorileri(BUGUN, kat, 0)["A"] == ["a0"]


def test_varsayilan_ayarla_istek_sayisi_artmaz():
    bugun = config.gunun_kategorileri(BUGUN)
    assert set(bugun) == set(config.KATEGORILER)
    assert sum(len(t) for t in bugun.values()) == len(config.KATEGORILER) * (1 + config.DONEN_TERIM_ADET)


def test_topla_yalnizca_gunun_terimlerini_arar_ama_kategoriyi_hepsiyle_bulur():
    aranan = []
    detay = {1: mw_tasarim(1, "Spinner Ring", 100, 900)}

    def handler(r: httpx.Request) -> httpx.Response:
        if r.url.path.endswith("/search-service/select/design2"):
            aranan.append(r.url.params["keyword"])
            hits = [{"id": 1, "title": "Spinner Ring", "downloadCount": 900}] if r.url.params["keyword"] == "" else []
            return httpx.Response(200, json={"hits": hits})
        if "/design-service/design/" in r.url.path:
            return httpx.Response(200, json=detay[int(r.url.path.rsplit("/", 1)[1])])
        return httpx.Response(404)

    kaynak = MakerWorldKaynak(httpx.Client(transport=httpx.MockTransport(handler)), bekleme_sn=0)
    kat = {"Fidget ve oyuncak": ["fidget", "spinner", "clicker"]}
    urunler = kaynak.topla(kat, detay_limiti=5, gun=30, genel_adet=5, genel_detay=5,
                           arama={"Fidget ve oyuncak": ["fidget", "clicker"]})
    assert aranan == ["fidget", "clicker", ""]
    # "spinner" bugün aranmadı ama genel listeden gelen model yine bu kategoriye yerleşir (Türkiye kontrolü gerekmez)
    assert urunler[0]["category"] == "Fidget ve oyuncak" and not urunler[0].get("genel")


def _puanli(n, kategori="Fidget ve oyuncak", bas=1, puan=95.0):
    return [{**urun(bas + i, f"Ürün {bas + i}", 10, 100, kategori=kategori), "score": puan - i,
             "score_detail": {"populerlik": 0, "artis": 0, "sure": 0}} for i in range(n)]


def test_gecmis_yoksa_eski_davranis():
    puanli = _puanli(4) + _puanli(4, "Hediyelik", bas=10) + _puanli(4, "Eklemli figür", bas=20, puan=80)
    secim = ozet.sec(puanli, adet=10, bugun=BUGUN)
    assert [s["product_id"] for s in secim] == [1, 10, 2, 11, 3, 12, 4, 13, 20, 21]
    assert all("Yeni öneri" not in s["reason"] and "geride" not in s["reason"] for s in secim)


def test_sik_onerilen_urun_siralamada_geri_duser_puani_degismez():
    puanli = [*_puanli(1, puan=95.0), *_puanli(1, "Hediyelik", bas=2, puan=92.0)]
    gecmis = {1: _gunler(*range(1, 14)), 2: _gunler(1)}            # 1 numara 13 gündür listede
    secim = ozet.sec(puanli, adet=10, gecmis=gecmis, bugun=BUGUN)
    assert [s["product_id"] for s in secim] == [2, 1]              # 95 − 8 (üst sınır) = 87 < 92
    assert secim[1]["score"] == 95.0
    assert "13 gün önerildi" in secim[1]["reason"] and "8 puan geride" in secim[1]["reason"]
    assert ozet.tekrar_cezasi(1, {1: _gunler(1, 2, 3)}, BUGUN) == (3, 0)        # 3 güne kadar serbest
    assert ozet.tekrar_cezasi(1, {1: _gunler(1, 2, 3, 4, 20)}, BUGUN) == (4, 0.8)  # 14 günden eski sayılmaz


def test_yeni_urun_kontenjani_alttaki_eskilerin_yerine_girer():
    eski = _puanli(4, bas=1, puan=99) + _puanli(4, "Hediyelik", bas=10, puan=99) \
        + _puanli(2, "Eklemli figür", bas=20, puan=99)
    yeni = _puanli(2, "Eklemli figür", bas=30, puan=80) + _puanli(2, "Fidget ve oyuncak", bas=40, puan=79) \
        + _puanli(1, "Hediyelik", bas=50, puan=70)                  # 70 < YENI_EN_AZ_PUAN: girmez
    gecmis = {u["id"]: _gunler(1) for u in eski}
    secim = ozet.sec(eski + yeni, adet=10, gecmis=gecmis, bugun=BUGUN)
    ids = [s["product_id"] for s in secim]
    assert len(ids) == 10
    yeniler = [i for i in ids if i not in gecmis]
    assert len(yeniler) == config.YENI_URUN_KONTENJANI == 3
    assert 50 not in ids
    sayac = {}
    for s in secim:
        sayac[s["urun"]["category"]] = sayac.get(s["urun"]["category"], 0) + 1
    assert max(sayac.values()) <= config.KATEGORI_BASINA_EN_FAZLA
    assert all("yeni ürün kontenjanından" in s["reason"] for s in secim if s["product_id"] in yeniler)


def test_turkiyede_dogrulanmamis_genel_urun_kontenjana_da_girmez():
    eski = _puanli(3, bas=1, puan=99)
    genel = [{**_puanli(1, "Diğer · Sanat", bas=60, puan=90)[0], "genel": True}]
    secim = ozet.sec(eski + genel, adet=10, gecmis={u["id"]: _gunler(1) for u in eski}, bugun=BUGUN)
    assert 60 not in [s["product_id"] for s in secim]


def test_sqlite_secim_gecmisi(tmp_path):
    depo = SqliteDepo(tmp_path / "t.db")
    u = urun(0, "X", 1, 1)
    u["id"] = depo.urunleri_kaydet([u])[("makerworld", "0")]
    satir = {"rank": 1, "product_id": u["id"], "score": 90, "reason": "r", "video_idea": "v"}
    for g in (1, 2, 40):
        depo.secimleri_kaydet(BUGUN - timedelta(days=g), [satir])
    depo.secimleri_kaydet(BUGUN, [satir])                             # bugün sayılmaz
    assert sorted(depo.secim_gecmisi(BUGUN, 30)[u["id"]]) == _gunler(2, 1)
