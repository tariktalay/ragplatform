# Geliştirme rehberi

Kodu değiştirecek kişi için: ne nerede, nasıl çalıştırılır, yeni bir şey nasıl eklenir. Neden böyle olduğu [tasarımda](design/2026-12-22-belge-analiz-tasarim.md) ve [kararlarda](kararlar.md) yazar.

## Bir sorunun yolu

1. `web` soruyu gönderir, `api` onu veritabanında sıraya koyar.
2. `runner` soruyu alır; standart mod ya da ajan modu belgelerde arar.
3. Modelin yazdığı her cümle denetlenir, geçmeyenler bir kez düzelttirilir.
4. Sohbette yalnızca OCR'ın okuyamadığı resimler varsa 2. ve 3. adım atlanır, soru doğrudan resme sorulur. Öteki sohbetlerde resme ancak cevap çıkmadıysa sorulur.
5. Sonuç veritabanına yazılır, `api` adımları ve cevabı canlı akışla ekrana taşır.

## Kodun haritası

| Yer | Ne yapar |
|---|---|
| `backend/app/api/` | HTTP uçları: oturum, belgeler, sohbetler, canlı akış. Soru cevaplamaz |
| `backend/app/runner.py` | Sıradan soru alır, modu çalıştırır, sonucu yazar |
| `backend/app/talk.py` | Selam ve belge dışı mesajlara sabit cevap |
| `backend/app/ingest/` | Belge kabulü, okuma ve OCR, parçalama, vektör. `worker.py` ayrı serviste koşar |
| `backend/app/retrieval/` | Arama ve sıralama (`core.py`), takip sorusunu düzenleme (`query_prep.py`) |
| `backend/app/answer/standard.py` | Standart mod |
| `backend/app/answer/images.py` | İki modu da sarar: soruyu sohbete eklenen resme ne zaman ve nasıl soracağına karar verir |
| `backend/app/answer/review.py` | Doğrulama turu: denetle, bir kez düzelttir, birleştir. İki mod da kullanır |
| `backend/app/answer/quoting.py`, `check.py`, `subject.py`, `calculate.py`, `verify.py` | Sırayla: alıntı belgede var mı, sayı ve olumsuzluk, yabancı belge kuralı, hesap, modelin denetçiliği |
| `backend/app/agent/` | Ajan döngüsü, araçları ve karşılaştırma tablosu |
| `backend/app/clients/` | Dil, arama ve sıralama modellerinin istemcileri |
| `backend/app/text/` | Türkçe metin, sayı ve alıntı karşılaştırma; modelsiz, saf işlevler |
| `backend/migrations/` | Tablolar ve satır düzeyi yetki |
| `gateway/` | Dışarı çıkan tek servis: anahtar, harcama sınırı, sıra |
| `web/src/` | Arayüz; `components/Workspace.tsx` ana ekran |
| `evaluation/` | Test belgeleri, sorular, ölçüm ve notlama |
| `config/rag.toml` | Parça boyu, eşikler, ajan sınırları |

## Yerelde çalışma

Anahtar istemeyen en kısa yol: gerçek `api`, işleyici ve veritabanı, sahte model. Docker açık olmalı ve `models/` inmiş olmalı (`./baslat.sh` ile iner). Anahtarın yoksa betik `.env`'i oluşturup durur; modelleri ayrıca indir:

```bash
docker compose run --rm --build model-init
```

Sonra iki ayrı terminalde:

```bash
cd backend && uv run --group ingest python -m tests.e2e_server 4181
```

```bash
cd web && npm ci && API_URL=http://127.0.0.1:4181 npm run dev
```

Arayüz `http://localhost:5173` adresinde açılır, kod değişince kendini yeniler. Kullanıcı `ayse`, parola [e2e_server.py](../backend/tests/e2e_server.py) içindeki `PASSWORD`. Sahte model yalnızca o dosyadaki birkaç konuyu bilir (teslim, garanti, izin). Arka uçta değişiklikten sonra ilk komut yeniden başlatılır. Gerçek modelle denemek için `docker compose up -d --build --wait`.

## Testler

```bash
uv run --project backend ruff check .
```

```bash
uv run --project backend --group ingest pytest backend evaluation gateway
```

```bash
cd web && npm ci && npx playwright test
```

Her PR'da [CI](../.github/workflows/testler.yml) ilk ikisini, arayüzün derlenmesini, türlerinin API ile aynı olduğunu ve compose dosyalarını denetler. Modeller CI'ya inmediği için belge okuma testleri ve Playwright yalnızca yerelde koşar.

