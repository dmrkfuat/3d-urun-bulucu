-- 3D Ürün Bulucu — güncelleme: güvenilir zamanlayıcı (Supabase pg_cron → GitHub Actions)
--
-- Neden: GitHub'ın kendi zamanlayıcısı bu depoda çok gecikiyor (15 dakikada bir çalışması gereken paylaşım
-- görevi ortalama 6 saatte bir çalıştı; 20:00 analizi 23:40-03:52 arasında başladı). Bu dosya zamanlamayı
-- Supabase'e taşır: veritabanı dakikada bir bakar, saati gelen Instagram gönderisi ya da sıradaki Shopier ürünü
-- varsa "Instagram paylaşımı" görevini o anda başlatır; günlük analizi de her gün 20:00'de (Türkiye) başlatır.
-- GitHub'daki zamanlamalar yedek olarak kalır (analiz o gün yapıldıysa yedek çalışma atlanır).
--
-- Kurulum (bir kez):
--   1) GitHub > Settings > Developer settings > Fine-grained personal access tokens > Generate new token:
--      Repository access: yalnızca dmrkfuat/3d-urun-bulucu · Permissions: Actions = Read and write.
--   2) Supabase panel > SQL Editor'de, <TOKEN> yerine o token'ı yazarak çalıştır (token bu dosyaya YAZILMAZ):
--        select vault.create_secret('<TOKEN>', 'github_actions_token');
--   3) Bu dosyanın tamamını SQL Editor'e yapıştırıp "Run" ile çalıştır. Tekrar çalıştırmak zararsızdır.
-- Token'ı yenilemek için:  select vault.update_secret(id, '<YENİ TOKEN>') from vault.secrets where name = 'github_actions_token';
-- Kapatmak için:           select cron.unschedule('instagram-paylasim'); select cron.unschedule('gunluk-analiz');

create extension if not exists pg_cron;
create extension if not exists pg_net;

-- Bir GitHub Actions görevini (workflow_dispatch) başlatır; pg_net isteğinin numarasını döndürür.
create or replace function public.github_gorevi_baslat(dosya text, girdiler jsonb default '{}'::jsonb)
returns bigint
language plpgsql
security definer
set search_path = ''
as $$
declare
  token text;
  istek bigint;
begin
  select decrypted_secret into token from vault.decrypted_secrets where name = 'github_actions_token';
  if token is null then
    raise exception 'github_actions_token bulunamadı (vault.create_secret ile ekle)';
  end if;
  select net.http_post(
    url := 'https://api.github.com/repos/dmrkfuat/3d-urun-bulucu/actions/workflows/' || dosya || '/dispatches',
    headers := jsonb_build_object(
      'Authorization', 'Bearer ' || token,
      'Accept', 'application/vnd.github+json',
      'X-GitHub-Api-Version', '2022-11-28',
      'User-Agent', '3d-urun-bulucu-zamanlayici',
      'Content-Type', 'application/json'),
    body := jsonb_build_object('ref', 'main', 'inputs', girdiler)
  ) into istek;
  return istek;
end;
$$;

-- Son tetikleme zamanı: aynı iş için görev üst üste başlatılmasın.
create table if not exists zamanlayici_durum (
  ad text primary key,
  son_tetikleme timestamptz not null
);
alter table zamanlayici_durum enable row level security;   -- politika yok: yalnızca sunucu (gizli anahtar) ve bu fonksiyonlar

-- Saati gelen gönderi ya da sıradaki Shopier ürünü varsa paylaşım görevini başlatır. Görev ~2-10 dakika sürer;
-- bu yüzden son tetiklemeden sonra 10 dakika beklenir (görev çalışırken yeniden başlatılmaz).
create or replace function public.paylasim_zamani_geldiyse_baslat()
returns text
language plpgsql
security definer
set search_path = ''
as $$
declare
  son timestamptz;
  is_var boolean;
begin
  select son_tetikleme into son from public.zamanlayici_durum where ad = 'instagram';
  if son is not null and son > now() - interval '10 minutes' then
    return 'bekleniyor';
  end if;
  select exists (select 1 from public.instagram_posts where status = 'bekliyor' and scheduled_at <= now())
      or exists (select 1 from public.instagram_posts where status = 'isleniyor')
      or exists (select 1 from public.shopier_urunler where status = 'bekliyor')
    into is_var;
  -- Panelden sorulan model sorgusu (guncelleme_2027-01-03_model_sorgusu.sql çalıştırıldıysa).
  if not is_var and to_regclass('public.model_sorgulari') is not null then
    execute 'select exists (select 1 from public.model_sorgulari where durum = ''bekliyor'')' into is_var;
  end if;
  if not is_var then
    return 'is yok';
  end if;
  insert into public.zamanlayici_durum (ad, son_tetikleme) values ('instagram', now())
    on conflict (ad) do update set son_tetikleme = excluded.son_tetikleme;
  perform public.github_gorevi_baslat('instagram.yml');
  return 'baslatildi';
end;
$$;

revoke all on function public.github_gorevi_baslat(text, jsonb) from public, anon, authenticated;
revoke all on function public.paylasim_zamani_geldiyse_baslat() from public, anon, authenticated;

-- Zamanlamalar (pg_cron saatleri UTC'dir). Aynı adla yeniden çalıştırınca eskisinin yerine geçer.
select cron.schedule('instagram-paylasim', '* * * * *', $$select public.paylasim_zamani_geldiyse_baslat()$$);
select cron.schedule('gunluk-analiz', '0 17 * * *',      -- her gün 20:00 (Türkiye)
                     $$select public.github_gorevi_baslat('gunluk.yml', '{"yoksa": "true"}'::jsonb)$$);

-- Denetim:  select * from cron.job;                                   -- iki iş görünmeli
--           select public.paylasim_zamani_geldiyse_baslat();          -- 'is yok' / 'baslatildi'
--           select status_code, content from net._http_response order by id desc limit 3;   -- 204 = başlatıldı
