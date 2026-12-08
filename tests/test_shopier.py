import json

import httpx
import pytest

from urun_bulucu import config, shopier


class SahteDepo:
    def __init__(self, kayitlar, urunler=None, takilan=None):
        self.kayitlar = {k["id"]: dict(k) for k in kayitlar}
        self.urunler = urunler or {7: {"id": 7, "name": "Roly Poly", "external_id": "111",
                                       "image_url": "https://img/kapak.png", "category": "Fidget ve oyuncak"}}
        self.takilan = takilan or []

    def bekleyenler(self, limit):
        return [dict(k) for k in self.kayitlar.values() if k["status"] == "bekliyor"][:limit]

    def sahiplen(self, kayit_id):
        if self.kayitlar[kayit_id]["status"] != "bekliyor":
            return False
        self.kayitlar[kayit_id]["status"] = "isleniyor"
        return True

    def takilanlar(self, once):
        return [dict(self.kayitlar[i]) for i in self.takilan]

    def guncelle(self, kayit_id, alanlar):
        self.kayitlar[kayit_id].update(alanlar)

    def urun(self, urun_id):
        return self.urunler.get(urun_id)


def _kayit(no=1, **ek):
    return {"id": no, "product_id": 7, "title": "Tespih Böceği Fidget", "description": "Satır 1\nSatır 2",
            "price_tl": 270, "shipping_payer": "buyerPays", "category": "Fidget ve Oyuncak", "status": "bekliyor", **ek}


TASARIM = {"coverUrl": "https://mw/kapak.png", "designExtension": {"design_pictures": [
    {"url": "https://mw/a.png"}, {"url": "https://mw/hareketli.gif"}, {"url": "https://mw/b.webp"},
    {"url": "https://mw/kapak.png"}, {"url": "https://mw/c.JPG?x=1"}]}}


def _istemci(isleyici):
    return shopier.ShopierIstemci("PAT", httpx.Client(transport=httpx.MockTransport(isleyici)))


def test_gorsel_adresleri_desteklenen_bicimler_tekrarsiz_ve_sinirli():
    assert shopier.gorsel_adresleri(TASARIM, yedek="https://img/kapak.png") == [
        "https://mw/kapak.png", "https://mw/a.png", "https://mw/c.JPG?x=1", "https://img/kapak.png"]
    assert shopier.gorsel_adresleri(TASARIM, en_fazla=2) == ["https://mw/kapak.png", "https://mw/a.png"]
    assert shopier.gorsel_adresleri(None, yedek="https://img/kapak.png") == ["https://img/kapak.png"]
    assert shopier.gorsel_adresleri({"coverUrl": "https://mw/x.webp"}) == []


MW = "https://makerworld.bblmw.com/makerworld/model/X/design/"
MB = 1024 * 1024


def test_kucuk_gorsel_bicimi_korur_ve_yalnizca_makerworld_adresini_kucultur():
    assert shopier.kucuk_gorsel(MW + "a.png") == MW + "a.png?x-oss-process=image/resize,w_2000/format,png"
    assert shopier.kucuk_gorsel(MW + "a.JPG", 1200) == MW + "a.JPG?x-oss-process=image/resize,w_1200/format,jpeg"
    assert shopier.kucuk_gorsel(MW + "a.jpeg").endswith("/format,jpeg")
    assert shopier.kucuk_gorsel(MW + "a.bmp") is None                       # biçimi korunamaz
    assert shopier.kucuk_gorsel(MW + "a.png?x=1") is None                   # zaten parametreli
    assert shopier.kucuk_gorsel("https://baska.site/a.png") is None


