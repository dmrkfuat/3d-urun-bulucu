"""Baskı maliyeti, önerilen satış fiyatı ve saat başına kazanç tahmini.

Kaba bir tahmindir: filament gramı ve baskı süresi MakerWorld'deki P1S profilinden gelir,
fiyatlar config.py'deki ayarlardan. Etsy/kargo ücretleri ve işçilik dahil değildir.

Önerilen fiyat önce maliyetten (maliyet × kademeli çarpan, FIYAT_KADEMELERI) hesaplanır. Aynı ürünün
Türkiye'deki satış fiyatları biliniyorsa (e-ticaret araması) piyasaya göre fiyat kullanılır: ortancanın
biraz altı, ama maliyetin en az PIYASA_EN_AZ_KAR_CARPANI katı. Aynı ürünün yeterli fiyatı yoksa aynı tipteki benzer
ürünlerin fiyatlarına bakılır (benzer_fiyati): maliyete göre fiyat benzerlerin ucuz çeyreği ile ortancası
arasında değilse o aralığa çekilir.
"""
from __future__ import annotations

import statistics

from . import analiz, config, pazar


# Gerçek baskılardan öğrenilen düzeltme (siparis.kalibrasyon; günlük analiz başında ayarlanır).
# MakerWorld'ün süre/gram tahmini senin yazıcında sistematik olarak farklıysa maliyet buna göre düzelir.
DUZELTME = {"sure": 1.0, "gram": 1.0}


def hesapla(gram: int | None, dakika: int | None) -> dict | None:
    """{'maliyet_tl', 'fiyat_tl', 'saatlik_kazanc_tl'} döndürür; gram veya süre yoksa None."""
    if not gram or not dakika:
        return None
    gram = gram * DUZELTME.get("gram", 1.0)
    dakika = dakika * DUZELTME.get("sure", 1.0)
    saat = dakika / 60
    filament = gram * (1 + config.FIRE_ORANI) * config.FILAMENT_TL_KG / 1000
    makine = saat * config.SAAT_MALIYETI_TL
    maliyet = filament + makine
    fiyat = max(config.EN_DUSUK_FIYAT_TL, carpanli_fiyat(maliyet))
    fiyat = _yuvarla(fiyat)
    return {
        "maliyet_tl": round(maliyet, 1),
        "fiyat_tl": fiyat,
        "saatlik_kazanc_tl": round((fiyat - maliyet) / saat, 1),
    }


def carpanli_fiyat(maliyet: float) -> float:
    """Maliyetin kademeli çarpanla fiyatı (yuvarlamadan ve en düşük fiyat sınırından önce).

    Her kademe maliyeti kendi üst eşiğine kadar kendi çarpanıyla fiyatlar; en büyüğü alınır. Böylece bir
    eşik geçilince fiyat düşmez, maliyet arttıkça fiyat hiç azalmaz."""
    kademeler = sorted(config.FIYAT_KADEMELERI)
    fiyat = 0.0
    for i, (esik, carpan) in enumerate(kademeler):
        if maliyet < esik:
            break
        ust = kademeler[i + 1][0] if i + 1 < len(kademeler) else maliyet
        fiyat = max(fiyat, carpan * min(maliyet, ust))
    return fiyat


