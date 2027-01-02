-- 3D Ürün Bulucu — güncelleme: elle model sorgusu ("bu ürünün ücretsiz modeli var mı, kaça satarım?")
-- Supabase panel > SQL Editor'e yapıştırıp "Run" ile bir kez çalıştırılır. Tekrar çalıştırmak zararsızdır.
-- Önce guncelleme_2026-11-09_panel.sql çalıştırılmış olmalıdır (panel_izinli_mi fonksiyonu).
--
-- Panelin Fiyat sekmesinde yazılan ürün adı buraya 'bekliyor' olarak düşer; sunucu (python -m urun_bulucu.sorgu:
-- Instagram görevi ve açıksa yazıcı köprüsü) MakerWorld'de ücretsiz modeli, tek formülle fiyatı ve Türkiye'deki
-- 3D baskı ilanlarını bulup sonucu aynı satıra yazar.

create table if not exists model_sorgulari (
  id bigint generated always as identity primary key,
  sorgu text not null check (char_length(sorgu) between 2 and 120),
  durum text not null default 'bekliyor' check (durum in ('bekliyor', 'isleniyor', 'tamam', 'hata')),
  sonuc jsonb,
  hata text,
  created_at timestamptz not null default now(),
  guncellendi timestamptz not null default now()
);
create index if not exists model_sorgulari_durum_idx on model_sorgulari (durum, id);
alter table model_sorgulari enable row level security;

-- Panel: sorgu ekler (yalnızca 'bekliyor', sonuçsuz), okur, siler. Sonucu yalnızca sunucu (gizli anahtar) yazar.
grant select, insert, delete on model_sorgulari to authenticated;

drop policy if exists panel_okur on model_sorgulari;
create policy panel_okur on model_sorgulari for select to authenticated using (panel_izinli_mi());
drop policy if exists panel_ekler on model_sorgulari;
create policy panel_ekler on model_sorgulari for insert to authenticated
  with check (panel_izinli_mi() and durum = 'bekliyor' and sonuc is null and hata is null);
drop policy if exists panel_siler on model_sorgulari;
create policy panel_siler on model_sorgulari for delete to authenticated using (panel_izinli_mi());
