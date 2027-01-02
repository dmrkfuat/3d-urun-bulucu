"""Özet: en iyi ürünleri seçer, neden seçildiğini ve video fikrini yazar."""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from . import analiz, instagram, lisans, maliyet, pazar, sezon, video
from . import config
from .config import KATEGORI_BASINA_EN_FAZLA, MAKERWORLD_HEPSI_SATILABILIR, OZET_ADET, YAZICI


def _kisa_sayi(n: int) -> str:
    if n >= 1_000_000:
        return f"{n / 1_000_000:.1f} milyon"
    if n >= 1000:
        return f"{n / 1000:.1f} bin"
    return str(n)


def video_fikri(urun: dict) -> str:
    return video.metin(video.fikir(urun))


def neden(urun: dict) -> str:
    d = urun["score_detail"]
    nedenler = []
    if d["populerlik"] >= 0.6:
        nedenler.append(f"çok popüler ({_kisa_sayi(urun['likes'])} beğeni, "
                        f"{_kisa_sayi(urun['downloads'])} indirme)")
    if d["artis"] >= 0.6:
        nedenler.append(f"ilgi hızla artıyor (günde ~{_kisa_sayi(int(d['gunluk_ilgi_artisi']))} etkileşim, "
                        f"{d['artis_tipi']})")
    if urun.get("features"):
        nedenler.append("görsel olarak ilgi çekici: " + ", ".join(urun["features"]))
    if urun.get("print_time_min") is not None and d["sure"] >= 0.85:
        nedenler.append(f"kısa baskı ({analiz.sure_yazi(urun['print_time_min'])})")
    if d.get("etsy_talep"):
        nedenler.append(f"Etsy talep listenizle eşleşiyor (\"{d['etsy_talep']}\")")
    if urun.get("trend_rank"):
        nedenler.append(f"MakerWorld trend listesinde #{urun['trend_rank']}")
    if d.get("sezon"):
        nedenler.append(f"sezon ürünü ({d['sezon']})")
    if d.get("piyasa") and (d.get("piyasa_bonusu") or 0) > 0:
        nedenler.append(d["piyasa"])
    if d.get("etsy_bonusu"):
        nedenler.append(f"Etsy'de benzerleri {_kisa_sayi(d['etsy_favori'])} kez favorilenmiş")
    if urun.get("tr_satista") and d.get("turkiye"):
        nedenler.append(d["turkiye"])
    if d.get("satis_gecmisi"):
        nedenler.append(d["satis_gecmisi"])
    if d.get("instagram") and (d.get("instagram_bonusu") or 0) > 0:
        nedenler.append(d["instagram"])
    if (urun.get("hourly_profit_tl") or 0) >= 50:
        nedenler.append(f"saat başına ~{urun['hourly_profit_tl']:.0f} TL kazanç")
    if not nedenler:
        nedenler.append("puan bileşenlerinin dengeli toplamı yüksek")
    metin = "; ".join(nedenler)
    return metin[:1].upper() + metin[1:] + "."  # capitalize() "AMS"i "ams" yapıyordu


def tekrar_cezasi(urun_id: int, gecmis: dict[int, list[str]], bugun: date) -> tuple[int, float]:
    """(son TEKRAR_PENCERE_GUN günde kaç gün önerildi, sıralamada düşülecek puan)."""
    sinir = (bugun - timedelta(days=config.TEKRAR_PENCERE_GUN)).isoformat()
    gun = sum(1 for g in gecmis.get(urun_id, []) if str(g) >= sinir)
    ceza = min(config.TEKRAR_CEZA_EN_FAZLA, max(0, gun - config.TEKRAR_SERBEST_GUN) * config.TEKRAR_CEZA_PUAN)
    return gun, round(ceza, 1)


GECTI, BEKLIYOR, ELENDI = "gecti", "bekliyor", "elendi"


