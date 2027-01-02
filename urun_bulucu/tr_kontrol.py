"""Talep kapısı (Türkiye pazar kontrolü): ürün Türkiye'de satılıyor mu?

config.TALEP_KAPISI_HEPSI açıkken (varsayılan) kanıt bütün ürünlerde aranır; kapalıyken yalnızca aşağıda
anlatıldığı gibi kategorilerimiz dışındaki ürünlerde. Kanıt üç yerden gelebilir: senin satışın, pazar keşfinde
görselle eşleşen çok satan ürün (kesif.model_kanitlari; arama harcamaz) ya da buradaki arama.

Kategorilerimiz (config.KATEGORILER) Türkiye'de satıldığı bilinen ürün tipleri. Onların dışından gelen
ürünler (MakerWorld'ün anahtar kelimesiz aramasından "Diğer · …" ve kategorimize uymayan trend modelleri;
ürün sözlüğünde "genel" işaretli) ancak Türkiye'de 3D BASKI benzerleri satışta bulunursa listeye girer.

Kontrol: Google Alışveriş (Türkiye, TL) "<Türkçe ad> <ürün tipi> 3d baskı" araması, ürün başına 1 arama;
az ilan çıkarsa Serper ile Trendyol / Hepsiburada / Amazon TR site araması da yapılır (pazar.site_ara).
Sonuç pazar.alisveris_sonuclari ile süzülür (yalnızca 3D baskı, Türk pazar yerleri ve bağımsız 3D baskı
mağazaları; dijital dosya ve yurt dışı pazar yerleri sayılmaz). En az TR_KONTROL_EN_AZ_ILAN satış ilanı
(aynı ürün ya da aynı tipte benzer ürün) varsa "Türkiye'de satılıyor" sayılır.

Sonuç e-ticaret kaydına (market_checks) yazılır: piyasa fiyatı ve bonusu da bundan hesaplanır, panelde
görünür ve TR_KONTROL_YENILEME_GUN gün boyunca tekrar aranmaz. Daha önce yapılmış tam e-ticaret araması
(Lens + Alışveriş) da aynı şekilde kullanılır.

Bütçe: SERPER_KEY varsa Serper ile (SerpApi aylık kotası harcanmaz); yoksa SerpApi'nin o günkü payının
üçte biri. Arama yapılamayan ürün o gün listeye girmez (kontrol şart). Daha önce sattığın ürün kontrolsüz
geçer: Türkiye'de satıldığı zaten belli.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import httpx

from . import config, kota, pazar


def gerekli_mi(u: dict) -> bool:
    return bool(config.TALEP_KAPISI_HEPSI or u.get("genel"))


def _kesif(u: dict, kesif: dict[str, dict] | None) -> dict | None:
    """Ürünün pazar keşfindeki ya da Trendyol'daki kanıtı: görselle eşleşen, yeterli ilanı olan küme ya da
    değerlendirmesi artan (satılan) Trendyol ürünü."""
    k = (kesif or {}).get(str(u.get("external_id")))
    return k if k and (k["ilan_sayisi"] >= config.TR_KONTROL_EN_AZ_ILAN or k.get("artan")) else None


def ilan_sayisi(o: dict | None) -> int:
    """Kayıttaki Türkiye satış ilanları (sosyal medya hariç; aynı ürün ve aynı tipte benzer ürünler).
    Ürünle ilgisiz çıkan ilanlar (pazar.isaretle → ilgili=False: 3D yazıcı, alakasız ürün) sayılmaz."""
    return sum(1 for r in (o or {}).get("results") or []
               if r.get("kaynak") != "sosyal" and r.get("ilgili") is not False)


def taze_mi(o: dict | None, simdi: datetime | None = None) -> bool:
    if not pazar.gecerli_mi(o):
        return False
    simdi = simdi or datetime.now(timezone.utc)
    try:
        return pazar._zaman(o["checked_at"]) >= simdi - timedelta(days=config.TR_KONTROL_YENILEME_GUN)
    except (KeyError, TypeError, ValueError):
        return False


def _satildi(u: dict, satis_ozeti: dict | None) -> int:
    return int(((satis_ozeti or {}).get("urun") or {}).get(u.get("id"), 0) or 0)


def aranacaklar(urunler: list[dict], kayitlar: dict[int, dict], adet: int,
                satis_ozeti: dict | None = None, simdi: datetime | None = None,
                kesif: dict[str, dict] | None = None) -> list[dict]:
    """Kontrol gereken, taze kaydı olmayan ürünler; en çok `adet`. Sıra: hiç kaydı olmayanlar, kategori dışı
    ürünler (kanıtsız hiç giremezler), trend listesindekiler, sonra en çok indirilen.
    Kaydı taze ama arama metni değişmiş ya da eksik aranmış ürünler de aranır (pazar.yeniden_aranmali),
    kaydı olmayanlardan sonra. Satılmış ya da pazar keşfinde kanıtı olan ürün aranmaz."""
    def taze(u: dict) -> bool:
        return taze_mi(kayitlar.get(u["id"]), simdi)

    adaylar = [u for u in urunler if gerekli_mi(u) and u.get("id") is not None and u.get("name")
               and not _satildi(u, satis_ozeti) and not _kesif(u, kesif)
               and (not taze(u) or pazar.yeniden_aranmali(kayitlar.get(u["id"]), u))]
    adaylar.sort(key=lambda u: (taze(u), not u.get("genel"), u.get("trend_rank") is None,
                                -(u.get("downloads") or 0)))
    return adaylar[:max(0, adet)]


def ara(urun: dict, serper_key: str = "", serpapi_key: str = "",
        client: httpx.Client | None = None) -> tuple[list[dict], str | None]:
    sorgu = pazar.arama_metni(urun.get("name"), None, urun.get("tags"))
    if not sorgu:
        return [], None
    if serper_key:
        yanit = pazar.serper_alisveris(serper_key, {"q": sorgu, "gl": "tr", "hl": "tr"}, client)
    else:
        yanit = pazar.alisveris_ara(serpapi_key, sorgu, client)
    sonuclar = pazar.alisveris_sonuclari(yanit)
    # Alışveriş az ilan bulduysa Trendyol / Hepsiburada / Amazon TR ürün sayfalarında da bakılır (+1 kredi).
    if (serper_key and config.PAZAR_SITE_ARAMA
            and pazar.ilgili_sayisi(sonuclar, urun.get("name"), sorgu) < config.TR_KONTROL_EN_AZ_ILAN):
        sonuclar = pazar.birlestir(sonuclar, pazar.site_sonuclari(pazar.site_ara(serper_key, sorgu, client)),
                                   en_fazla=20)
    return sonuclar, sorgu


def butce(ayarlar: config.Ayarlar, bugun: date, client: httpx.Client | None = None) -> tuple[int, str]:
    """(bugün en çok kaç ürün, hangi servis)."""
    if ayarlar.serper_key:
        return config.TR_KONTROL_GUNLUK, "Serper"
    if ayarlar.serpapi_key:
        kalan = pazar.kalan_hak(ayarlar.serpapi_key, client)
        return min(config.TR_KONTROL_GUNLUK, kota.gunluk_arama(kalan, bugun) // 3), "SerpApi"
    return 0, "anahtar yok"


def isaretle(urunler: list[dict], kayitlar: dict[int, dict], satis_ozeti: dict | None = None,
             kesif: dict[str, dict] | None = None) -> None:
    """Kontrol gereken ürünlere 'tr_satista' (True/False/None) ve 'tr_kontrol' (açıklama) yazar."""
    for u in urunler:
        if not gerekli_mi(u):
            continue
        adet = _satildi(u, satis_ozeti)
        o = kayitlar.get(u.get("id"))
        k = _kesif(u, kesif)
        if adet:
            u["tr_satista"], u["tr_kontrol"] = True, f"Türkiye'de satılıyor (sen {adet} adet sattın)"
        elif k and not (pazar.gecerli_mi(o) and ilan_sayisi(o) >= config.TR_KONTROL_EN_AZ_ILAN):
            u["tr_satista"] = True
            if k.get("kaynak") == "trendyol":
                u["tr_kontrol"] = (f"Trendyol'da satılıyor: \"{k['ad']}\" {k['ilan_sayisi']} ilan"
                                   + (f", izlenen sürede +{k['artan']} değerlendirme" if k.get("artan") else ""))
            else:
                u["tr_kontrol"] = f"Türkiye'de çok satanlarda: \"{k['ad']}\" {k['ilan_sayisi']} ilan (pazar keşfi)"
        elif pazar.gecerli_mi(o):
            n = ilan_sayisi(o)
            u["tr_satista"] = n >= config.TR_KONTROL_EN_AZ_ILAN
            u["tr_kontrol"] = (f"Türkiye'de {n} adet 3D baskı satış ilanı var" if u["tr_satista"] else
                               f"Türkiye'de 3D baskı satışı yok/az ({n} ilan); listeye alınmadı")
        elif u.get("genel"):
            u["tr_satista"], u["tr_kontrol"] = None, "Türkiye pazarı kontrol edilemedi; listeye alınmadı"
        else:
            u["tr_satista"], u["tr_kontrol"] = None, "Türkiye'de talep kanıtı henüz aranmadı"


def calistir(depo, urunler: list[dict], kayitlar: dict[int, dict], ayarlar: config.Ayarlar, bugun: date,
             satis_ozeti: dict | None = None, client: httpx.Client | None = None,
             kesif: dict[str, dict] | None = None) -> dict[int, dict]:
    """Taze kaydı olmayan, kontrol gereken ürünleri arar, kaydeder, `kayitlar`ı günceller ve ürünleri işaretler.
    Bugün yapılan kayıtları döndürür. Bir arama hata verirse (ör. kredi bitti) o ana kadarkiler kaydedilir."""
    yeni: dict[int, dict] = {}
    gerekenler = [u for u in urunler if gerekli_mi(u)]
    if gerekenler:
        adet, servis = butce(ayarlar, bugun, client)
        hedefler = aranacaklar(urunler, kayitlar, adet, satis_ozeti, kesif=kesif)
        for u in hedefler:
            try:
                sonuclar, sorgu = ara(u, ayarlar.serper_key, ayarlar.serpapi_key, client)
            except (pazar.PazarHatasi, httpx.HTTPError) as e:
                print(f"UYARI: Türkiye pazar kontrolü durdu ({u.get('name')}): {e}")
                break
            sonuclar = pazar.gorselleri_tasi(sonuclar, kayitlar.get(u["id"]), config.TR_KONTROL_YENILEME_GUN)
            yeni[u["id"]] = pazar.ozetle(u["id"], sonuclar, sorgu, u.get("name") or "")
        if yeni:
            depo.pazar_kaydet(list(yeni.values()))
            kayitlar.update(yeni)
        isaretle(urunler, kayitlar, satis_ozeti, kesif)
        gecen = sum(1 for u in gerekenler if u.get("tr_satista"))
        bekleyen = sum(1 for u in gerekenler if u.get("tr_satista") is None)
        print(f"Talep kapısı ({servis}): {len(gerekenler)} ürün, bugün {len(yeni)} arama; "
              f"{gecen} ürün Türkiye'de satılıyor, {len(gerekenler) - gecen - bekleyen} satılmıyor, "
              f"{bekleyen} henüz aranmadı.")
    return yeni
