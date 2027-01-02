"""Baskı maliyeti, önerilen satış fiyatı ve saat başına kazanç tahmini.

TEK FİYAT FORMÜLÜ buradadır (kullanıcı kararı, 2027-01-02): günlük analiz, panelin "Fiyat" sekmesi
(panel/fiyat.js, aynı hesabın tarayıcıdaki karşılığı) ve Shopier fiyatı aynı ayar dosyasını (panel/fiyat.json)
kullanır; tests/test_fiyat_tek.py Python ile panelin aynı sonucu verdiğini denetler.

Kaba bir tahmindir: filament gramı ve baskı süresi MakerWorld'deki P1S profilinden gelir. Etsy/kargo
ücretleri ve işçilik dahil değildir.

Önerilen fiyat önce maliyetten (maliyet × kademeli çarpan, FIYAT_KADEMELERI) hesaplanır. Aynı ürünün
Türkiye'deki satış fiyatları biliniyorsa (e-ticaret araması) piyasaya göre fiyat kullanılır: ortancanın
biraz altı, ama maliyetin en az PIYASA_EN_AZ_KAR_CARPANI katı. Aynı ürün Türkiye'de satılmıyorsa (ya da
yeterli fiyatı yoksa) fiyat maliyetten, yani gram ve baskı süresinden hesaplanır; aynı tipteki farklı
ürünlerin fiyatları fiyata katılmaz (kullanıcı kararı, 2026-12-09: 38 dakikada basılan 21 gramlık fidget
çok parçalı setlerin fiyatına göre 65 yerine 290 TL çıkıyordu).

Fiyat kapısı: piyasa fiyatı bilinen üründe taban (maliyet × PIYASA_EN_AZ_KAR_CARPANI) ve tavan (ortanca ×
PIYASA_FIYAT_ORANI) hesaplanır; taban tavanı aşıyorsa ürün Türkiye'de kârla satılamaz ve listeye girmez
(u["fiyat_kapisi"] = False; ozet.kapi). Aynı ürünün fiyatı iki yerden gelir: e-ticaret araması (market_checks)
ve pazar keşfinde görselle eşleşen çok satan ürün kümesi (kesif.model_kanitlari).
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
    """Fiyatı YUVARLAMA_TL'nin (5 TL) katına yukarı yuvarlar (ör. 83 → 85). Önce kuruşa yuvarlanır: 88 × 1,1 × 0,8
    gibi hesaplardaki küçük kayan nokta fazlası (235,0000001) tam fiyatı bir sonraki 5'e (240) atlatmasın."""
    adim = config.YUVARLAMA_TL
    return int(-(-round(tl, 2) // adim) * adim)


def shopier_fiyati(fiyat: float, kargo: float = 0) -> dict:
    """Shopier'e yazılacak fiyat: kesinti (ve satıcı ödüyorsa kargo) düşünce elde önerilen fiyat kalır."""
    satis = _yuvarla((fiyat + config.SHOPIER_SABIT_TL + kargo) / (1 - config.SHOPIER_KESINTI_ORANI))
    return {"satis": satis, "kesinti": satis * config.SHOPIER_KESINTI_ORANI + config.SHOPIER_SABIT_TL}


def piyasa_fiyati(maliyet: float, medyan: float) -> int:
    return max(_yuvarla(medyan * config.PIYASA_FIYAT_ORANI),
               _yuvarla(maliyet * config.PIYASA_EN_AZ_KAR_CARPANI), config.EN_DUSUK_FIYAT_TL)


def piyasaya_uygula(urunler: list[dict], kayitlar: dict[int, dict],
                    kesif: dict[str, dict] | None = None) -> list[dict]:
    """Piyasa verisi olan ürünlerde önerilen fiyatı ve saatlik kazancı piyasaya göre günceller; ürüne
    'piyasa' ve 'maliyet_fiyati' ekler. Güncellenenleri döndürür. Yalnızca AYNI ürünün en az
    PIYASA_EN_AZ_FIYATLI fiyatı varsa onların ortancası kullanılır; aynı ürün yoksa fiyat maliyetten
    (gram ve süre) kalır, benzer ürünlerin fiyatına bakılmaz. Daha önce piyasaya göre fiyatlanmış bir ürünün
    kaydı artık fiyat vermiyorsa (aynı çalışmada yeniden arandı, fiyatlı ilan azaldı) maliyete göre fiyata
    döner: fiyat, silinmiş bir kayda dayanmasın.

    `kesif` ({model numarası: kanıt}, kesif.model_kanitlari) verilirse, kendi aramasında yeterli fiyatı olmayan
    ürün pazar keşfinde görselle eşleştiği kümenin ortancasıyla fiyatlanır. Piyasa fiyatı olan her üründe
    taban/tavan ve 'fiyat_kapisi' yazılır."""
    guncellenen = []
    for u in urunler:
        o = kayitlar.get(u.get("id"))
        k = (kesif or {}).get(str(u.get("external_id")))
        if k and not (k.get("medyan") and k.get("ilan_sayisi", 0) >= config.PIYASA_EN_AZ_FIYATLI):
            k = None
        if (not o and not k) or u.get("cost_tl") is None or not u.get("print_time_min"):
            continue
        sonuclar = (o or {}).get("results") or []
        maliyet_fiyati = u.get("maliyet_fiyati") or u.get("price_tl")   # ikinci uygulamada ilk fiyat esas alınır
        fiyatlar = pazar.fiyat_kumesi(sonuclar)
        yeni = bilgi = None
        if len(fiyatlar) >= config.PIYASA_EN_AZ_FIYATLI:
            medyan = statistics.median(fiyatlar)
            yeni = piyasa_fiyati(u["cost_tl"], medyan)
            bilgi = {"medyan": round(medyan), "fiyatli": len(fiyatlar), "satis_sonucu": int(o.get("found_count") or 0)}
        elif k:
            medyan = k["medyan"]
            yeni = piyasa_fiyati(u["cost_tl"], medyan)
            bilgi = {"medyan": round(medyan), "fiyatli": k["ilan_sayisi"], "satis_sonucu": k["ilan_sayisi"],
                     "kaynak": k.get("kaynak") or "kesif", "ad": k.get("ad")}
        if bilgi:
            taban, tavan = u["cost_tl"] * config.PIYASA_EN_AZ_KAR_CARPANI, medyan * config.PIYASA_FIYAT_ORANI
            bilgi.update(taban=_yuvarla(taban), tavan=round(tavan))
            u["fiyat_kapisi"] = tavan >= taban
        else:
            u.pop("fiyat_kapisi", None)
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
    if piyasa and not piyasa.get("benzer"):   # "benzer": 2026-12-09'dan önceki kayıtlarda kalmış olabilir
        nereden = (f"pazar keşfindeki {piyasa['fiyatli']} ilanın" if piyasa.get("kaynak") == "kesif"
                   else f"Trendyol'daki {piyasa['fiyatli']} ilanın" if piyasa.get("kaynak") == "trendyol"
                   else f"Türkiye'deki {piyasa['fiyatli']} aynı ürünün")
        fiyat += f" ({nereden} ortancası {piyasa['medyan']} TL'ye göre; maliyete göre {maliyet_fiyati} TL olurdu"
        if piyasa.get("taban") is not None:
            fiyat += f"; taban {piyasa['taban']} TL, tavan {piyasa['tavan']} TL"
            if piyasa["tavan"] < urun["cost_tl"] * config.PIYASA_EN_AZ_KAR_CARPANI:
                fiyat += ": piyasa fiyatı kârlı tabanın altında, fiyat kapısından geçmez"
        fiyat += ")"
    tabla = ""
    if (urun.get("tabla_adedi") or 1) > 1:
        tabla = (f" · parça başına; MakerWorld profili bir tablada {urun['tabla_adedi']} adet basar"
                 + (f" ({analiz.sure_yazi(urun['tabla_suresi_dk'])}, {urun.get('tabla_gram')} g)"
                    if urun.get("tabla_suresi_dk") else ""))
    return (f"~{urun['cost_tl']:.0f} TL maliyet ({urun.get('weight_g')} g filament) · {fiyat} · "
            f"saat başına ~{urun['hourly_profit_tl']:.0f} TL kazanç{tabla}")
