"""Elle model sorgusu (sorgu.py) ve sipariş aktarımı (siparis_aktar.py)."""
from urun_bulucu import config, siparis, siparis_aktar, sorgu

from .ornek_veri import mw_tasarim


class SahteKaynak:
    def __init__(self, tasarimlar):
        self.tasarimlar = {t["id"]: t for t in tasarimlar}
        self.aramalar = []

    def ara(self, terim, adet=30, gun=30):
        self.aramalar.append(terim)
        return [{"id": t["id"], "title": t["title"]} for t in self.tasarimlar.values()]

    def detay(self, tid):
        return self.tasarimlar[tid]


def _ayarlar(**ek):
    import dataclasses
    return dataclasses.replace(config.ayarlari_oku(), supabase_url="", supabase_key="", serper_key="", serpapi_key="", **ek)


def _profil(gram, sure_sn):
    return [{"id": 1, "yazici": "P1S", "sure_sn": sure_sn, "gram": gram}]


def test_turkce_ad_ingilizce_aranir_ve_tek_formulle_fiyatlanir():
    kaynak = SahteKaynak([mw_tasarim(1, "Cute Cat Planter", 50, 900, profiller=_profil(90, 6 * 3600)),
                          mw_tasarim(2, "Dragon Egg", 10, 5000, profiller=_profil(20, 3600))])
    c = sorgu.cevapla("kedi saksı", kaynak, _ayarlar())
    assert kaynak.aramalar == ["cat planter"]
    assert [m["eslesme"] for m in c["modeller"]] == ["isim", "benzer"]      # adı uyan önce
    assert c["modeller"][0]["price_tl"] == 245                              # 90 g / 6 saat: tek formül
    assert c["tr_sorgu"] is None and any("anahtar" in n for n in c["notlar"])


def test_ucretli_model_gosterilmez_ve_ceviri_yoksa_not_duser():
    ucretli = {**mw_tasarim(1, "Cat Planter", 5, 50), "paidSetting": {"isPaid": True}}
    c = sorgu.cevapla("kedi saksı", SahteKaynak([ucretli]), _ayarlar())
    assert c["modeller"] == [] and any("bulunamadı" in n for n in c["notlar"])
    c = sorgu.cevapla("şğüçö", SahteKaynak([]), _ayarlar())
    assert c["mw_sorgu"] is None and any("İngilizce" in n for n in c["notlar"])


def test_ingilizce_ad_oldugu_gibi_aranir():
    assert sorgu.makerworld_sorgusu("xyzzy holder")[0]
    assert sorgu.turkiye_sorgusu("kedi saksı") == "kedi saksı 3d baskı"
    assert sorgu.turkiye_sorgusu("3d baskı kedi saksı") == "3d baskı kedi saksı"


def test_piyasa_fiyati_yalniz_isim_eslesmesine_ve_iki_fiyata(monkeypatch):
    ilanlar = [{"price": 300.0, "birebir": True, "ilgili": True}, {"price": 340.0, "birebir": True, "ilgili": True},
               {"price": 900.0, "birebir": False, "ilgili": True}, {"price": 50.0, "birebir": False, "ilgili": False}]
    p = sorgu.piyasa_ozeti(ilanlar)
    assert p["ilan"] == 3 and p["ayni"] == 2 and p["medyan_ayni"] == 320
    isim = {"eslesme": "isim", "cost_tl": 100.0}
    benzer = {"eslesme": "benzer", "cost_tl": 100.0}
    sorgu.fiyatla(isim, p)
    sorgu.fiyatla(benzer, p)
    assert isim["taban_tl"] == 150 and isim["tavan_tl"] == 288 and isim["piyasa_fiyati_tl"] == 290
    assert isim["fiyat_kapisi"] is True and "taban_tl" not in benzer
    tek = sorgu.piyasa_ozeti(ilanlar[:1])
    assert tek["medyan_ayni"] is None                                       # tek fiyat fiyat vermez


class SahteTablo:
    def __init__(self, satirlar):
        self.satirlar, self.yazilan, self._id = satirlar, [], None

    def table(self, ad):
        return self

    def select(self, *a):
        return self

    def in_(self, *a):
        return self

    def order(self, *a):
        return self

    def limit(self, *a):
        return self

    def update(self, alanlar):
        self._alanlar = alanlar
        return self

    def eq(self, alan, deger):
        self.yazilan.append((deger, self._alanlar))
        return self

    def execute(self):
        return type("Y", (), {"data": self.satirlar})()


