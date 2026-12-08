"""Panelden sıraya alınan ürünleri Shopier mağazasına yükler.

Akış:
1. Panelde bir ürünün "Shopier'e yükle" düğmesine basılır; ad, açıklama ve fiyat `shopier_urunler`
   tablosuna 'bekliyor' olarak yazılır (supabase/guncelleme_2026-12-08_shopier.sql).
2. Bu betik (GitHub Actions; `python -m urun_bulucu.shopier`) bekleyenleri sırayla alır, MakerWorld'den
   modelin görsel adreslerini okur ve resmi Shopier REST API'siyle ürünü oluşturur
   (https://developer.shopier.com/reference/post-products). Shopier görselleri kendi sunucusuna kopyalar.
3. Sonuç satıra yazılır: 'yuklendi' (ürün bağlantısıyla) ya da 'hata' (nedeniyle).

Kendiliğinden hiçbir ürün yüklenmez: sıraya yalnızca kullanıcı panelden ekler. SHOPIER_PAT (kişisel erişim
anahtarı) yoksa betik hiçbir şey yapmadan biter. Oluşturulan ürün hemen yayına girer; hesapta ürün
okuma/güncelleme API'si kapalı olabildiği için (403) düzeltmeler Shopier panelinden yapılır. Bu yüzden
sonucu belirsiz kalan bir istek (zaman aşımı) yeniden denenmez, 'hata' olarak bırakılır.
"""
from __future__ import annotations

import re
import sys
import time
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Protocol
from urllib.parse import urlsplit

import httpx

from . import bildirim, config

GORSEL_UZANTI = (".jpg", ".jpeg", ".png", ".bmp")   # Shopier'in kabul ettiği biçimler
GORSEL_SUNUCUSU = "makerworld.bblmw.com"            # küçültme parametresini destekleyen sunucu (Aliyun OSS)
# Küçültülen görsel aynı biçimde kalsın diye biçim açıkça istenir: biçim yazılmazsa ya da "jpg" yazılırsa
# sunucu Shopier'in kabul etmediği WebP döndürür (2026-12-09'da denendi).
KUCUK_BICIM = {".png": "png", ".jpg": "jpeg", ".jpeg": "jpeg"}


class ShopierHatasi(RuntimeError):
    pass


