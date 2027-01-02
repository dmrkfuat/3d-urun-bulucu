"""Sipariş e-tablosunu panele SALT OKUNUR aktarır: e-tabloya dokunulmaz.

Kullanım (e-tabloda Dosya → İndir → Virgülle ayrılmış değerler (.csv)):
    python -m urun_bulucu.siparis_aktar siparisler.csv            # önizleme: hiçbir şey yazılmaz
    python -m urun_bulucu.siparis_aktar siparisler.csv --yaz      # panelin Siparişler tablosuna ekler

Sütunlar başlıklarından tanınır (ürün/iş adı, adet, tutar, tarih, süre, gram, durum). Tanınmayan başlık için
`--sutun alan=Başlık` verilir (alanlar: urun_adi, adet, fiyat_tl, tarih, sure, gram, durum). Müşteri adı, telefon
ve adres sütunları AKTARILMAZ. Aynı dosya yeniden aktarılırsa daha önce eklenen satırlar atlanır (satır, ürün adı
ve tarih aynıysa). Sipariş adı katalogdaki tek bir ürünle eşleşirse ürüne bağlanır (satış bonusu ve maliyet
düzeltmesi için); eşleşmezse yalnızca kategorisi sayılır (siparis.kategori_tahmini).
"""
from __future__ import annotations

import csv
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

from . import config, kesif, pazar, siparis

ISARET = "e-tablodan aktarıldı"
BASLIKLAR = {   # alan: başlıkta aranan parçalar (öncelik sırasıyla)
    "urun_adi": ["ürün", "urun", "model", "parça", "parca", "sipariş", "siparis", "açıklama", "aciklama", "iş", "ad"],
    "adet": ["adet", "miktar"],
    "fiyat_tl": ["tutar", "toplam", "fiyat", "ücret", "ucret"],
    "tarih": ["tarih"],
    "sure": ["süre", "sure", "saat", "dakika"],
    "gram": ["gram", "filament", "ağırlık", "agirlik"],
    "durum": ["durum"],
}
DURUMLAR = {"iptal": "iptal", "teslim": "teslim", "kargo": "kargoda", "hazır": "hazir", "hazir": "hazir",
            "basılıyor": "basiliyor", "basiliyor": "basiliyor", "yeni": "yeni", "bekl": "yeni"}


def _kucuk(metin: str) -> str:
    return str(metin or "").replace("İ", "i").replace("I", "ı").lower().strip()


def sutunlari_bul(basliklar: list[str], elle: dict[str, str] | None = None) -> dict[str, int]:
    """{alan: sütun sırası}. Bir sütun yalnızca bir alana verilir; `elle` ({alan: başlık}) önce uygulanır."""
    kucuk = [_kucuk(b) for b in basliklar]
    sonuc: dict[str, int] = {}
    for alan, baslik in (elle or {}).items():
        if alan not in BASLIKLAR:
            raise ValueError(f"Bilinmeyen alan: {alan} (alanlar: {', '.join(BASLIKLAR)})")
        if _kucuk(baslik) not in kucuk:
            raise ValueError(f"Başlık bulunamadı: {baslik}")
        sonuc[alan] = kucuk.index(_kucuk(baslik))
    for alan, parcalar in BASLIKLAR.items():
        if alan in sonuc:
            continue
        for parca in parcalar:
            uyan = [i for i, b in enumerate(kucuk) if i not in sonuc.values()
                    and (parca in b.split() if len(parca) <= 2 else parca in b)
                    and not re.search(r"müşteri|musteri|telefon|adres|e-?posta", b)]
            if uyan:
                sonuc[alan] = uyan[0]
                break
    return sonuc


def sayi(metin: str | None) -> float | None:
    """'1.250,50 TL', '₺250', '90 g' → sayı; sayı yoksa None."""
    m = re.search(r"\d[\d.,]*", str(metin or ""))
    if not m:
        return None
    s = m.group(0).rstrip(".,")
    if "," in s:                       # Türkçe yazım: nokta binlik, virgül ondalık
        s = s.replace(".", "").replace(",", ".")
    elif re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
        s = s.replace(".", "")         # 1.250 → 1250
    try:
        return float(s)
    except ValueError:
        return None


