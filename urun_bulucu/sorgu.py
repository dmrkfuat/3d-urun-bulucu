"""Elle model sorgusu: "bu ürünün ücretsiz modeli var mı, kaça satarım?"

Müşteri bir ürün sorduğunda panelin Fiyat sekmesinden ürün adı (Türkçe ya da İngilizce) yazılır; sorgu
`model_sorgulari` tablosuna 'bekliyor' olarak düşer. Bu modül sıradakileri cevaplar:

1. MakerWorld'de ücretsiz, basılabilir modeller aranır (en çok SORGU_MODEL_ADET). Adı aranan kelimelerin
   hepsini içeren model "isim" eşleşmesidir; diğerleri "benzer" olarak, yalnızca fikir vermesi için gelir.
2. Her modelin P1S profilinden gram ve süre okunur; maliyet ve fiyat günlük analizle aynı tek formülden çıkar.
3. Türkiye'deki 3D baskı satış ilanları aranır (Google Alışveriş; 1 arama hakkı). "isim" eşleşmesi olan
   modelle aynı ürünün en az PIYASA_EN_AZ_FIYATLI fiyatlı ilanı varsa taban/tavan ve piyasa fiyatı da verilir.

Çalıştıran: Instagram görevi (her çalışmada, sıra boşsa istek atmaz) ve açıksa yazıcı köprüsü (20 saniyede bir).
Elle: `python -m urun_bulucu.sorgu "kedi saksı"` sonucu ekrana yazar, tabloya dokunmaz.
"""
from __future__ import annotations

import json
import re
import statistics
import sys
from datetime import datetime, timedelta, timezone

import httpx

from . import config, kesif, maliyet, marka, pazar
from .kaynaklar import makerworld as mw

TR_HARF = re.compile(r"[çğıöşüÇĞİÖŞÜ]")
KATEGORI = "Elle sorgu"


def temizle(metin: str | None) -> str:
    return re.sub(r"\s+", " ", str(metin or "")).strip()[: config.SORGU_UZUNLUK]


def turkce_mi(metin: str) -> bool:
    """Türkçe harf ya da sözlükte Türkçe karşılığı bilinen bir kelime varsa Türkçe sayılır."""
    if TR_HARF.search(metin):
        return True
    sozluk = kesif._tr_en()
    return any(k in sozluk or kesif._kok(k) in sozluk for k in kesif.kelimeler(metin))


def makerworld_sorgusu(metin: str) -> tuple[str | None, list[str]]:
    """(MakerWorld'de aranacak İngilizce metin, model adında aranacak İngilizce kelimeler). Türkçe yazılıp hiçbir
    kelimesi çevrilemeyen ad için (None, [])."""
    kel = kesif.kelimeler(metin)
    ayirt, genel = kesif.ingilizce_kelimeler(kel)
    ayirt = ayirt + genel if ayirt else []   # "cat" + "planter": model adında ikisi de geçmeli
    sorgu = kesif.ingilizce_sorgu(kel, en_fazla=4)
    if not sorgu and not turkce_mi(metin):
        sorgu = " ".join(re.findall(r"[a-z0-9]+", metin.lower())[:5]) or None
    return sorgu, ayirt


def model_ozeti(u: dict, eslesme: str) -> dict:
    return {**{a: u.get(a) for a in ("external_id", "name", "url", "image_url", "creator", "downloads", "likes",
                                     "print_time_min", "weight_g", "color_count", "cost_tl", "price_tl",
                                     "hourly_profit_tl", "license", "lisans_sinifi")},
            "eslesme": eslesme, "marka": marka.bul(u.get("name")) or None}


def modelleri_bul(kaynak: mw.MakerWorldKaynak, metin: str) -> tuple[str | None, list[dict]]:
    """(aranan İngilizce metin, model özetleri). İsimle uyanlar önce, sonra en çok indirilen benzerler."""
    sorgu, ayirt = makerworld_sorgusu(metin)
    if not sorgu:
        return None, []
    ucretsiz = [h for h in kaynak.ara(sorgu, adet=30, gun=None) if h.get("id") and not mw._atlanacak(h)]
    uyan = [h for h in ucretsiz if ayirt and kesif.isim_uyar(h.get("title"), ayirt)]
    uyan_idler = {h["id"] for h in uyan}
    sirali = [(h, "isim") for h in uyan] + [(h, "benzer") for h in ucretsiz if h["id"] not in uyan_idler]
    modeller: list[dict] = []
    for hit, tur in sirali:
        if len(modeller) >= config.SORGU_MODEL_ADET:
            break
        try:
            tasarim = kaynak.detay(hit["id"])
        except (mw.MakerWorldHatasi, httpx.HTTPError):
            continue
        if not isinstance(tasarim, dict) or not tasarim.get("id") or mw._atlanacak(tasarim):
            continue
        modeller.append(model_ozeti(mw.urune_cevir(tasarim, KATEGORI), tur))
    return sorgu, modeller


