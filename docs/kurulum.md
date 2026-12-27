# Kurulum ayrıntıları

Temel kurulum [README](../README.md#kurulum) içinde. Burada model değiştirme, kurumun kendi arama sunucusu ve internete kapalı kurulum var.

## Başka bir model ya da sağlayıcı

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

Tek bir iş süre yüzünden geçmezse yinele; sağlayıcı o an yavaş olabilir. Dil modeli denemeleri altı firmanın modelleriyle, hepsi Wiro üzerinden koşuldu; sonuçlar [TESTING.md](../TESTING.md#model-değişince-çalışıyor-mu) içinde. **Gerçek bir vLLM sunucusunda ve OpenAI'nin kendi adresinde denenmedi**; yukarıdaki ayarlar onların belgelerinden alındı. Denetim çalıştığını gösterir, doğruluğu göstermez: model değişince [ölçümler](../README.md#ölçüm) yeniden koşulmalıdır.

OpenAI için `.env` satırlarının tamamı (denenmedi, belgelerinden alındı):

```
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-6-luna
LLM_API_KEY=<anahtarın>
LLM_EXTRA_BODY={"temperature": null, "reasoning_effort": "none"}
```

Küçük yardımcı model için `HELPER_BASE_URL`, `HELPER_MODEL` ve `HELPER_API_KEY` birlikte yazılır. Adres boşsa yardımcı model kullanılmaz.

## Arama modelleri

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