def sure_dk(metin: str | None, baslik: str = "") -> int | None:
    """'6', '6,5', '6:30', '6 sa 30 dk', '45 dk' → dakika. Birimsiz sayı, başlıkta 'dakika'/'dk' yoksa saattir."""
    t = _kucuk(metin)
    if not t:
        return None
    if m := re.fullmatch(r"(\d+):(\d{1,2})(?::\d{1,2})?", t):
        dk = int(m.group(1)) * 60 + int(m.group(2))
    else:
        sa = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:sa|saat|h)\b", t)
        d = re.search(r"(\d+)\s*(?:dk|dakika|min)\b", t)
        if sa or d:
            dk = round((sayi(sa.group(1)) or 0) * 60 if sa else 0) + (int(d.group(1)) if d else 0)
        else:
            n = sayi(t)
            if n is None:
                return None
            dk = round(n if re.search(r"dakika|\bdk\b", _kucuk(baslik)) else n * 60)
    return dk if dk > 0 else None


def tarih(metin: str | None) -> str | None:
    t = str(metin or "").strip()
    for bicim in ("%d.%m.%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%y", "%d-%m-%Y"):
        try:
            return datetime.strptime(t[:10], bicim).replace(hour=12, tzinfo=timezone.utc).isoformat(timespec="seconds")
        except ValueError:
            continue
    return None


def durum(metin: str | None) -> str:
    t = _kucuk(metin)
    return next((d for parca, d in DURUMLAR.items() if parca in t), "teslim")   # geçmiş sipariş: teslim edildi


def urun_eslestir(ad: str, urunler: list[dict]) -> int | None:
    """Sipariş adı katalogda TEK bir ürünle isim olarak uyuyorsa (en az 2 kelime, biri ayırt edici) onun id'si."""
    ayirt, genel = kesif.ingilizce_kelimeler(kesif.kelimeler(ad))
    aranan = ayirt + genel          # "cat" + "planter": genel kelime tek başına yetmez ama birlikte aranır
    if not ayirt or sum(len(w.split()) for w in aranan) < 2:
        return None
    uyan = [u["id"] for u in urunler if kesif.isim_uyar(u.get("name"), aranan)]
    return uyan[0] if len(uyan) == 1 else None


def satirlari_oku(yol: Path, elle: dict[str, str] | None = None) -> tuple[dict[str, str], list[dict]]:
    """({alan: başlık}, sipariş kayıtları). Ürün adı boş ya da 'toplam' satırları atlanır."""
    metin = yol.read_text(encoding="utf-8-sig")
    try:
        lehce = csv.Sniffer().sniff(metin[:4000], delimiters=",;\t")
    except csv.Error:
        lehce = csv.excel
    satirlar = [s for s in csv.reader(metin.splitlines(), lehce) if any(h.strip() for h in s)]
    if not satirlar:
        return {}, []
    basliklar = satirlar[0]
    sutun = sutunlari_bul(basliklar, elle)
    if "urun_adi" not in sutun:
        raise ValueError("Ürün adı sütunu bulunamadı; --sutun urun_adi=<başlık> ile belirt. Başlıklar: "
                         + ", ".join(basliklar))

    def al(satir: list[str], alan: str) -> str:
        i = sutun.get(alan)
        return satir[i].strip() if i is not None and i < len(satir) else ""

    kayitlar = []
    for no, s in enumerate(satirlar[1:], start=2):
        ad = re.sub(r"\s+", " ", al(s, "urun_adi"))[:200]
        if not ad or _kucuk(ad).startswith(("toplam", "genel toplam")):
            continue
        adet = sayi(al(s, "adet"))
        fiyat = sayi(al(s, "fiyat_tl"))
        gram = sayi(al(s, "gram"))
        kayitlar.append({
            "urun_adi": ad, "adet": int(min(1000, max(1, adet))) if adet else 1,
            "fiyat_tl": round(fiyat, 2) if fiyat is not None else None,
            "gercek_sure_dk": sure_dk(al(s, "sure"), basliklar[sutun["sure"]] if "sure" in sutun else ""),
            "gercek_gram": round(gram) if gram and gram >= 1 else None,
            "durum": durum(al(s, "durum")), "created_at": tarih(al(s, "tarih")),
            "musteri_notu": f"{ISARET} (satır {no})"})
    return {alan: basliklar[i] for alan, i in sutun.items()}, kayitlar


def hazirla(kayitlar: list[dict], urunler: list[dict], kanal: str) -> list[dict]:
    """Kayıtlara kanal, ödendi ve (eşleşirse) product_id ekler; tarihi olmayan kayıtta created_at bırakılmaz."""
    sonuc = []
    for k in kayitlar:
        k = {**k, "kanal": kanal, "odendi": k["durum"] != "iptal", "product_id": urun_eslestir(k["urun_adi"], urunler)}
        if not k["created_at"]:
            k.pop("created_at")
        sonuc.append(k)
    return sonuc


