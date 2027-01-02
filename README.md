# 3D Ürün Bulucu

3D yazıcıda (Bambu Lab P1S Combo, AMS) basıp Instagram/TikTok'ta paylaşılacak popüler modelleri bulur,
her birine **içerik puanı** verir ve her gün **en iyi 10 ürünün özetini** yazar.

Özet `raporlar/` klasörüne `2026-11-09.md` gibi bir dosya olarak kaydedilir. Her üründe:
link, kapak görseli, neden seçildiği, tahmini baskı süresi, **maliyet → önerilen fiyat**, lisans durumu
ve modele özel bir **video planı** (kanca, çekim adımları, açıklama, hashtag) bulunur.

- **Telegram:** her gün ilk 3 ürün kapak görseliyle telefona gelir; analiz çalışmazsa hata uyarısı,
  takip edilen tasarımcılar yeni model yüklerse bildirim gelir.
- **Sezon takvimi:** Yılbaşı, Sevgililer Günü, Anneler/Babalar Günü, bayramlar, Cadılar Bayramı,
  okula dönüş ve Öğretmenler Günü'nden 4-8 hafta önce temaya uyan modeller +5 puan alır (`sezon.py`).
- **E-ticaret araştırması (isteğe bağlı):** özetteki ürünlerin (1. sıradan başlayarak) kapak görseli + "<Türkçe ad> 3d baskı" metniyle Google
  Lens (SerpApi; GIF kapaklar yerine gerçek baskı fotoğrafı) ve aynı metinle Google Alışveriş araması.
  Görsel eşleşmeler yalnızca başlığı ürünle ilgili bir kelime içeriyorsa sayılır; Temu/DHgate gibi
  yurt dışı toptan siteler bağımsız mağaza sayılmaz.
  **Aynı ürün şartı:** bir sonuç ancak başlığında modelin ayırt edici kavramları geçerse "aynı ürün"
  sayılır (tür/sezon kelimeleri — figür, süs, yılbaşı, fidget, kutu — sayılmaz). Görsel eşleşmede en az
  2 kavram (model tek kavramlıysa o), metin aramasında model en az 2 kavramlı olmalı ve ikisi de geçmeli.
  Örn. "Personalized Reindeer Sweater Ornament" için {geyik, kazak} gerekir; her geyik figürü sayılmaz.
  Yalnızca aynı ürünler fiyata, piyasa bonusuna ve satış bağlantılarına girer; diğerleri "aynı
  kategoride, farklı ürün" olarak ayrı gösterilir. Kayıtlı sonuçlar her gün bu kurala göre yeniden
  işaretlenir (yeni arama yapılmaz). Klavye switch'i gibi "3D baskı için" satılan parçalar elenir.
  Arama metnine ürün tipi eklenir (ad + MakerWorld etiketlerinden: "grinch mini figür", "yılbaşı süsü").
  3'ten az sonuç gelirse ve SerpApi'de 40'tan fazla hak kaldıysa daha geniş metinle ("fidget" →
  "stres oyuncağı") bir arama daha yapılır (`PAZAR_YEDEK_ARAMA`). **Yalnızca 3D baskı ürünler** karşılaştırılır (fabrika
  üretimi ve dijital model dosyaları elenir). Trendyol, Hepsiburada, n11, Amazon TR, Çiçeksepeti, Pazarama,
  PttAVM, Etsy ve 3D baskı satan bağımsız Türk mağazaları tutulur (`config.PAZAR_SITELERI`,
  `PAZAR_BAGIMSIZ_MAGAZALAR`). Siteler doğrudan taranmaz (Trendyol
  robots.txt aramayı yasaklıyor, Hepsiburada/n11 otomatik isteği engelliyor). `SERPAPI_KEY` gerekir.
- **Web paneli:** <https://dmrkfuat.github.io/3d-urun-bulucu/> — iş akışı sırasıyla dört sekme:
  **Ürünler** (bugünün önerileri ve Türkiye'de çok satanlar; kartta satış fiyatı, maliyet, kâr, "Üretime ekle"
  ve "Instagram'da paylaş"), **Üretim** (baskı planı: toplam süre, kaç gün, renk renk filament listesi),
  **Instagram** (erişim, beğeni, yorum, kaydetme, paylaşım, etkileşim oranı; sıradaki ve paylaşılan gönderiler)
  ve **Siparişler**. "Bastım / video çektim / sattım" işaretleri, not, video fikri ve indirme grafiği kartın
  "Ayrıntılar ve işaretler" bölümündedir; **tüm ürünlerde arama/sıralama**, **tasarımcı takibi** ve kategoriye
  göre satış ve kâr "Diğer" menüsündedir. Yalnızca izinli e-postayla giriş yapılır.

---

## Şu an ne çalışıyor?

| Kaynak | Durum | Not |
|---|---|---|
| **MakerWorld** | ✅ Çalışıyor | Anahtar gerekmez. Sitenin kendi JSON uçlarıyla (resmi/belgelenmiş API değil). robots.txt izinli; kullanım şartlarında otomatik erişim yasağı yok (Kasım 2026). Baskı süresi P1S profilinden gelir. |
| Thingiverse | ✖ Kaldırıldı | Kasım 2026'da API'nin önüne Cloudflare bot kontrolü geldi (403). Eski kayıtlar veritabanında duruyor. |
| Printables | ⏸ Beklemede | Resmi API yok; site otomatik erişime Cloudflare bot kontrolü uyguluyor. |
| Etsy | ✍️ Elle liste + 🧶 API (isteğe bağlı) | Etsy API'si satış adedi vermez. Gördüğünüz çok satanları `talep/etsy_talep.csv` dosyasına yazarsınız (4. adım). `ETSY_API_KEY` varsa her ürünün Etsy'deki benzerlerinin **favori sayısı** da okunur (6d). |
| Google Trends | ✖ Kapalı | Sizin tercihinizle atlandı; ücretsiz resmi API'si de yok. TikTok Creative Center ve Pinterest Trends'in de herkese açık API'si olmadığı için eklenmedi. |

Veritabanı: `.env` içinde Supabase anahtarları varsa **Supabase**, yoksa bilgisayardaki
`data/urunler.db` dosyası kullanılır. İkisi de aynı tabloları tutar: `sources`, `products`,
`product_snapshots` (günlük sayılar — "son 7 günde artış" için), `weekly_picks` (özet seçimleri).
Aynı model iki kez eklenmez; tekrar görüldüğünde sayıları güncellenir.

