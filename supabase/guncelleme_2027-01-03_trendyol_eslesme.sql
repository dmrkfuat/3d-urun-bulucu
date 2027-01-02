-- 3D Ürün Bulucu — güncelleme: Trendyol ürününe eşleşen MakerWorld modelleri
-- Supabase panel > SQL Editor'e yapıştırıp "Run" ile bir kez çalıştırılır. Tekrar çalıştırmak zararsızdır.
-- Önce guncelleme_2026-11-11_trendyol.sql çalıştırılmış olmalıdır.
--
-- Ne değişir: haftalık Trendyol analizi, en çok satan ürünlere bulduğu MakerWorld modellerini artık ürün
-- satırına yazar. Günlük analiz bunu okur: görselle eşleşen model Türkiye'de talep kanıtı sayılır ve
-- Trendyol fiyatı fiyat tavanına girer. Sütun yoksa analiz eşleşmeleri kaydetmeden devam eder.

alter table trendyol_products add column if not exists eslesmeler jsonb;