def test_gorsel_boyutu_head_ile_okur_okuyamazsa_none():
    def isleyici(istek: httpx.Request) -> httpx.Response:
        assert istek.method == "HEAD" and istek.url.host == "makerworld.bblmw.com" and istek.url.scheme == "https"
        if istek.url.path.endswith("yok.png"):
            return httpx.Response(404)
        if istek.url.path.endswith("yonlenen.png"):
            return httpx.Response(302, headers={"location": "http://169.254.169.254/x.png", "content-length": "5"})
        if istek.url.path.endswith("kopuk.png"):
            raise httpx.ConnectError("kopuk")
        return httpx.Response(200, headers={"content-length": "17335717"})

    client = httpx.Client(transport=httpx.MockTransport(isleyici))
    assert shopier.gorsel_boyutu(MW + "a.png", client) == 17335717
    assert shopier.gorsel_boyutu(MW + "yok.png", client) is None
    assert shopier.gorsel_boyutu(MW + "kopuk.png", client) is None
    assert shopier.gorsel_boyutu(MW + "yonlenen.png", client) is None            # yönlendirme izlenmez
    # Başka sunucuya ya da http ile hiç istek atılmaz (isleyici çağrılsa assert düşerdi).
    assert shopier.gorsel_boyutu("https://baska.site/a.png", client) is None
    assert shopier.gorsel_boyutu("http://makerworld.bblmw.com/a.png", client) is None
    assert shopier.gorsel_boyutu("https://makerworld.bblmw.com.kotu.site/a.png", client) is None


def test_buyukleri_kucult_buyugu_degistirir_kucultulemeyeni_atlar():
    boyutlar = {MW + "kucuk.png": 3 * MB, MW + "buyuk.png": 17 * MB, MW + "bilinmez.png": None,
                MW + "buyuk.png?x-oss-process=image/resize,w_2000/format,png": 3 * MB,
                "https://baska.site/dev.png": 20 * MB, MW + "dev.bmp": 30 * MB,
                MW + "inatci.png": 40 * MB, MW + "inatci.png?x-oss-process=image/resize,w_2000/format,png": 13 * MB}
    girdi = [MW + "kucuk.png", MW + "buyuk.png", MW + "bilinmez.png", "https://baska.site/dev.png", MW + "dev.bmp",
             MW + "inatci.png"]
    assert shopier.buyukleri_kucult(girdi, boyutlar.get) == [
        MW + "kucuk.png", MW + "buyuk.png?x-oss-process=image/resize,w_2000/format,png", MW + "bilinmez.png"]
    # Hepsi atlanacaksa liste olduğu gibi kalır: nedeni Shopier'in yanıtı söyler.
    assert shopier.buyukleri_kucult(["https://baska.site/dev.png"], boyutlar.get) == ["https://baska.site/dev.png"]


def test_isle_buyuk_gorseli_kucultulmus_adresiyle_gonderir():
    govdeler = []

    def isleyici(istek: httpx.Request) -> httpx.Response:
        if istek.url.path.endswith("/categories"):
            return httpx.Response(200, json=[{"id": "K9", "title": "fidget ve oyuncak"}])
        govdeler.append(json.loads(istek.content))
        return httpx.Response(200, json={"id": 555, "url": "https://www.shopier.com/555"})

    tasarim = {"coverUrl": MW + "kapak.png", "designExtension": {"design_pictures": [{"url": MW + "dev.png"}]}}
    depo = SahteDepo([_kayit()], urunler={7: {"id": 7, "external_id": "111", "image_url": None}})
    shopier.isle(depo, _istemci(isleyici), lambda dis_id: tasarim,
                 boyut_getir=lambda u: 17 * MB if u == MW + "dev.png" else 2 * MB)
    assert [m["url"] for m in govdeler[0]["media"]] == [
        MW + "kapak.png", MW + "dev.png?x-oss-process=image/resize,w_2000/format,png"]
    assert depo.kayitlar[1]["status"] == "yuklendi"