def kapi(u: dict) -> tuple[str, str | None]:
    """Ürün hattının kapıları: (GECTI | BEKLIYOR | ELENDI, takıldığı kapı).

    Fiyat kapısı: piyasa tavanı kârlı tabanın altındaysa elenir (maliyet.piyasaya_uygula → fiyat_kapisi).
    Talep kapısı: Türkiye'de satıldığı doğrulanan geçer, arandı ve bulunamadıysa elenir. Henüz aranmamış ürün
    kategorilerimizdense bekler (liste dolmuyorsa girer), kategori dışıysa elenir. TALEP_KAPISI_HEPSI kapalıyken
    kapı yalnızca kategori dışı ürünlere uygulanır."""
    if config.FIYAT_KAPISI and u.get("fiyat_kapisi") is False:
        return ELENDI, "fiyat"
    if config.TALEP_KAPISI_HEPSI or u.get("genel"):
        if u.get("tr_satista"):
            return GECTI, None
        if u.get("tr_satista") is False or u.get("genel"):
            return ELENDI, "talep"
        return BEKLIYOR, "talep"
    return GECTI, None


def hat_ozeti(puanli_urunler: list[dict], secimler: list[dict]) -> str:
    """Günlük çalışmanın tek satırlık hat dökümü: kaç aday hangi kapıda kaldı."""
    durumlar = [kapi(u) for u in puanli_urunler]
    say = lambda d, k=None: sum(1 for x in durumlar if x[0] == d and (k is None or x[1] == k))  # noqa: E731
    return (f"Ürün hattı: {len(puanli_urunler)} aday → {say(GECTI)} kapılardan geçti, {say(BEKLIYOR)} talep kanıtı "
            f"bekliyor, {say(ELENDI, 'talep')} talep kapısında, {say(ELENDI, 'fiyat')} fiyat kapısında elendi → "
            f"{len(secimler)} öneri.")


