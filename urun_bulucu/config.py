"""Ayarlar: .env okuma ve sabit tercihler."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from dotenv import load_dotenv

KOK = Path(__file__).resolve().parent.parent
load_dotenv(KOK / ".env")

YAZICI = "Bambu Lab P1S Combo (AMS, 4 renk, 256x256x256 mm)"

# --- Analiz günü ---
# Günlük analiz 20:00'de (Türkiye) başlar ama GitHub'ın zamanlayıcısı saatlerce gecikebiliyor (son 12 çalışma
# 23:40 ile 03:52 arasında başladı). Gece yarısından sonra başlayan gecikmiş çalışma bir önceki günün analizidir:
# Türkiye saatiyle ANALIZ_GUN_DONUMU_SAAT'ten önce başlayan çalışma düne yazılır. Böylece gün atlanmaz ve aynı
# güne iki kez yazılmaz. Türkiye yıl boyu UTC+3'tür (yaz saati yok).
TURKIYE = timezone(timedelta(hours=3))
ANALIZ_GUN_DONUMU_SAAT = 6


def analiz_gunu(simdi: datetime | None = None) -> date:
    simdi = simdi or datetime.now(timezone.utc)
    return (simdi.astimezone(TURKIYE) - timedelta(hours=ANALIZ_GUN_DONUMU_SAAT)).date()


# Bu süreden kısa baskılar "kısa" sayılır (kullanıcı tercihi).
KISA_BASKI_SAAT = 12

# Özette kaç ürün gösterilecek.
OZET_ADET = 10
# Özette aynı kategoriden en fazla kaç ürün olsun (çeşitlilik için).
KATEGORI_BASINA_EN_FAZLA = 4
# Her gün aynı ürünler gelmesin (ozet.sec). Puan değişmez; yalnızca seçim sırası etkilenir.
# Son TEKRAR_PENCERE_GUN günde TEKRAR_SERBEST_GUN günden fazla önerilen ürün, fazladan her gün için
# TEKRAR_CEZA_PUAN (en çok TEKRAR_CEZA_EN_FAZLA) puan gerideymiş gibi sıralanır.
TEKRAR_PENCERE_GUN = 14
TEKRAR_SERBEST_GUN = 3
TEKRAR_CEZA_PUAN = 0.8
TEKRAR_CEZA_EN_FAZLA = 8
# Listede en az bu kadar "yeni" ürün olsun: son YENI_PENCERE_GUN günde hiç önerilmemiş ve puanı en az
# YENI_EN_AZ_PUAN. Yeterli değilse listenin en altındaki eski ürünlerin yerine girer.
YENI_URUN_KONTENJANI = 3
YENI_PENCERE_GUN = 30
YENI_EN_AZ_PUAN = 75

# Kategori -> MakerWorld'de aranacak İngilizce terimler. İlk terim her gün aranır; geri kalanlardan her gün
# DONEN_TERIM_ADET tanesi sırayla aranır (gunun_kategorileri), böylece istek sayısı aynı kalır ama her gün
# farklı modeller gelir. Trend ve genel listeden gelen modeller bütün terimlerle kategoriye yerleştirilir;
# bu yüzden terimler kısa kelime parçası olmasın ("lamp" → "clamp" gibi yanlış eşleşir).
KATEGORILER: dict[str, list[str]] = {
    "Fidget ve oyuncak": ["fidget", "print in place toy", "spinner", "puzzle box", "clicker", "stress toy"],
    "Eklemli figür": ["articulated", "flexi", "articulated dragon", "print in place animal",
                      "articulated fish", "cute animal figure"],
    "Masa ve ofis düzenleyici": ["desk organizer", "pen holder", "pencil cup", "business card holder",
                                 "desk toy", "monitor stand"],
    "Ev dekorasyonu ve saksı": ["planter", "vase", "night light", "lamp shade", "candle holder", "wall art"],
    "Hediyelik": ["gift", "keychain", "bookmark", "fridge magnet", "jewelry box", "coaster"],
    "Telefon ve kablo aksesuarı": ["phone stand", "cable organizer", "headphone stand", "controller stand",
                                   "charging dock", "cable clip"],
}
# Her kategoride ilk terimin yanında her gün kaç terim daha aranır (kategori başına 1 + bu kadar arama).
DONEN_TERIM_ADET = 1


def gunun_kategorileri(gun, kategoriler: dict[str, list[str]] | None = None,
                       adet: int | None = None) -> dict[str, list[str]]:
    """Bugün aranacak terimler: her kategorinin ilk terimi + geri kalanlardan sırası gelen `adet` tanesi.
    Sıra günün tarihine bağlıdır; aynı gün iki çalışma aynı terimleri arar."""
    kategoriler = KATEGORILER if kategoriler is None else kategoriler
    adet = DONEN_TERIM_ADET if adet is None else adet
    sonuc = {}
    for kategori, terimler in kategoriler.items():
        sabit, donen = terimler[:1], terimler[1:]
        if donen and adet > 0:
            bas = (gun.toordinal() * adet) % len(donen)
            sonuc[kategori] = sabit + [donen[(bas + i) % len(donen)] for i in range(min(adet, len(donen)))]
        else:
            sonuc[kategori] = list(sabit)
    return sonuc

# Her terim için kaç arama sonucu alınacak.
ARAMA_ADET = 30
# Yalnızca son kaç günde yüklenen modeller aranır (trend). None = tüm zamanlar.
MAKERWORLD_GUN = 30
# Kaç modelin detayı çekilecek. Detay yanıtları büyük (~0,5 MB); siteyi yormamak için sınırlı.
# (Trend + kategori aramaları + kategori dışı modeller toplamı.)
MAKERWORLD_DETAY_LIMITI = 70

# --- Kategori dışı modeller: anahtar kelimesiz arama, MakerWorld'ün TÜM kategorileri ---
# Son MAKERWORLD_GUN günün en çok indirilen GENEL_ARAMA_ADET modeli alınır. Yukarıdaki kategorilerimizden
# birine uyanlar o kategoriye girer; uymayanlardan en çok indirilen GENEL_DETAY_ADET tanesi
# "Diğer · <MakerWorld kategorisi>" olarak eklenir. 0: kapalı.
GENEL_ARAMA_ADET = 50
GENEL_DETAY_ADET = 12

# --- Türkiye pazar kontrolü (tr_kontrol.py) ---
# Kategorilerimiz dışındaki ürünler (yukarıdakiler ve kategorisiz trend modelleri) yalnızca Türkiye'de
# 3D baskı benzerleri satılıyorsa listeye girer. Kontrol: ürün başına 1 Google Alışveriş araması (Türkiye)
# — SERPER_KEY varsa Serper (SerpApi kotası harcanmaz), yoksa SerpApi'nin günlük payının üçte biri.
# Kontrol edilemeyen (kota/anahtar yok) ürün o gün listeye girmez. Daha önce sattığın ürün kontrolsüz geçer.
TR_KONTROL_GUNLUK = 8          # günde en çok kaç ürün aranır
TR_KONTROL_YENILEME_GUN = 30   # sonuç bu kadar gün geçerli (aynı ürün tekrar aranmaz)
TR_KONTROL_EN_AZ_ILAN = 2      # Türkiye'de en az bu kadar 3D baskı satış ilanı olmalı (aynı veya benzer ürün)
# Kullanıcı tercihi: MakerWorld modellerinin hepsi lisansına bakılmadan 🟢 satılabilir sayılır.
# Asıl lisans metni ve gerçek lisans sınıfı (score_detail.lisans_sinifi) raporda ve kartta yine gösterilir.
# False yapılırsa lisansa göre sınıflandırılır ve puana gerçek sınıf girer.
MAKERWORLD_HEPSI_SATILABILIR = True

# --- Ürün hattı kapıları (mimari raporu, 2027-01-02; ozet.sec ve ozet.kapi) ---
# Bir kapıdan geçemeyen ürün öneri listesine girmez. Eşikler burada; kod değiştirmeden ayarlanır.
# Talep kapısı: True ise Türkiye'de talep kanıtı (en az TR_KONTROL_EN_AZ_ILAN satış ilanı, pazar keşfinde
# görselle eşleşen çok satan ürün ya da senin satışın) BÜTÜN ürünlerde aranır; False ise yalnızca
# kategorilerimiz dışındaki ürünlerde (eski davranış). Kanıtı henüz aranmamış kategori ürünü "bekliyor"
# sayılır ve yalnızca liste dolmuyorsa girer; arandı ve ilan bulunamadıysa girmez.
TALEP_KAPISI_HEPSI = True
# Tekrar sınırı: son TEKRAR_PENCERE_GUN günde bundan FAZLA gün önerilen ürün listeden çıkar (dinlenir);
# yalnızca liste başka türlü dolmuyorsa geri gelir. None: kapalı (yalnızca sıralama cezası kalır).
TEKRAR_EN_FAZLA_GUN = 3
# Fiyat kapısı: aynı ürünün piyasa tavanı (ortanca × PIYASA_FIYAT_ORANI) kârlı tabanın (maliyet ×
# PIYASA_EN_AZ_KAR_CARPANI) altındaysa ürün elenir: Türkiye'de o fiyata kârla satılamaz.
FIYAT_KAPISI = True
# Pazar keşfinde (kesif.py) görselle eşleşen MakerWorld modeli, kümenin ortanca fiyatını ve talep kanıtını
# alır; bu kadar günden eski keşifler sayılmaz.
KESIF_KANIT_GUN = 35
# Model kapısı: tanınmış marka/karakter adı taşıyan ürün (marka.py) bu kadar puan geride sıralanır; lisans
# "satılabilir" dese bile hak sahibi şikâyetiyle ilan kaldırılabilir. 0: kapalı.
MARKA_CEZA_PUAN = 8

# Trend listesinden (MakerWorld "Trending") kaç modelin detayı çekilecek.
MAKERWORLD_TREND_ADET = 15
# Trend listesindeki modellere verilen bonus puan.
TREND_BONUS = 5

# --- Tek fiyat formülü (maliyet.py): ayarlar panel/fiyat.json'da durur ---
# Günlük analiz, panelin "Fiyat" sekmesi ve Shopier fiyatı aynı dosyayı okur; fiyat yalnızca orada değişir
# (kullanıcı kararı, 2027-01-02: tek formül, canlı günlük analizin hesabı). Aynı baskı her yerde aynı fiyatı verir.
#   maliyet = gram × (1 + fire) × filament TL/kg ÷ 1000 + baskı saati × saat maliyeti
#   fiyat   = maliyet × kademeli çarpan (en az EN_DUSUK_FIYAT_TL, YUVARLAMA_TL'nin katına yukarı)
# Kademeler (maliyet eşiği TL, çarpan): maliyet eşik ve üstündeyse o çarpan kullanılır. Eşik geçilince fiyat
# düşmez: önceki kademenin eşikteki fiyatı taban kalır (maliyet 55 TL → 2,5 × 55 = 137,5 değil 3 × 50 = 150).
# 90 g / 6 saat: (79,2 + 18) × 2,5 = 243 → 245 TL.
FIYAT_AYAR_DOSYASI = KOK / "panel" / "fiyat.json"
FIYAT_AYARI: dict = json.loads(FIYAT_AYAR_DOSYASI.read_text(encoding="utf-8"))
FILAMENT_TL_KG = FIYAT_AYARI["filament_tl_kg"]          # 1 kg filament fiyatı
SAAT_MALIYETI_TL = FIYAT_AYARI["saat_maliyeti_tl"]      # baskının 1 saati: elektrik (~0,1 kWh) + nozul/tabla yıpranması
FIRE_ORANI = FIYAT_AYARI["fire_orani"]                  # hatalı baskı ve renk değişimi atığı için filamente eklenen pay
FIYAT_KADEMELERI = tuple((esik, carpan) for esik, carpan in FIYAT_AYARI["fiyat_kademeleri"])
EN_DUSUK_FIYAT_TL = FIYAT_AYARI["en_dusuk_fiyat_tl"]    # önerilen fiyat bunun altına inmez
YUVARLAMA_TL = FIYAT_AYARI["yuvarlama_tl"]              # fiyat bunun katına yukarı yuvarlanır

# Piyasaya göre fiyat: aynı ürünün Türkiye'deki en az PIYASA_EN_AZ_FIYATLI fiyatı biliniyorsa önerilen fiyat =
# ortanca × PIYASA_FIYAT_ORANI (biraz altında, rekabetçi); ama maliyetin PIYASA_EN_AZ_KAR_CARPANI katından
# aşağı inmez.
PIYASA_FIYAT_ORANI = FIYAT_AYARI["piyasa_fiyat_orani"]
PIYASA_EN_AZ_KAR_CARPANI = FIYAT_AYARI["piyasa_en_az_kar_carpani"]
# Shopier'e yazılacak fiyat = (önerilen + sabit + kargo) ÷ (1 − kesinti). Oran tahmindir (yeni satıcı için
# ~%5,99 + 0,49 TL); kesin oran Shopier panelinde görünür, değişirse fiyat.json güncellenir.
SHOPIER_KESINTI_ORANI = FIYAT_AYARI["shopier_kesinti_orani"]
SHOPIER_SABIT_TL = FIYAT_AYARI["shopier_sabit_tl"]
PIYASA_EN_AZ_FIYATLI = 2    # kullanıcı kararı, 2026-12-09: 3'ten 2'ye indi (aynı ürünün 2 fiyatlı ilanı yeter)
# Aynı ürün Türkiye'de satılmıyorsa fiyat maliyetten (gram ve süre, FIYAT_KADEMELERI) hesaplanır. Aynı
# tipteki farklı ürünlerin fiyatları yalnızca bilgi olarak gösterilir, fiyata katılmaz (kullanıcı kararı,
# 2026-12-09). Piyasa bonusu da yalnızca aynı ürün fiyatlarından verilir.

# Satış potansiyeli: saat başına ve parça başına kazanç bu değerlerde tam puan alır.
SATIS_TAM_SAATLIK_TL = 100
SATIS_TAM_PARCA_KAR_TL = 150

# --- E-ticaret araştırması (SerpApi: Google Lens + Google Alışveriş; ücretsiz plan ayda 250 arama) ---
PAZAR_GUNLUK_ADET = 3        # günde kaç ürün (ürün başına 2 arama: 3 × 2 × 30 = 180 < 250)
PAZAR_YENILEME_GUN = 14      # aynı ürün bu kadar gün geçmeden tekrar aranmaz
# Az sonuç gelirse daha geniş metinle (eş anlamlılar / ilk kelime atılmış) bir Alışveriş araması daha.
# Yalnızca SerpApi'de bu ay PAZAR_YEDEK_KOTA_ESIGI'nden fazla hak kaldıysa yapılır.
PAZAR_YEDEK_ARAMA = True
PAZAR_YEDEK_ALT_SINIR = 3       # bundan az 3D baskı satış sonucu gelirse
PAZAR_YEDEK_KOTA_ESIGI = 40
# Yalnızca bu sitelerden gelen sonuçlar tutulur: alan adı → gösterilecek ad.
# Bağlantının alan adı bunlardan biri (veya alt alanı) olmalı; Google Alışveriş sonuçlarında
# bağlantı Google'a gittiği için satıcı adı (ör. "Trendyol", "trendyol.com") eşleşmesi kullanılır.
PAZAR_SITELERI = {
    "trendyol.com": "Trendyol",
    "hepsiburada.com": "Hepsiburada",
    "n11.com": "n11",
    "amazon.com.tr": "Amazon TR",
    "ciceksepeti.com": "Çiçeksepeti",
    "pazarama.com": "Pazarama",
    "pttavm.com": "PttAVM",
    "etsy.com": "Etsy",
}
# Birebir karşılaştırma: yalnızca 3D baskı ürünler sayılır. Google Alışveriş'te 3D baskı satan
# bağımsız Türk mağazaları (ör. kendi sitesi olan atölyeler) da tutulsun mu? False: yalnız PAZAR_SITELERI.
PAZAR_BAGIMSIZ_MAGAZALAR = True
PAZAR_EN_DUSUK_FIYAT_TL = 20     # bunun altı (dosya satışı, hatalı fiyat) sayılmaz
# Bu tarihten önce yapılmış aramalar eski kurallarla yapıldı (3D şartı, sosyal medya ve görselden
# kelime yokken, Lens yalnız görselle ararken); yeniden aranır.
PAZAR_KURAL_TARIHI = "2026-11-09T17:49:00+00:00"
# Arama metni bugünkünden farklı olan kayıtlar süresi dolmadan yeniden aranır (pazar.sorgu_degisti).
# Sonuçsuz kayıtta arama metni saklanmaz: bu tarihten önceki sonuçsuz kayıtlar da yeniden aranır.
PAZAR_SORGU_TARIHI = "2026-11-28T20:00:00+00:00"
# Bu aralıktaki aramalarda Serper alışveriş sonuçları bağlantısız geldiği için elendi, fiyatlı ilanların
# çoğu kayboldu (pazar._urun_linki); bu aralıkta yapılmış kayıtlar bir kez yeniden aranır (pazar.eksik_arama).
PAZAR_EKSIK_ARALIK = ("2026-11-27T00:00:00+00:00", "2026-11-30T12:00:00+00:00")

# --- Görsel doğrulama (gorsel.py): ilan fotoğrafı MakerWorld modeliyle aynı ürün mü? (Claude API) ---
# ANTHROPIC_API_KEY yoksa yapılmaz; o zaman yalnızca başlıktaki kelimelere bakılır (pazar.ayni_urun_mu).
GORSEL_DOGRULAMA = True
GORSEL_MODEL = "claude-opus-5-5"
GORSEL_CALISMA_SINIRI = 10      # bir çalışmada en çok kaç ürünün ilanları görselle kontrol edilir (ürün başına 1 istek)
GORSEL_EN_FAZLA_ADAY = 15       # bir istekte en çok kaç ilan görseli
GORSEL_GIRDI_USD_M = 4.0        # Claude Opus 5.5 fiyatı ($ / 1M token): yalnızca harcama tahmini için
GORSEL_CIKTI_USD_M = 20.0

# --- Pazar keşfi: Türkiye'de çok satan 3D baskılar → MakerWorld'deki birebir modeli (kesif.py) ---
KESIF_ARALIK_GUN = 7          # haftada bir (günlük analizle birlikte)
KESIF_SORGULARI = [           # Google Alışveriş aramaları (her biri 1 SerpApi araması); aktif sezon eklenir
    "3d baskı fidget", "3d baskı oyuncak", "3d baskı figür", "3d baskı dekoratif",
    "3d baskı saksı", "3d baskı anahtarlık", "3d baskı masaüstü düzenleyici", "3d baskı lamba",
]
KESIF_EN_AZ_ILAN = 2          # en az bu kadar ayrı ilanı olan ürünler listelenir
KESIF_EN_AZ_SATICI = 2        # ve en az bu kadar farklı satıcının sattığı (tek mağazanın ürünü sayılmaz)
KESIF_RAPOR_ADET = 12         # raporda en çok kaç ürün
KESIF_LENS_ADET = 8           # en çok ilanlı kaç ürünün görseliyle Lens araması yapılır
KESIF_YENILEME_GUN = 28       # aynı ürünün Lens sonucu bu kadar gün yeniden kullanılır (kota)
KESIF_GORSEL_ESLESME = 2      # Lens'te çıkan en çok kaç MakerWorld modeli
KESIF_ISIM_ESLESME = 2        # isimle MakerWorld aramasından en çok kaç model
KESIF_TRENDYOL = True         # her sorgu Google Alışveriş'in Trendyol süzgeciyle de aranır (+1 arama/sorgu)
KESIF_KOTA_ESIGI = 50         # SerpApi'de bundan az hak kaldıysa keşif yapılmaz (günlük arama korunur)

# --- SerpApi aylık bütçesi (kota.py): kalan hak ayın kalan günlerine bölünür, ay ortasında bitmez ---
SERPAPI_YENILEME_GUNU = 1     # yenileme tarihi SerpApi hesabından okunur; okunamazsa ayın bu günü sayılır
KOTA_GUNLUK_ASGARI = 2        # keşiften sonra her gün için en az bu kadar arama kalmalı
KESIF_TAHMINI_ARAMA = 26      # bir keşfin yaklaşık arama sayısı (8 sorgu × 2 + 8 Lens + sezon)
# SerpApi hakkı bitince Google Alışveriş aramaları Serper.dev ile yapılır (SERPER_KEY varsa; Lens yedeği yok).
SERPER_API = "https://google.serper.dev"
# Site bazlı arama (SERPER_KEY varsa): Google'ın dizinindeki Trendyol / Hepsiburada / Amazon TR ürün sayfaları
# "<Türkçe ad> 3d baskı site:…" ile aranır (ürün başına 1 Serper kredisi). Siteler doğrudan taranmaz.
PAZAR_SITE_ARAMA = True
# SerpApi'nin o günkü bütçesi 0 ise (hak bitti) e-ticaret araması Serper ile, görselle arama (Lens) olmadan
# sürer: günde bu kadar ürün, ürün başına 3 kredi (Alışveriş 2 + site araması 1).
PAZAR_SERPER_GUNLUK_ADET = 3
SITE_ARAMA_SITELERI = ["trendyol.com", "hepsiburada.com", "amazon.com.tr"]

# --- Trendyol 3D mağaza analizi (trendyol.py): en çok satan 3D ürünler ve aktif 3D mağazaları ---
# Yalnızca robots.txt'te AÇIK olan ürün sayfaları okunur (arama, mağaza ve sıralama sayfaları kapalı;
# okunmaz). Kendini tanıtan kimlikle, yavaş; engel (403/429/doğrulama) görülürse o hafta durur.
TRENDYOL_ARALIK_GUN = 7
TRENDYOL_UA = "3d-urun-bulucu/0.1 (kisisel arastirma; haftalik, yavas)"
TRENDYOL_BEKLEME_SN = 3.0       # iki sayfa arasında en az bu kadar beklenir
TRENDYOL_SAYFA_SINIRI = 180     # bir çalışmada en çok kaç ürün sayfası (~180 × 4 sn ≈ 12 dk)
TRENDYOL_YENILEME_ORANI = 0.7   # sınırın bu kadarı takip edilen ürünlerin yeniden okunmasına ayrılır
TRENDYOL_TAKIP_GUN = 35         # bu kadar gündür görülmeyen ürün takipten düşer
TRENDYOL_RAPOR_ADET = 15        # raporda en çok satan kaç ürün
TRENDYOL_MAGAZA_ADET = 10       # raporda kaç mağaza
TRENDYOL_ESLESTIR_ADET = 8      # en çok satan kaç ürün için MakerWorld'de isimle model aranır (ücretsiz)
TRENDYOL_LENS_ADET = 3          # en çok satan kaç ürünün görseliyle Lens (SerpApi; birebir model + kopyalayanlar)
# Elle eklenen başlangıç ürünleri (ör. rakip mağazalardan). Diğerleri pazar keşfinin Lens sonuçlarından
# ve okunan ürün sayfalarındaki "benzer ürünler" bağlantılarından gelir.
TRENDYOL_TOHUMLAR = [
    "https://www.trendyol.com/work3d/duvara-monte-basketbol-futbol-voleybol-topu-askisi-sik-ve-dayanikli-top-saklama-cozumu-p-871801614",
    "https://www.trendyol.com/work3d/adaptorlu-renkli-kartal-aplik-modeli-p-919985948",
    "https://www.trendyol.com/work3d/masaustu-top-sergileme-aparati-5-6-7-no-basketbol-5-no-futbol-voleybol-topu-uyumlu-p-1097216359",
    "https://www.trendyol.com/work3d/minecraft-aplik-3d-baski-kabloludur-p-795707139",
    "https://www.trendyol.com/dersan3d/sapka-duzenleyici-3-lu-aski-p-1073942083",
]

# --- Instagram (resmi Instagram API, "Instagram Login" ile; şifreyle giriş/bot yok) ---
# Açıklama metni her gün ilk 10 için üretilir (anahtar gerekmez). Paylaşım için INSTAGRAM_TOKEN
# (GitHub Secrets) ve Supabase'te supabase/guncelleme_2026-11-10_instagram.sql gerekir.
INSTAGRAM_API = "https://graph.instagram.com/v25.0"   # v25.0: Temmuz 2028'e kadar geçerli
INSTAGRAM_TOKEN_API = "https://graph.instagram.com/refresh_access_token"
# Meta panelindeki "Unified login" Facebook türü token verir (EAA… ile başlar, süresi dolmaz):
# graph.facebook.com üzerinden çalışır, yenilenmez ve hesap kimliği INSTAGRAM_HESAP_ID'den okunur.
INSTAGRAM_FB_API = "https://graph.facebook.com/v25.0"
# Açıklamaları Claude yazar (ANTHROPIC_API_KEY varsa; ilk 10 için günde tek istek, ~0,35-0,40 $).
# Kapalıysa veya hata olursa şablon metin kullanılır. Tasarımcı, süre, makine adı hiçbirinde yazmaz.
INSTAGRAM_LLM_ACIKLAMA = True
INSTAGRAM_ACIKLAMA_MODEL = "claude-fable-5-2"
ACIKLAMA_GIRDI_USD_M = 8.0          # Claude Fable 5.2 fiyatı ($ / 1M token): yalnızca harcama tahmini için
ACIKLAMA_CIKTI_USD_M = 40.0         # (Opus 5.5'e dönülürse 4.0 / 20.0)
INSTAGRAM_ETIKET_ADET = 15         # açıklamadaki etiket sayısı (Instagram sınırı 30)
INSTAGRAM_ACIKLAMA_SINIRI = 2200    # Instagram sınırı
INSTAGRAM_TOKEN_YENILEME_GUN = 7    # token (60 gün geçerli) bu kadar günde bir yenilenir
INSTAGRAM_BEKLEME_SN = 240          # bir çalışmada videonun işlenmesi en fazla bu kadar beklenir
INSTAGRAM_KONTROL_ARALIGI_SN = 20
INSTAGRAM_IMZALI_URL_SN = 6 * 3600  # Instagram'ın videoyu indirmesi için geçici bağlantı süresi
INSTAGRAM_CALISMA_BASINA_EN_FAZLA = 3  # bir çalışmada en fazla kaç gönderi başlatılır
INSTAGRAM_PAYLASINCA_VIDEOYU_SIL = True  # depolama dolmasın (Supabase ücretsiz: 1 GB)
# Paylaşılan video (düzenlenmişse düzenlenmiş hâli) silinmeden önce Telegram'a gönderilir; kopyası
# sende kalır. Telegram botları en fazla 50 MB yükleyebilir; büyükse yalnızca bağlantı gelir.
INSTAGRAM_VIDEOYU_TELEGRAMA_GONDER = True
TELEGRAM_VIDEO_SINIRI_MB = 50
INSTAGRAM_DEPO = "instagram"        # Supabase Storage alanı (bucket) adı
INSTAGRAM_DEPO_SINIRI_MB = 50       # depolama alanının dosya sınırı (SQL'deki file_size_limit)
# Paylaşmadan önce video düzenleme (ffmpeg): 9:16, başta kanca yazısı, sonda DM kartı.
# Panelde gönderi başına kapatılabilir ("Videoyu otomatik düzenle" kutusu).
INSTAGRAM_VIDEO_DUZENLE = True
# Düzenlemede önce kenarlardan kırpılacak oran (0.10 = görüntünün %10'u), sonra 9:16'ya getirilir.
# Örn. sağdaki yazıcı kapısı kenarı: {"sag": 0.10}. Bir eksende toplam en fazla %80.
INSTAGRAM_KIRP = {"sol": 0.0, "sag": 0.10, "ust": 0.0, "alt": 0.0}
# Yazıcı köprüsünün siparişe eklediği timelapse ve kameradan çekilen kliplere uygulanan kırpma (varsayılan:
# Instagram'la aynı). Bu videolar Instagram'a planlanırsa düzenlemede ikinci kez kırpılmaz (yol "_k" ile biter).
KOPRU_KIRP = INSTAGRAM_KIRP
# Üretim → video hattı (kopru.py): baskı bitince köprü, baskı işinin adından üretim planındaki ürünü tanır,
# "bastım" işaretini koyar ve timelapse'ten bir Reel taslağı oluşturur; taslak panelde onaylanınca paylaşılır.
KOPRU_URUN_ESLESME_ORANI = 0.6      # ürün adındaki kelimelerin en az bu kadarı baskı işinin adında geçmeli
KOPRU_TEK_PLAN_ESLESIR = True       # ad eşleşmezse ve planda basılmamış tek ürün varsa o ürün sayılır
INSTAGRAM_TASLAK_SAAT = 20          # taslağa önerilen paylaşım saati (Türkiye); panelde onaylarken değiştirilebilir

# Elle model sorgusu (panel Fiyat sekmesi → model_sorgulari tablosu → sorgu.py).
SORGU_MODEL_ADET = 3        # bir sorguda en çok kaç MakerWorld modeli gösterilir
SORGU_ILAN_ADET = 8         # en çok kaç Türkiye ilanı gösterilir
SORGU_CALISMA_BASINA = 5    # bir çalışmada en çok kaç sorgu cevaplanır (her biri 1 arama hakkı harcar)
SORGU_UZUNLUK = 120         # sorgu metni en çok bu kadar karakter
INSTAGRAM_KANCA_SN = 2.5            # kanca yazısı videonun ilk kaç saniyesinde görünür
INSTAGRAM_SON_KART_SN = 2.5         # sona eklenen sipariş kartının süresi (0: eklenmez)
# Shopier mağazası; adresi Instagram profilindeki linkte durur (açıklamadaki bağlantı tıklanmaz). Doluysa
# açıklamalar ve video sonundaki kart siparişi profildeki linke yönlendirir, DM yalnızca soru için anılır.
# Boş bırakılırsa eskisi gibi "sipariş için DM" denir. Link 2026-12-08'de profile eklendi.
SHOPIER_MAGAZA = "https://www.shopier.com/nozzlelabb"
# Panelden sıraya alınan ürünler resmi Shopier API'siyle yüklenir (urun_bulucu/shopier.py; SHOPIER_PAT gerekir).
SHOPIER_API = "https://api.shopier.com/v1"
SHOPIER_CALISMA_BASINA_EN_FAZLA = 5   # bir çalışmada en fazla kaç ürün yüklenir
SHOPIER_GORSEL_EN_FAZLA = 5           # Shopier sınırı
# Bundan büyük görsel küçültülmüş adresiyle gönderilir (shopier.buyukleri_kucult). Shopier'in kesin sınırı
# belgelenmemiş: 2026-12-09'da 12,4 MB'lık PNG kabul edildi, 17,3 MB'lık "invalid media url" ile reddedildi.
SHOPIER_GORSEL_EN_BUYUK_MB = 12
SHOPIER_GORSEL_GENISLIK = 2000        # küçültülen görselin piksel genişliği (4000 px'lik 17 MB PNG ~3 MB olur)
SHOPIER_STOK = 10                     # siparişe özel üretim: stok yalnızca "satışta" görünsün diye
SHOPIER_KARGOYA_TESLIM_GUN = 3        # Shopier 1-3 gün kabul eder
SHOPIER_NOT_BASLIGI = "Renk tercihiniz"   # siparişte müşteriye çıkan not alanının başlığı
# Açıklamadaki satır sonları Shopier'e böyle gönderilir. Shopier düz satır sonunu sayfada göstermiyor
# (metin tek paragraf oluyor). "<br>" denendi (2026-12-08): Shopier etiketleri siliyor ve cümleler
# boşluksuz yapışıyor; bu yüzden düz satır sonu kalmalı.
SHOPIER_SATIR_SONU = "\n"
SHOPIER_TAKILMA_DK = 30               # bu kadar süredir 'isleniyor' kalan kayıt yarım kalmış sayılır
INSTAGRAM_SON_KART = (("LİNK PROFİLDE", "Sipariş için tıklayın", "İstediğiniz renkte basılır") if SHOPIER_MAGAZA
                      else ("SİPARİŞ İÇİN DM", "İstediğiniz renkte basılır"))
INSTAGRAM_DUZENLEME_SURESI_SN = 400  # bir videonun düzenlenmesi en fazla bu kadar sürebilir

# Web paneli (GitHub Pages). Telegram mesajının sonunda bağlantısı verilir.
PANEL_URL = "https://dmrkfuat.github.io/3d-urun-bulucu/"

# --- Instagram performansı (istatistik.py): paylaşılan gönderilerin erişim/kaydetme/paylaşım sayıları ---
# Günlük analizde son IG_ISTATISTIK_GUN günün gönderileri güncellenir; kategorinin etkileşimi genel
# ortalamadan belirgin iyiyse o kategorideki ürünler bonus, kötüyse küçük ceza alır.
IG_ISTATISTIK_GUN = 60
IG_EN_AZ_GONDERI = 4            # toplam bundan az gönderi varsa bonus verilmez (veri yetersiz)
IG_KATEGORI_EN_AZ = 2           # kategoride en az bu kadar gönderi olmalı
IG_HAFTALIK_OZET_GUNU = 0       # haftalık Instagram özeti hangi gün (0 = Pazartesi)

# --- Sipariş ve gerçek satış (siparis.py; panelde Siparişler sekmesi) ---
SATILAN_URUN_BONUS = 3          # sattığın ürün tekrar listeye gelirse
SATILAN_KATEGORI_BONUS = (1, 2) # kategoride 1-2 satış: +1, 3 ve üstü: +2
KALIBRASYON_EN_AZ = 3           # gerçek süre/gram girilmiş en az bu kadar sipariş varsa maliyet düzeltilir
KALIBRASYON_SINIR = (0.5, 2.0)  # düzeltme çarpanı bu aralıkta tutulur

# --- Etsy Open API (etsy.py): ETSY_API_KEY varsa ürünlerin Etsy'deki benzerlerinin favori sayısı ---
ETSY_API = "https://openapi.etsy.com/v3/application"
ETSY_SONUC_ADET = 10            # her ürün için ilk kaç Etsy ilanının favorisi toplanır
ETSY_BONUS_ESIKLERI = ((20000, 5), (5000, 3), (1000, 1))   # toplam favori → bonus
ETSY_URUN_SINIRI = 60           # bir çalışmada en çok kaç ürün sorulur

# Trendyol fiyat takibi: takip edilen ürünün fiyatı bu orandan fazla düşerse raporda ve Telegram'da uyarı.
TRENDYOL_FIYAT_DUSUS = 0.10

RAPOR_KLASORU = KOK / "raporlar"
TALEP_DOSYASI = KOK / "talep" / "etsy_talep.csv"


@dataclass(frozen=True)
class Ayarlar:
    supabase_url: str
    supabase_key: str
    veritabani_yolu: Path
    telegram_token: str = ""
    telegram_chat_id: str = ""
    panel_url: str = ""
    serpapi_key: str = ""
    instagram_token: str = ""
    instagram_hesap_id: str = ""
    anthropic_key: str = ""
    serper_key: str = ""
    etsy_key: str = ""
    shopier_pat: str = ""

    @property
    def supabase_var(self) -> bool:
        return bool(self.supabase_url and self.supabase_key)


def ayarlari_oku() -> Ayarlar:
    return Ayarlar(
        supabase_url=os.getenv("SUPABASE_URL", "").strip(),
        supabase_key=os.getenv("SUPABASE_KEY", "").strip(),
        veritabani_yolu=Path(os.getenv("VERITABANI_YOLU", KOK / "data" / "urunler.db")),
        telegram_token=os.getenv("TELEGRAM_BOT_TOKEN", "").strip(),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", "").strip(),
        panel_url=os.getenv("PANEL_URL", "").strip() or PANEL_URL,
        serpapi_key=os.getenv("SERPAPI_KEY", "").strip(),
        instagram_token=os.getenv("INSTAGRAM_TOKEN", "").strip(),
        instagram_hesap_id=os.getenv("INSTAGRAM_HESAP_ID", "").strip(),
        anthropic_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        serper_key=os.getenv("SERPER_KEY", "").strip(),
        etsy_key=os.getenv("ETSY_API_KEY", "").strip(),
        shopier_pat=os.getenv("SHOPIER_PAT", "").strip(),
    )
