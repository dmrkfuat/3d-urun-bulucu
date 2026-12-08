"""Instagram: gönderi açıklaması (Türkçe metin + etiketler) ve zamanlanmış Reels paylaşımı.

Yalnızca resmi Instagram API'si (Instagram Login ile) kullanılır; şifreyle giriş, tarayıcı
otomasyonu veya resmi olmayan kütüphane yoktur.

Akış:
1. Günlük analiz ilk 10 ürünün her biri için açıklama metni üretir (weekly_picks.instagram_caption);
   Telegram'a ve panele gelir. Bunun için anahtar gerekmez.
2. Sen ürünü basıp videosunu çekersin; panelden videoyu yükleyip saat seçersin
   (Supabase Storage 'instagram' alanı + instagram_posts tablosu).
3. GitHub Actions 15 dakikada bir `python -m urun_bulucu.instagram` çalıştırır: saati gelen video
   ffmpeg ile hazırlanır (9:16, başta kanca yazısı, sonda "DM" kartı; bkz. video_duzenle.py),
   Reels oluşturulur, Instagram videoyu işleyince yayınlanır, ürüne "video" işareti konur ve
   paylaşılan video bağlantısıyla birlikte Telegram'a gönderilir (sonra depodan silinir).

İki tür token desteklenir:
- Instagram türü (IG… ile başlar, "API setup with Instagram login"): graph.instagram.com, 60 gün
  geçerli, haftada bir otomatik yenilenir; yenisi Supabase'teki kapalı gizli_ayarlar tablosunda tutulur.
- Facebook türü (EAA… ile başlar, "API setup with Unified login"): graph.facebook.com, süresi dolmaz,
  yenilenmez; paylaşılacak hesabın kimliği INSTAGRAM_HESAP_ID'den okunur.
"""
from __future__ import annotations

import hashlib
import re
import sys
import tempfile
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Protocol

import httpx

from . import bildirim, config, pazar, video, video_duzenle

# --------------------------------------------------------------------------- açıklama metni
TEMEL_ETIKETLER = ["#3dbaskı", "#3dyazıcı", "#3dprinting", "#elyapımı"]
# Yazıcı/marka ve kaynak site etiketleri açıklamaya girmez.
MAKINE_ETIKETI = re.compile(r"bambu|p1s|p1p|x1c|a1mini|prusa|creality|ender|makerworld", re.IGNORECASE)
KATEGORI_ETIKETLERI = {
    "Fidget ve oyuncak": ["#fidget", "#stresoyuncağı", "#oyuncak"],
    "Eklemli figür": ["#figür", "#eklemlifigür", "#koleksiyon"],
    "Masa ve ofis düzenleyici": ["#masadüzeni", "#ofisdekorasyonu", "#düzenleyici"],
    "Ev dekorasyonu ve saksı": ["#evdekorasyonu", "#dekorasyon", "#saksı"],
    "Hediyelik": ["#hediye", "#hediyelik", "#kişiyeözel"],
    "Telefon ve kablo aksesuarı": ["#telefontutucu", "#masaüstü", "#aksesuar"],
}
# Tek başına anlamsız/çok genel MakerWorld etiketleri.
ETIKET_GURULTU = {"mini", "little", "small", "tiny", "cute", "new", "test", "holiday", "3d", "print",
                  "3d print", "3d printing", "papa noel", "santa claus", "micro", "bad", "good",
                  "collection", "model", "design", "toy", "ams", "noams", "no ams", "no-ams", "multipart",
                  "multi part", "print in place", "printinplace", "multicolor", "multi color", "home"}
KATEGORI_CUMLESI = {
    "Fidget ve oyuncak": "🌀 Elinizden bırakamayacağınız bir stres oyuncağı.",
    "Eklemli figür": "🦎 Her parçası hareketli, masanızın yeni maskotu.",
    "Masa ve ofis düzenleyici": "🗂️ Masanızı toparlamanın en şık yolu.",
    "Ev dekorasyonu ve saksı": "🏡 Evinize küçük ama fark edilen bir dokunuş.",
    "Hediyelik": "🎁 Sevdiklerinize farklı bir hediye.",
    "Telefon ve kablo aksesuarı": "📱 Günlük kullanımda hep elinizin altında.",
}


def _bas_harf(metin: str) -> str:
    """Türkçe büyük harf: 'imkansız vida' → 'İmkansız vida' (str.capitalize 'I' yapar)."""
    if not metin:
        return metin
    ilk = {"i": "İ", "ı": "I"}.get(metin[0], metin[0].upper())
    return ilk + metin[1:]