def test_sira_cevaplanir_ve_bos_sirada_istek_atilmaz():
    sb = SahteTablo([{"id": 7, "sorgu": "kedi saksı", "durum": "bekliyor", "guncellendi": "2027-01-03T10:00:00+00:00"},
                     {"id": 8, "sorgu": "x", "durum": "isleniyor", "guncellendi": "2999-01-01T00:00:00+00:00"}])
    kaynak = SahteKaynak([mw_tasarim(1, "Cat Planter", 5, 50)])
    assert sorgu.bekleyenleri_isle(sb, kaynak, _ayarlar()) == 1            # taze 'isleniyor' başkasının işidir
    assert [y[0] for y in sb.yazilan] == [7, 7]
    assert sb.yazilan[-1][1]["durum"] == "tamam" and sb.yazilan[-1][1]["sonuc"]["modeller"]
    bos, kaynak2 = SahteTablo([]), SahteKaynak([])
    assert sorgu.bekleyenleri_isle(bos, kaynak2, _ayarlar()) == 0 and kaynak2.aramalar == []


# ------------------------------------------------------------------ sipariş aktarımı
CSV = """Tarih;Müşteri;İş;Adet;Süre (saat);Filament (g);Tutar;Durum
05.12.2026;Ali V.;Kedi saksı;2;6,5;140;"1.250,00 TL";Teslim edildi
07.12.2026;Ayşe;Telefon standı;1;2:30;45;250;İptal
;;TOPLAM;;;;1500;
09.12.2026;Can;Özel isimlik;1;3;60;350 TL;
"""


def test_csv_sutunlari_taninir_ve_musteri_aktarilmaz(tmp_path):
    yol = tmp_path / "s.csv"
    yol.write_text(CSV, encoding="utf-8")
    sutunlar, kayitlar = siparis_aktar.satirlari_oku(yol)
    assert sutunlar["urun_adi"] == "İş" and "Müşteri" not in sutunlar.values()
    assert [k["urun_adi"] for k in kayitlar] == ["Kedi saksı", "Telefon standı", "Özel isimlik"]   # TOPLAM atlandı
    ilk = kayitlar[0]
    assert (ilk["adet"], ilk["fiyat_tl"], ilk["gercek_sure_dk"], ilk["gercek_gram"]) == (2, 1250.0, 390, 140)
    assert ilk["created_at"].startswith("2026-12-05") and ilk["durum"] == "teslim"
    assert kayitlar[1]["durum"] == "iptal" and kayitlar[1]["gercek_sure_dk"] == 150
    assert all("Ali" not in str(k) and "Ayşe" not in str(k) for k in kayitlar)


def test_aktarim_urune_baglar_ve_tekrar_eklemez(tmp_path):
    yol = tmp_path / "s.csv"
    yol.write_text(CSV, encoding="utf-8")
    _, kayitlar = siparis_aktar.satirlari_oku(yol)
    urunler = [{"id": 11, "name": "Cute Cat Planter"}, {"id": 12, "name": "Phone Stand"}, {"id": 13, "name": "Phone Stand v2"}]
    hazir = siparis_aktar.hazirla(kayitlar, urunler, "elden")
    assert hazir[0]["product_id"] == 11            # tek eşleşme
    assert hazir[1]["product_id"] is None          # iki aday: bağlanmaz
    assert hazir[1]["odendi"] is False and hazir[0]["kanal"] == "elden"
    assert siparis_aktar.yenileri(hazir, hazir[:2]) == hazir[2:]


def test_sayi_ve_sure_bicimleri():
    assert siparis_aktar.sayi("1.250,50 TL") == 1250.5 and siparis_aktar.sayi("₺1.250") == 1250
    assert siparis_aktar.sayi("12.5") == 12.5 and siparis_aktar.sayi("yok") is None
    assert siparis_aktar.sure_dk("6 sa 30 dk") == 390 and siparis_aktar.sure_dk("45", "Süre (dakika)") == 45
    assert siparis_aktar.sure_dk("45 dk") == 45 and siparis_aktar.sure_dk("") is None


def test_urunsuz_siparis_kategorisine_sayilir():
    assert siparis.kategori_tahmini("Kedi saksı") == "Ev dekorasyonu ve saksı"
    assert siparis.kategori_tahmini("Özel isimlik") is None
    ozet = siparis.satis_ozeti([{"urun_adi": "Kedi saksı", "adet": 2, "durum": "teslim"},
                                {"urun_adi": "Kedi saksı", "adet": 5, "durum": "iptal"}], [])
    assert ozet == {"urun": {}, "kategori": {"Ev dekorasyonu ve saksı": 2}}
    bonus, metin = siparis.satis_bonusu({"id": 1, "category": "Ev dekorasyonu ve saksı"}, ozet)
    assert bonus == config.SATILAN_KATEGORI_BONUS[0] and "2 satış" in metin