def _yuvarla(tl: float) -> int:
    """Fiyatı 5 TL'nin katına yukarı yuvarlar (ör. 83 → 85). Önce kuruşa yuvarlanır: 88 × 1,1 × 0,8 gibi
    hesaplardaki küçük kayan nokta fazlası (235,0000001) tam fiyatı bir sonraki 5'e (240) atlatmasın."""
    return int(-(-round(tl, 2) // 5) * 5)


def piyasa_fiyati(maliyet: float, medyan: float) -> int:
    return max(_yuvarla(medyan * config.PIYASA_FIYAT_ORANI),
               _yuvarla(maliyet * config.PIYASA_EN_AZ_KAR_CARPANI), config.EN_DUSUK_FIYAT_TL)


def benzer_fiyati(maliyet_fiyati: float, maliyet: float, ceyrek: float, medyan: float) -> int | None:
    """Benzer ürünlerin fiyatlarına göre öneri; maliyete göre fiyat zaten ucuz çeyrek ile ortanca
    arasındaysa None (değişmez). Benzerler boyutça farklı olabildiği için temkinli: yukarı çıkarken ucuz
    çeyreğe, aşağı inerken ortancaya bakılır."""
    taban = max(_yuvarla(maliyet * config.PIYASA_EN_AZ_KAR_CARPANI), config.EN_DUSUK_FIYAT_TL)
    alt = max(_yuvarla(ceyrek * config.PIYASA_FIYAT_ORANI), taban)
    ust = max(_yuvarla(medyan * config.PIYASA_FIYAT_ORANI), taban)
    yeni = alt if alt > maliyet_fiyati else ust if ust < maliyet_fiyati else None
    return None if yeni == maliyet_fiyati else yeni


def piyasaya_uygula(urunler: list[dict], kayitlar: dict[int, dict]) -> list[dict]:
    """Piyasa verisi olan ürünlerde önerilen fiyatı ve saatlik kazancı piyasaya göre günceller; ürüne
    'piyasa' ve 'maliyet_fiyati' ekler. Güncellenenleri döndürür. Aynı ürünün en az PIYASA_EN_AZ_FIYATLI
    fiyatı varsa onların ortancası, yoksa en az PIYASA_EN_AZ_BENZER benzer ürün fiyatı (benzer_fiyati;
    'piyasa' kaydında "benzer": True) kullanılır. Daha önce piyasaya göre fiyatlanmış bir ürünün kaydı
    artık fiyat vermiyorsa (aynı çalışmada yeniden arandı, fiyatlı ilan azaldı) maliyete göre fiyata döner:
    fiyat, silinmiş bir kayda dayanmasın."""
    guncellenen = []
    for u in urunler:
        o = kayitlar.get(u.get("id"))
        if not o or u.get("cost_tl") is None or not u.get("print_time_min"):
            continue
        sonuclar = o.get("results") or []
        maliyet_fiyati = u.get("maliyet_fiyati") or u.get("price_tl")   # ikinci uygulamada ilk fiyat esas alınır
        fiyatlar = pazar.fiyat_kumesi(sonuclar)
        yeni = bilgi = None
        if len(fiyatlar) >= config.PIYASA_EN_AZ_FIYATLI:
            medyan = statistics.median(fiyatlar)
            yeni = piyasa_fiyati(u["cost_tl"], medyan)
            bilgi = {"medyan": round(medyan), "fiyatli": len(fiyatlar), "satis_sonucu": int(o.get("found_count") or 0)}
        elif maliyet_fiyati:
            fiyatlar = pazar.benzer_fiyat_kumesi(sonuclar)
            if len(fiyatlar) >= config.PIYASA_EN_AZ_BENZER:
                medyan = statistics.median(fiyatlar)
                ceyrek = statistics.quantiles(fiyatlar, n=4, method="inclusive")[0]
                yeni = benzer_fiyati(maliyet_fiyati, u["cost_tl"], ceyrek, medyan)
                bilgi = {"medyan": round(medyan), "ceyrek": round(ceyrek), "fiyatli": len(fiyatlar),
                         "satis_sonucu": int(o.get("found_count") or 0), "benzer": True}
        if yeni is None:
            if not u.get("piyasa"):
                continue
            yeni, bilgi = maliyet_fiyati, None   # önceki piyasa fiyatının dayanağı kalmadı
        u["maliyet_fiyati"] = maliyet_fiyati
        u["price_tl"] = yeni
        u["hourly_profit_tl"] = round((u["price_tl"] - u["cost_tl"]) / (u["print_time_min"] / 60), 1)
        if bilgi:
            u["piyasa"] = bilgi
        else:
            u.pop("piyasa", None)
        guncellenen.append(u)
    return guncellenen


def yazi(urun: dict) -> str:
    if urun.get("cost_tl") is None:
        return "hesaplanamadı (filament gramı veya baskı süresi yok)"
    d = urun.get("score_detail") or {}
    piyasa = urun.get("piyasa") or d.get("piyasa_bilgisi")
    maliyet_fiyati = urun.get("maliyet_fiyati") or d.get("maliyet_fiyati")
    fiyat = f"önerilen fiyat ~{urun['price_tl']} TL"
    if piyasa and piyasa.get("benzer"):
        fiyat += (f" (Türkiye'deki {piyasa['fiyatli']} benzer ürüne göre: ucuz çeyrek {piyasa['ceyrek']} TL, "
                  f"ortanca {piyasa['medyan']} TL; maliyete göre {maliyet_fiyati} TL olurdu)")
    elif piyasa:
        fiyat += (f" (Türkiye'deki {piyasa['fiyatli']} aynı ürünün ortancası {piyasa['medyan']} TL'ye göre; "
                  f"maliyete göre {maliyet_fiyati} TL olurdu)")
    tabla = ""
    if (urun.get("tabla_adedi") or 1) > 1:
        tabla = (f" · parça başına; MakerWorld profili bir tablada {urun['tabla_adedi']} adet basar"
                 + (f" ({analiz.sure_yazi(urun['tabla_suresi_dk'])}, {urun.get('tabla_gram')} g)"
                    if urun.get("tabla_suresi_dk") else ""))
    return (f"~{urun['cost_tl']:.0f} TL maliyet ({urun.get('weight_g')} g filament) · {fiyat} · "
            f"saat başına ~{urun['hourly_profit_tl']:.0f} TL kazanç{tabla}")