def baslik(urun: dict) -> str:
    """Türkçe ürün adı + ürün tipi (e-ticaret aramasıyla aynı sözlük, ör. 'Grinch mini figür');
    çevrilemezse modelin kendi adı."""
    ad = (urun.get("name") or "").strip()
    tr = pazar.arama_metni(ad, None, urun.get("tags"))
    tr = re.sub(r"\s*3d baskı$", "", tr or "").strip()
    return _bas_harf(tr) if tr else (ad or "3D baskı model")


def _turkce_etiketler(urun: dict) -> list[str]:
    """MakerWorld etiketleri; sözlükte karşılığı olan yabancı kelimeler Türkçeye çevrilir
    (navidad/xmas/christmas → yılbaşı)."""
    sonuc = []
    for ham in urun.get("tags") or []:
        k = str(ham).strip().lower()
        if k in ETIKET_GURULTU or re.search(r"\d", k):   # sayılı etiketler: christmastree20, xmax2026
            continue
        tr = pazar.CEVIRI.get(k) or pazar.CEVIRI.get(k.rstrip("s"))
        sonuc.append(tr.replace(" ", "") if tr else str(ham))
    return sonuc


def etiketler(urun: dict, en_fazla: int | None = None) -> list[str]:
    en_fazla = min(en_fazla or config.INSTAGRAM_ETIKET_ADET, 30)
    sonuc: list[str] = []
    for e in [*TEMEL_ETIKETLER, *KATEGORI_ETIKETLERI.get(urun.get("category"), []),
              *video.etiketler({**urun, "tags": _turkce_etiketler(urun)}, en_fazla=30)]:
        if e.lower() not in {x.lower() for x in sonuc} and not MAKINE_ETIKETI.search(e):
            sonuc.append(e)
    return sonuc[:en_fazla]


def kanca(urun: dict) -> str:
    """Açıklamanın ilk satırı: baskı süresi veya maliyet geçmeyen ilk video kancası."""
    for k in video.kancalar(urun):
        if not re.search(r"dakika|maliyet", k, re.IGNORECASE):
            return k
    return "3D yazıcıda böyle basılıyor 👀"


def gonderi_metni(urun: dict) -> str:
    """Şablon Instagram açıklaması (Claude yazamazsa): kanca, Türkçe ad, satış çağrısı, etiketler.
    Tasarımcı, baskı süresi ve yazıcı adı yazılmaz."""
    satirlar = [kanca(urun), "", f"✨ {baslik(urun)}"]
    if (urun.get("color_count") or 0) >= 2:
        satirlar.append(f"🎨 {urun['color_count']} renk")
    sezon_notu = (urun.get("score_detail") or {}).get("sezon")
    if sezon_notu:
        satirlar.append(f"{sezon_notu.split(':')[0]} için şimdiden sipariş verebilirsiniz.")
    elif urun.get("category") in KATEGORI_CUMLESI:
        satirlar.append(KATEGORI_CUMLESI[urun["category"]])
    satirlar += ["", "🎨 İstediğiniz renkte basabiliriz."]
    if config.SHOPIER_MAGAZA:
        satirlar += ["🛍️ Sipariş için profilimizdeki linke tıklayabilirsiniz.", "📩 Sorularınız için DM'den yazabilirsiniz."]
    else:
        satirlar.append("📩 Sipariş ve fiyat için DM'den yazabilirsiniz.")
    etiket = " ".join(etiketler(urun))
    govde = "\n".join(satirlar)
    sinir = config.INSTAGRAM_ACIKLAMA_SINIRI - len(etiket) - 2
    return f"{govde[:sinir]}\n\n{etiket}"


def metni_dogrula(metin: str) -> str | None:
    """Instagram sınırlarını aşan açıklama için hata yazısı; uygunsa None."""
    if len(metin) > config.INSTAGRAM_ACIKLAMA_SINIRI:
        return f"açıklama {len(metin)} karakter (en fazla {config.INSTAGRAM_ACIKLAMA_SINIRI})"
    if len(re.findall(r"#\w", metin)) > 30:
        return "açıklamada 30'dan fazla etiket var"
    if len(re.findall(r"@\w", metin)) > 20:
        return "açıklamada 20'den fazla @ var"
    return None


# --------------------------------------------------------------------------- Instagram API
class InstagramHatasi(RuntimeError):
    pass


def facebook_tokeni_mi(token: str) -> bool:
    """Meta'nın Facebook türü token'ları 'EAA' ile başlar (Instagram türü 'IG' ile)."""
    return token.startswith("EAA")