def test_urun_govdesi_alanlari():
    g = shopier.urun_govdesi(_kayit(price_tl="270.00", shipping_payer="sellerPays"), ["u1", "u2"], "K1")
    assert g["title"] == "Tespih Böceği Fidget" and g["type"] == "physical"
    assert g["priceData"] == {"currency": "TRY", "price": "270"}
    assert g["media"] == [{"type": "image", "url": "u1", "placement": 1}, {"type": "image", "url": "u2", "placement": 2}]
    assert g["shippingPayer"] == "sellerPays" and g["categories"] == [{"categoryId": "K1"}]
    assert g["stockQuantity"] == config.SHOPIER_STOK and g["customNote"] == config.SHOPIER_NOT_BASLIGI
    assert "categories" not in shopier.urun_govdesi(_kayit(price_tl=99.5), ["u1"])
    assert shopier.urun_govdesi(_kayit(price_tl=99.5), ["u1"])["priceData"]["price"] == "99.50"


def test_satir_sonu_ayari(monkeypatch):
    monkeypatch.setattr(config, "SHOPIER_SATIR_SONU", "<br>")
    assert shopier.urun_govdesi(_kayit(), ["u1"])["description"] == "Satır 1<br>Satır 2"


def test_isle_yukler_kategoriyi_bulur_ve_sonucu_yazar():
    istekler = []

    def isleyici(istek: httpx.Request) -> httpx.Response:
        istekler.append((istek.method, istek.url.path, json.loads(istek.content) if istek.content else None))
        assert istek.headers["authorization"] == "Bearer PAT"
        if istek.url.path.endswith("/categories"):
            return httpx.Response(200, json=[{"id": "K9", "title": "fidget ve oyuncak"}])
        return httpx.Response(200, json={"id": 555, "url": "https://www.shopier.com/555"})

    depo = SahteDepo([_kayit()])
    bildirimler = shopier.isle(depo, _istemci(isleyici), lambda dis_id: TASARIM)
    k = depo.kayitlar[1]
    assert k["status"] == "yuklendi" and k["shopier_id"] == "555" and k["shopier_url"] == "https://www.shopier.com/555"
    assert [(m, y) for m, y, _ in istekler] == [("GET", "/v1/categories"), ("POST", "/v1/products")]   # kategori yeniden açılmadı
    govde = istekler[1][2]
    assert govde["categories"] == [{"categoryId": "K9"}] and len(govde["media"]) == 4
    assert "Shopier'e yüklendi" in bildirimler[0] and "shopier.com/555" in bildirimler[0]


def test_isle_kategori_yoksa_olusturur_ve_iki_urunde_bir_kez_sorar():
    istekler = []

    def isleyici(istek: httpx.Request) -> httpx.Response:
        istekler.append((istek.method, istek.url.path))
        if istek.url.path.endswith("/categories"):
            return httpx.Response(200, json=[] if istek.method == "GET" else {"id": "YENI", "title": "Fidget ve Oyuncak"})
        return httpx.Response(200, json={"id": len(istekler), "url": "https://www.shopier.com/x"})

    depo = SahteDepo([_kayit(1), _kayit(2)])
    shopier.isle(depo, _istemci(isleyici), lambda dis_id: TASARIM)
    assert istekler == [("GET", "/v1/categories"), ("POST", "/v1/categories"), ("POST", "/v1/products"), ("POST", "/v1/products")]
    assert all(k["status"] == "yuklendi" for k in depo.kayitlar.values())


def test_isle_shopier_reddederse_hata_yazar_ve_digerine_devam_eder():
    def isleyici(istek: httpx.Request) -> httpx.Response:
        if istek.url.path.endswith("/categories"):
            return httpx.Response(403, json={"error": "forbidden", "message": "denied"})   # kategori sorunu yüklemeyi durdurmaz
        govde = json.loads(istek.content)
        if govde["title"] == "Kötü":
            return httpx.Response(403, json={"error": "forbidden", "message": "Access to this resource on the server is denied"})
        return httpx.Response(200, json={"id": 9, "url": "https://www.shopier.com/9"})

    depo = SahteDepo([_kayit(1, title="Kötü"), _kayit(2)])
    bildirimler = shopier.isle(depo, _istemci(isleyici), lambda dis_id: TASARIM)
    assert depo.kayitlar[1]["status"] == "hata" and "403" in depo.kayitlar[1]["error"]
    assert depo.kayitlar[2]["status"] == "yuklendi"
    assert "yüklenemedi" in bildirimler[0]


