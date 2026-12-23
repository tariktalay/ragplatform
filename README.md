# Belge Analiz

Belgelerine Türkçe ya da İngilizce soru sorarsın; cevap yalnızca belgelerde yazanlardan gelir ve her cümle kaynağındaki sayfayı açar. Belgede olmayan bilgi için "belgelerinde yok" der.

- PDF, JPG ve PNG okur, taranmış sayfaları tanır.
- **Standart mod** sabit adımlarla cevaplar. **Ajan modu** belgeleri kendisi araştırır ve belgeleri tablo hâlinde karşılaştırır.
- **Derin araştırma** açıkken yalnızca sohbetteki belgeler değil, erişebildiğin bütün belgeler aranır.
- Selam, teşekkür ya da belge dışı bir mesaja da karşılık verir, ama **yalnızca belgelerden cevap verdiğini söyler**. Bu cevapların metni sabittir, model yazmaz.
- Kurum içinde, internete kapalı çalışacak biçimde kuruldu. Dışarı çıkan tek bağlantı dil modeli adresidir; o da kurum içindeki bir modele çevrilebilir.

> Dil modeli adresi dışarıdaysa (örnek ayarda Wiro) soruyla ilgili belge bölümleri ve iyi okunamayan sayfaların görüntüleri o adrese gider. Gizli belgeleri yalnızca kurum içi modelle kullan.

![Mimari](docs/design/mimari.svg)

Modların karşılaştırması ve bütün özellikler: [docs/ozellikler.md](docs/ozellikler.md)

## Kurulum

Gerekenler: Docker (Compose v2), en az 8 GB'ı Docker'a ayrılmış bellek, yaklaşık 12 GB boş disk. İlk kurulum internet ister. macOS'ta denendi.

**Windows'ta** depoyu WSL2 içindeki bir Linux klasörüne indir ve komutları orada çalıştır; Docker Desktop'ta o dağıtım için WSL bağlantısı açık olmalı. Bu yol denenmedi. Betikler `sh` ister, PowerShell'de çalışmaz.

```bash
./baslat.sh
```

1. İlk çalıştırma `.env` dosyasını oluşturur, veritabanı parolalarını üretir ve dil modeli anahtarını ister.
2. `.env` içindeki `LLM_API_KEY` satırını doldur ve betiği yeniden çalıştır.
3. Betik bitince adresi ve iki örnek kullanıcının parolasını yazar. Parolalar bir daha gösterilmez.

Kullanıcı eklemek ya da parola yenilemek için:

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

Denemek için hazır belgeler [evaluation/documents](evaluation/documents) klasöründedir. Hepsi kurgudur.

## Ayarlar

`.env` bağlantıları, parolaları ve servis sınırlarını tutar. Her satırın açıklaması [.env.example](.env.example) içindedir; silinen ya da boş bırakılan satır varsayılan değere döner.