class ShopierIstemci:
    def __init__(self, pat: str, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(timeout=60)
        self._basliklar = {"accept": "application/json", "authorization": f"Bearer {pat}"}

    def _istek(self, yontem: str, yol: str, govde: dict | None = None) -> Any:
        for deneme in range(2):
            yanit = self._client.request(yontem, f"{config.SHOPIER_API}{yol}", json=govde, headers=self._basliklar)
            # 429 yalnızca istek işlenmeden döner (dakikada 200 sınırı); bir kez beklenip yinelenir.
            if yanit.status_code == 429 and deneme == 0:
                time.sleep(min(float(yanit.headers.get("Retry-After", 30)), 60))
                continue
            break
        try:
            veri = yanit.json()
        except ValueError:
            veri = None
        if yanit.status_code >= 400:
            mesaj = (veri or {}).get("message") if isinstance(veri, dict) else None
            raise ShopierHatasi(f"Shopier {yanit.status_code}: {mesaj or yanit.text[:200]}")
        return veri

    def kategoriler(self) -> list[dict]:
        veri = self._istek("GET", "/categories")
        return veri if isinstance(veri, list) else []

    def kategori_olustur(self, ad: str) -> dict:
        return self._istek("POST", "/categories", {"title": ad}) or {}

    def urun_olustur(self, govde: dict) -> dict:
        veri = self._istek("POST", "/products", govde)
        if not isinstance(veri, dict) or not veri.get("id"):
            raise ShopierHatasi("Shopier ürün kimliği döndürmedi; ürün oluşmuş olabilir, Shopier panelinden kontrol et")
        return veri


def gorsel_adresleri(tasarim: dict | None, yedek: str | None = None, en_fazla: int | None = None) -> list[str]:
    """Modelin Shopier'e verilecek görsel adresleri: kapak, sonra tasarımcının görselleri. GIF ve Shopier'in
    desteklemediği biçimler atlanır; hiçbiri yoksa `yedek` (veritabanındaki kapak) kullanılır."""
    en_fazla = config.SHOPIER_GORSEL_EN_FAZLA if en_fazla is None else en_fazla
    t = tasarim or {}
    ek = t.get("designExtension") or {}
    adaylar = [t.get("coverUrl") or t.get("cover")]
    adaylar += [p.get("url") for p in (ek.get("design_pictures") or []) if isinstance(p, dict)]
    adaylar.append(yedek)
    sonuc: list[str] = []
    for u in adaylar:
        if u and u not in sonuc and u.lower().split("?")[0].endswith(GORSEL_UZANTI):
            sonuc.append(u)
    return sonuc[:en_fazla]


def kucuk_gorsel(url: str, genislik: int | None = None) -> str | None:
    """Görselin küçültülmüş hâlinin adresi (en çok `genislik` piksel genişlik, aynı biçim); küçültülemiyorsa None.

    Yalnızca MakerWorld görsel sunucusundaki PNG ve JPG adresleri küçültülebilir. Görsel zaten daha darsa
    sunucu büyütmez, olduğu gibi verir."""
    genislik = config.SHOPIER_GORSEL_GENISLIK if genislik is None else genislik
    parca = urlsplit(url)
    bicim = next((b for uzanti, b in KUCUK_BICIM.items() if parca.path.lower().endswith(uzanti)), None)
    if parca.hostname != GORSEL_SUNUCUSU or parca.query or not bicim:
        return None
    return f"{url}?x-oss-process=image/resize,w_{genislik}/format,{bicim}"


def gorsel_boyutu(url: str, client: httpx.Client | None = None) -> int | None:
    """Görselin bayt cinsinden boyutu (indirmeden, HEAD isteğiyle); öğrenilemezse None.

    Adres dış veridir (MakerWorld yanıtı, veritabanındaki kapak): yalnızca MakerWorld görsel sunucusuna,
    https ile ve yönlendirme izlenmeden sorulur; başka adrese istek atılmaz."""
    parca = urlsplit(url)
    if parca.scheme != "https" or parca.hostname != GORSEL_SUNUCUSU:
        return None
    try:
        yanit = (client or httpx).head(url, timeout=30, follow_redirects=False)
        return int(yanit.headers["content-length"]) if yanit.status_code == 200 else None
    except (httpx.HTTPError, KeyError, ValueError):
        return None


def buyukleri_kucult(gorseller: list[str], boyut_getir: Callable[[str], int | None]) -> list[str]:
    """SHOPIER_GORSEL_EN_BUYUK_MB'tan büyük görsellerin yerine küçültülmüş adreslerini koyar.

    Shopier çok büyük bir görsel yüzünden ürünün tamamını reddeder ("invalid media url"). Küçültülemeyen
    (BMP) ya da küçültülmüşü de sınırı aşan görsel atlanır; boyutu öğrenilemeyen görsele (gorsel_boyutu
    başka sunucudaki adrese sormaz) dokunulmaz. Hepsi atlanacaksa liste olduğu gibi döner: asıl nedeni Shopier'in yanıtı söylesin."""
    sinir = config.SHOPIER_GORSEL_EN_BUYUK_MB * 1024 * 1024
    sonuc: list[str] = []
    for u in gorseller:
        boyut = boyut_getir(u)
        if boyut is None or boyut <= sinir:
            sonuc.append(u)
            continue
        kucuk = kucuk_gorsel(u)
        kucuk_boyut = boyut_getir(kucuk) if kucuk else None
        if kucuk and kucuk_boyut and kucuk_boyut <= sinir:
            sonuc.append(kucuk)
        else:
            print(f"UYARI: görsel çok büyük ({boyut / 1024 / 1024:.0f} MB) ve küçültülemedi, atlandı: {u}")
    return sonuc or list(gorseller)


def urun_govdesi(kayit: dict, gorseller: list[str], kategori_id: str | None = None) -> dict:
    """Shopier 'ürün oluşturma' isteğinin gövdesi."""
    fiyat = float(kayit["price_tl"])
    govde = {
        "title": kayit["title"].strip(),
        "description": (kayit.get("description") or "").strip().replace("\n", config.SHOPIER_SATIR_SONU),
        "type": "physical",
        "media": [{"type": "image", "url": u, "placement": i} for i, u in enumerate(gorseller, start=1)],
        "priceData": {"currency": "TRY", "price": f"{fiyat:.2f}".removesuffix(".00")},
        "stockQuantity": config.SHOPIER_STOK,
        "shippingPayer": kayit.get("shipping_payer") or "buyerPays",
        "customNote": config.SHOPIER_NOT_BASLIGI,
        "dispatchDuration": config.SHOPIER_KARGOYA_TESLIM_GUN,
    }
    if kategori_id:
        govde["categories"] = [{"categoryId": kategori_id}]
    return govde


class ShopierDepo(Protocol):
    def bekleyenler(self, limit: int) -> list[dict]: ...
    def sahiplen(self, kayit_id: int) -> bool: ...
    def takilanlar(self, once: str) -> list[dict]: ...
    def guncelle(self, kayit_id: int, alanlar: dict) -> None: ...
    def urun(self, urun_id: int) -> dict | None: ...


class SupabaseShopierDepo:
    def __init__(self, url: str, key: str) -> None:
        from supabase import create_client

        self.sb = create_client(url, key)

    def bekleyenler(self, limit: int) -> list[dict]:
        return list(self.sb.table("shopier_urunler").select("*").eq("status", "bekliyor")
                    .order("created_at").limit(limit).execute().data)

    def sahiplen(self, kayit_id: int) -> bool:
        """Satırı 'isleniyor' yapar; başka bir çalışma (ya da panelden iptal) araya girdiyse False."""
        yanit = (self.sb.table("shopier_urunler").update({"status": "isleniyor", "updated_at": _simdi()})
                 .eq("id", kayit_id).eq("status", "bekliyor").execute())
        return bool(yanit.data)

    def takilanlar(self, once: str) -> list[dict]:
        return list(self.sb.table("shopier_urunler").select("id, title").eq("status", "isleniyor")
                    .lt("updated_at", once).execute().data)

    def guncelle(self, kayit_id: int, alanlar: dict) -> None:
        self.sb.table("shopier_urunler").update({**alanlar, "updated_at": _simdi()}).eq("id", kayit_id).execute()

    def urun(self, urun_id: int) -> dict | None:
        veri = (self.sb.table("products").select("id, name, external_id, image_url, category")
                .eq("id", urun_id).execute().data)
        return veri[0] if veri else None


def _simdi() -> str:
    return datetime.now(timezone.utc).isoformat()


def _kategori_id(shopier: ShopierIstemci, ad: str | None, onbellek: dict[str, str]) -> str | None:
    """Mağazadaki aynı adlı kategorinin kimliği; yoksa oluşturulur. Kategori sorunu yüklemeyi durdurmaz."""
    if not ad:
        return None
    anahtar = ad.strip().casefold()
    try:
        if not onbellek:
            onbellek.update({(k.get("title") or "").strip().casefold(): k["id"]
                             for k in shopier.kategoriler() if k.get("id")})
        if anahtar not in onbellek:
            yeni = shopier.kategori_olustur(ad.strip())
            if not yeni.get("id"):
                return None
            onbellek[anahtar] = yeni["id"]
        return onbellek[anahtar]
    except (ShopierHatasi, httpx.HTTPError) as e:
        print(f"UYARI: Shopier kategorisi ayarlanamadı ({ad}): {e}")
        return None


def isle(depo: ShopierDepo, shopier: ShopierIstemci, tasarim_getir: Callable[[str], dict],
         limit: int | None = None, boyut_getir: Callable[[str], int | None] | None = None) -> list[str]:
    """Sıradaki ürünleri yükler; Telegram'a gidecek bildirim metinlerini döndürür. `boyut_getir` verilirse
    (gorsel_boyutu) çok büyük görseller küçültülmüş adresleriyle gönderilir."""
    limit = config.SHOPIER_CALISMA_BASINA_EN_FAZLA if limit is None else limit
    bildirimler: list[str] = []
    kategoriler: dict[str, str] = {}
    # Önceki çalışma yarıda kesildiyse (ürün oluşmuş da olabilir) kayıt sonsuza dek 'isleniyor' kalmasın.
    esik = (datetime.now(timezone.utc) - timedelta(minutes=config.SHOPIER_TAKILMA_DK)).isoformat()
    for kayit in depo.takilanlar(esik):
        depo.guncelle(kayit["id"], {"status": "hata", "error": "yükleme yarıda kaldı; ürün oluşmuş olabilir, "
                                                                "Shopier panelinden kontrol et"})
        bildirimler.append(f"⚠️ Shopier yüklemesi yarıda kalmış: {bildirim._e(kayit.get('title') or '')}")
    for kayit in depo.bekleyenler(limit):
        if not depo.sahiplen(kayit["id"]):
            continue
        ad = bildirim._e(kayit.get("title") or "")
        try:
            urun = depo.urun(kayit["product_id"]) or {}
            tasarim = None
            if urun.get("external_id"):
                try:
                    tasarim = tasarim_getir(str(urun["external_id"]))
                except Exception as e:  # noqa: BLE001 — görseller için kapak yedeği var
                    print(f"UYARI: MakerWorld görselleri okunamadı ({kayit.get('title')}): {e}")
            gorseller = gorsel_adresleri(tasarim, yedek=urun.get("image_url"))
            if not gorseller:
                raise ShopierHatasi("yüklenebilecek görsel bulunamadı (jpg, png ya da bmp gerekir)")
            if boyut_getir:
                gorseller = buyukleri_kucult(gorseller, boyut_getir)
            govde = urun_govdesi(kayit, gorseller, _kategori_id(shopier, kayit.get("category"), kategoriler))
            sonuc = shopier.urun_olustur(govde)
        except ShopierHatasi as e:
            depo.guncelle(kayit["id"], {"status": "hata", "error": str(e)[:500]})
            bildirimler.append(f"⚠️ Shopier'e yüklenemedi: {ad}\n{bildirim._e(str(e)[:300])}")
            continue
        except (httpx.TimeoutException, httpx.NetworkError, httpx.ProtocolError) as e:
            # İstek Shopier'e ulaşmış olabilir: aynı ürün iki kez açılmasın diye yeniden denenmez.
            mesaj = f"bağlantı sorunu ({type(e).__name__}); ürün oluşmuş olabilir, Shopier panelinden kontrol et"
            depo.guncelle(kayit["id"], {"status": "hata", "error": mesaj})
            bildirimler.append(f"⚠️ Shopier yüklemesi belirsiz: {ad}\n{mesaj}")
            continue
        depo.guncelle(kayit["id"], {"status": "yuklendi", "error": None, "shopier_id": str(sonuc["id"]),
                                    "shopier_url": sonuc.get("url"), "uploaded_at": _simdi()})
        bildirimler.append(f"🛍️ Shopier'e yüklendi: {ad}\n{sonuc.get('url') or ''}".strip())
    return bildirimler


def calistir() -> int:
    ayarlar = config.ayarlari_oku()
    if not ayarlar.shopier_pat:
        print("SHOPIER_PAT yok; Shopier yüklemesi kapalı.")
        return 0
    if not ayarlar.supabase_var:
        print("Shopier yüklemesi için Supabase gerekir (yükleme sırası).")
        return 0
    from .kaynaklar.makerworld import MakerWorldKaynak

    depo = SupabaseShopierDepo(ayarlar.supabase_url, ayarlar.supabase_key)
    try:
        bildirimler = isle(depo, ShopierIstemci(ayarlar.shopier_pat), MakerWorldKaynak().detay,
                           boyut_getir=gorsel_boyutu)
    except Exception as e:  # noqa: BLE001 — çoğunlukla SQL güncellemesi çalıştırılmamıştır
        if "shopier_urunler" in str(e) and "PGRST205" in str(e):
            # Tablo henüz kurulmamış: sıra da olamaz. Aynı iş akışındaki Instagram adımını başarısız göstermesin.
            print("UYARI: shopier_urunler tablosu yok; Supabase'te supabase/guncelleme_2026-12-08_shopier.sql "
                  "çalıştırılınca Shopier yüklemesi açılır.")
            return 0
        print(f"HATA: {e}\nSupabase'te supabase/guncelleme_2026-12-08_shopier.sql çalıştırıldı mı?")
        return 1
    if not bildirimler:
        print("Shopier: sırada ürün yok.")
    for m in bildirimler:
        print(re.sub(r"<[^>]+>", "", m))
    if bildirimler and ayarlar.telegram_token and ayarlar.telegram_chat_id:
        try:
            bildirim.gonder(ayarlar.telegram_token, ayarlar.telegram_chat_id,
                            [{"metot": "sendMessage", "veri": {"text": m, "disable_web_page_preview": True}}
                             for m in bildirimler])
        except (bildirim.BildirimHatasi, httpx.HTTPError) as e:
            print(f"UYARI: Telegram bildirimi gönderilemedi: {e}")
    return 0


if __name__ == "__main__":
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    sys.exit(calistir())