def _anahtar(k: dict) -> tuple:
    return (k.get("musteri_notu"), k.get("urun_adi"), str(k.get("created_at") or "")[:10])


def yenileri(kayitlar: list[dict], mevcut: list[dict]) -> list[dict]:
    """Daha önce aktarılmamış kayıtlar (satır, ürün adı ve tarih aynıysa aktarılmış sayılır)."""
    var = {_anahtar(m) for m in mevcut}
    return [k for k in kayitlar if _anahtar(k) not in var]


def onizleme(sutunlar: dict[str, str], kayitlar: list[dict]) -> str:
    s = ["Tanınan sütunlar: " + ", ".join(f"{alan} ← \"{b}\"" for alan, b in sutunlar.items()),
         f"{len(kayitlar)} sipariş · {sum(1 for k in kayitlar if k.get('product_id'))} tanesi katalog ürününe bağlandı · "
         f"iptaller hariç toplam {sum(k['fiyat_tl'] or 0 for k in kayitlar if k['durum'] != 'iptal'):,.0f} TL"
         .replace(",", "."), ""]
    for k in kayitlar:
        kat = siparis.kategori_tahmini(k["urun_adi"]) if not k.get("product_id") else None
        s.append(f"- {str(k.get('created_at') or '')[:10] or 'tarih yok':10} {k['urun_adi'][:40]:40} ×{k['adet']} "
                 f"{k['fiyat_tl'] if k['fiyat_tl'] is not None else '-':>8} TL"
                 + (f" · {k['gercek_sure_dk']} dk" if k.get("gercek_sure_dk") else "")
                 + (f" · {k['gercek_gram']} g" if k.get("gercek_gram") else "")
                 + (f" · ürün #{k['product_id']}" if k.get("product_id") else f" · kategori: {kat or 'bilinmiyor'}")
                 + (" · iptal" if k["durum"] == "iptal" else ""))
    return "\n".join(s)


def ana(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    dosyalar = [a for a in argv if not a.startswith("--")]
    elle, kanal, atla = {}, "elden", False
    for i, a in enumerate(argv):
        if atla:
            atla = False
        elif a in ("--sutun", "--kanal") and i + 1 < len(argv):
            deger = argv[i + 1]
            dosyalar.remove(deger)
            atla = True
            if a == "--kanal":
                kanal = deger
            else:
                alan, _, baslik = deger.partition("=")
                elle[alan.strip()] = baslik.strip()
    if len(dosyalar) != 1:
        print(__doc__)
        return 2
    try:
        sutunlar, kayitlar = satirlari_oku(Path(dosyalar[0]), elle)
    except (OSError, ValueError) as e:
        print(f"Okunamadı: {e}")
        return 2
    ayarlar = config.ayarlari_oku()
    sb, urunler = None, []
    if ayarlar.supabase_var:
        from supabase import create_client

        sb = create_client(ayarlar.supabase_url, ayarlar.supabase_key)
        while True:   # Supabase bir yanıtta en çok 1000 satır verir
            parca = sb.table("products").select("id, name").order("id").range(len(urunler), len(urunler) + 999).execute().data
            urunler += parca
            if len(parca) < 1000:
                break
    kayitlar = hazirla(kayitlar, urunler, kanal)
    print(onizleme(sutunlar, kayitlar))
    if "--yaz" not in argv:
        print("\nÖnizleme: hiçbir şey yazılmadı. Doğruysa aynı komutu --yaz ile çalıştır.")
        return 0
    if sb is None:
        print("\nYazılamadı: SUPABASE_URL ve SUPABASE_KEY .env dosyasında olmalı.")
        return 2
    mevcut = (sb.table("siparisler").select("musteri_notu, urun_adi, created_at")
              .like("musteri_notu", f"{ISARET}%").limit(5000).execute().data) or []
    yeni = yenileri(kayitlar, mevcut)
    for i in range(0, len(yeni), 100):
        sb.table("siparisler").insert(yeni[i:i + 100]).execute()
    print(f"\n{len(yeni)} sipariş eklendi, {len(kayitlar) - len(yeni)} tanesi daha önce aktarılmıştı.")
    return 0


if __name__ == "__main__":
    raise SystemExit(ana())