---

## Kurulum ve çalıştırma (adım adım)

### 1. Python

Bu bilgisayarda Python 3.13 zaten kurulu. Başka bir bilgisayarda: <https://www.python.org/downloads/>
adresinden indirip kurun; kurulumda **"Add python.exe to PATH"** kutusunu işaretleyin.

### 2. Çalıştırın

Proje klasöründeki **`calistir.bat`** dosyasına çift tıklayın. İlk seferde gerekli paketleri kurar.
Program yaklaşık 2-3 dakikada (istekleri yavaş ve az sayıda yaparak) MakerWorld'den modelleri
toplar, puanlar ve özeti yazar. Anahtar gerekmez.
Bitince `raporlar` klasöründeki bugünün tarihli dosyayı açın.

> İpucu: `.md` dosyalarını VS Code'da açıp sağ üstteki "Önizleme" düğmesiyle görsellerle birlikte okuyabilirsiniz.

### 3. (İsteğe bağlı) Supabase

1. <https://supabase.com> panelinde projenizi açın.
2. **SQL Editor** → `supabase/schema.sql` dosyasının içeriğini yapıştırıp **Run**.
3. **Project Settings → API Keys** bölümünden `Project URL` ve **secret** (`sb_secret_...`) anahtarını
   `.env` içindeki `SUPABASE_URL=` ve `SUPABASE_KEY=` satırlarına yazın.

Bundan sonra veriler Supabase'e yazılır. `.env` dosyası gizlidir ve GitHub'a **gönderilmez**.

### 4. Etsy talep listesi (isteğe bağlı)

Etsy'de (ABD veya Türkiye) çok satan 3D baskı ürünleri gördükçe `talep/etsy_talep.csv`
dosyasına (Excel veya Not Defteri ile) satır ekleyin:

```csv
anahtar_kelime,ulke,not
articulated dragon,US,ilk sayfada çok yorum var
kablo düzenleyici,TR,
```

Adında bu kelimeler geçen modeller **+5 puan** alır ve özette "Etsy talep listenizle eşleşiyor" yazar.

### 5. Her gün otomatik çalışma (GitHub)

Depoda `.github/workflows/gunluk.yml` her gün **20:00 (Türkiye)** saatinde çalışır,
özeti `raporlar/` klasörüne kaydeder. Bilgisayarınızın açık olması gerekmez.
Supabase kullanıyorsanız anahtarların GitHub'a da girilmesi gerekir:
GitHub'da depo → **Settings → Secrets and variables → Actions → New repository secret**:
`SUPABASE_URL`, `SUPABASE_KEY`.

Elle çalıştırmak için: depo → **Actions → Günlük ürün analizi → Run workflow**.

### 6. Telegram bildirimi (isteğe bağlı)

1. Telegram'da **@BotFather** → `/newbot` → ad ve sonu `bot` ile biten kullanıcı adı verin.
2. Verilen anahtarı `.env` içine `TELEGRAM_BOT_TOKEN=` olarak yazın.
3. Kendi botunuzu açıp **Başlat**'a basın; sohbet numarasını (`TELEGRAM_CHAT_ID`) bulmak için gerekir.
4. GitHub Secrets'a `TELEGRAM_BOT_TOKEN` ve `TELEGRAM_CHAT_ID` ekleyin.

### 6b. E-ticaret araştırması (isteğe bağlı)

1. <https://serpapi.com> adresinde ücretsiz hesap açın (ayda 250 arama).
2. **Dashboard → API Key** değerini `.env` içine `SERPAPI_KEY=` olarak yazın ve GitHub Secrets'a
   `SERPAPI_KEY` adıyla ekleyin.
3. Günde en fazla 3 ürün aranır (ürün başına 2 arama; `config.py` → `PAZAR_GUNLUK_ADET`), aynı ürün 14 gün içinde tekrar
   aranmaz. Görsel benzerliği kesin eşleşme değildir; sonuçlar "benzer ürün" olarak okunmalıdır.
   **Aylık bütçe** (`kota.py`): kalan hak, SerpApi hesabının bildirdiği yenileme tarihine kadar kalan
   günlere bölünür (ör. 9 hak / 13 gün → o gün arama yok). Haftalık keşif (~26 arama) ve Trendyol Lens'i
   yalnızca sonrasında her gün için en az 2 arama kalıyorsa çalışır; böylece hak ay ortasında bitmez.
   Bir arama hata verirse o ana kadar arananlar yine kaydedilir.
   **Yedek (isteğe bağlı):** <https://serper.dev> anahtarı `SERPER_KEY` olarak eklenirse SerpApi hakkı
   bittiğinde Google Alışveriş aramaları Serper'dan yapılır (Google Lens'in yedeği yoktur).
4. **Fotoğrafla doğrulama (isteğe bağlı, ücretli):** bulunan ilanların fotoğrafları MakerWorld görseliyle
   Claude'a (Anthropic API, `gorsel.py`) gösterilir; her ilan için "aynı / farklı / belirsiz" kararı alınır.
   Karar varsa başlıktaki kelimelerden önce gelir (başlığı eksik ama fotoğrafı aynı ilan da bulunur);
   "belirsiz" veya anahtar yoksa kelime kuralı geçerlidir. <https://platform.claude.com> → API Keys'ten
   anahtar alıp `.env` içine `ANTHROPIC_API_KEY=` olarak yazın ve GitHub Secrets'a aynı adla ekleyin.
   Ürün başına tek istek, bir çalışmada en çok 10 ürün (`GORSEL_CALISMA_SINIRI`); her çalışmada kullanılan
   token ve tahmini ücret yazdırılır. Kararı verilen ilan bir daha sorulmaz.

**Pazar keşfi: Türkiye'de çok satan 3D baskılar → MakerWorld modeli** (`kesif.py`, haftada bir)

