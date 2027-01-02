"""Tek fiyat formülü: günlük analiz (Python) ile panel (panel/fiyat.js) aynı ayar dosyasından aynı fiyatı verir."""
import json
import shutil
import subprocess

import pytest

from urun_bulucu import config, maliyet

PANEL = config.KOK / "panel"
GRAMLAR = [1, 3, 8, 21, 35, 47, 56, 60, 61, 90, 150, 320, 800]
DAKIKALAR = [5, 16, 38, 59, 120, 240, 360, 645, 1440]
KARGOLAR = [0, 59.9, 120]


def test_ayarlar_tek_dosyadan_okunur():
    ayar = json.loads((PANEL / "fiyat.json").read_text(encoding="utf-8"))
    assert config.FIYAT_AYARI == ayar
    assert config.FILAMENT_TL_KG == ayar["filament_tl_kg"] and config.FIRE_ORANI == ayar["fire_orani"]
    assert config.SAAT_MALIYETI_TL == ayar["saat_maliyeti_tl"]
    assert [list(k) for k in config.FIYAT_KADEMELERI] == ayar["fiyat_kademeleri"]
    assert config.EN_DUSUK_FIYAT_TL == ayar["en_dusuk_fiyat_tl"] and config.YUVARLAMA_TL == ayar["yuvarlama_tl"]


def test_canli_formul_ornekleri():
    # Canlı günlük analizin hesabı (kullanıcı kararı, 2027-01-02): (filament + saat × 3 TL) × 3, 50 TL üstü × 2,5.
    assert maliyet.hesapla(90, 360)["fiyat_tl"] == 245      # (79,2 + 18) × 2,5 = 243
    assert maliyet.hesapla(21, 38)["fiyat_tl"] == 65        # (18,48 + 1,9) × 3 = 61,1
    assert maliyet.hesapla(3, 11)["fiyat_tl"] == 50         # en düşük fiyat
    assert maliyet.hesapla(60, 120)["fiyat_tl"] == 150      # maliyet 58,8: eşikteki 3 × 50 taban kalır


def test_panelde_ayri_fiyat_sabiti_yok():
    js = (PANEL / "uygulama.js").read_text(encoding="utf-8")
    for yasak in ("FIYAT_VARSAYILAN", "0.0599", "filamentKg", "saatUcreti", "localStorage.getItem(\"fiyatAyar\")"):
        assert yasak not in js, f"panelde ayrı fiyat ayarı kalmış: {yasak}"
    html = (PANEL / "index.html").read_text(encoding="utf-8")
    assert html.index('src="fiyat.js"') < html.index('src="uygulama.js"')
    assert "data-ayar" not in html


@pytest.mark.skipif(not shutil.which("node"), reason="node yok")
def test_panel_ve_python_ayni_sonucu_verir():
    betik = """
      const F = require(process.argv[1] + "/fiyat.js"), a = require(process.argv[1] + "/fiyat.json");
      const g = JSON.parse(process.argv[2]);
      const c = [];
      for (const gram of g.gramlar) for (const dk of g.dakikalar) {
        const h = F.hesapla(gram, dk, a);
        c.push([h.maliyet_tl, h.fiyat_tl, h.saatlik_kazanc_tl, F.piyasaFiyati(h.maliyet_tl, gram * 7, a),
                g.kargolar.map((k) => F.shopierFiyati(h.fiyat_tl, k, a).satis)]);
      }
      console.log(JSON.stringify({c, bos: [F.hesapla(0, 10, a), F.hesapla(10, 0, a)]}));
    """
    girdi = json.dumps({"gramlar": GRAMLAR, "dakikalar": DAKIKALAR, "kargolar": KARGOLAR})
    cikti = json.loads(subprocess.run(["node", "-e", betik, str(PANEL), girdi], capture_output=True, text=True,
                                      check=True).stdout)
    assert cikti["bos"] == [None, None] and maliyet.hesapla(0, 10) is None
    i = 0
    for gram in GRAMLAR:
        for dk in DAKIKALAR:
            py = maliyet.hesapla(gram, dk)
            m, f, s, piyasa, shopier = cikti["c"][i]
            i += 1
            assert f == py["fiyat_tl"], (gram, dk)
            assert m == pytest.approx(py["maliyet_tl"], abs=0.11) and s == pytest.approx(py["saatlik_kazanc_tl"], abs=0.11)
            assert piyasa == maliyet.piyasa_fiyati(m, gram * 7), (gram, dk)
            assert shopier == [maliyet.shopier_fiyati(py["fiyat_tl"], k)["satis"] for k in KARGOLAR], (gram, dk)
