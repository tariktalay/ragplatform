# Kurulum ayrıntıları

Temel kurulum [README](../README.md#kurulum) içinde. Burada model seçimi, bütün ayarlar, ağa açma, kurumun kendi arama sunucusu ve internete kapalı kurulum var.

## Başka bir model ya da sağlayıcı

Sistem hiçbir sağlayıcıya bağlı değil: OpenAI istemcisiyle, **Chat Completions** arayüzünü sunan her adrese bağlanır. Kod değişmez, `.env` değişir. Wiro yalnızca örnek ayardır. İlk kurulumda betik adresi, model adını ve anahtarı sorar; sonradan `.env` içindeki `LLM_BASE_URL`, `LLM_MODEL` ve `LLM_API_KEY` satırları değiştirilir.

| Modelde olması gereken | Nerede kullanılır | Yoksa |
|---|---|---|
| Araç çağırma (`tools`) | Ajan modu | Ajan modu çalışmaz, standart mod çalışır |
| Görüntü girişi | OCR'ın iyi okuyamadığı sayfalar | O sayfalar OCR'ın okuduğu hâliyle kalır ve düşük kaliteli diye işaretlenir |
| JSON yanıtı | Her cevap | Kendiliğinden uyarlanır: sunucu `json_schema` ya da `json_object` tanımıyorsa şema istemin içinde gönderilir, yanıt yine denetlenir |

| Sunucu | `.env` |
|---|---|
| Wiro (örnek ayar) | Yalnızca anahtar yazılır. Projenin türü "API Key Only" ise anahtarın kendisi, "Signature" ise `ANAHTAR:GİZLİ_ANAHTAR` biçiminde ikisi. 1.000 soru yaklaşık 0,3-0,8 dolar tutar |
| Kurum içi vLLM | `LLM_BASE_URL=http://vllm.kurum.local:8000/v1`, `LLM_API_KEY=yok`. Ajan modu için sunucu `--enable-auto-tool-choice --tool-call-parser <modele uygun>` ile, düşünen modelde ayrıca `--reasoning-parser` ile açılır |
| OpenAI | `LLM_BASE_URL=https://api.openai.com/v1`. Ek ayar gerekmemeli: aşağıdaki uyarlama onların kurallarına göre yazıldı, kendi adreslerinde denenmedi. Araçları yalnızca Responses arayüzünde sunan modellerde ajan modu çalışmaz |
| Bu bilgisayardaki model | `LLM_BASE_URL=http://localhost:11434/v1` (Ollama'nın kapısı). `localhost` kapsayıcının içinden de bu bilgisayarı gösterir. Linux'ta model sunucusu yalnızca `127.0.0.1`'i dinliyorsa kapsayıcı ona ulaşamaz; Ollama'da `OLLAMA_HOST=0.0.0.0` ile açılır, o zaman ağa da açılacağı için güvenlik duvarı gerekir |
| Ollama | Küçük ekran kartında bağlamı 4.096 token'dır; uzun sorularda belge bölümleri kesilir. `OLLAMA_CONTEXT_LENGTH=16384` ile başlatmak iyi bir başlangıçtır |
| Düşünen model yavaşsa | Düşünme kapatılır. vLLM'de Qwen: `LLM_EXTRA_BODY={"chat_template_kwargs": {"enable_thinking": false}}` |

`.env` değişince servisleri yenile; yoksa yeni model adı eski adrese gider:

```bash
docker compose up -d --wait
```

Seçilen modellerin uygun olup olmadığını yedi kısa denemeyle görmek için (beşi dil modeli, ikisi arama modelleri):

```bash
docker compose run --rm evaluation python -m evaluation.model_check
```

Tek bir iş süre yüzünden geçmezse yinele; sağlayıcı o an yavaş olabilir. Dil modeli denemeleri altı firmanın modelleriyle, hepsi Wiro üzerinden koşuldu; bu bilgisayardaki adres ise katı davranan sahte bir sunucuyla denendi ([TESTING.md](../TESTING.md#model-değişince-çalışıyor-mu)). **Gerçek bir vLLM ya da Ollama sunucusunda ve OpenAI'nin kendi adresinde denenmedi**; yukarıdaki ayarlar onların belgelerinden alındı. Denetim çalıştığını gösterir, doğruluğu göstermez: model değişince [ölçümler](gelistirme.md#ölçüm) yeniden koşulmalıdır.

**Sunucu isteği reddederse** sistem kendiliğinden uyarlanır: önce JSON biçimini değiştirir, sonra düşünmeyi kapatır (`reasoning_effort: "none"`), son olarak `temperature` alanını çıkarır. Kabul edilen biçimi servis kapanana kadar hatırlar ve günlüğe yazar (`docker compose logs runner`). `LLM_EXTRA_BODY` içine yazdığın alana dokunmaz; model düşünsün istiyorsan: `LLM_EXTRA_BODY={"reasoning_effort": "low", "temperature": null}`.

Küçük yardımcı model için `HELPER_BASE_URL`, `HELPER_MODEL` ve `HELPER_API_KEY` birlikte yazılır. Adres boşsa yardımcı model kullanılmaz.

## Ayarlar

`.env` bağlantıları, parolaları ve servis sınırlarını tutar. Her satırın açıklaması [.env.example](../.env.example) içindedir; silinen ya da boş bırakılan satır varsayılan değere döner. Değişiklikten sonra: `docker compose up -d --wait`.

| Alan | Anlamı |
|---|---|
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | OpenAI uyumlu dil modeli |
| `LLM_EXTRA_BODY` | Her isteğe eklenecek alanlar (JSON). `null` yazılan alan istekten çıkar |
| `HELPER_*` | İsteğe bağlı küçük model; takip sorusunu düzenler. `HELPER_BASE_URL` boşsa ana model kullanılır, `HELPER_MODEL` yok sayılır |
| `VERIFIER_MODEL` | İsteğe bağlı ayrı doğrulama modeli |
| `LLM_BUDGET_USD` | Toplam harcama sınırı (dolar). Dolunca model istekleri durur. 0: sınır yok |
| `LLM_PRICE_IN`, `LLM_PRICE_OUT` | Milyon token başına dolar. Model sunucusu ücret bildirmiyorsa sınır bununla hesaplanır; sınır yazılıp fiyat yazılmazsa istekler durur |
| `EMBED_*`, `RERANK_*` | Arama ve sıralama modelinin adresi, adı ve anahtarı. Adres boşsa yerel servisler kullanılır; [ayrıntı](#arama-modelleri) |
| `TEI_TAG` | Yerel arama servislerinin görüntüsü. Betik işlemciye göre seçer: x86 için `cpu-1.10`, ARM (Apple Silicon) için `cpu-arm64-1.10` |
| `WEB_BIND`, `WEB_PORT` | Arayüzün adresi. Varsayılan yalnızca bu bilgisayar |
| `COOKIE_SECURE`, `SESSION_HOURS` | Çerezin yalnızca HTTPS ile gitmesi ve oturumun süresi |
| `MAX_FILE_MB`, `MAX_PAGES`, `MAX_MEGAPIXELS` | Yüklenen dosyanın sınırları |
| `MAX_STANDARD_RUNS`, `MAX_AGENT_RUNS` | Aynı anda cevaplanan soru sayısı |
| `POOL_*` | Model sunucularına aynı anda giden istek sayısı |
| `PARSER_THREADS` | Belge işlerken kullanılan çekirdek sayısı |

Parça boyu, aday sayısı, eşikler ve ajan sınırları [config/rag.toml](../config/rag.toml) dosyasındadır. Her değerin gerekçesi [RAG tasarımında](design/2026-12-22-rag-tasarimi.md) yazar.

Çok taranmış belge yüklenecekse işleyici sayısı artırılır: `docker compose up -d --scale worker=2`. Her işleyici en çok 4 GB bellek kullanır.

## Ağa açmadan önce

Kurulum tek bilgisayarda denemek içindir. Başkaları kullanacaksa:

1. **İsimle girişi kaldır.** İki alana da aynı ismi yazan girer, hesabı yoksa açılır. [auth.py](../backend/app/api/auth.py) içindeki `by_name` yolu kaldırılmalı, isimle açılmış hesaplar silinmeli ya da parolaları yenilenmeli. Kurum kimlik sistemi (LDAP, OIDC) bağlı değil.
2. **Parolalı hesap aç.** Aynı komut var olan hesabın parolasını yeniler; parola ekrana yazılır:

```bash
docker compose run --rm migrate python -m app.users ayse "Ayşe Yılmaz"
```

3. **Önüne kurumun HTTPS sunucusunu koy** ve `COOKIE_SECURE=true` yaz. O sunucu `Host` başlığını değiştirmeden iletmeli; değiştirirse giriş dahil bütün değişiklik istekleri reddedilir.
4. **`web` kapsayıcısının dışarı çıkışını** sunucunun güvenlik duvarında kapat; ayrıntı [compose.yaml](../compose.yaml) içinde.

## Arama modelleri

Varsayılan kurulum arama ve sıralama modelini kendi içinde çalıştırır. Kurumun bir sunucusu varsa adresi `.env`'e yazılır:

```
EMBED_BASE_URL=http://vllm.kurum.local:8001/v1
EMBED_COPIES=0
RERANK_BASE_URL=http://vllm.kurum.local:8002/v1
RERANK_COPIES=0
```

- İstekler `llm-gateway` üzerinden gider. Dışarı çıkan tek servis yine odur, anahtarlar da yalnızca onda durur.
- `COPIES=0` yerel servisi açmaz ve modelini indirmez; bellek ve disk boşalır. Yalnızca 34 MB'lık sözlükleri iner, parça boyu onlarla sayılır.
- Sıralama sunucusu TEI ise `RERANK_FORMAT=tei` yazılır. Boş bırakılırsa dış adreste `/v1/rerank` biçimi kullanılır (vLLM, Jina, Cohere).
- Embedding modeli 1.024 boyutlu vektör üretmelidir; veritabanındaki sütun bu boydadır.
- Başka bir sıralama modelinin puan aralığı farklı olabilir. "Belgede yok" kararı bu puana bakar; `config/rag.toml` içindeki `answer_threshold` yeniden ayarlanmalıdır. `model_check` boyu ve eşiği denetler.
- Sıralama adresi, anahtarı ya da biçimi yanlışsa sistem durmaz: sonuçları sıralamadan kullanır ve bunu yalnızca günlüğe yazar. Bu yüzden her değişiklikten sonra `model_check` çalıştır.

`EMBED_MODEL` değişince eski vektörler yeni modelle uyuşmaz ve belge işleyici açılmaz. Belgeleri bir kez baştan işle, sonra servisleri yenile. Belgeler hazır olana kadar aranamaz:

```bash
docker compose run --rm worker python -m app.ingest.reindex --all
```

```bash
docker compose up -d --wait
```

Bu yol, dış ağda duran ve anahtar isteyen ayrı bir TEI sunucusuyla denendi ([sonuç](../TESTING.md#dış-arama-sunucusu)). **Gerçek bir vLLM sunucusunda denenmedi**; `/v1/rerank` biçimi yalnızca otomatik testlerde sınandı.

## Windows'ta komut satırı

`baslat.cmd` yerine Git Bash ya da WSL2 içinde `./baslat.sh` da kullanılabilir. WSL2'de depoyu `/mnt/c` altına değil Linux klasörüne indir.

## Kullanıcıya gönderilecek paket

Hazır ZIP'te görüntüler derlenmez, indirilir: kendi görüntülerimiz yaklaşık 0,9 GB, hepsi modellerle birlikte yaklaşık 3 GB. ZIP 3-4 MB'tır; e-postayla da gönderilebilir.

1. İş dosyası `main` dalına girdikten sonra GitHub'da Actions > Paket > Run workflow ile bir sürüm adı (örnek `v1`) ver. İş, x86 ve ARM görüntülerini `ghcr.io` paket deposuna yükler, ZIP'i sayfanın altına koyar.
2. Paketler ilk seferde özeldir. Kullanıcıların giriş yapmadan indirebilmesi için dört paketi (`app`, `worker`, `gateway`, `web`) GitHub'da ayarlarından herkese aç. **Görüntülerde uygulamanın kaynak kodu da bulunur**; açmak kodu da açmaktır.

Bu iş henüz GitHub'da koşulmadı. ZIP ve hazır görüntüyle kurulum yerel bir paket deposuyla denendi.

## Kapalı ağda kurulum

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