def turkiye_sorgusu(metin: str) -> str:
    if turkce_mi(metin):
        return metin if re.search(r"3\s?d|bask[ıi]", metin.lower()) else f"{metin} 3d baskı"
    return pazar.arama_metni(metin, None, None) or f"{metin} 3d baskı"


def ilanlari_bul(metin: str, model_adi: str | None, ayarlar: config.Ayarlar,
                 client: httpx.Client | None = None) -> tuple[str | None, list[dict]]:
    """(aranan Türkçe metin, 3D baskı satış ilanları). `model_adi` verilirse ilanlar aynı ürün kurallarıyla
    işaretlenir ('birebir'). Arama anahtarı yoksa (None, [])."""
    if not (ayarlar.serper_key or ayarlar.serpapi_key):
        return None, []
    sorgu = turkiye_sorgusu(metin)
    if ayarlar.serper_key:
        yanit = pazar.serper_alisveris(ayarlar.serper_key, {"q": sorgu, "gl": "tr", "hl": "tr"}, client)
    else:
        yanit = pazar.alisveris_ara(ayarlar.serpapi_key, sorgu, client)
    sonuclar = pazar.alisveris_sonuclari(yanit)
    if model_adi:
        sonuclar = pazar.isaretle(sonuclar, model_adi, sorgu)
    return sorgu, sonuclar


def piyasa_ozeti(ilanlar: list[dict]) -> dict:
    """İlan sayıları ve ortancalar: 'ayni' aynı ürün sayılanlar (fiyata girer), 'ilan' ilgili bütün ilanlar."""
    ilgili = [r for r in ilanlar if r.get("ilgili") is not False]
    ayni = pazar.fiyat_kumesi(ilanlar)
    hepsi = pazar._kirp([r["price"] for r in ilgili if r.get("price") is not None])
    return {"ilan": len(ilgili), "ayni": sum(1 for r in ilanlar if r.get("birebir")),
            "ayni_fiyatli": len(ayni),
            "medyan_ayni": round(statistics.median(ayni)) if len(ayni) >= config.PIYASA_EN_AZ_FIYATLI else None,
            "medyan_ilan": round(statistics.median(hepsi)) if hepsi else None}


def fiyatla(model: dict, piyasa: dict) -> None:
    """'isim' eşleşmeli modele piyasa fiyatını ekler: taban, tavan, önerilen fiyat ve fiyat kapısı."""
    medyan = piyasa.get("medyan_ayni")
    if model.get("eslesme") != "isim" or not medyan or model.get("cost_tl") is None:
        return
    taban, tavan = model["cost_tl"] * config.PIYASA_EN_AZ_KAR_CARPANI, medyan * config.PIYASA_FIYAT_ORANI
    model.update(taban_tl=maliyet._yuvarla(taban), tavan_tl=round(tavan),
                 piyasa_fiyati_tl=maliyet.piyasa_fiyati(model["cost_tl"], medyan), fiyat_kapisi=tavan >= taban)


def cevapla(metin: str, kaynak: mw.MakerWorldKaynak, ayarlar: config.Ayarlar,
            client: httpx.Client | None = None) -> dict:
    """Sorgunun cevabı: modeller, Türkiye ilanları, piyasa özeti ve notlar. Bir adım hata verirse diğeri yine
    döner; hata 'notlar'a yazılır."""
    metin = temizle(metin)
    notlar: list[str] = []
    mw_sorgu, modeller = None, []
    try:
        mw_sorgu, modeller = modelleri_bul(kaynak, metin)
        if not mw_sorgu:
            notlar.append("Ad İngilizceye çevrilemedi; MakerWorld'de aramak için ürünün İngilizce adını yaz.")
        elif not modeller:
            notlar.append(f"MakerWorld'de \"{mw_sorgu}\" için ücretsiz, basılabilir model bulunamadı.")
        elif all(m["eslesme"] != "isim" for m in modeller):
            notlar.append("Adı tam uyan model yok; gösterilenler aynı aramanın en çok indirilen benzerleri.")
    except (mw.MakerWorldHatasi, httpx.HTTPError) as e:
        notlar.append(f"MakerWorld araması yapılamadı: {str(e)[:150]}")
    isimli = next((m for m in modeller if m["eslesme"] == "isim"), None)
    tr_sorgu, ilanlar = None, []
    try:
        tr_sorgu, ilanlar = ilanlari_bul(metin, isimli["name"] if isimli else None, ayarlar, client)
        if tr_sorgu is None:
            notlar.append("Türkiye ilanları aranmadı: arama anahtarı (SERPER_KEY ya da SERPAPI_KEY) yok.")
    except (pazar.PazarHatasi, httpx.HTTPError) as e:
        notlar.append(f"Türkiye ilanları aranamadı: {str(e)[:150]}")
    piyasa = piyasa_ozeti(ilanlar)
    for m in modeller:
        fiyatla(m, piyasa)
    ilanlar = sorted((r for r in ilanlar if r.get("ilgili") is not False),
                     key=lambda r: (not r.get("birebir"), r.get("price") is None, r.get("price") or 0))
    return {"sorgu": metin, "mw_sorgu": mw_sorgu, "tr_sorgu": tr_sorgu, "modeller": modeller,
            "ilanlar": [{a: r.get(a) for a in ("site", "title", "link", "price", "birebir")}
                        for r in ilanlar[: config.SORGU_ILAN_ADET]],
            "piyasa": piyasa, "notlar": notlar}


