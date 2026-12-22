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

Gerekenler: Docker (Compose v2), en az 8 GB'ı Docker'a ayrılmış bellek, yaklaşık 12 GB boş disk. İlk kurulum internet ister.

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

`.env` bağlantıları ve parolaları tutar:

| Alan | Anlamı |
|---|---|
| `LLM_BASE_URL`, `LLM_MODEL`, `LLM_API_KEY` | OpenAI uyumlu dil modeli. Görüntü okuyabilmeli ve araç çağırabilmelidir |
| `HELPER_*` | İsteğe bağlı küçük model; takip sorusunu düzenler. Boşsa ana model kullanılır |
| `VERIFIER_MODEL` | İsteğe bağlı ayrı doğrulama modeli |
| `LLM_BUDGET_USD` | Toplam harcama sınırı (dolar). Dolunca model istekleri durur. 0: sınır yok |
| `LLM_PRICE_IN`, `LLM_PRICE_OUT` | Milyon token başına dolar. Model sunucusu ücret bildirmiyorsa sınır bununla hesaplanır; sınır yazılıp fiyat yazılmazsa istekler durur |
| `TEI_TAG` | x86 için `cpu-1.10`, Apple Silicon için `cpu-arm64-1.10` |
| `WEB_BIND`, `WEB_PORT` | Arayüzün adresi. Varsayılan yalnızca bu bilgisayar |

Parça boyu, aday sayısı, eşikler ve ajan sınırları [config/rag.toml](config/rag.toml) dosyasındadır. Her değerin gerekçesi [RAG tasarımında](docs/design/2026-12-22-rag-tasarimi.md) yazar.

### Kurum içi modele geçiş

vLLM ile sunulan bir model için yalnızca `.env` değişir:

```
LLM_BASE_URL=http://vllm.kurum.local:8000/v1
LLM_MODEL=vllm-de-sunulan-model-adi
LLM_API_KEY=
```

Bu geçiş gerçek bir vLLM sunucusunda denenmedi. Aynı arayüzü sunan sahte bir modelle, interneti kapalı ağda denendi. Model değişince [ölçümler](#ölçüm) yeniden koşulmalıdır.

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

İlk komut test belgelerini yükler, ikincisi soruları sorar ve cevapları beklenenle karşılaştırır. `--mode` değerleri: `baseline`, `standard`, `agent`. Sohbet mesajlarını ve kandırma denemelerini koşmak için aynı komutta `evaluation.messages` yazılır; o koşudan önce `docker compose stop worker` gerekir. Sonuçlar ve bilinen zayıflıklar [TESTING.md](TESTING.md) dosyasında.

## Testler

```bash
uv run --project backend pytest -m "not live" backend evaluation gateway
```

```bash
cd web && npm ci && npx playwright test
```

Testler Docker'da geçici bir Postgres açar. Arayüz testleri kurulu Chrome'u kullanır.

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
