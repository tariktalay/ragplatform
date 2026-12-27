# Belge Analiz

Belgelerine Türkçe ya da İngilizce soru sorarsın; cevap yalnızca belgelerden gelir ve her cümle kaynağındaki sayfayı açar; tek istisna, resme bakılarak verilen cevaptır. Belgede olmayan bilgi için "belgelerinde yok" der. Ölçümde kalan hatalar [TESTING.md](TESTING.md#8-başarısız-olduğu-ya-da-yetersiz-kaldığı-durumlar) içinde.

- PDF, JPG ve PNG okur, taranmış sayfaları tanır.
- Sohbete eklenen bir **resme** soru sorulabilir ("bu resmi açıkla"). Soru doğrudan resme gider ve cevabın alıntısı olmaz. Taranmış belgede önce yazı aranır, cevap alıntılı gelir.
- **Standart mod** sabit adımlarla cevaplar. **Ajan modu** belgeleri kendisi araştırır ve belgeleri tablo hâlinde karşılaştırır.
- Sorular **yalnızca o sohbetteki belgelerden** cevaplanır; ajan modu bunu değiştirmez. **Derin araştırma** açılınca kendi belgelerinin ve ortak belgelerin tamamı da aranır. [Hangi mod nereye bakar?](docs/ozellikler.md#hangi-mod-nereye-bakar)
- Selam, teşekkür ya da belge dışı bir mesaja da karşılık verir, ama **yalnızca belgelerden cevap verdiğini söyler**. Bu cevapların metni sabittir, model yazmaz.
- Kurum içinde, internete kapalı çalışacak biçimde kuruldu. Belge ve soru içeriği yalnızca dil modelinin (yazıldıysa dış arama sunucusunun) adresine gider; o da kurum içindeki bir modele çevrilebilir.

> Dil modeli adresi dışarıdaysa (örnek ayarda Wiro) soruyla ilgili belge bölümleri, iyi okunamayan sayfaların görüntüleri ve sohbete eklenen resimler o adrese gider. Gizli belgeleri yalnızca kurum içi modelle kullan.

![Ajan modunda iki sözleşmenin karşılaştırması; kaynağa basınca sayfadaki yeri işaretli açılıyor](docs/ekran.png)

Arayüzde uygulamanın adı Belge Asistanı. Görüntü gerçek modelle, örnek belgelerle alındı.

**Demo videosu** (4 dakika 52 saniye, [hangi dakikada ne var](docs/demo-senaryosu.md)):

https://github.com/user-attachments/assets/3e687e46-4996-4b99-a7dc-9b4df750240b

Video görünmezse [buradan indir](docs/demo.mp4?raw=true).

![Mimari](docs/design/mimari.svg)

Modların karşılaştırması ve bütün özellikler: [docs/ozellikler.md](docs/ozellikler.md)

## Kurulum

Gerekenler: 16 GB bellekli bir bilgisayar (en az 6, tercihen 8 GB'ı Docker'a ayrılmış), 12 GB boş disk, [Docker Desktop](https://docs.docker.com/get-started/get-docker/) ve bir dil modeli anahtarı. İlk kurulum internet ister.

| | Ne yapılır |
|---|---|
| **Windows** | Docker Desktop'ı kur. ZIP'i bir klasöre çıkar, `baslat.cmd` dosyasına çift tıkla |
| **macOS, Linux** | Docker'ı kur. Terminal'de proje klasöründe `./baslat.sh` çalıştır |

1. Betik Docker kapalıysa açar (Windows, macOS), `.env` dosyasını oluşturur ve veritabanı parolalarını üretir.
2. Dil modeli anahtarını sorar ve indirmeden önce denetler. Örnek ayar Wiro'dur: Wiro hesabındaki projenin anahtarı yazılır. Projenin türü "API Key Only" ise anahtarın kendisi, "Signature" ise `ANAHTAR:GİZLİ_ANAHTAR` biçiminde ikisi yazılır. Başka sağlayıcı için [hazır satırlar](docs/kurulum.md#başka-bir-model-ya-da-sağlayıcı).
3. Bellek ya da disk yetmiyorsa söyleyip durur. 8080 portu doluysa sıradaki boş portu seçer.
4. Bitince adresi yazar. **Girişte kullanıcı adına da parolaya da ismini yaz** (ör. Tarık / Tarık); hesap ilk girişte açılır.

**Windows notları**

- İndirilen dosyada "Windows kişisel bilgisayarınızı korudu" uyarısı çıkarsa "Ek bilgi", sonra "Yine de çalıştır" denir; betik imzalı değildir.
- Windows belleğin yarısını Docker'a verir. Betik belleği yetersiz bulursa `%UserProfile%\.wslconfig` dosyasına `[wsl2]` ve altına `memory=8GB` yaz, PowerShell'de `wsl --shutdown` çalıştır, Docker Desktop'ı yeniden aç.
- Git Bash ya da WSL2 içinde `./baslat.sh` da kullanılabilir. WSL2'de depoyu `/mnt/c` altına değil Linux klasörüne indir.
- **Gerçek bir Windows bilgisayarda baştan sona kurulum henüz denenmedi**; neyin nasıl denendiği [TESTING.md](TESTING.md#windows-ve-linux) içinde.

Depodan çalışınca görüntüler bilgisayarında derlenir. Derlemeyen, hazır görüntü indiren ZIP'i hazırlamak için: [Kullanıcıya gönderilecek paket](docs/kurulum.md#kullanıcıya-gönderilecek-paket).

İsimle açılan hesabı ismi bilen herkes açabilir. Gerçek parolalı hesap eklemek ya da parola yenilemek için (parola ekrana yazılır):

```bash
docker compose run --rm migrate python -m app.users ayse "Ayşe Yılmaz"
```

Yeni sürüme geçerken servisleri yeniden kur, sonra eski belgeleri yeni ayrıştırıcıyla yenile. Belgeler yenilenirken aranmaya devam eder:

```bash
docker compose up -d --build --wait
```

```bash
docker compose exec worker python -m app.ingest.reindex
```

Örnek ayarla 1.000 soru yaklaşık 0,3-0,8 dolar tutar; karşılaştırma soruları daha pahalıdır. Anahtarsız, sahte modelle denemek için: [geliştirme rehberi](docs/gelistirme.md#yerelde-çalışma).

Denemek için hazır belgeler [evaluation/documents](evaluation/documents) klasöründedir. Hepsi kurgudur.

## Ayarlar

`.env` bağlantıları, parolaları ve servis sınırlarını tutar. Her satırın açıklaması [.env.example](.env.example) içindedir; silinen ya da boş bırakılan satır varsayılan değere döner.

| Alan | Anlamı |
|---|---|
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | OpenAI uyumlu dil modeli; koşulları [burada](docs/kurulum.md#başka-bir-model-ya-da-sağlayıcı) |
| `LLM_EXTRA_BODY` | Her isteğe eklenecek alanlar (JSON). `null` yazılan alan istekten çıkar |
| `HELPER_*` | İsteğe bağlı küçük model; takip sorusunu düzenler. `HELPER_BASE_URL` boşsa ana model kullanılır, `HELPER_MODEL` yok sayılır |
| `VERIFIER_MODEL` | İsteğe bağlı ayrı doğrulama modeli |
| `LLM_BUDGET_USD` | Toplam harcama sınırı (dolar). Dolunca model istekleri durur. 0: sınır yok |
| `LLM_PRICE_IN`, `LLM_PRICE_OUT` | Milyon token başına dolar. Model sunucusu ücret bildirmiyorsa sınır bununla hesaplanır; sınır yazılıp fiyat yazılmazsa istekler durur |
| `EMBED_*`, `RERANK_*` | Arama ve sıralama modelinin adresi, adı ve anahtarı. Adres boşsa yerel servisler kullanılır; [ayrıntı](docs/kurulum.md#arama-modelleri) |
| `TEI_TAG` | Yerel arama servislerinin görüntüsü. x86 için `cpu-1.10`, Apple Silicon için `cpu-arm64-1.10` |
| `WEB_BIND`, `WEB_PORT` | Arayüzün adresi. Varsayılan yalnızca bu bilgisayar |
| `COOKIE_SECURE`, `SESSION_HOURS` | Çerezin yalnızca HTTPS ile gitmesi ve oturumun süresi |
| `MAX_FILE_MB`, `MAX_PAGES`, `MAX_MEGAPIXELS` | Yüklenen dosyanın sınırları |
| `MAX_STANDARD_RUNS`, `MAX_AGENT_RUNS` | Aynı anda cevaplanan soru sayısı |
| `POOL_*` | Model sunucularına aynı anda giden istek sayısı |
| `PARSER_THREADS` | Belge işlerken kullanılan çekirdek sayısı |

Parça boyu, aday sayısı, eşikler ve ajan sınırları [config/rag.toml](config/rag.toml) dosyasındadır. Her değerin gerekçesi [RAG tasarımında](docs/design/2026-12-22-rag-tasarimi.md) yazar.

### Başka model, kurumun arama sunucusu, internete kapalı kurulum

Sistem hiçbir sağlayıcıya bağlı değil: Chat Completions arayüzünü sunan her adresle çalışır, `.env` değişir, kod değişmez. Üç konunun adımları [docs/kurulum.md](docs/kurulum.md) içinde:

- [Başka bir model ya da sağlayıcı](docs/kurulum.md#başka-bir-model-ya-da-sağlayıcı) (OpenAI, vLLM)
- [Arama modelleri](docs/kurulum.md#arama-modelleri)
- [Kapalı ağda kurulum](docs/kurulum.md#kapalı-ağda-kurulum)

## Ölçüm

```bash
docker compose run --rm evaluation python -m evaluation.load
```

```bash
docker compose run --rm evaluation python -m evaluation.answers --mode agent --name deneme-agent
```

İlk komut test belgelerini yükler, ikincisi soruları sorar ve cevapları beklenenle karşılaştırır. `--name` verilmezse depodaki kayıtlı sonucun üstüne yazar. `--mode` değerleri: `baseline`, `standard`, `agent`. `--split` değerleri: `tuning` (varsayılan), `final`, `english`. Sohbet mesajlarını ve kandırma denemelerini koşmak için aynı komutta `evaluation.messages` yazılır; o koşudan önce `docker compose stop worker` gerekir. Sonuçlar ve bilinen zayıflıklar [TESTING.md](TESTING.md) dosyasında.

## Testler

Gerekenler: çalışan Docker (geçici bir Postgres açılır), [uv](https://docs.astral.sh/uv/), Node 24 ve arayüz testleri için kurulu Chrome. Anahtar gerekmez, dil modeline istek atılmaz.

```bash
uv run --project backend --group ingest pytest backend evaluation gateway
```

```bash
cd web && npm ci && npx playwright test
```

`--group ingest` belge okuma kütüphanelerini (Docling, PyTorch) indirir. Belge okuma testleri ayrıca `models/` klasörünü ister; `./baslat.sh` bir kez çalışınca hazır olur. Klasör yokken 32 test nedeni yazılarak atlanır, geri kalanı koşar. **Arayüz testleri gerçek belge işlediği için `models/` olmadan başlamaz.** Onlardan önce ilk komutu bir kez çalıştır; kütüphaneler inmemişse test sunucusu süresinde açılamayabilir.

## Bilinen sınırlar

- **Giriş deneme içindir:** iki alana da aynı ismi yazan girer, hesabı yoksa açılır. Ağa ya da gerçek kullanıma açmadan önce [auth.py](backend/app/api/auth.py) içindeki `by_name` yolu kaldırılmalı, isimle açılmış hesaplar silinmeli ya da parolaları yenilenmeli. Kurum kimlik sistemi (LDAP, OIDC) bağlı değil.
- HTTPS yok. Ağa açmadan önce önüne kurumun HTTPS sunucusu konmalı ve `COOKIE_SECURE=true` yapılmalı. O sunucu `Host` başlığını değiştirmeden iletmeli; değiştirirse giriş dahil bütün değişiklik istekleri reddedilir.
- Uzun taramalar yavaş okunur ve sırayı tutar. Çok taranmış belge yüklenecekse işleyici sayısı artırılmalı: `docker compose up -d --scale worker=2`.
- `web` kapsayıcısının dışarı çıkışını sunucunun güvenlik duvarı kapatmalı; ayrıntı [compose.yaml](compose.yaml) içinde.
- Word ve Excel dosyaları okunmaz.
- Doğrulama bazen doğru bir cümleyi eler. Böyle durumda ekranda kaç cümlenin gösterilmediği yazar.
- Bir belge silinince ondan alınan alıntılar da silinir, ama eski sohbetlerdeki cevap cümleleri kalır. Sohbet silme henüz yok.

## Belgeler

| Dosya | İçerik |
|---|---|
| [DEVLOG.md](DEVLOG.md) | Geliştirme günlüğü: kararlar, denemeler, hatalar |
| [TESTING.md](TESTING.md) | Ölçümler, örnek cevaplar, başarısız durumlar |
| [Kararlar ve dayanakları](docs/kararlar.md) | Her kararın ölçümü, kaynağı ya da gerekçesi |
| [Geliştirme rehberi](docs/gelistirme.md) | Kodun haritası, yerel çalışma, yeni uç ya da araç ekleme |
| [Kurulum ayrıntıları](docs/kurulum.md) | Başka model, arama sunucusu, internetsiz kurulum |
| [Özellikler](docs/ozellikler.md) | Modların, proje isterlerinin ve hazır bir ürünün karşılaştırması |
| [Tasarım](docs/design/2026-12-22-belge-analiz-tasarim.md) | Mimari ve kararlar |
| [RAG tasarımı](docs/design/2026-12-22-rag-tasarimi.md) | Belge işleme, arama, ayarlar |