Gerekenler: çalışan Docker (geçici bir Postgres açılır), [uv](https://docs.astral.sh/uv/), Node 24 ve arayüz testleri için kurulu Chrome. Anahtar gerekmez, dil modeline istek atılmaz.

`--group ingest` belge okuma kütüphanelerini (Docling, PyTorch) indirir. Belge okuma testleri ayrıca `models/` klasörünü ister. Klasör yokken 32 test nedeni yazılarak atlanır, geri kalanı koşar. **Arayüz testleri gerçek belge işlediği için `models/` olmadan başlamaz.** Onlardan önce pytest komutunu bir kez çalıştır; kütüphaneler inmemişse test sunucusu süresinde açılamayabilir.

Testlerin veritabanı (`belge-analiz-test-db`) sonraki koşu hızlı olsun diye açık kalır; `docker stop belge-analiz-test-db` kapatır.

## Ölçüm

Dil modeline gerçek istek atar, ücretlidir.

```bash
docker compose run --rm evaluation python -m evaluation.load
```

```bash
docker compose run --rm evaluation python -m evaluation.answers --mode agent --name deneme-agent
```

İlk komut test belgelerini yükler, ikincisi soruları sorar ve cevapları beklenenle karşılaştırır. `--name` verilmezse depodaki kayıtlı sonucun üstüne yazar. `--mode` değerleri: `baseline`, `standard`, `agent`. `--split` değerleri: `tuning` (varsayılan), `final`, `english`. Sohbet mesajlarını ve kandırma denemelerini koşmak için aynı komutta `evaluation.messages` yazılır; o koşudan önce `docker compose stop worker` gerekir. Sonuçlar ve bilinen zayıflıklar [TESTING.md](../TESTING.md) dosyasında.

## Yeni bir şey eklemek

**API ucu.** İlgili `backend/app/api/` dosyasına eklenir. Veritabanına `db.user_tx(user.id)` ile girilir; satır düzeyi yetki böyle çalışır. Sonra arayüzün türleri yenilenir:

```bash
cd web && npm run types
```

**Ajan aracı.** [tools.py](../backend/app/agent/tools.py) içinde parametre sınıfı ve `TOOLS` satırı yazılır, `Toolbox` içinde karşılığı eklenir. Adım listesinde görünecek adı [text.ts](../web/src/text.ts) içindeki `stepText`'e yazılır; parametresi `queries`, `phrase` ya da `name` değilse [loop.py](../backend/app/agent/loop.py) içindeki `_shown_input`'a da eklenir, yoksa adımda yalnızca aracın adı görünür. Araç yalnızca okumalı ve kullanıcının görebildiği belgelerle sınırlı kalmalı. Testler `backend/tests/agent/` içinde.

**Tablo ya da sütun.** `backend/migrations/` içine sıradaki numarayla yeni bir `.sql` dosyası konur; eskiler değişmez. Kurulumda kendiliğinden, bir kez uygulanır. Kullanıcı verisi tutan tabloya yetki kuralı yazılır ve `backend/tests/test_rls.py` içine testi eklenir.

**Ayar.** `config.py`, `compose.yaml` ve `.env.example` birlikte değişir. Biri unutulursa `test_config.py` kırılır.

**İstem, arama ya da denetim kuralı.** Bunlar cevapları değiştirir: TESTING.md'deki sayılar artık geçerli olmaz, üç küme yeniden koşulmalıdır (ücretlidir). Kayıtlı bir koşunun tablosu şöyle çıkar:

```bash
PYTHONPATH=backend uv run --project backend python -m evaluation.report tuning
```

## HTTP uçları

Hazır API sayfası (Swagger) kapalıdır. Hepsi `/api` altındadır; `login` ve `health` dışındakiler oturum ister.

| Uç | İş |
|---|---|
| `POST /login`, `POST /logout`, `GET /me` | Oturum |
| `GET /documents`, `POST /documents`, `DELETE /documents/{id}` | Listeleme, yükleme, silme |
| `POST /documents/{id}/share` | Ortak listeye ekleme |
| `GET /documents/{id}/pages/{n}/image` | Sayfa görüntüsü |
| `GET /chats`, `POST /chats`, `GET /chats/{id}` | Sohbetler |
| `PUT /chats/{id}/documents` | Sohbetin belgeleri |
| `POST /chats/{id}/questions` | Soru sorma; koşunun kimliğini döner |
| `GET /runs/{id}/events`, `DELETE /runs/{id}` | Canlı adımlar ve cevap; durdurma |
| `POST /messages/{id}/feedback` | Cevaba geri bildirim |
| `GET /search` | Sohbet ve belge arama |
| `GET /health` | Servis ayakta mı |