def test_isle_baglanti_kesilirse_yeniden_denemez():
    cagri = []

    def isleyici(istek: httpx.Request) -> httpx.Response:
        if istek.url.path.endswith("/categories"):
            return httpx.Response(200, json=[{"id": "K", "title": "Fidget ve Oyuncak"}])
        cagri.append(1)
        raise httpx.ReadTimeout("zaman aşımı")

    depo = SahteDepo([_kayit()])
    bildirimler = shopier.isle(depo, _istemci(isleyici), lambda dis_id: TASARIM)
    assert len(cagri) == 1                                   # ürün oluşmuş olabilir: ikinci istek yok
    assert depo.kayitlar[1]["status"] == "hata" and "oluşmuş olabilir" in depo.kayitlar[1]["error"]
    assert "belirsiz" in bildirimler[0]


def test_isle_makerworld_okunamazsa_kapak_gorseliyle_yukler_gorsel_yoksa_hata():
    govdeler = []

    def isleyici(istek: httpx.Request) -> httpx.Response:
        if istek.url.path.endswith("/categories"):
            return httpx.Response(200, json=[{"id": "K", "title": "Fidget ve Oyuncak"}])
        govdeler.append(json.loads(istek.content))
        return httpx.Response(200, json={"id": 1, "url": "u"})

    def bozuk(dis_id):
        raise RuntimeError("MakerWorld 403")

    depo = SahteDepo([_kayit()])
    shopier.isle(depo, _istemci(isleyici), bozuk)
    assert [m["url"] for m in govdeler[0]["media"]] == ["https://img/kapak.png"]

    depo = SahteDepo([_kayit()], urunler={7: {"id": 7, "external_id": "1", "image_url": "https://img/kapak.webp"}})
    shopier.isle(depo, _istemci(isleyici), bozuk)
    assert depo.kayitlar[1]["status"] == "hata" and "görsel" in depo.kayitlar[1]["error"] and len(govdeler) == 1


def test_isle_sahiplenilemeyen_kaydi_atlar_ve_takilani_hataya_cevirir():
    def isleyici(istek: httpx.Request) -> httpx.Response:
        raise AssertionError("Shopier'e istek gitmemeliydi")

    depo = SahteDepo([_kayit(1), _kayit(2, status="isleniyor")], takilan=[2])
    depo.sahiplen = lambda kayit_id: False                   # panelden sıradan çıkarıldı / başka çalışma aldı
    bildirimler = shopier.isle(depo, _istemci(isleyici), lambda dis_id: TASARIM)
    assert depo.kayitlar[1]["status"] == "bekliyor"
    assert depo.kayitlar[2]["status"] == "hata" and "yarıda kaldı" in depo.kayitlar[2]["error"]
    assert "yarıda kalmış" in bildirimler[0]


def test_istemci_429da_bir_kez_bekleyip_yineler(monkeypatch):
    monkeypatch.setattr(shopier.time, "sleep", lambda sn: None)
    yanitlar = [httpx.Response(429, headers={"Retry-After": "1"}, json={}), httpx.Response(200, json={"id": 3, "url": "u"})]
    assert _istemci(lambda istek: yanitlar.pop(0)).urun_olustur({"title": "x"})["id"] == 3
    with pytest.raises(shopier.ShopierHatasi, match="kimliği"):
        _istemci(lambda istek: httpx.Response(200, json={})).urun_olustur({"title": "x"})


def test_calistir_anahtar_yoksa_hicbir_sey_yapmaz(monkeypatch, capsys):
    monkeypatch.delenv("SHOPIER_PAT", raising=False)
    assert shopier.calistir() == 0
    assert "SHOPIER_PAT yok" in capsys.readouterr().out
