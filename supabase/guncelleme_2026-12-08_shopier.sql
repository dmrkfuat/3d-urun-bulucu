-- 3D Ürün Bulucu — güncelleme: Shopier'e ürün yükleme sırası
-- Supabase panel > SQL Editor'e yapıştırıp "Run" ile bir kez çalıştırılır. Tekrar çalıştırmak zararsızdır.
-- Önce guncelleme_2026-11-09_panel.sql çalıştırılmış olmalıdır (panel_izinli_mi fonksiyonu).

-- Panelde "Shopier'e yükle" düğmesine basılan ürün buraya 'bekliyor' olarak yazılır; GitHub Actions
-- (python -m urun_bulucu.shopier) Shopier API'siyle yükler ve sonucu aynı satıra yazar.
create table if not exists shopier_urunler (
  id bigint generated always as identity primary key,
  product_id bigint not null references products(id) on delete cascade,
  title text not null check (char_length(title) between 3 and 150),
  description text not null default '' check (char_length(description) <= 5000),
  price_tl numeric(10, 2) not null check (price_tl > 0),        -- Shopier'de görünecek satış fiyatı
  shipping_payer text not null default 'buyerPays' check (shipping_payer in ('buyerPays', 'sellerPays')),
  category text,                                                 -- Shopier'deki kategori adı (yoksa oluşturulur)
  status text not null default 'bekliyor'
    check (status in ('bekliyor', 'isleniyor', 'yuklendi', 'hata')),
  shopier_id text,
  shopier_url text,
  error text,
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now(),
  uploaded_at timestamptz
);
-- Aynı ürün iki kez sıraya girmesin / iki kez yüklenmesin ('hata' kaydı yeniden denemeye engel olmaz).
create unique index if not exists shopier_urunler_tek on shopier_urunler (product_id)
  where status in ('bekliyor', 'isleniyor', 'yuklendi');
create index if not exists shopier_urunler_status_idx on shopier_urunler (status, created_at);
alter table shopier_urunler enable row level security;

-- Panel: sıraya ekler (yalnızca 'bekliyor'), okur, işlenmekte olmayanı siler (sıradan çıkarma, hatalıyı
-- yeniden deneme, yüklenmiş kaydı unutma). Sonuç alanlarını yalnızca sunucu (gizli anahtar) yazar.
grant select, insert, delete on shopier_urunler to authenticated;

drop policy if exists panel_okur on shopier_urunler;
create policy panel_okur on shopier_urunler for select to authenticated using (panel_izinli_mi());
drop policy if exists panel_ekler on shopier_urunler;
create policy panel_ekler on shopier_urunler for insert to authenticated
  with check (panel_izinli_mi() and status = 'bekliyor'
              and shopier_id is null and shopier_url is null and error is null);
drop policy if exists panel_siler on shopier_urunler;
create policy panel_siler on shopier_urunler for delete to authenticated
  using (panel_izinli_mi() and status <> 'isleniyor');