class InstagramIstemci:
    def __init__(self, token: str, client: httpx.Client | None = None, hesap_id: str = "") -> None:
        self.token = token
        self.client = client or httpx.Client(timeout=60)
        self.hesap_id = hesap_id
        self.facebook = facebook_tokeni_mi(token)
        self.api = config.INSTAGRAM_FB_API if self.facebook else config.INSTAGRAM_API

    def _yanit(self, yanit: httpx.Response) -> dict:
        try:
            veri = yanit.json()
        except ValueError:
            veri = {}
        if yanit.status_code != 200 or "error" in veri:
            h = veri.get("error") or {}
            mesaj = h.get("error_user_msg") or h.get("message") or yanit.text[:200]
            raise InstagramHatasi(f"Instagram {yanit.status_code}: {mesaj}")
        return veri

    def _get(self, yol: str, **params) -> dict:
        return self._yanit(self.client.get(f"{self.api}/{yol}",
                                           params={**params, "access_token": self.token}))

    def _post(self, yol: str, **veri) -> dict:
        return self._yanit(self.client.post(f"{self.api}/{yol}",
                                            params={"access_token": self.token}, data=veri))

    def hesap(self) -> dict:
        """{'user_id', 'username'}: paylaşımda kullanılan profesyonel hesap kimliği."""
        if self.facebook:
            # Facebook türü token'da /me Instagram hesabını vermez; kimlik ayardan gelir.
            if not self.hesap_id:
                raise InstagramHatasi("Facebook türü token için INSTAGRAM_HESAP_ID gerekli")
            veri = self._get(self.hesap_id, fields="id,username")
            return {"user_id": veri.get("id") or self.hesap_id, "username": veri.get("username")}
        veri = self._get("me", fields="user_id,username")
        if isinstance(veri.get("data"), list) and veri["data"]:
            veri = veri["data"][0]
        if not veri.get("user_id"):
            raise InstagramHatasi("Hesap kimliği alınamadı (profesyonel hesap mı?)")
        return veri

    def reels_olustur(self, ig_id: str, video_url: str, aciklama: str) -> str:
        veri = self._post(f"{ig_id}/media", media_type="REELS", video_url=video_url,
                          caption=aciklama, share_to_feed="true")
        return str(veri["id"])

    def hikaye_olustur(self, ig_id: str, video_url: str) -> str:
        """Hikâye (24 saat). Instagram hikâye videosunu en çok 60 saniye kabul eder."""
        return str(self._post(f"{ig_id}/media", media_type="STORIES", video_url=video_url)["id"])

    def carousel_ogesi(self, ig_id: str, gorsel_url: str) -> str:
        """Carousel'in bir fotoğrafı (yalnızca JPEG)."""
        return str(self._post(f"{ig_id}/media", image_url=gorsel_url, is_carousel_item="true")["id"])

    def carousel_olustur(self, ig_id: str, cocuklar: list[str], aciklama: str) -> str:
        return str(self._post(f"{ig_id}/media", media_type="CAROUSEL", children=",".join(cocuklar),
                              caption=aciklama)["id"])

    def istatistik(self, medya_id: str, metrikler: list[str]) -> dict:
        """{metrik: sayı}. Desteklenmeyen bir metrik istenirse Instagram hata verir (InstagramHatasi)."""
        veri = self._get(f"{medya_id}/insights", metric=",".join(metrikler))
        sonuc = {}
        for m in veri.get("data") or []:
            deger = ((m.get("values") or [{}])[0].get("value") if m.get("values")
                     else (m.get("total_value") or {}).get("value"))
            if m.get("name") and isinstance(deger, (int, float)):
                sonuc[m["name"]] = int(deger)
        return sonuc

    def kap_durumu(self, kap_id: str) -> tuple[str, str]:
        """(status_code, status): FINISHED, IN_PROGRESS, ERROR, EXPIRED veya PUBLISHED."""
        veri = self._get(kap_id, fields="status_code,status")
        return veri.get("status_code") or "", veri.get("status") or ""

    def yayinla(self, ig_id: str, kap_id: str) -> str:
        return str(self._post(f"{ig_id}/media_publish", creation_id=kap_id)["id"])

    def kalici_baglanti(self, medya_id: str) -> str | None:
        try:
            return self._get(medya_id, fields="permalink").get("permalink")
        except InstagramHatasi:
            return None

    def token_yenile(self) -> tuple[str, int]:
        """Uzun ömürlü token'ı yeniler (en az 24 saatlik olmalı). (yeni token, saniye)."""
        veri = self._yanit(self.client.get(config.INSTAGRAM_TOKEN_API, params={
            "grant_type": "ig_refresh_token", "access_token": self.token}))
        return veri["access_token"], int(veri.get("expires_in") or 0)