def sec(puanli_urunler: list[dict], adet: int = OZET_ADET, gecmis: dict[int, list[str]] | None = None,
        bugun: date | None = None) -> list[dict]:
    """Kapılardan geçen ürünleri puan sırasıyla seçer; aynı kategoriden en fazla KATEGORI_BASINA_EN_FAZLA ürün.

    Öncelik sırası (her grup kendi içinde puan sırasıyla, liste dolana kadar): kapılardan geçen ürünler, talep
    kanıtı bekleyen kategori ürünleri, son olarak tekrar sınırını aşmış (dinlenen) ürünler. Elenen ürün hiç girmez.

    `gecmis` ({ürün id: [önerildiği günler]}, son YENI_PENCERE_GUN gün) verilirse her gün aynı ürünler gelmesin
    diye: son TEKRAR_PENCERE_GUN günde TEKRAR_EN_FAZLA_GUN günden fazla önerilen ürün dinlenir, sık önerilen ürün
    sıralamada geri düşer (tekrar_cezasi; puanı değişmez) ve listede en az YENI_URUN_KONTENJANI yeni (o dönemde
    hiç önerilmemiş) ürün olur."""
    gecmis = gecmis or {}
    bugun = bugun or date.today()
    durum = {u["id"]: kapi(u)[0] for u in puanli_urunler}
    uygun = [u for u in puanli_urunler if durum[u["id"]] != ELENDI]
    ceza = {u["id"]: tekrar_cezasi(u["id"], gecmis, bugun) for u in uygun}
    sira = lambda u: u["score"] - ceza[u["id"]][1]  # noqa: E731
    sirali = sorted(uygun, key=sira, reverse=True)
    sinir = config.TEKRAR_EN_FAZLA_GUN
    dinlenen = {u["id"] for u in uygun if sinir is not None and ceza[u["id"]][0] > sinir}
    oncelik = lambda u: (u["id"] in dinlenen, durum[u["id"]] != GECTI)  # noqa: E731

    secilen, sayac = [], {}
    for u in sorted(sirali, key=oncelik):   # kararlı sıralama: grup içinde puan sırası korunur
        k = u.get("category")
        if sayac.get(k, 0) >= KATEGORI_BASINA_EN_FAZLA:
            continue
        sayac[k] = sayac.get(k, 0) + 1
        secilen.append(u)
        if len(secilen) == adet:
            break

    yeni = (lambda u: u["id"] not in gecmis) if gecmis else (lambda u: False)
    eksik = config.YENI_URUN_KONTENJANI - sum(1 for u in secilen if yeni(u)) if gecmis else 0
    eklenen = set()
    for aday in sirali:
        if eksik <= 0:
            break
        if not yeni(aday) or aday in secilen or aday["score"] < config.YENI_EN_AZ_PUAN:
            continue
        for cikan in reversed(secilen):   # listenin en altındaki eski ürün yer açar
            if yeni(cikan) or oncelik(aday) > oncelik(cikan):   # kanıtsız yeni ürün kanıtlı ürünün yerini almaz
                continue
            ayni_kat = cikan.get("category") == aday.get("category")
            if sayac.get(aday.get("category"), 0) - ayni_kat >= KATEGORI_BASINA_EN_FAZLA:
                continue
            secilen.remove(cikan)
            sayac[cikan.get("category")] -= 1
            sayac[aday.get("category")] = sayac.get(aday.get("category"), 0) + 1
            secilen.append(aday)
            eklenen.add(aday["id"])
            eksik -= 1
            break
    secilen.sort(key=sira, reverse=True)

    def gerekce(u: dict) -> str:
        metin = neden(u)
        gun, c = ceza[u["id"]]
        if c:
            metin += (f" Son {config.TEKRAR_PENCERE_GUN} günde {gun} gün önerildi; yeni ürünlere yer açmak için "
                      f"sıralamada {c:g} puan geride.")
        if u["id"] in dinlenen:
            metin += f" Tekrar sınırını ({sinir} gün) aştı; liste başka ürünle dolmadığı için yine girdi."
        if durum[u["id"]] == BEKLIYOR:
            metin += " Türkiye'de talep kanıtı henüz aranmadı; kanıtlı ürün yetmediği için listeye girdi."
        if yeni(u):
            metin += (f" Yeni öneri: son {config.YENI_PENCERE_GUN} günde listeye girmemişti"
                      + (" (yeni ürün kontenjanından)." if u["id"] in eklenen else "."))
        return metin

    return [
        {"rank": i, "product_id": u["id"], "score": u["score"], "reason": gerekce(u),
         "video_idea": video_fikri(u), "instagram_caption": instagram.gonderi_metni(u), "urun": u}
        for i, u in enumerate(secilen, start=1)
    ]


