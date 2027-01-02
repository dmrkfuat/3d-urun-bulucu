// Tek fiyat formülü: günlük analizin hesabı (urun_bulucu/maliyet.py) ile aynıdır.
// Ayarlar panel/fiyat.json'dan gelir; Python da aynı dosyayı okur (urun_bulucu/config.py). Formül burada ve
// maliyet.py'de birer kez yazılıdır; tests/test_fiyat_tek.py ikisinin her girdi için aynı sonucu verdiğini
// node ile çalıştırarak denetler. Fiyatı değiştirmek için yalnızca fiyat.json değişir.
(function (kok) {
  "use strict";

  // Fiyatı yuvarlama adımının katına yukarı yuvarlar; önce kuruşa (maliyet._yuvarla gibi: 235,0000001 → 235).
  function yuvarla(tl, ayar) {
    const adim = ayar.yuvarlama_tl;
    return Math.ceil(Math.round(tl * 100) / 100 / adim) * adim;
  }

  // Maliyetin kademeli çarpanla fiyatı. Her kademe maliyeti kendi üst eşiğine kadar kendi çarpanıyla fiyatlar,
  // en büyüğü alınır: eşik geçilince fiyat düşmez.
  function carpanliFiyat(maliyet, ayar) {
    const kademeler = ayar.fiyat_kademeleri.slice().sort((a, b) => a[0] - b[0]);
    let fiyat = 0;
    kademeler.forEach(([esik, carpan], i) => {
      if (maliyet < esik) return;
      const ust = i + 1 < kademeler.length ? kademeler[i + 1][0] : maliyet;
      fiyat = Math.max(fiyat, carpan * Math.min(maliyet, ust));
    });
    return fiyat;
  }

  // gram ve dakikadan maliyet, fiyat ve döküm. Geçersiz girdide null.
  function hesapla(gram, dakika, ayar) {
    if (!(gram > 0) || !(dakika > 0)) return null;
    const saat = dakika / 60;
    const filament = gram * (1 + ayar.fire_orani) * ayar.filament_tl_kg / 1000;
    const makine = saat * ayar.saat_maliyeti_tl;
    const maliyet = filament + makine;
    const ham = carpanliFiyat(maliyet, ayar);
    const fiyat = yuvarla(Math.max(ayar.en_dusuk_fiyat_tl, ham), ayar);
    return {
      maliyet_tl: Math.round(maliyet * 10) / 10,
      fiyat_tl: fiyat,
      saatlik_kazanc_tl: Math.round((fiyat - maliyet) / saat * 10) / 10,
      filament_tl: filament, makine_tl: makine, ham_fiyat_tl: ham, carpan: maliyet > 0 ? ham / maliyet : 0,
    };
  }

  // Aynı ürünün Türkiye'deki ortanca fiyatı biliniyorsa: ortancanın biraz altı, ama maliyetin belli katından az değil.
  function piyasaFiyati(maliyet, medyan, ayar) {
    return Math.max(yuvarla(medyan * ayar.piyasa_fiyat_orani, ayar),
      yuvarla(maliyet * ayar.piyasa_en_az_kar_carpani, ayar), ayar.en_dusuk_fiyat_tl);
  }

  // Shopier'e yazılacak fiyat: kesinti (ve satıcı öderse kargo) düşünce elde önerilen fiyat kalsın.
  function shopierFiyati(fiyat, kargo, ayar) {
    const satis = yuvarla((fiyat + ayar.shopier_sabit_tl + (kargo || 0)) / (1 - ayar.shopier_kesinti_orani), ayar);
    return { satis, kesinti: satis * ayar.shopier_kesinti_orani + ayar.shopier_sabit_tl };
  }

  const Fiyat = { yuvarla, carpanliFiyat, hesapla, piyasaFiyati, shopierFiyati };
  if (typeof module !== "undefined" && module.exports) module.exports = Fiyat;
  else kok.Fiyat = Fiyat;
})(typeof window !== "undefined" ? window : globalThis);