| Alan | Anlamı |
|---|---|
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | OpenAI uyumlu dil modeli; koşulları [aşağıda](#başka-bir-model-ya-da-sağlayıcı) |
| `LLM_EXTRA_BODY` | Her isteğe eklenecek alanlar (JSON). `null` yazılan alan istekten çıkar |
| `HELPER_*` | İsteğe bağlı küçük model; takip sorusunu düzenler. Boşsa ana model kullanılır |
| `VERIFIER_MODEL` | İsteğe bağlı ayrı doğrulama modeli |
| `LLM_BUDGET_USD` | Toplam harcama sınırı (dolar). Dolunca model istekleri durur. 0: sınır yok |
| `LLM_PRICE_IN`, `LLM_PRICE_OUT` | Milyon token başına dolar. Model sunucusu ücret bildirmiyorsa sınır bununla hesaplanır; sınır yazılıp fiyat yazılmazsa istekler durur |
| `EMBED_*`, `RERANK_*` | Arama ve sıralama modelinin adresi, adı ve anahtarı. Adres boşsa yerel servisler kullanılır; [ayrıntı](#arama-modelleri) |
| `TEI_TAG` | Yerel arama servislerinin görüntüsü. x86 için `cpu-1.10`, Apple Silicon için `cpu-arm64-1.10` |
| `WEB_BIND`, `WEB_PORT` | Arayüzün adresi. Varsayılan yalnızca bu bilgisayar |
| `COOKIE_SECURE`, `SESSION_HOURS` | Çerezin yalnızca HTTPS ile gitmesi ve oturumun süresi |
| `MAX_FILE_MB`, `MAX_PAGES`, `MAX_MEGAPIXELS` | Yüklenen dosyanın sınırları |
| `MAX_STANDARD_RUNS`, `MAX_AGENT_RUNS` | Aynı anda cevaplanan soru sayısı |
| `POOL_*` | Model sunucularına aynı anda giden istek sayısı |
| `PARSER_THREADS` | Belge işlerken kullanılan çekirdek sayısı |

Parça boyu, aday sayısı, eşikler ve ajan sınırları [config/rag.toml](config/rag.toml) dosyasındadır. Her değerin gerekçesi [RAG tasarımında](docs/design/2026-12-22-rag-tasarimi.md) yazar.

### Başka bir model ya da sağlayıcı

Sistem hiçbir sağlayıcıya bağlı değil: OpenAI istemcisiyle, **Chat Completions** arayüzünü sunan her adrese bağlanır. Kod değişmez, `.env` değişir. Wiro yalnızca örnek ayardır.

| Modelde olması gereken | Nerede kullanılır | Yoksa |
|---|---|---|
| Araç çağırma (`tools`) | Ajan modu | Ajan modu çalışmaz, standart mod çalışır |
| Görüntü girişi | OCR'ın iyi okuyamadığı sayfalar | O sayfalar OCR'ın okuduğu hâliyle kalır ve düşük kaliteli diye işaretlenir |
| JSON yanıtı | Her cevap | Kendiliğinden uyarlanır: sunucu `json_schema` ya da `json_object` tanımıyorsa şema istemin içinde gönderilir, yanıt yine denetlenir |

| Sunucu | `.env` |
|---|---|
| Kurum içi vLLM | `LLM_BASE_URL=http://vllm.kurum.local:8000/v1`, `LLM_API_KEY=yok`. Ajan modu için sunucu `--enable-auto-tool-choice --tool-call-parser <modele uygun>` ile, düşünen modelde ayrıca `--reasoning-parser` ile açılır |
| OpenAI | `LLM_BASE_URL=https://api.openai.com/v1`. Düşünen modeller `temperature` kabul etmez: `LLM_EXTRA_BODY={"temperature": null}`. GPT-6 Luna araç çağırmak için ayrıca `"reasoning_effort": "none"` ister. Araçları yalnızca Responses arayüzünde sunan modellerde ajan modu çalışmaz |
| Düşünen model yavaşsa | Düşünme kapatılır. vLLM'de Qwen: `LLM_EXTRA_BODY={"chat_template_kwargs": {"enable_thinking": false}}` |

`.env` değişince servisleri yenile; yoksa yeni model adı eski adrese gider:

```bash
docker compose up -d --wait
```

Seçilen modellerin uygun olup olmadığını yedi kısa denemeyle görmek için (beşi dil modeli, ikisi arama modelleri):

```bash
docker compose run --rm evaluation python -m evaluation.model_check
```

Tek bir iş süre yüzünden geçmezse yinele; sağlayıcı o an yavaş olabilir. Dil modeli denemeleri altı firmanın modelleriyle, hepsi Wiro üzerinden koşuldu; sonuçlar [TESTING.md](TESTING.md#model-değişince-çalışıyor-mu) içinde. **Gerçek bir vLLM sunucusunda ve OpenAI'nin kendi adresinde denenmedi**; yukarıdaki ayarlar onların belgelerinden alındı. Denetim çalıştığını gösterir, doğruluğu göstermez: model değişince [ölçümler](#ölçüm) yeniden koşulmalıdır.

### Arama modelleri

Varsayılan kurulum arama ve sıralama modelini kendi içinde çalıştırır. Kurumun bir sunucusu varsa adresi `.env`'e yazılır:

```
EMBED_BASE_URL=http://vllm.kurum.local:8001/v1
EMBED_COPIES=0
RERANK_BASE_URL=http://vllm.kurum.local:8002/v1
RERANK_COPIES=0
```

- İstekler `llm-gateway` üzerinden gider. Dışarı çıkan tek servis yine odur, anahtarlar da yalnızca onda durur.
- `COPIES=0` yerel servisi açmaz, bellek boşalır. `models/` klasörü yine gerekir: parça boyu oradaki sözlükle sayılır.
- Sıralama sunucusu TEI ise `RERANK_FORMAT=tei` yazılır. Boş bırakılırsa dış adreste `/v1/rerank` biçimi kullanılır (vLLM, Jina, Cohere).
- Arama modeli 1.024 boyutlu vektör üretmelidir; veritabanındaki sütun bu boydadır.
- Başka bir sıralama modelinin puan aralığı farklı olabilir. "Belgede yok" kararı bu puana bakar; `config/rag.toml` içindeki `answer_threshold` yeniden ayarlanmalıdır. `model_check` boyu ve eşiği denetler.
- Sıralama adresi, anahtarı ya da biçimi yanlışsa sistem durmaz: sonuçları sıralamadan kullanır ve bunu yalnızca günlüğe yazar. Bu yüzden her değişiklikten sonra `model_check` çalıştır.

`EMBED_MODEL` değişince eski vektörler yeni modelle uyuşmaz ve belge işleyici açılmaz. Belgeleri bir kez baştan işle, sonra servisleri yenile. Belgeler hazır olana kadar aranamaz:

```bash
docker compose run --rm worker python -m app.ingest.reindex --all
```

```bash
docker compose up -d --wait
```

Bu yol, dış ağda duran ve anahtar isteyen ayrı bir TEI sunucusuyla denendi ([sonuç](TESTING.md#dış-arama-sunucusu)). **Gerçek bir vLLM sunucusunda denenmedi**; `/v1/rerank` biçimi yalnızca otomatik testlerde sınandı.

### İnternete kapalı kurulum

İnternete açık ve aynı işlemci türündeki bir bilgisayarda `./baslat.sh` bir kez çalışınca görüntüler ve `models/` hazır olur. Görüntüleri dosyaya al:

```bash
docker save $(docker compose config --images | sort -u) | gzip > goruntuler.tar.gz
```

Proje klasörünü (`models/` dahil, `.env` hariç) ve bu dosyayı taşı. Hedef bilgisayarda:

```bash
gunzip -c goruntuler.tar.gz | docker load
```

```bash
./baslat.sh --internetsiz
```

Bu seçenek hiçbir şey derlemez ve indirmez; eksik dosya varsa adını söyleyip durur.

Dışarı çıkışı tümüyle kapatılmış ağda, sahte bir dil modeliyle deneme:

```bash
sh evaluation/airgap.sh
```

## Ölçüm

```bash
docker compose run --rm evaluation python -m evaluation.load
```

```bash
docker compose run --rm evaluation python -m evaluation.answers --mode agent
```

İlk komut test belgelerini yükler, ikincisi soruları sorar ve cevapları beklenenle karşılaştırır. `--mode` değerleri: `baseline`, `standard`, `agent`. `--split` değerleri: `tuning` (varsayılan), `final`, `english`. Sohbet mesajlarını ve kandırma denemelerini koşmak için aynı komutta `evaluation.messages` yazılır; o koşudan önce `docker compose stop worker` gerekir. Sonuçlar ve bilinen zayıflıklar [TESTING.md](TESTING.md) dosyasında.

## Testler

Gerekenler: çalışan Docker (geçici bir Postgres açılır), [uv](https://docs.astral.sh/uv/), Node 24 ve arayüz testleri için kurulu Chrome. Anahtar gerekmez, dil modeline istek atılmaz.

```bash
uv run --project backend --group ingest pytest backend evaluation gateway
```

```bash
cd web && npm ci && npx playwright test
```

`--group ingest` belge okuma kütüphanelerini (Docling, PyTorch) indirir. Belge okuma testleri ayrıca `models/` klasörünü ister; `./baslat.sh` bir kez çalışınca hazır olur. Klasör yokken 30 test nedeni yazılarak atlanır, geri kalanı koşar. **Arayüz testleri gerçek belge işlediği için `models/` olmadan başlamaz.** Onlardan önce ilk komutu bir kez çalıştır; kütüphaneler inmemişse test sunucusu süresinde açılamayabilir.

## Bilinen sınırlar

- Giriş kullanıcı adı ve parolayla; kurum kimlik sistemi (LDAP, OIDC) bağlı değil.
- HTTPS yok. Ağa açmadan önce önüne kurumun HTTPS sunucusu konmalı ve `COOKIE_SECURE=true` yapılmalı. O sunucu `Host` başlığını değiştirmeden iletmeli; değiştirirse giriş dahil bütün değişiklik istekleri reddedilir.
- Uzun taramalar yavaş okunur ve sırayı tutar. Çok taranmış belge yüklenecekse işleyici sayısı artırılmalı: `docker compose up -d --scale worker=2`.
- `web` kapsayıcısının dışarı çıkışını sunucunun güvenlik duvarı kapatmalı; ayrıntı [compose.yaml](compose.yaml) içinde.
- Word ve Excel dosyaları okunmaz.
- Doğrulama bazen doğru bir cümleyi eler. Böyle durumda ekranda kaç cümlenin gösterilmediği yazar.
- Bir belge silinince ondan alınan alıntılar da silinir, ama eski sohbetlerdeki cevap cümleleri kalır. Cümlenin de gitmesi için sohbet silinmelidir.

## Belgeler

| Dosya | İçerik |
|---|---|
| [DEVLOG.md](DEVLOG.md) | Geliştirme günlüğü: kararlar, denemeler, hatalar |
| [TESTING.md](TESTING.md) | Ölçümler, örnek cevaplar, başarısız durumlar |
| [Özellikler](docs/ozellikler.md) | Modların, case isteklerinin ve hazır bir ürünün karşılaştırması |
| [Tasarım](docs/design/2026-12-22-belge-analiz-tasarim.md) | Mimari ve kararlar |
| [RAG tasarımı](docs/design/2026-12-22-rag-tasarimi.md) | Belge işleme, arama, ayarlar |