# --------------------------------------------------------------------------- depo
class InstagramDepo(Protocol):
    def gizli_oku(self, anahtar: str) -> dict | None: ...
    def gizli_yaz(self, anahtar: str, deger: str, kaynak: str, yenilendi: str) -> None: ...
    def zamani_gelenler(self, simdi: str, limit: int) -> list[dict]: ...
    def islenenler(self) -> list[dict]: ...
    def guncelle(self, gonderi_id: int, alanlar: dict) -> None: ...
    def imzali_url(self, yol: str, saniye: int) -> str: ...
    def video_indir(self, yol: str, hedef: Path) -> None: ...
    def video_yukle(self, yol: str, dosya: Path) -> None: ...
    def video_sil(self, yollar: list[str]) -> None: ...
    def video_isaretle(self, urun_id: int) -> None: ...
    def urun_adi(self, urun_id: int | None) -> str | None: ...
    def paylasilanlar(self, en_erken: str) -> list[dict]: ...
    def yol_kullaniliyor(self, yol: str, haric_id: int) -> bool: ...


class SupabaseInstagramDepo:
    def __init__(self, url: str, key: str) -> None:
        from supabase import create_client

        self.sb = create_client(url, key)

    def gizli_oku(self, anahtar: str) -> dict | None:
        yanit = self.sb.table("gizli_ayarlar").select("*").eq("anahtar", anahtar).execute()
        return yanit.data[0] if yanit.data else None

    def gizli_yaz(self, anahtar: str, deger: str, kaynak: str, yenilendi: str) -> None:
        self.sb.table("gizli_ayarlar").upsert({"anahtar": anahtar, "deger": deger, "kaynak": kaynak,
                                               "yenilendi": yenilendi}, on_conflict="anahtar").execute()

    def zamani_gelenler(self, simdi: str, limit: int) -> list[dict]:
        return list(self.sb.table("instagram_posts").select("*").eq("status", "bekliyor")
                    .lte("scheduled_at", simdi).order("scheduled_at").limit(limit).execute().data)

    def islenenler(self) -> list[dict]:
        return list(self.sb.table("instagram_posts").select("*").eq("status", "isleniyor")
                    .order("scheduled_at").execute().data)

    def guncelle(self, gonderi_id: int, alanlar: dict) -> None:
        self.sb.table("instagram_posts").update({**alanlar, "updated_at": _simdi()}).eq("id", gonderi_id).execute()

    def imzali_url(self, yol: str, saniye: int) -> str:
        yanit = self.sb.storage.from_(config.INSTAGRAM_DEPO).create_signed_url(yol, saniye)
        adres = yanit.get("signedURL") or yanit.get("signedUrl") or yanit.get("signed_url")
        if not adres:
            raise InstagramHatasi(f"Video bağlantısı oluşturulamadı: {yol}")
        return adres

    def video_indir(self, yol: str, hedef: Path) -> None:
        hedef.write_bytes(self.sb.storage.from_(config.INSTAGRAM_DEPO).download(yol))

    def video_yukle(self, yol: str, dosya: Path) -> None:
        self.sb.storage.from_(config.INSTAGRAM_DEPO).upload(
            yol, dosya, {"content-type": "video/mp4", "upsert": "true"})

    def video_sil(self, yollar: list[str]) -> None:
        self.sb.storage.from_(config.INSTAGRAM_DEPO).remove(yollar)

    def video_isaretle(self, urun_id: int) -> None:
        var = self.sb.table("product_marks").select("product_id").eq("product_id", urun_id).execute().data
        if var:
            self.sb.table("product_marks").update({"video": True, "updated_at": _simdi()}).eq("product_id", urun_id).execute()
        else:
            self.sb.table("product_marks").insert({"product_id": urun_id, "video": True}).execute()

    def urun_adi(self, urun_id: int | None) -> str | None:
        if not urun_id:
            return None
        veri = self.sb.table("products").select("name").eq("id", urun_id).execute().data
        return veri[0]["name"] if veri else None

    def paylasilanlar(self, en_erken: str) -> list[dict]:
        """Bu tarihten sonra paylaşılan gönderiler (ürün adı ve kategorisiyle), en yeni önce."""
        return list(self.sb.table("instagram_posts").select("*, products(name, category)")
                    .eq("status", "paylasildi").gte("published_at", en_erken)
                    .order("published_at", desc=True).limit(500).execute().data)

    def yol_kullaniliyor(self, yol: str, haric_id: int) -> bool:
        """Aynı video başka bir bekleyen/işlenen gönderide (ör. Reels + hikâye) kullanılıyor mu."""
        return bool(self.sb.table("instagram_posts").select("id").eq("video_path", yol).neq("id", haric_id)
                    .in_("status", ["bekliyor", "isleniyor"]).limit(1).execute().data)