def markdown(gun: date, secimler: list[dict], toplam: int, depo_adi: str,
             pazar_sonuclari: dict[int, dict] | None = None) -> str:
    pazar_sonuclari = pazar_sonuclari or {}
    satirlar = [
        f"# 3D Ürün Özeti — {gun.isoformat()}",
        "",
        f"Yazıcı: {YAZICI} · İncelenen model: {toplam} · Kaynak: MakerWorld · Veritabanı: {depo_adi}",
        "",
    ]
    aktif = sezon.aktif_sezonlar(gun)
    if aktif:
        satirlar += ["**Yaklaşan sezon:** " + " · ".join(sezon.yazi(s, k) for s, k in aktif)
                     + f" (temaya uyan modeller +{sezon.SEZON_BONUS} puan)", ""]
    satirlar += [
        "Lisans işaretleri: 🟢 satılabilir · 🟡 NC / kişisel kullanım: satılamaz, içerikte gösterilebilir · "
        "🔴 kontrol et. (Bilgilendirme amaçlıdır, hukuki görüş değildir.)",
        "",
        "Maliyet ve fiyat kaba tahmindir (config.py: filament TL/kg, saat maliyeti, fiyat çarpanı).",
        "",
        "| # | Ürün | Puan | Baskı süresi | Maliyet → Fiyat | Lisans |",
        "|---|------|-----:|--------------|-----------------|--------|",
    ]
    for s in secimler:
        u = s["urun"]
        fiyat = (f"~{u['cost_tl']:.0f} → {u['price_tl']:.0f} TL" if u.get("cost_tl") is not None else "-")
        satirlar.append(
            f"| {s['rank']} | [{u['name'].replace('|', '/')}]({u['url']}) | {s['score']} | "
            f"{analiz.sure_yazi(u.get('print_time_min'))} | {fiyat} | "
            f"{lisans.ETIKET[u['license_flag']].split(' ')[0]} |"
        )
    satirlar.append("")
    for s in secimler:
        u = s["urun"]
        satirlar += [
            f"## {s['rank']}. {u['name']} — {s['score']} puan",
            "",
        ]
        if u.get("image_url"):
            satirlar += [f"![{u['name']}]({u['image_url']})", ""]
        satirlar += [
            f"- **Link:** {u['url']}",
            f"- **Kategori:** {u.get('category') or '-'} · **Tasarımcı:** {u.get('creator') or '-'}",
            f"- **Neden seçildi:** {s['reason']}",
            f"- **Tahmini baskı süresi:** {analiz.sure_yazi(u.get('print_time_min'))}"
            + (f" · **Malzeme:** {u['material']}" if u.get("material") else ""),
            f"- **Maliyet:** {maliyet.yazi(u)}",
            *([f"- **Türkiye'de satışta:** {pazar.fiyat_yazi(pazar_sonuclari[s['product_id']], u.get('price_tl'))}"]
              + [f"  - {r['site']}: [{(r.get('title') or 'ürün')[:60].replace(']', ')')}]({pazar.satis_linki(r) or '#'})"
                 + (f" — {r['price']:.0f} TL" if r.get("price") is not None else "")
                 + (" (bağımsız mağaza)" if r.get("pazar_yeri") is False else "")
                 + (" (görsel eşleşme)" if r.get("kaynak") == "görsel" else "")
                 + (" ✓ fotoğraf aynı" if r.get("gorsel_karar") == "ayni" else "")
                 for r in pazar.ayni_urunler(pazar_sonuclari[s["product_id"]])[:6]]
              if s["product_id"] in pazar_sonuclari else []),
            *([f"- **{pazar.sosyal_yazi(pazar_sonuclari[s['product_id']])}**"]
              + [f"  - {r['site']}: [{(r.get('title') or 'gönderi')[:60]}]({r['link']}){pazar.sosyal_etiket(r)}"
                 for r in pazar.sosyal_yerler(pazar_sonuclari[s["product_id"]], en_fazla=4)]
              if pazar.sosyal_yazi(pazar_sonuclari.get(s["product_id"])) else []),
            f"- **Lisans:** {u.get('license') or 'belirtilmemiş'} → {lisans.ETIKET[u['license_flag']]}"
            + (" (ayar: MakerWorld modelleri satılabilir sayılıyor; gerçek lisans sınıfı: "
               f"{lisans.ETIKET[u.get('lisans_sinifi') or lisans.siniflandir(u.get('license'))]})"
               if MAKERWORLD_HEPSI_SATILABILIR else ""),
            *([f"- **Marka/karakter uyarısı:** adında {', '.join(u['score_detail']['marka'])} geçiyor; hak sahibi "
               f"şikâyetiyle ilan kaldırılabilir ({u['score_detail']['marka_cezasi']} puan düşüldü)"]
              if (u.get("score_detail") or {}).get("marka") else []),
            "- **Video fikri:**",
            *[f"  - {satir}" for satir in s["video_idea"].splitlines()],
            "",
        ]
    return "\n".join(satirlar)


def rapor_yaz(klasor: Path, gun: date, icerik: str) -> Path:
    klasor.mkdir(parents=True, exist_ok=True)
    yol = klasor / f"{gun.isoformat()}.md"
    yol.write_text(icerik, encoding="utf-8")
    return yol
