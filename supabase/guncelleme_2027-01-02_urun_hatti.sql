-- 3D Ürün Bulucu — güncelleme: ürün hattı (baskı → ürün → Reel taslağı → onay)
-- Supabase panel > SQL Editor'e yapıştırıp "Run" ile bir kez çalıştırılır. Tekrar çalıştırmak zararsızdır.
-- Önce guncelleme_2026-11-10_instagram.sql çalıştırılmış olmalıdır.
--
-- Ne değişir: Instagram gönderilerine 'taslak' durumu eklenir. Yazıcı köprüsü, siparişsiz biten baskıyı üretim
-- planındaki ürüne bağlar ve timelapse'ten bir taslak oluşturur (yalnızca sunucu anahtarıyla eklenebilir).
-- Panel taslağı yalnızca onaylayabilir ('bekliyor'a alır, saatini seçer) ya da silebilir; taslak onaylanmadan
-- paylaşılmaz (paylaşım görevi yalnızca 'bekliyor' gönderileri alır).

alter table instagram_posts drop constraint if exists instagram_posts_status_check;
alter table instagram_posts add constraint instagram_posts_status_check
  check (status in ('taslak', 'bekliyor', 'isleniyor', 'paylasildi', 'hata'));

-- Panel: taslağı, bekleyeni ve hatalıyı günceller; güncelleme sonunda durum yalnızca 'bekliyor' olabilir.
drop policy if exists panel_gunceller on instagram_posts;
create policy panel_gunceller on instagram_posts for update to authenticated
  using (panel_izinli_mi() and status in ('taslak', 'bekliyor', 'hata'))
  with check (panel_izinli_mi() and status = 'bekliyor');