def _simdi() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _zaman(metin: str | None) -> datetime | None:
    if not metin:
        return None
    try:
        return datetime.fromisoformat(str(metin).replace("Z", "+00:00"))
    except ValueError:
        return None


# --------------------------------------------------------------------------- token
def _ozet(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()[:16]


def token_hazirla(depo: InstagramDepo, ortam_token: str, simdi: datetime,
                  client: httpx.Client | None = None) -> str:
    """Kullanılacak token: GitHub'daki token değişmediyse depodaki (yenilenmiş) token.
    Son yenilemeden INSTAGRAM_TOKEN_YENILEME_GUN geçtiyse yeniler. Token hiç yazdırılmaz.
    Facebook türü token (süresi dolmaz) yenilenmez ve depoya yazılmaz."""
    if facebook_tokeni_mi(ortam_token):
        return ortam_token
    kaynak = _ozet(ortam_token)
    kayit = depo.gizli_oku("instagram_token")
    if kayit and kayit.get("kaynak") == kaynak and kayit.get("deger"):
        token, yenilendi = kayit["deger"], _zaman(kayit.get("yenilendi")) or simdi
    else:
        # Yeni (veya GitHub'da değiştirilmiş) token: yaşı bilinmiyor, bugünden sayılır.
        token, yenilendi = ortam_token, simdi
        depo.gizli_yaz("instagram_token", token, kaynak, simdi.isoformat(timespec="seconds"))
    if simdi - yenilendi >= timedelta(days=config.INSTAGRAM_TOKEN_YENILEME_GUN):
        try:
            yeni, sure = InstagramIstemci(token, client).token_yenile()
            depo.gizli_yaz("instagram_token", yeni, kaynak, simdi.isoformat(timespec="seconds"))
            print(f"Instagram token yenilendi ({sure // 86400} gün geçerli).")
            token = yeni
        except (InstagramHatasi, httpx.HTTPError, KeyError) as e:
            kalan = 60 - (simdi - yenilendi).days
            print(f"UYARI: Instagram token yenilenemedi ({e}); yaklaşık {kalan} gün içinde süresi dolar.")
    return token


# --------------------------------------------------------------------------- video hazırlama
def tur(g: dict) -> str:
    """Gönderi türü: REELS (varsayılan), STORIES veya CAROUSEL."""
    return (g.get("media_type") or "REELS").upper()


def duzenlenecek_mi(g: dict) -> bool:
    return (config.INSTAGRAM_VIDEO_DUZENLE and g.get("video_edit") is not False and tur(g) != "CAROUSEL"
            and bool(g.get("video_path")))


def video_hazirla(depo: InstagramDepo, g: dict,
                  duzenle: Callable[[Path, Path, str], dict] = video_duzenle.duzenle) -> tuple[str, str | None]:
    """Paylaşılacak videonun depodaki yolu ve (varsa) not. Düzenleme olmazsa özgün video kullanılır;
    paylaşım yine yapılır, not Telegram'a yazılır."""
    yol = g["video_path"]
    if not duzenlenecek_mi(g):
        return yol, None
    if not video_duzenle.ffmpeg_yolu():
        return yol, "ffmpeg bulunamadı; video düzenlenmeden paylaşıldı"
    # Panelin ürettiği biçim: {ürün}/{zaman}.mp4; "_k" eki: video zaten kırpılmış (yazıcı köprüsünün timelapse/klibi)
    eslesme = re.fullmatch(r"\d+/\d+(_k)?\.(mp4|mov)", yol or "")
    if not eslesme:
        return yol, "video adı beklenen biçimde değil; video düzenlenmeden paylaşıldı"
    kirpilmis = bool(eslesme.group(1))
    hedef = video_duzenle.hazir_yolu(yol)
    try:
        with tempfile.TemporaryDirectory() as d:
            giris = Path(d) / "giris.video"   # uzantı dosya adından alınmaz
            cikis = Path(d) / "hazir.mp4"
            depo.video_indir(yol, giris)
            if kirpilmis:
                duzenle(giris, cikis, g.get("caption") or "", kirp=False)   # ikinci kez kırpma
            else:
                duzenle(giris, cikis, g.get("caption") or "")
            if cikis.stat().st_size > config.INSTAGRAM_DEPO_SINIRI_MB * 1024 * 1024:
                return yol, "düzenlenen video depolama sınırını aştı; video düzenlenmeden paylaşıldı"
            depo.video_yukle(hedef, cikis)
    except Exception as e:  # noqa: BLE001 — düzenleme olmasa da paylaşım sürsün
        return yol, f"video düzenlenemedi ({str(e)[:150]}); olduğu gibi paylaşıldı"
    return hedef, None


# --------------------------------------------------------------------------- paylaşım
def _bildir(ayarlar: config.Ayarlar, metinler: list[str]) -> None:
    if not (metinler and ayarlar.telegram_token and ayarlar.telegram_chat_id):
        return
    try:
        bildirim.gonder(ayarlar.telegram_token, ayarlar.telegram_chat_id,
                        [{"metot": "sendMessage", "veri": {"text": m, "disable_web_page_preview": True}}
                         for m in metinler])
    except (bildirim.BildirimHatasi, httpx.HTTPError) as e:
        print(f"UYARI: Telegram bildirimi gönderilemedi: {e}")


def _ad(depo: InstagramDepo, g: dict) -> str:
    try:
        return depo.urun_adi(g.get("product_id")) or f"gönderi #{g['id']}"
    except Exception:  # noqa: BLE001 — yalnızca bildirim metni için
        return f"gönderi #{g['id']}"


def isle(depo: InstagramDepo, ig: InstagramIstemci, simdi: datetime,
         bekle: Callable[[float], None] = time.sleep,
         hazirla: Callable[[InstagramDepo, dict], tuple[str, str | None]] = video_hazirla,
         video_gonder: Callable[[Path, str], None] | None = None) -> list[str]:
    """Saati gelen gönderileri başlatır, işlenenleri yayınlar. Telegram metinlerini (HTML) döndürür.
    video_gonder verilirse paylaşılan video bildirim metniyle birlikte ona verilir (Telegram'a yüklenir);
    gönderilen videonun bildirimi ayrıca metin olarak dönmez."""
    bildirimler: list[str] = []
    gelenler = depo.zamani_gelenler(simdi.isoformat(timespec="seconds"), config.INSTAGRAM_CALISMA_BASINA_EN_FAZLA)
    islenen = depo.islenenler()
    if not gelenler and not islenen:
        print("Saati gelen Instagram gönderisi yok.")
        return bildirimler

    def hata(g: dict, mesaj: str) -> None:
        depo.guncelle(g["id"], {"status": "hata", "error": mesaj[:500]})
        bildirimler.append(f"⚠️ Instagram paylaşımı başarısız: <b>{bildirim._e(_ad(depo, g))}</b>\n"
                           f"{bildirim._e(mesaj[:300])}\nPanelde Instagram sekmesinden tekrar deneyebilirsin.")

    try:
        ig_id = str(ig.hesap()["user_id"])
    except (InstagramHatasi, httpx.HTTPError) as e:
        # Token/hesap sorunu: gönderiler hataya alınır ki her 15 dakikada tekrar denenip uyarı yağmasın.
        for g in [*gelenler, *islenen]:
            hata(g, f"Instagram hesabına erişilemedi (token geçersiz veya süresi dolmuş olabilir): {e}")
        return bildirimler

    for g in gelenler:
        sorun = metni_dogrula(g.get("caption") or "")
        if sorun:
            hata(g, sorun)
            continue
        try:
            if tur(g) == "CAROUSEL":
                g["_not"] = None
                yollar = g.get("image_paths") or []
                if not 2 <= len(yollar) <= 10:
                    hata(g, f"carousel 2-10 fotoğraf ister ({len(yollar)} var)")
                    continue
                cocuklar = [ig.carousel_ogesi(ig_id, depo.imzali_url(p, config.INSTAGRAM_IMZALI_URL_SN))
                            for p in yollar]
                kap = ig.carousel_olustur(ig_id, cocuklar, g.get("caption") or "")
            else:
                yol, g["_not"] = hazirla(depo, g)
                adres = depo.imzali_url(yol, config.INSTAGRAM_IMZALI_URL_SN)
                kap = (ig.hikaye_olustur(ig_id, adres) if tur(g) == "STORIES"
                       else ig.reels_olustur(ig_id, adres, g.get("caption") or ""))
        except (InstagramHatasi, httpx.HTTPError) as e:
            hata(g, str(e))
            continue
        except Exception as e:  # noqa: BLE001 — depolama hatası vb.; diğer gönderiler sürsün
            hata(g, f"Video bağlantısı oluşturulamadı: {e}")
            continue
        g.update(status="isleniyor", container_id=kap, attempts=(g.get("attempts") or 0) + 1,
                 updated_at=simdi.isoformat(timespec="seconds"))  # 23 saat sınırı buradan sayılır
        depo.guncelle(g["id"], {"status": "isleniyor", "container_id": kap, "error": None,
                                "attempts": g["attempts"]})
        islenen.append(g)

    bitis = time.monotonic() + config.INSTAGRAM_BEKLEME_SN
    bekleyen = list(islenen)
    while bekleyen:
        sonraki = []
        for g in bekleyen:
            try:
                kod, aciklama = ig.kap_durumu(g["container_id"])
                if kod in ("FINISHED", "PUBLISHED"):
                    medya = ig.yayinla(ig_id, g["container_id"]) if kod == "FINISHED" else g.get("media_id")
                    baglanti = ig.kalici_baglanti(medya) if medya else None
                    depo.guncelle(g["id"], {"status": "paylasildi", "media_id": medya, "permalink": baglanti,
                                            "published_at": _simdi(), "error": None})
                    etiket = {"STORIES": "hikâye olarak", "CAROUSEL": "carousel olarak"}.get(tur(g), "")
                    metin = (f"✅ Instagram'da {etiket + ' ' if etiket else ''}paylaşıldı: "
                             f"<b>{bildirim._e(_ad(depo, g))}</b>"
                             + (f"\n{bildirim._e(baglanti)}" if baglanti else "")
                             + (f"\nℹ️ {bildirim._e(g['_not'])}" if g.get("_not") else ""))
                    # Günlüğe her zaman yazılır (Telegram'a video olarak gittiyse yazılı bildirim listesine girmez)
                    print(f"Paylaşıldı: #{g['id']} {_ad(depo, g)} {baglanti or ''}".rstrip())
                    if not _paylasim_sonrasi(depo, g, metin, video_gonder):
                        bildirimler.append(metin)   # video gönderilemediyse bildirim yazıyla gelir
                elif kod in ("ERROR", "EXPIRED"):
                    hata(g, f"Instagram videoyu işleyemedi ({kod}): {aciklama or 'video biçimini kontrol et'}")
                else:
                    olusturma = _zaman(g.get("updated_at")) or simdi
                    if simdi - olusturma > timedelta(hours=23):
                        hata(g, "Instagram videoyu 23 saatte işleyemedi")
                    else:
                        sonraki.append(g)
            except (InstagramHatasi, httpx.HTTPError) as e:
                hata(g, str(e))
        bekleyen = sonraki
        if bekleyen:
            if time.monotonic() + config.INSTAGRAM_KONTROL_ARALIGI_SN > bitis:
                print(f"{len(bekleyen)} video hâlâ işleniyor; sonraki çalışmada kontrol edilecek.")
                break
            bekle(config.INSTAGRAM_KONTROL_ARALIGI_SN)
    return bildirimler


def _videoyu_gonder(depo: InstagramDepo, g: dict, metin: str, gonder: Callable[[Path, str], None]) -> bool:
    """Paylaşılan videoyu (düzenlenmiş hâli varsa o) depodan indirip gönderir. Başarılıysa True."""
    yollar = [video_duzenle.hazir_yolu(g["video_path"]), g["video_path"]] if duzenlenecek_mi(g) else [g["video_path"]]
    with tempfile.TemporaryDirectory() as d:
        dosya = Path(d) / "paylasilan.mp4"
        for yol in yollar:   # düzenleme başarısız olduysa _hazir dosyası yoktur; özgün video paylaşılmıştır
            try:
                depo.video_indir(yol, dosya)
                break
            except Exception:  # noqa: BLE001
                continue
        else:
            print("UYARI: Paylaşılan video Telegram için indirilemedi.")
            return False
        if dosya.stat().st_size > config.TELEGRAM_VIDEO_SINIRI_MB * 1024 * 1024:
            print("UYARI: Video Telegram sınırından büyük; yalnızca bağlantı gönderilecek.")
            return False
        try:
            gonder(dosya, metin)
        except Exception as e:  # noqa: BLE001 — video gitmezse bildirim yazıyla gider
            print(f"UYARI: Video Telegram'a gönderilemedi: {str(e)[:200]}")
            return False
    return True


def _paylasim_sonrasi(depo: InstagramDepo, g: dict, metin: str = "",
                      video_gonder: Callable[[Path, str], None] | None = None) -> bool:
    """Ürüne 'videosunu çektim' işareti; istenirse video Telegram'a gönderilir; sonra depolamadaki video
    silinir. Hata paylaşımı bozmaz. Video gönderildiyse True."""
    try:
        if g.get("product_id"):
            depo.video_isaretle(g["product_id"])
    except Exception as e:  # noqa: BLE001
        print(f"UYARI: Video işareti konamadı: {e}")
    # Video Telegram'a yalnızca Reels'te gider (aynı videonun hikâyesi tekrar gelmesin).
    gonderildi = bool(video_gonder and config.INSTAGRAM_VIDEOYU_TELEGRAMA_GONDER and tur(g) == "REELS"
                      and _videoyu_gonder(depo, g, metin, video_gonder))
    if config.INSTAGRAM_PAYLASINCA_VIDEOYU_SIL:
        try:
            if tur(g) == "CAROUSEL":
                depo.video_sil(list(g.get("image_paths") or []))
            elif not _baska_gonderide(depo, g):
                depo.video_sil([g["video_path"], video_duzenle.hazir_yolu(g["video_path"])])
        except Exception as e:  # noqa: BLE001
            print(f"UYARI: Video depodan silinemedi: {e}")
    return gonderildi


def _baska_gonderide(depo: InstagramDepo, g: dict) -> bool:
    """Aynı video bekleyen başka bir gönderide (Reels + hikâye) varsa silinmez; sonuncusu siler."""
    kontrol = getattr(depo, "yol_kullaniliyor", None)
    if not kontrol:
        return False
    try:
        return bool(kontrol(g["video_path"], g["id"]))
    except Exception:  # noqa: BLE001 — emin olunamıyorsa silme (sonraki gönderi videosuz kalmasın)
        return True


def ffmpeg_gerekli() -> bool:
    """GitHub Actions'ta ffmpeg kurulsun mu: saati gelmiş, düzenlenecek bir gönderi var mı.
    (Boşuna her 15 dakikada kurulum yapılmasın.) Hata olursa False; asıl adım hatayı bildirir."""
    ayarlar = config.ayarlari_oku()
    if not (config.INSTAGRAM_VIDEO_DUZENLE and ayarlar.instagram_token and ayarlar.supabase_var):
        return False
    try:
        depo = SupabaseInstagramDepo(ayarlar.supabase_url, ayarlar.supabase_key)
        gelenler = depo.zamani_gelenler(_simdi(), config.INSTAGRAM_CALISMA_BASINA_EN_FAZLA)
    except Exception:  # noqa: BLE001
        return False
    return any(duzenlenecek_mi(g) for g in gelenler)


def calistir() -> int:
    ayarlar = config.ayarlari_oku()
    if not ayarlar.instagram_token:
        print("INSTAGRAM_TOKEN yok; Instagram paylaşımı kapalı.")
        return 0
    if not ayarlar.supabase_var:
        print("Instagram paylaşımı için Supabase gerekir (video depolama ve gönderi listesi).")
        return 0
    depo = SupabaseInstagramDepo(ayarlar.supabase_url, ayarlar.supabase_key)
    simdi = datetime.now(timezone.utc)
    video_gonder = None
    if ayarlar.telegram_token and ayarlar.telegram_chat_id:
        def video_gonder(dosya: Path, metin: str) -> None:
            bildirim.video_gonder(ayarlar.telegram_token, ayarlar.telegram_chat_id, dosya, metin)
    try:
        token = token_hazirla(depo, ayarlar.instagram_token, simdi)
        bildirimler = isle(depo, InstagramIstemci(token, hesap_id=ayarlar.instagram_hesap_id), simdi,
                           video_gonder=video_gonder)
    except (InstagramHatasi, httpx.HTTPError) as e:
        print(f"HATA: {e}")
        _bildir(ayarlar, [f"⚠️ Instagram görevi çalışmadı: {bildirim._e(str(e)[:300])}"])
        return 1
    except Exception as e:  # noqa: BLE001 — çoğunlukla SQL güncellemesi çalıştırılmamıştır
        print(f"HATA: {e}\nSupabase'te supabase/guncelleme_2026-11-10_instagram.sql çalıştırıldı mı?")
        return 1
    for m in bildirimler:
        print(re.sub(r"<[^>]+>", "", m))
    _bildir(ayarlar, bildirimler)
    return 0


if __name__ == "__main__":
    for akis in (sys.stdout, sys.stderr):
        try:
            akis.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    if "--ffmpeg-gerekli" in sys.argv:
        print("true" if ffmpeg_gerekli() else "false")
        sys.exit(0)
    sys.exit(calistir())