Günlük analizin tersi: MakerWorld'de popüler olandan değil, Türkiye'de satılandan başlar.
1. Google Alışveriş'te kategori aramaları (`config.py` → `KESIF_SORGULARI`; yaklaşan sezon eklenir).
2. Aynı ürünün ilanları kümelenir. Google Alışveriş satış adedi vermediği için talep işareti, aynı
   ürünü satan **farklı satıcı sayısıdır** (satıcılar satan ürünü kopyalar). Satıcı, başlığın başındaki
   markadan anlaşılır ("Bezos 3D Baskı ..."); bir satıcının her renk için açtığı ilanlar tek sayılır,
   tek mağazanın ürünleri listelenmez (en az 2 satıcı). Tek sitede (ör. yalnızca Trendyol'da) birden
   çok satıcının sattığı ürünler de sayılır.
3. En çok satılan 8 ürünün fotoğrafıyla Google Lens: aynı ürünü satan diğer ilanlar eklenir ve
   sonuçlarda MakerWorld model sayfası çıkarsa **🎯 görsel eşleşme** (birebir kaynak model) olur.
4. Ürün adının İngilizcesiyle MakerWorld'de ücretsiz arama: **🔤 isimle bulundu**. Yalnızca en az
   2 ayırt edici kelimenin hepsi model adında geçiyorsa; panelde görseller yan yana gösterilir.
5. Eşleşen modelin baskı süresi ve maliyeti MakerWorld'den alınır; kâr = piyasa ortancası − maliyet.
6. **Trendyol yelpazesi:** her kategori Google Alışveriş'in kendi "Mağazalar → Trendyol" süzgeciyle bir
   kez daha aranır (sorgu başına +1 arama; `KESIF_TRENDYOL`). Trendyol'a hiç istek atılmaz; Google'ın
   dizini kullanılır. Raporda kategori başına Trendyol'daki 3D baskı ürün sayısı, fiyat aralığı ve
   ortancası, en çok ürünü olan rakip satıcılar ve öne çıkan ürünler yer alır.

Trendyol/Hepsiburada arama sayfaları taranmaz: `robots.txt` ile otomatik programlara kapalıdır ve
bot koruması vardır (Kasım 2026'da tek istek bile 403 aldı). Trendyol'un ürün sayfaları ise açıktır;
onları aşağıdaki haftalık analiz okur.

**Trendyol 3D mağaza analizi: en çok satan 3D ürünler ve aktif 3D mağazaları** (`trendyol.py`, haftada bir,
**bu bilgisayarda**)

Trendyol bulut sunucularından (GitHub Actions dahil) gelen isteği engelliyor (Kasım 2026: ilk ürün
sayfasında 403). Bu yüzden analiz GitHub'da değil, bilgisayarındaki Windows görevinde çalışır.
Kurulum bir kez: `powershell -ExecutionPolicy Bypass -File araclar\trendyol_gorevi_kur.ps1`. Görev
her gün 10:00'da denenir, son analizden 7 gün geçmediyse kapanır; bilgisayar kapalıysa açılınca
çalışır. Çıktı `logs\trendyol.log`, sonuç Supabase ve Telegram'a gider.

1. **Ne okunur:** Yalnızca `robots.txt`'te açık olan ürün sayfaları (`/marka/ad-p-123`). Arama (`/sr`),
   mağaza (`/magaza/...`, kapalı `?sst=` adresine yönlenir), sıralama (`?sst=`) ve `/genel-markalar/`
   sayfaları okunmaz. `robots.txt` her çalışmada yeniden okunur; okunamazsa hiçbir sayfa açılmaz.
2. **Nasıl okunur:** Kendini tanıtan kimlikle (`TRENDYOL_UA`), sayfalar arasında 3 sn beklenir, haftada en
   çok 180 sayfa. 403/429 ya da doğrulama sayfası görülürse o hafta durulur; engel aşılmaya çalışılmaz.
   Mağaza sahibinin kişisel bilgileri (resmi ad, e-posta, vergi no) sayfada olsa da alınmaz.
3. **Hangi ürünler:** Önceki haftalarda takip edilenler, elle eklenenler (`TRENDYOL_TOHUMLAR`), pazar
   keşfinin Lens sonuçlarındaki Trendyol ürünleri ve okunan sayfalardaki "benzer ürünler"den 3D baskı
   olanlar. Başka 3D mağazalarına bu bağlantılarla ulaşılır; takip listesi her hafta büyür.
4. **Satış ölçüsü:** Trendyol satış adedi göstermez. Ürünün değerlendirme sayısı satışla en çok örtüşen
   açık veridir. İki hafta arasındaki **değerlendirme artışı** (+ favori artışının onda biri) satış
   hızıdır. İlk hafta toplam sayılarla sıralanır.
5. **Çıktı:** En çok satan 3D ürünler (mağaza, fiyat, değerlendirme, favori, haftalık artış), aktif 3D
   mağazaları (ürün sayısı, toplam ve haftalık talep) ve ilk 8 ürün için MakerWorld modeli (isimle,
   ücretsiz). İlk 3 ürünün görseliyle Lens yapılır (birebir model ve aynı ürünü satan diğer mağazalar;
   haftada 3 SerpApi araması).

Sonuç: Telegram mesajı ve yerel `raporlar/trendyol-TARİH.md` (depoya gönderilmez). Supabase'te bir kez
`supabase/guncelleme_2026-11-11_trendyol.sql` çalıştırılmalıdır. Elle çalıştırma:
`python -m urun_bulucu.trendyol` (`--telegram` ile mesaj, `--sinir 40` ile daha az sayfa).
Trendyol bu bağlantıyı da engellerse analiz durur ve Telegram'a bildirir; engel aşılmaya çalışılmaz.

Sonuç: `raporlar/cok-satanlar-TARİH.md`, Telegram mesajı ve panelde **Ürünler → Türkiye'de çok satanlar** görünümü.
Kota: haftada ~28 arama (ayda ~120; 10 kategori + 10 Trendyol süzgeçli + 8 görsel); SerpApi'de 50'den az hak kaldıysa atlanır, aynı ürünün Lens
sonucu 28 gün yeniden kullanılır. Elle çalıştırma: `python -m urun_bulucu.kesif` (`--telegram` ile
mesaj da gönderilir). Supabase'te bir kez `supabase/guncelleme_2026-11-10_kesif.sql` çalıştırılmalıdır.

### 6c. Instagram otomasyonu (isteğe bağlı)

Yalnızca **resmi Instagram API'si** kullanılır (şifreyle giriş, bot veya tarayıcı otomasyonu yok).

**Ne yapar?**
- Her gün ilk 10 ürünün her biri için Türkçe gönderi açıklaması yazılır. `ANTHROPIC_API_KEY` varsa
  metni Claude yazar (ürün bilgisi + kapak görseliyle tek istek, günde ~0,15 $): kısa bir kanca (ilk
  satır; videoda da yazı olarak çıkar), ürünü anlatan doğal bir gövde, "profildeki linkten sipariş" çağrısı (`SHOPIER_MAGAZA` boşsa "DM ile sipariş") ve
  çoğu Türkçe 8-12 etiket (kodla denetlenir: marka/yazıcı, tasarımcı, sayılı etiketler atılır).
  Anahtar yoksa veya hata olursa şablon metin kullanılır (etiketler MakerWorld'den, Türkçeye
  çevrilerek). İkisinde de tasarımcı adı, baskı süresi, yazıcı adı ve fiyat yazmaz. İlk 3'ün açıklaması Telegram'a
  dokununca kopyalanan bloklar hâlinde gelir; hepsi panelde kartın "Instagram'da paylaş" bölümündedir.
  **Bunun için kurulum gerekmez.**
- Paylaşım: ürünü basıp videosunu çekersin, panelde açıklamayı düzenleyip videoyu yüklersin ve saat
  seçersin. GitHub her 15 dakikada bir `.github/workflows/instagram.yml`'i çalıştırır; saati gelen
  video **Reels** olarak paylaşılır, ürüne "Videosunu çektim" işareti konur, bağlantı Telegram'a gelir.
  Paylaşılan video depodan silinir. Hata olursa Telegram'a yazılır; panelin **Instagram** sekmesinden
  "Tekrar dene" denebilir.
- Otomatik video düzenleme (ffmpeg, ücretsiz; panelde "Videoyu otomatik düzenle" kutusu, varsayılan
  açık): video dikey 1080×1920'ye getirilir (yatay/kare videoda boşluk videonun bulanık hâliyle dolar),
  ilk 2,5 saniyede açıklamanın ilk satırı büyük harflerle üstte yazar, sona 2,5 saniyelik
  "LİNK PROFİLDE" kartı eklenir (son kare donar ve kararır; `SHOPIER_MAGAZA` boşsa kart
  "SİPARİŞ İÇİN DM" yazar). Emojiler videoya yazılmaz.
  Düzenleme başarısız olursa video olduğu gibi paylaşılır ve Telegram'a not düşülür. Ayarlar:
  `config.py` → `INSTAGRAM_VIDEO_DUZENLE`, `INSTAGRAM_KANCA_SN`, `INSTAGRAM_SON_KART…`. Yerelde
  denemek için ffmpeg PATH'te olmalı veya `.env` → `FFMPEG_YOLU=` ile gösterilmeli.

**Bir kerelik kurulum**
1. Instagram hesabını **profesyonel hesaba** çevir: Ayarlar → Hesap türü ve araçlar →
   Profesyonel hesaba geç (İşletme veya İçerik üreticisi).
2. <https://developers.facebook.com> → **Uygulama oluştur** (tür: İşletme) → **Instagram** ürününü
   ekle → **API setup with Instagram business login** → hesabını ekle → **Generate token**.
   İzinler: `instagram_business_basic`, `instagram_business_content_publish`. Token 60 gün geçerlidir;
   sistem haftada bir kendisi yeniler (yenisi Supabase'te dışarıya kapalı `gizli_ayarlar` tablosunda tutulur).
   Panelde bu seçenek yerine **API setup with Unified login** varsa: uygulamayı bir **Business
   portfolio**'ya bağla, aynı sayfadaki **Generate access tokens** adımında hesabını ekleyip
   **Generate token** de. Bu token `EAA…` ile başlar, süresi dolmaz, yenilenmez; hesabın altındaki
   sayı (Instagram hesap kimliği) `INSTAGRAM_HESAP_ID` olarak verilir (`.env`; GitHub'da
   `.github/workflows/instagram.yml` içinde @nozzlelabb'nin kimliği varsayılan, Variables →
   `INSTAGRAM_HESAP_ID` ile değiştirilebilir). İçgörüler için `instagram_manage_insights` izni de eklenmeli.
3. Token'ı GitHub'da **Settings → Secrets and variables → Actions** altına `INSTAGRAM_TOKEN` adıyla ekle
   (yerelde denemek için `.env` → `INSTAGRAM_TOKEN=`). Token hiçbir yere yazdırılmaz.
4. Supabase **SQL Editor** → `supabase/guncelleme_2026-11-10_instagram.sql` → **Run**
   (açıklama sütunu, gönderi tablosu, kapalı video deposu ve izinler).

**Video şartları (Instagram):** MP4 veya MOV, 3 sn–15 dk, dikey 9:16 önerilir, en fazla 1920 px
genişlik. Panelden yükleme sınırı 50 MB'tır (Supabase ücretsiz planı); telefonda 1080p dışa aktarmak
yeterlidir. Instagram API ile günde en fazla 100 gönderi paylaşılabilir.

**Düzenleme ve kopya:** Düzenlemede video önce kenarlarından kırpılır (`config.py` →
`INSTAGRAM_KIRP`; şimdilik sağdan %10, yazıcı kapısının kenarı), sonra 9:16'ya getirilir.
Paylaşılan video depodan silinmeden önce bağlantısıyla birlikte Telegram'a gönderilir
(`INSTAGRAM_VIDEOYU_TELEGRAMA_GONDER`; 50 MB'tan büyükse yalnızca bağlantı gelir).

**Zamanlama:** GitHub zamanlanmış görevleri birkaç dakika (yoğun saatlerde 15-30 dk) gecikebilir;
gönderi seçtiğin saatten biraz sonra çıkabilir.

**Telif notu:** Paylaşılan video ve fotoğraflar senin kendi baskının olmalı. MakerWorld'deki tasarımcı
fotoğrafları tasarımcıya aittir. Açıklamada tasarımcı adı yazılmaz; lisansı atıf isteyen (ör. CC BY)
modellerde tasarımcıyı açıklamaya elle eklemen gerekebilir.

### 6d. Satış ve performans verisi (isteğe bağlı)

Önce Supabase **SQL Editor** → `supabase/guncelleme_2026-11-26_performans.sql` → **Run** (bir kez).

- **Siparişler** (panelde "Siparişler" sekmesi): ürün, adet, renk, tutar, kanal, durum, ödendi. Ayrıca
  `supabase/guncelleme_2026-11-26b_siparis_detay.sql` çalıştırıldıysa müşteri/teslimat/fatura, kargo ve takip no,
  termin, acil, yazıcı ataması ve siparişe bağlı videolar (timelapse) tutulur. Müşteri bilgileri kişisel veridir:
  yalnızca panel kullanıcıları görür; fatura/kargo için gerekeni gir. Sattığın ürün listeye tekrar gelirse **+3**, sattığın
  kategoriden ürünler **+1** (1-2 satış) / **+2** (3+ satış) alır. "Sattım" sayacı da sayılır (çift sayılmaz).
- **Maliyet düzeltmesi:** siparişe gerçek baskı süresini ve filament gramını girersen, en az 3 siparişten
  sonra MakerWorld tahminiyle oranlanır ve maliyet/fiyat hesabı senin yazıcına göre düzeltilir (×0,5–×2).
- **Instagram performansı:** günlük analiz (INSTAGRAM_TOKEN varsa) sistemden paylaşılan gönderilerin
  erişim, beğeni, yorum, kaydetme, paylaşım ve izlenme sayılarını alır (panelde Instagram sekmesinde görünür).
  Etkileşim oranı = (3×kaydetme + 3×paylaşım + 2×yorum + beğeni) / erişim. Bir kategori ortalamanın
  1,5 katı iyi gidiyorsa **+4**, 1,15 katıysa **+2**, 0,6 katının altındaysa **−2** (en az 4 gönderi, kategoride
  en az 2). Her **Pazartesi** Telegram'a haftalık Instagram özeti gelir: en iyi 3 gönderi, en çok erişim
  alan saat dilimi, kategori etkisi. Instagram'a elle (sistem dışından) atılan gönderiler sayılmaz.
- **Etsy favorileri:** <https://developers.etsy.com> → uygulama oluşturup anahtarı `keystring:shared_secret`
  biçiminde `ETSY_API_KEY` olarak `.env`'e ve GitHub Secrets'a ekleyin. Her ürün için İngilizce adıyla
  aranır; ilk 10 ilanın toplam favorisi ≥1000 → +1, ≥5000 → +3, ≥20000 → +5 (Etsy listesi bonusuyla büyük olan).
- **Trendyol rakip fiyatları:** Trendyol analizi (`python -m urun_bulucu.trendyol`) önceki okumaya göre
  fiyatı %10'dan fazla düşen rakip ürünleri raporda ve Telegram'da ayrıca listeler.
- **Hikâye ve carousel:** panelde kartın "Instagram'da paylaş" bölümünde "Hikâye olarak da paylaş"
  kutusu (hikâye videosu en çok 60 sn) ve kendi fotoğraflarınla **carousel** (2-10 fotoğraf; tarayıcıda
  JPEG'e çevrilir, Instagram'ın 4:5–1.91:1 oran sınırına göre ortadan kırpılır) var.
- **Özel günler:** takvime Kadınlar Günü, 23 Nisan ve Cumhuriyet Bayramı eklendi (3 hafta önceden +5).

### 6e. Yazıcı köprüsü — Bambu Lab P1S (isteğe bağlı)

Panel bir web sayfası olduğu için yazıcıya doğrudan bağlanamaz. **Köprü**, evdeki bir bilgisayarda (yazıcıyla
aynı ağda) çalışan küçük bir programdır: yazıcının durumunu (ilerleme, katman, kalan süre, sıcaklıklar, AMS)
panele taşır, panelden istenince kamerayı sonraki 15/30/60 saniye kaydedip klibi siparişe ekler (kameraya yalnızca
kayıt sırasında bağlanır; sürekli bağlı kalmak P1S'te Bambu Handy/Studio canlı görüntüsünü yavaşlatıyor), SD karttaki
timelapse'leri listeler/aktarır (AVI → MP4) ve baskı bitince timelapse'i otomatik olarak o siparişe ekleyip
Telegram'a haber verir. Yazıcıya yalnızca bağlanıp **okur**; baskı başlatma/durdurma gibi komut göndermez.

1. Supabase **SQL Editor** → `supabase/guncelleme_2026-11-26c_yazici_koprusu.sql` → **Run** (bir kez).
2. Yazıcının ekranından: **IP adresi** ve **Access Code** (Ayarlar → WLAN), **seri numarası** (Ayarlar → Cihaz).
   Yazıcıda microSD kart takılı olsun; Bambu Studio'da baskıyı gönderirken **Timelapse** kutusunu işaretleyin.
   IP değişmesin diye modem arayüzünden yazıcıya sabit IP (DHCP rezervasyonu) verin.
3. Bilgisayarda (proje klasöründe): `.venv\Scripts\python -m pip install -r requirements-kopru.txt`
   ve ffmpeg (`winget install Gyan.FFmpeg`; PATH'te değilse `FFMPEG_YOLU`).
4. `.env` dosyasına `YAZICI_IP`, `YAZICI_ERISIM_KODU`, `YAZICI_SERI` (isteğe bağlı `YAZICI_ADI`) yazın.
   Bu bilgiler yalnızca bu bilgisayarda kalır; GitHub Secrets'a **eklemeyin**.
5. Deneyin: `.venv\Scripts\python -m urun_bulucu.kopru --dene` → MQTT, kamera, SD kart ve ffmpeg tek tek
   denenir. İlk çalıştırmada yazdırılan **sertifika parmak izini** `.env`'e `YAZICI_PARMAK_IZI=...` olarak
   ekleyin (**zorunlu**): köprü erişim kodunu göndermeden önce her bağlantıda yazıcının kimliğini bu izle
   doğrular; iz yoksa ya da eşleşmezse bağlanmaz.
6. Çalıştırın: `.venv\Scripts\python -m urun_bulucu.kopru` (Ctrl+C ile durur). Windows açılınca arka planda
   kendiliğinden başlasın diye proje klasöründe PowerShell'de bir kez:
   ```powershell
   $p = (Get-Location).Path
   $a = New-ScheduledTaskAction -Execute "$p\.venv\Scripts\pythonw.exe" -Argument "-m urun_bulucu.kopru --gunluk" -WorkingDirectory $p
   $s = New-ScheduledTaskSettingsSet -ExecutionTimeLimit 0 -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
   Register-ScheduledTask -TaskName "3D Yazici Koprusu" -Action $a -Trigger (New-ScheduledTaskTrigger -AtLogOn) -Settings $s
   ```
   Günlük: `data\kopru.log`. Kaldırmak için: `Unregister-ScheduledTask -TaskName "3D Yazici Koprusu"`.

Panelde: siparişe yazılan yazıcı adı `YAZICI_ADI` ile aynı olmalı (tek yazıcı varsa "Baskıya başla" deyince
otomatik atanır). Köprü çalışırken Siparişler sekmesinde "Canlı • Katman 42/120", çekmecede sıcaklık/katman/AMS,
video penceresinde "Yazıcıdan Anlık Video Çek" ve "MicroSD'yi Yenile" çalışır. Köprü 1 dakikadan uzun süre
sinyal göndermezse panel "Köprü kapalı" gösterir ve süre tahminine döner.

> Bambu'nun bazı yeni firmware sürümleri üçüncü parti yerel erişimi kısıtlıyor. `--dene` MQTT'de rapor
> alamıyorsa yazıcıda **LAN modu / Geliştirici modu** seçeneğine bakın (bu, Bambu Handy uzaktan erişimini
> etkileyebilir). Kamera ve SD kart genellikle yalnızca LAN erişim koduyla da çalışır; `--dene` hangisinin
> çalıştığını ayrı ayrı gösterir.

### 7. Web paneli

Panel `panel/` klasöründedir ve GitHub Pages ile yayınlanır (`.github/workflows/panel.yml`).
Bir kerelik kurulum:
1. Supabase **SQL Editor** → `supabase/guncelleme_2026-11-09_panel.sql` → **Run**.
2. **Authentication → URL Configuration → Site URL**: panel adresi.
3. **Publishable key**'i `panel/ayar.js` dosyasına yazın (bu anahtar tarayıcı için tasarlanmıştır;
   **secret** anahtarı asla buraya yazmayın — yayın iş akışı bunu kontrol eder).
4. Giriş izni: e-posta `panel_izinli` tablosuna eklenir ve Supabase'te kullanıcı oluşturulur
   (**Authentication → Users → Add user**). Panelde e-postanızı yazınca giriş bağlantısı gelir.

Görünüm Tailwind ile yazılıdır ama tarayıcıya üçüncü parti betik yüklenmez: `panel/tailwind.css`,
`panel_stil/tailwind.config.js` yapılandırmasından derlenir. Yayın iş akışı bunu her seferinde kendisi yapar
(dosya repoya girmez). Tailwind sürümü `panel_stil/package-lock.json`'da hash'iyle sabittir. Paneli yerelde
açmadan önce bir kez derleyin (Node.js gerekir; repo kökünden):
`npm ci --ignore-scripts --prefix panel_stil` ve
`panel_stil/node_modules/.bin/tailwindcss -c panel_stil/tailwind.config.js -i panel_stil/giris.css -o panel/tailwind.css --minify`

---

## İçerik puanı nasıl hesaplanır? (100 üzerinden)

| Bileşen | Ağırlık | Açıklama |
|---|---:|---|
| Popülerlik | 25 | Beğeni, indirme ve baskı sayısı (logaritmik, o günkü en iyiye göre) |
| Son 7 gündeki artış | 25 | Bir hafta önceki kayda göre günlük artış. İlk hafta henüz kayıt olmadığı için "yayından beri günlük ortalama" kullanılır. |
| Satış potansiyeli | 20 | Saat başına kazanç (%40), parça başına kâr (%30), fiyat aralığı (%30: ≤300 TL en iyi, 1000 TL üstü zor satar) |
| Görsel çekicilik | 15 | Hareketli parça / print-in-place (en yüksek), çok renkli (AMS), "satisfying", ışık efekti |
| Kısa baskı | 10 | ≤2 sa en iyi; 12 saatin altı "kısa"; 12 saatten uzun düşük puan. Süre yazmıyorsa nötr. |
| Lisans | 5 | Satılabilir > NC (yalnızca içerik) > belirsiz |
| Bonus | +5 / +5 / +5 | Etsy talep listesiyle eşleşme; MakerWorld "Trending" listesinde olma; sezon ürünü |
| Satış / Instagram / Etsy | +1…+3 / −2…+4 / +1…+5 | Sattığın ürün +3, sattığın kategori +1..+2; Instagram'da iyi/kötü giden kategori; Etsy'deki benzerlerin favori sayısı (6d) |
| Piyasa bonusu | −5…+5 | E-ticarette aranmış ürünlerde: Türkiye'de satılan AYNI ürünün fiyat ortancası maliyetin ≥5 katı +5, ≥3 katı +3, 1,5 katından az −3; 12+ satış sonucu (kalabalık pazar) −2 |

Aynı kategoriden en fazla 4 ürün seçilir (çeşitlilik için).

**Kategori dışı ürünler ve Türkiye kontrolü:** `config.KATEGORILER` dışındaki ürünler de taranır:
MakerWorld'de anahtar kelimesiz arama (tüm kategoriler, son 30 günün en çok indirilen
`GENEL_ARAMA_ADET` modeli). Kategorilerimize uyanlar o kategoriye girer; uymayanlardan en çok indirilen
`GENEL_DETAY_ADET` tanesi "Diğer · <MakerWorld kategorisi>" olarak eklenir. Bunlar ve kategorimize
uymayan trend modelleri ancak **Türkiye'de 3D baskı benzerleri satılıyorsa** listeye girer
(`tr_kontrol.py`): Google Alışveriş (Türkiye) araması, en az `TR_KONTROL_EN_AZ_ILAN` satış ilanı.
Arama `SERPER_KEY` ile yapılır (SerpApi kotası harcanmaz; yoksa SerpApi günlük payının üçte biri),
günde en çok `TR_KONTROL_GUNLUK` ürün; sonuç 30 gün geçerli ve e-ticaret kaydına yazılır.
Kontrol edilemeyen ürün o gün listeye girmez; daha önce sattığın ürün kontrolsüz geçer.

**Trendyol / Hepsiburada / Amazon TR site araması:** `SERPER_KEY` varsa e-ticaret araması ve (az ilan
çıkarsa) Türkiye kontrolü, Google'ın dizinindeki bu üç sitenin ürün sayfalarına da bakar
(`"<Türkçe ad> 3d baskı" site:trendyol.com OR site:hepsiburada.com OR site:amazon.com.tr`, ürün başına
1 Serper kredisi; `config.PAZAR_SITE_ARAMA`). Siteler doğrudan taranmaz. Yalnızca 3D baskı ilanlar sayılır;
fiyat, Google özetinde yazıyorsa alınır.

**Scrapling:** Trendyol ürün sayfaları [Scrapling](https://github.com/D4Vinci/Scrapling)'in HTML
ayrıştırıcısıyla okunur (JSON-LD, Open Graph yedeği, benzer ürün bağlantıları). Sürüm v0.5.1'e
(PyPI, hash'iyle) sabittir. Yalnızca ayrıştırıcı kullanılır: istekler yine kendini
tanıtan kimlikle `httpx` üzerinden gider, robots.txt kuralları ve "engel görülünce dur" kuralı geçerlidir;
Scrapling'in gizli tarayıcı, bot korumasını aşma ve proxy özellikleri kullanılmaz.

### Ürün hattı: kapılar

Günlük analizde her aday sırayla kapılardan geçer; geçemeyen ürün öneri listesine girmez. Çalışmanın
çıktısında tek satırlık döküm yazılır (`Ürün hattı: 70 aday → … → 10 öneri`). Eşikler `config.py`'dedir.

| Kapı | Kural | Ayar |
|------|-------|------|
| Talep | Türkiye'de en az 2 satış ilanı (e-ticaret araması), pazar keşfinde görselle eşleşen çok satan ürün ya da senin satışın. Arandı ve bulunamadıysa ürün girmez; henüz aranmamış kategori ürünü yalnızca liste dolmuyorsa girer (gerekçesinde yazar). | `TALEP_KAPISI_HEPSI`, `TR_KONTROL_EN_AZ_ILAN`, `KESIF_KANIT_GUN` |
| Fiyat | Piyasa fiyatı bilinen üründe taban (maliyet × 1,5) ve tavan (ortanca × 0,9) hesaplanır; taban tavanı aşarsa ürün elenir. Fiyat kendi aramasından, yoksa pazar keşfindeki kümenin ortancasından gelir. | `FIYAT_KAPISI` |
| Model | Ücretli modeller elenir. Gerçek lisans sınıfı kartta ve raporda görünür; adında tanınmış marka/karakter geçen ürün 8 puan düşer. | `MARKA_CEZA_PUAN`, `MAKERWORLD_HEPSI_SATILABILIR` |
| Tekrar | Son 14 günde 3 günden fazla önerilen ürün dinlenir; yalnızca liste başka ürünle dolmuyorsa geri gelir. | `TEKRAR_EN_FAZLA_GUN` |

Üretim ve video tarafı: panelde "Üretime ekle" ürünü baskı planına alır. Yazıcı köprüsü, siparişsiz biten
baskının adından plandaki ürünü tanır, "bastım" işaretini koyar ve timelapse'ten bir Reel taslağı oluşturur.
Taslak panelde Instagram sekmesinde onay bekler ("Onayla ve planla"); kanca yazısı ve son kart paylaşım
sırasında eklenir. Bunun için Supabase'te `supabase/guncelleme_2027-01-02_urun_hatti.sql` bir kez çalıştırılır.

### Üç ayrı ölçü, Trendyol kanıtı, elle model sorgusu, sipariş aktarımı

- **Üç ölçü.** Sıralama toplam puanla yapılır; kartta ayrıca `talep · kâr · içerik` (0-100) görünür
  (`puanlama.olculer`). Talep `?` ise Türkiye'de henüz aranmamıştır; çok izlenen ama satılmayan ürün
  içerik puanı yüksek, talep puanı 0 olarak ayırt edilir.
- **Trendyol kanıtı.** Haftalık Trendyol analizi, en çok satan ürünlere görselle eşleşen MakerWorld modelini
  ürün satırına yazar (`trendyol_products.eslesmeler`; `supabase/guncelleme_2027-01-03_trendyol_eslesme.sql`).
  Günlük analiz bunu pazar keşfi kanıtıyla birleştirir (`kesif.trendyol_kanitlari`, `kesif.kanit_birlestir`):
  değerlendirmesi artan ya da en az 2 ilanı olan model talep kapısından geçer; en az 2 fiyat varsa ortancası
  fiyat tavanına girer.
- **Elle model sorgusu.** Panel → Fiyat → "Model sor": ürün adı (Türkçe ya da İngilizce) yazılır; ücretsiz
  MakerWorld modelleri, tek formülle fiyat ve Türkiye'deki 3D baskı ilanları gelir
  (`urun_bulucu/sorgu.py`, `supabase/guncelleme_2027-01-03_model_sorgusu.sql`). Sorguyu açıksa yazıcı köprüsü
  (20 saniyede bir), değilse Instagram görevi cevaplar; her sorgu 1 arama hakkı harcar. Komut satırından:
  `python -m urun_bulucu.sorgu "kedi saksı"`. Fotoğrafla sorgu yoktur.
- **Sipariş aktarımı.** Sipariş e-tablosu CSV olarak indirilip salt okunur aktarılır; e-tabloya dokunulmaz,
  müşteri bilgisi aktarılmaz: `python -m urun_bulucu.siparis_aktar siparisler.csv` (önizleme), sonra `--yaz`.
  Katalogdaki tek bir ürünle eşleşen sipariş ürüne bağlanır; eşleşmeyen, adından tahmin edilen kategoriye
  sayılır (`siparis.kategori_tahmini`) ve o kategorideki ürünlere satış bonusu verir.

### Zamanlama

GitHub'ın zamanlayıcısı bu depoda saatlerce gecikebiliyor. Bu yüzden günlük analiz 19:37, 21:37 ve 23:37'de
(Türkiye) denenir; o günün analizi yapıldıysa sonraki denemeler hiçbir şey yapmadan biter (`--yoksa`). Gece
06:00'dan önce başlayan gecikmiş çalışma bir önceki güne yazılır (`config.analiz_gunu`). Gönderilerin seçilen
saatte çıkması ve analizin tam 20:00'de başlaması için Supabase zamanlayıcısı kurulabilir:
`supabase/guncelleme_2027-01-02_zamanlayici.sql` (dosyanın başındaki üç adım; bir GitHub token'ı gerekir).

### Maliyet ve fiyat: tek formül

Fiyatın tek bir formülü vardır ve her yerde aynıdır: günlük analiz, panel kartları, panelin "Fiyat" sekmesi
ve Shopier fiyatı. Ayarlar tek dosyadadır: `panel/fiyat.json`. Python (`urun_bulucu/maliyet.py`) ve panel
(`panel/fiyat.js`) bu dosyayı okur; `tests/test_fiyat_tek.py` ikisinin aynı sonucu verdiğini denetler.
Fiyatı değiştirmek için yalnızca `panel/fiyat.json` değişir.

`maliyet = gram × (1 + fire) × filament TL/kg ÷ 1000 + baskı saati × saat maliyeti`,
`önerilen fiyat = maliyet × fiyat çarpanı` (en az 50 TL, 5 TL'ye yukarı yuvarlanır).
Çarpan maliyete göre kademelidir (`fiyat_kademeleri`): maliyet 50 TL'nin altındaysa ×3, üstündeyse ×2,5;
eşik geçilince fiyat düşmez (maliyet 50–60 TL arası 150 TL'de kalır, sonra ×2,5 ile artar).
Gram ve süre modelin P1S profilinden gelir. Varsayılanlar: 800 TL/kg, saatlik 3 TL, %10 fire.
Örnek: 90 g / 6 saat → (79,2 + 18) × 2,5 = 243 → 245 TL. Etsy/kargo ücreti ve işçilik dahil değildir.

**Panelde fiyat hesaplama:** "Fiyat" sekmesinde gram ve baskı süresini girince fiyat, maliyet dökümü ve
Shopier'e yazılacak fiyat görünür. Sekmede ayar değiştirilmez; hesap günlük analizle aynıdır.

**Piyasaya göre fiyat:** ürün e-ticarette aranmışsa ve en az 2 fiyatlı **aynı ürün** bulunduysa
önerilen fiyat `ortanca × 0,9` olur (rekabetçi), ama maliyetin 1,5 katının altına inmez
(`PIYASA_FIYAT_ORANI`, `PIYASA_EN_AZ_KAR_CARPANI`). Raporda maliyete göre fiyat da yazılır.
Aynı ürün Türkiye'de satılmıyorsa fiyat maliyetten (gram ve süre) hesaplanır; aynı kategorideki farklı
ürünlerin fiyatları yalnızca bilgi olarak gösterilir, fiyata katılmaz.
Ayarlar (`kategoriler`, `kısa baskı süresi`, özet adedi) `urun_bulucu/config.py` dosyasındadır.

### Lisans işaretleri

- 🟢 **Satılabilir** — CC BY, CC0, GPL vb. (Atıf gerekebilir.)
- 🟡 **NC / kişisel kullanım** — Ticari kullanıma kapalı: **satmayın**, ama içerikte gösterebilirsiniz.
  MakerWorld'ün "Standard Digital File License" ve "MakerWorld Exclusive License" lisansları da
  normalde buraya girer (baskıyı satmak için tasarımcının ücretli ticari lisansı gerekir).
  **Şu anki ayar:** `config.py` → `MAKERWORLD_HEPSI_SATILABILIR = True`, yani MakerWorld
  modellerinin hepsi 🟢 sayılıyor; raporda asıl lisans metni yine yazar. Lisansa göre
  sınıflandırma için `False` yapın.
- 🔴 **Kontrol et** — Lisans yazmıyor veya standart dışı; model sayfasından kontrol edin.

Bu işaretler bilgilendirme amaçlıdır, hukuki görüş değildir.

### Bilinen sınırlar

- Baskı süresi modelin P1S profilinden gelir; P1S profili yoksa varsayılan profil kullanılır
  (başka yazıcı için hazırlanmış olabilir). Profil hiç yoksa "bilinmiyor" görünür.
- Tek kaynak MakerWorld olduğu için, MakerWorld uçları değişir veya istekleri engellerse
  o gün özet yazılamaz ("MakerWorld'den veri alınamadı" hatası).
- Popüler modellerin bir kısmı marka/karakter içerir (Minecraft, Coraline vb.); lisans
  🟢 olsa bile bunların baskısını satmak marka hakkı sorunu doğurabilir.

---

## Klasör yapısı

```
calistir.bat              ← çift tıkla çalıştır
.env.example              ← anahtar şablonu (.env'in kopyalanacağı dosya)
requirements.in           ← doğrudan Python bağımlılıkları (elle düzenlenen liste)
requirements.txt          ← kilit dosyası: tüm paketler tam sürüm + hash (requirements.in'den uv ile üretilir)
supabase/schema.sql       ← Supabase tabloları (+ guncelleme_*.sql)
talep/etsy_talep.csv      ← Etsy talep listeniz
raporlar/                 ← günlük özetler
panel/                    ← web paneli (GitHub Pages)
urun_bulucu/
  __main__.py             ← ana akış
  config.py               ← ayarlar (kategoriler, süreler, maliyet)
  kaynaklar/makerworld.py ← MakerWorld (arama + Trending)
  analiz.py               ← baskı süresi, malzeme, görsel özellikler
  lisans.py               ← lisans sınıflandırma
  puanlama.py             ← içerik puanı
  maliyet.py              ← maliyet, önerilen fiyat, saatlik kazanç
  video.py                ← modele özel video planı
  sezon.py                ← sezon takvimi
  tasarimci.py            ← tasarımcı takibi
  pazar.py                ← e-ticaret araştırması (SerpApi Google Lens + Alışveriş, Serper site araması)
  tr_kontrol.py           ← kategori dışı ürünler Türkiye'de satılıyor mu
  kesif.py                ← pazar keşfi: Türkiye'de çok satanlar → MakerWorld modeli (haftalık)
  trendyol.py             ← Trendyol 3D mağaza analizi: en çok satanlar, aktif mağazalar (haftalık; Scrapling ayrıştırıcı)
  ozet.py                 ← özet (rapor)
  bildirim.py             ← Telegram
  instagram.py            ← Instagram açıklaması + zamanlanmış Reels paylaşımı
  video_duzenle.py        ← Reels öncesi video düzenleme (ffmpeg: 9:16, kanca yazısı, sipariş kartı)
  db.py                   ← Supabase / SQLite
tests/                    ← otomatik testler
```

Geliştirici notu: testler `.venv\Scripts\python -m pytest -q` ile çalışır.

## Sorun giderme

| Mesaj | Çözüm |
|---|---|
| `MakerWorld'den veri alınamadı` | Birkaç saat sonra tekrar deneyin; sürerse MakerWorld'ün site yapısı değişmiş olabilir. |
| `Python bulunamadı` | 1. adım; kurulumda "Add to PATH" işaretli olmalı. |