# ------------------------------------------------------------------ sıra (Supabase)
def _simdi() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def bekleyenler(sb, simdi: datetime | None = None) -> list[dict]:
    """Sıradaki sorgular (eskiden yeniye). Yarıda kalmış ('isleniyor', 10 dakikadan eski) sorgular da alınır."""
    simdi = simdi or datetime.now(timezone.utc)
    eski = (simdi - timedelta(minutes=10)).isoformat(timespec="seconds")
    satirlar = (sb.table("model_sorgulari").select("id, sorgu, durum, guncellendi")
                .in_("durum", ["bekliyor", "isleniyor"]).order("id").limit(50).execute().data) or []
    return [s for s in satirlar if s["durum"] == "bekliyor" or str(s.get("guncellendi") or "") < eski
            ][: config.SORGU_CALISMA_BASINA]


def bekleyenleri_isle(sb, kaynak: mw.MakerWorldKaynak | None, ayarlar: config.Ayarlar,
                      client: httpx.Client | None = None) -> int:
    """Sıradaki sorguları cevaplar ve sonucu yazar; cevaplanan sayısı. Sıra boşsa dış istek atılmaz."""
    sira = bekleyenler(sb)
    adet = 0
    for s in sira:
        kaynak = kaynak or mw.MakerWorldKaynak()
        sb.table("model_sorgulari").update({"durum": "isleniyor", "guncellendi": _simdi()}).eq("id", s["id"]).execute()
        try:
            alanlar = {"durum": "tamam", "sonuc": cevapla(s["sorgu"], kaynak, ayarlar, client), "hata": None}
        except Exception as e:  # noqa: BLE001 — bir sorgunun hatası sırayı durdurmaz
            alanlar = {"durum": "hata", "hata": str(e)[:300]}
        sb.table("model_sorgulari").update({**alanlar, "guncellendi": _simdi()}).eq("id", s["id"]).execute()
        adet += 1
    return adet


def yazi(c: dict) -> str:
    """Komut satırı için okunur özet."""
    s = [f"Sorgu: {c['sorgu']}  (MakerWorld: {c['mw_sorgu'] or '-'} · Türkiye: {c['tr_sorgu'] or '-'})"]
    for m in c["modeller"]:
        fiyat = f"~{m['price_tl']} TL" if m.get("price_tl") is not None else "fiyat hesaplanamadı"
        if m.get("piyasa_fiyati_tl") is not None:
            fiyat += f" · piyasaya göre {m['piyasa_fiyati_tl']} TL (taban {m['taban_tl']}, tavan {m['tavan_tl']})"
        s.append(f"- [{m['eslesme']}] {m['name']} · {m.get('weight_g') or '?'} g, {m.get('print_time_min') or '?'} dk · "
                 f"{fiyat} · lisans: {m.get('lisans_sinifi')}" + (f" · marka: {', '.join(m['marka'])}" if m.get("marka") else "")
                 + f"\n  {m['url']}")
    p = c["piyasa"]
    s.append(f"Türkiye: {p['ilan']} ilan ({p['ayni']} aynı ürün)"
             + (f", aynı ürün ortancası {p['medyan_ayni']} TL" if p.get("medyan_ayni") else "")
             + (f", bütün ilanların ortancası {p['medyan_ilan']} TL" if p.get("medyan_ilan") else ""))
    for r in c["ilanlar"]:
        s.append(f"  · {r['site']}: {r['title']} — {r['price'] if r.get('price') is not None else '?'} TL"
                 + (" (aynı ürün)" if r.get("birebir") else ""))
    return "\n".join(s + [f"Not: {n}" for n in c["notlar"]])


def ana(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    ayarlar = config.ayarlari_oku()
    if argv:
        c = cevapla(" ".join(a for a in argv if a != "--json"), mw.MakerWorldKaynak(), ayarlar)
        print(json.dumps(c, ensure_ascii=False, indent=2) if "--json" in argv else yazi(c))
        return 0
    if not ayarlar.supabase_var:
        print("Model sorguları: Supabase ayarlı değil; atlandı.")
        return 0
    from supabase import create_client

    try:
        adet = bekleyenleri_isle(create_client(ayarlar.supabase_url, ayarlar.supabase_key), None, ayarlar)
    except Exception as e:  # noqa: BLE001 — tablo yoksa görev hata vermesin
        print(f"Model sorguları atlandı ({str(e)[:150]}). Supabase'te "
              "supabase/guncelleme_2027-01-03_model_sorgusu.sql çalıştırıldı mı?")
        return 0
    print(f"Model sorguları: {adet} sorgu cevaplandı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(ana())
