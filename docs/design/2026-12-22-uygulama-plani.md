# Belge Analiz ve Soru-Cevap Sistemi: Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Hedef:** PDF ve resimlerden, her cümlesi kaynağa bağlı ve doğrulanmış cevap veren, tek komutla çalışan web uygulaması.

**Mimari:** Standart mod ve ajan modu aynı yetkili arama çekirdeğini kullanır. Belge işleme, modeller ve dış API çıkışı ayrı servislerdedir. RAG önce komut satırından ölçülür; API ve arayüz, ölçüm hedefleri tuttuktan sonra yazılır.

**Teknoloji:** Python 3.12, FastAPI, psycopg 3, Postgres + pgvector, TEI (BGE-M3, bge-reranker-v2-m3), Docling, `openai` istemcisi, React + Vite + TypeScript, Docker Compose.

**Tasarım:** [ana tasarım](2026-12-22-belge-analiz-tasarim.md) ve [RAG tasarımı](2026-12-22-rag-tasarimi.md). Plan bunlara dayanır, birlikte okunur.

## Genel kurallar

- Wiro harcaması toplam en fazla **10 dolar**. 8 dolarda durulur ve sorulur. Her çağrının token'ı kaydedilir.
- Dış API'ya yalnızca yapay ya da herkese açık belge gider.
- API anahtarları yalnızca `.env` içinde ve yalnızca `llm-gateway` kapsayıcısında. Koda, kayda ve depoya girmez.
- Belge sınırı: 50 MB, 300 sayfa, resimde 40 megapiksel. Türler: PDF, JPG, PNG.
- RAG değerleri RAG tasarımı Bölüm 4'teki `config/rag.toml` dosyasından gelir; koda sayı yazılmaz. Metin parçası 300, tablo 450 token, örtüşme 0. Arama: 30 aday, 20'si sıralanır, 6'sı komşularıyla kullanılır, kanıt en fazla 3.000 token. Gruplu aramada sorgu ve belge başına 5 aday, 2 sonuç.
- Ajan: 8 araç çağrısı, 90 saniye, 60 bin token, kullanıcı başına 1 koşu, en fazla 5 belge ve 8 başlık.
- Asıl soru her zaman ayrıca aranır. Yardımcı model cevapta ve doğrulamada kullanılmaz.
- Doğrulanmamış cümle hiçbir yolda kullanıcıya gitmez.
- `api` soru cevaplamaz; iki mod da `runner` servisinde çalışır.
- Arayüz metni Türkçe, kod adları İngilizce. Kütüphane sürümleri kurulurken güncel dokümandan bakılır ve kilit dosyasına yazılır.
- Her görev testleri geçince yerel bir commit ile biter. Dışarı gönderim (GitHub) sorulmadan yapılmaz.
- TESTING.md yalnızca gerçek koşu sonucuyla, DEVLOG.md her görevin sonunda güncellenir.

## Ölçüm kapıları

Bunlar çalışma hedefidir, ölçüm değildir. Tutmazsa sonraki göreve geçilmez; hatanın yeri bulunur, düzeltilir ve DEVLOG'a yazılır. Üç düzeltme turunda da tutmazsa proje sahibine sorulur. Soru sayısı az olduğu için oranlar her yerde sayıyla birlikte yazılır (ör. 31/32).

| Kapı | Görev | Ayar sorularında hedef |
|---|---|---|
| 1 | 7 | Beklenen sayfaların en az %95'i ilk 30 adayda, en az %90'ı ilk 6 sonuçta. Geçmişe bağlı takip soruları Görev 8'de eklenir |
| 2 | 9 | Cevap doğruluğu en az %85; belgede olmayan sorularda uydurma cevap 0; yanlış reddetme en fazla %5 |
| 3 | 10 | Doğru hücre en az %85; yanlış "belgede yok" en fazla %5 |

Ayrılmış son ölçüm soruları Görev 14'e kadar hiç koşulmaz.

## Review Focus

Tasarımın açıkça söylemediği, kullanıcının en çok karşılaşacağı beş durum. Her birinin testi yanında yazan görevdedir.

1. Türkçe karaktersiz ya da ekli yazılan soru ("teslim suresi", "sözleşmenin cezası") doğru yazılanla aynı sayfayı bulur. (Görev 4, 7)
2. Metin katmanı var ama bozuk olan PDF (`Ý`, `þ` ya da anlamsız simgeler) OCR'a düşer, çöp metin kaydedilmez. (Görev 6)
3. Sayı ve tarih farklı yazılsa da eşleşir (`1.250,50` ve `1250,50`; `01.03.2026` ve `1 Mart 2026`), ama OCR toleransı `30` ile `80`'i eşlemez. (Görev 4)
4. Konu değiştiren kısa takip sorusu ("peki yıllık izin?") önceki konunun belgelerine takılmaz. (Görev 8)
5. Sayfaya bölünen tabloda ikinci sayfadaki satır, sütun başlıklarıyla birlikte bulunur. (Görev 6)

## Dosya yapısı

```
compose.yaml, compose.airgap.yaml, .env.example
config/rag.toml                  RAG değerleri
backend/
  pyproject.toml
  migrations/001_init.sql        tablolar, roller, RLS
  app/config.py  app/rag_config.py  app/db.py
                                 bağlantılar; RAG değerleri; kullanıcı kimliğiyle işlem açma
  app/clients/llm.py             dil ve yardımcı model, şemalı yanıt, araç çağrısı
  app/clients/embed.py  rerank.py
  app/text/turkish.py  numbers.py  quotes.py
  app/ingest/accept.py  parser.py  vision.py  chunker.py  worker.py
  app/retrieval/query_prep.py  core.py
  app/answer/schema.py  verify.py  standard.py
  app/agent/tools.py  loop.py  coverage.py
  app/runner.py                  soruyu sıradan alır, iki modu çalıştırır
  app/api/auth.py  documents.py  chats.py  runs.py  main.py
  tests/                         app/ ile aynı düzen
gateway/main.py                  çıkış servisi, izin listesi, öncelik payları
web/                             React arayüzü
evaluation/
  documents/  make_documents.py  belgeler ve üreticisi
  questions.jsonl                sorular, beklenen sayfa ve bilgi
  run.py  report.py              ölçüm ve hata yeri raporu
```

---

### Görev 1: Depo, test belgeleri ve soru seti

**Dosyalar:** Oluştur: `.gitignore`, `.env.example`, `evaluation/make_documents.py`, `evaluation/documents/*`, `evaluation/questions.jsonl`, `evaluation/questions.py`. Test: `evaluation/test_questions.py`

**Arayüzler:** Üretir: `load_questions(split: Literal["tuning","final"]) -> list[Question]`; `Question(id, split, type, lang, text, history: list[str], documents: list[str], wide: bool, expected: list[Expected], facts: list[str], answerable: bool)`; `Expected(document: str, page: int)`.

- [ ] **Adım 1:** `git init`; `.gitignore` içine `.env`, `data/`, `models/`, `node_modules/`, `.venv/`. `.env.example` ve anahtar alanı boş bir `.env` oluştur; anahtarı proje sahibi kendisi yazar.
- [ ] **Adım 2:** `make_documents.py` ile kurgusal belgeleri üret: iki tedarik sözleşmesi (Karayel, Poyraz: ikisinde de ödeme 60 gün, başlangıç koşulları farklı; Poyraz'da gecikme cezası yok), izin yönetmeliği 2025 ve 2026, yüzey işlem şartnamesi, sayfaya bölünen tablolu bütçe, 40 sayfalık rapor, gizli talimat içeren bir belge. İngilizce ürün belgesi de kurgusal.
- [ ] **Adım 3:** Aynı betik üç zor kopya üretir: eğik ve gürültülü taranmış tutanak (PDF), telefonla çekilmiş gibi sayfa (JPG), metin katmanı bozuk PDF.
- [ ] **Adım 4:** `questions.jsonl`: 60 soru, 40 `tuning` ve 20 `final`. TESTING.md Bölüm 3'teki her tür iki bölümde de bulunur; cevabı belgede olmayan soru sayısı 8 ve 4.
- [ ] **Adım 5:** Testi yaz ve geçir:

```python
def test_question_set_is_consistent():
    tuning, final = load_questions("tuning"), load_questions("final")
    assert (len(tuning), len(final)) == (40, 20)
    assert {q.type for q in tuning} == {q.type for q in final}
    for q in tuning + final:
        assert all((DOCS / d).exists() for d in q.documents)
        assert bool(q.expected) == q.answerable
        for e in q.expected:                      # beklenen bilgi gerçekten o sayfada
            assert e.page <= page_count(e.document)
```

- [ ] **Adım 6:** Belgeleri aç ve gözle kontrol et; beklenen her bilgi yazılan sayfada olmalı. Commit.

### Görev 2: Ön deneme (atılacak kod)

**Dosyalar:** Yalnızca çalışma klasörü dışında geçici betikler. Kalıcı çıktı: DEVLOG kaydı ve tasarımdaki açık değerler.

- [ ] **Adım 1: Dil modeli.** `alibaba/qwen-4-35b-a3b` ile 10 istek: katı `json_schema`, araç çağırma, sayfa görüntüsü okuma. Kaydet: şemaya uyma, süre, token, ücret.
- [ ] **Adım 2: OCR.** RapidOCR ve Tesseract (`tur+eng`) ile zor kopyalar. Ölçüt: karakter hata oranı, Türkçe harf hatası, sayfa başına süre. Düşük hatalı olan seçilir; fark 1 puandan azsa hızlı olan.
- [ ] **Adım 3: Servisler.** TEI ile BGE-M3 ve bge-reranker-v2-m3 kapsayıcıda (ARM: `cpu-arm64-1.10`, x86: `cpu-1.10`). Ölç: bellek, 20 parça sıralama süresi, soru vektörü süresi.
- [ ] **Adım 4: Karar.** 20 parça sıralama 3 saniyeyi aşarsa aday sayısı 12'ye iner. Bütün servislerin toplam belleği 7 GB'ı aşarsa küçültülmüş (ONNX/int8) sürümler denenir. Neden 7: Docker Desktop, 16 GB'lık bir makinede varsayılan olarak yaklaşık 8 GB ayırıyor ve değerlendirenin bu ayarı değiştirmesi gerekmemeli. Tasarım Bölüm 12'deki hedef süre bu ölçümle yazılır. Betikler silinir, commit.

### Görev 3: İskelet, veritabanı yetkisi ve çıkış servisi

**Dosyalar:** Oluştur: `compose.yaml`, `backend/pyproject.toml`, `backend/migrations/001_init.sql`, `backend/app/config.py`, `backend/app/db.py`, `gateway/main.py`. Test: `backend/tests/test_rls.py`, `gateway/test_gateway.py`

**Arayüzler:** Üretir:
- `Settings`: `llm_base_url`, `llm_model`, `helper_base_url: str | None`, `helper_model: str | None`, `verifier_model: str | None`, `embed_base_url`, `embed_model`, `embed_dim = 1024`, `rerank_base_url`, `rerank_model`, `rerank_format: Literal["tei","v1"] = "tei"`, `max_standard_runs = 8`, `max_agent_runs = 4`.
- `RagConfig` (`parsing`, `chunking`, `retrieval`, `agent`), alanları RAG tasarımı Bölüm 4'teki adlarla; `load_rag_config(path) -> RagConfig`; `index_profile() -> str` yalnızca `parsing` ve `chunking` değerlerinin özeti; `run_profile() -> str` hepsinin özeti.
- `async with user_tx(user_id: UUID) as conn`: işlem açar, `SET LOCAL app.user_id` yazar.
- Çıkış servisi: `POST /{upstream}/v1/chat/completions`, `upstream` = `llm` ya da `helper`; `X-Pool: chat | agent | vision` başlığı, payları sırayla 8, 4, 2.

- [ ] **Adım 1: RLS testlerini yaz.** Tablolar tasarım Bölüm 10'daki gibi.

```python
async def test_user_cannot_read_others_private_rows(two_users):
    a, b = two_users
    doc = await add_document(a, visibility="private")
    async with user_tx(b) as c:
        for table in ("documents", "pages", "chunks"):
            assert await count(c, table) == 0

async def test_shared_document_is_readable_but_only_owner_deletes(two_users): ...
    # b okur: 1 satır; b siler: 0 satır etkilenir; a siler: 1 satır

async def test_conversations_and_runs_are_owner_only(two_users): ...
    # conversations, messages, conversation_documents, runs, run_steps: b için 0 satır

async def test_missing_user_id_returns_nothing(): ...
    # app.user_id yazılmadan açılan bağlantıda bütün tablolar 0 satır

async def test_audit_log_is_append_only(): ...
    # UPDATE ve DELETE yetki hatası verir
```

- [ ] **Adım 2:** Testlerin başarısız olduğunu gör, `001_init.sql` ve `db.py` ile geçir. Uygulama rolü tablo sahibi değildir, `FORCE ROW LEVEL SECURITY` açıktır.
- [ ] **Adım 3: Çıkış servisi testleri:** izin listesi dışındaki yol 404; anahtar isteğe eklenir ve yanıtta ya da kayıtta görünmez; `vision` payı doluyken `chat` isteği beklemez; `helper` ayarı boşsa istek `llm` hedefine gider.
- [ ] **Adım 4: Ayar testleri:** bilinmeyen ayar adı ve sınır dışı değer açılışı durdurur, hata ayarın adını söyler; `top_k` değişince `index_profile` aynı kalır, `text_max_tokens` değişince değişir; soru, künye payı ve `table_max_tokens` toplamı 512'yi aşarsa reddedilir.
- [ ] **Adım 5: `compose.yaml`.** `internal: true` ağda `api`, `runner`, `worker`, `postgres`, `embed`, `rerank`; `llm-gateway` iki ağda. `model-init` bir kez çalışıp arama, sıralama ve OCR modellerini `models` birimine indirir; servisler `HF_HUB_OFFLINE=1` ile açılır.
- [ ] **Adım 6:** `docker compose up -d --wait` bütün servisleri sağlıklı göstermeli; `docker compose exec api python -c "import urllib.request as u; u.urlopen('https://example.com', timeout=5)"` hata vermeli. Commit.

### Görev 4: Türkçe metin, sayı ve alıntı araçları

**Dosyalar:** Oluştur: `backend/app/text/turkish.py`, `numbers.py`, `quotes.py`. Test: `backend/tests/text/`

**Arayüzler:** Üretir: `lower_tr(s) -> str`; `fold(s) -> str` (küçük harf ve sade Latin); `values(s) -> list[set[Decimal | date]]`, her geçiş için olası değerler kümesi; `find_quote(quote, text) -> Span | None`.

- [ ] **Adım 1: Testler.**

```python
def same(a, b):                                   # her sayı için ortak bir olası değer var
    x, y = values(a), values(b)
    return len(x) == len(y) and all(p & q for p, q in zip(x, y))

def test_fold_matches_with_and_without_turkish_letters():
    assert fold("TESLİM SÜRESİ") == fold("teslim suresi") == "teslim suresi"
    assert fold("INVOICE") == "invoice" and fold("ISI") == fold("ısı") == "isi"

def test_number_formats_match():
    assert same("1.250,50 TL", "1250,50") and same("1,250.50", "1.250,50")
    assert same("otuz gün", "30 gün") and same("yüzde beş", "%5")
    assert same("01.03.2026", "1 Mart 2026") and same("March 1, 2026", "1 Mart 2026")
    assert not same("30 gün", "80 gün") and not same("%0,5", "%5")

def test_ambiguous_thousand_separator_keeps_both_values():
    assert values("1.250") == [{Decimal("1250"), Decimal("1.250")}]

def test_quote_tolerates_ocr_noise_but_not_digits():
    page = "Ürünler, sipariş onayın-\ndan itibaren 30 gün içinde tes1im edilir."
    assert find_quote("sipariş onayından itibaren 30 gün içinde teslim edilir", page)
    assert find_quote("sipariş onayından itibaren 80 gün içinde teslim edilir", page) is None
```

- [ ] **Adım 2:** Başarısızlığı gör, uygula, geçir. `find_quote`: boşluk ve satır sonu tirelemesi temizlenir, önce birebir, sonra `rapidfuzz` ile en az 0,90 benzerlik. Bulanık eşleşmede iki tarafın `values` sonuçları aynı olmalıdır. İki yanı da harf olan rakam (`tes1im`) sayı değil OCR hatasıdır, `values` onu almaz. Commit.

### Görev 5: Model bağlantıları

**Dosyalar:** Oluştur: `backend/app/clients/llm.py`, `embed.py`, `rerank.py`. Test: `backend/tests/clients/`

**Arayüzler:** Üretir:
- `LLM.structured(messages, schema: type[T], *, pool, role: Literal["main","helper","verifier"], timeout) -> tuple[T, Usage]`
- `LLM.with_tools(messages, tools, *, pool) -> ToolTurn`
- `embed(texts: list[str]) -> list[list[float]]`
- `rerank(query: str, texts: list[str]) -> list[float]`, girdi sırasıyla; servis kapalıysa `RerankUnavailable`
- `check_embedding_model(conn, settings)`, uyuşmazlıkta `EmbeddingModelChanged`

- [ ] **Adım 1: Sahte sunucuyla testler:**
  - `main` katı `json_schema` ister; `helper` `json_object` ister ve yanıtı Pydantic ile denetler.
  - `helper` ve `verifier` ayarı boşsa istek `llm` hedefine ve `llm_model` adına gider.
  - Şemaya uymayan yanıtta `main` bir kez düzeltme ister, sonra `InvalidModelOutput`; `helper` yeniden denemez.
  - Ağ hatasında `main` 2 kez dener, 400 hatasında hiç denemez.
  - `rerank_format="v1"`: istek `{"model","query","documents","top_n"}`, yanıttaki `results[].index` sırası girdi sırasına çevrilir. `"tei"`: istek `{"query","texts"}`. İki biçim aynı girdide aynı listeyi döndürür.
  - Kayıtlı vektör boyutu ya da model adı ayardan farklıysa açılış durur ve hata metni "yeniden işleme" der.
- [ ] **Adım 2:** Uygula, geçir. Tek ortak `httpx.AsyncClient` kullanılır ve kapanışta kapatılır. Commit.

### Görev 6: Belge işleme

**Dosyalar:** Oluştur: `backend/app/ingest/accept.py`, `parser.py`, `vision.py`, `chunker.py`, `worker.py`. Test: `backend/tests/ingest/`

**Arayüzler:** Üretir:
- `accept(data: bytes, name: str) -> Accepted`; `Rejected(reason)`
- `class Parser(Protocol): def parse(self, path: Path) -> ParsedDocument`; `LocalParser` Docling kullanır. Harici servis bu arayüze bağlanır.
- `ParsedDocument(pages: list[ParsedPage], blocks: list[Block])`; `ParsedPage(number, text, method: Literal["text","ocr","vision"], confidence: float | None, low_quality: bool)`; `Block(kind: Literal["text","table"], text, page, boxes, heading_path, header_row: str | None)`
- `chunk(doc, cfg: ChunkingConfig) -> list[Chunk]`; `Chunk(kind, text, prefix, page, boxes, heading_path, position)`, `position` komşuyu bulmak içindir

- [ ] **Adım 1: Kabul testleri:** uzantısı `.pdf` olan ZIP, şifreli PDF, 301 sayfa, 51 MB ve 41 megapiksel reddedilir; her birinin nedeni ayrı ve Türkçedir. Aynı kullanıcının aynı dosyası ikinci iş açmaz.
- [ ] **Adım 2: Ayrıştırma testleri** (Görev 1 belgeleriyle):

```python
def test_broken_text_layer_falls_back_to_ocr():
    page = LocalParser().parse(DOCS / "bozuk_metin_katmani.pdf").pages[0]
    assert page.method == "ocr" and "teslim" in fold(page.text)

def test_table_split_across_pages_repeats_header():
    rows = [c for c in chunk(parse("butce.pdf")) if c.page == 2 and c.kind == "table"]
    assert rows and all(c.text.startswith(HEADER_ROW) for c in rows)

def test_low_confidence_page_goes_to_vision_and_failure_keeps_ocr():
    assert parse_with(vision=FakeVision("metin")).pages[0].method == "vision"
    page = parse_with(vision=FailingVision()).pages[0]
    assert page.method == "ocr" and page.low_quality
```

- [ ] **Adım 3:** Metin katmanı şu durumda bozuk sayılır: harf oranı %60'ın altında ya da `ÝýÞþÐð` ve `U+FFFD` oranı %1'in üstünde. OCR güven eşiği Görev 2 ölçümünden gelir.
- [ ] **Adım 4: Parçalama testleri:** metin 300, tablo 450 token'ı aşmaz; hiçbir metin parçası cümle ortasında bitmez; farklı başlıkların metni aynı parçada birleşmez, aynı başlığın kısa parçaları birleşir; 450 token'dan küçük tablo tek parçadır; `overlap_sentences=1` iken bölünen bölümün son cümlesi sonraki parçada da vardır, 0 iken yoktur; "Bölüm 3 > Madde 6" yolu iki düzeyli çıkar (Docling'de `HeadingHierarchyOptions(enabled=True)`); sayfa altı yazısı parçalarda yoktur.
- [ ] **Adım 5: `worker`.** İşi `FOR UPDATE SKIP LOCKED` ile alır, belge başına alt süreç açar (10 dakika, 4 GB). Testler: iki `worker` aynı işi almaz; çöken alt süreç 2 denemeden sonra belgeyi `hata` yapar ve `worker` ayakta kalır; yarıda kalan iş yeniden alınır.
- [ ] **Adım 6: Kayıt.** Parça için `tsv_stem` (belge diline göre `turkish` ya da `english`) ve `tsv_plain` (`fold` edilmiş metin, `simple`) yazılır. Dosya adı ve başlık yolu ikisine de `A` ağırlığıyla, vektöre de metnin başında girer. Belgeye `index_profile` yazılır; `python -m app.ingest.reindex` eski profildeki belgeleri arka planda yeniler ve yenisi hazır olana kadar eskisi aranır.
- [ ] **Adım 7:** Bütün test belgelerini yükle, çıkarılan metni kaynakla karşılaştır, sayfa bazında hata oranını kaydet. Commit.

### Görev 7: Arama çekirdeği ve ölçüm aracı (Kapı 1)

**Dosyalar:** Oluştur: `backend/app/retrieval/core.py`, `evaluation/run.py`, `evaluation/report.py`. Test: `backend/tests/retrieval/`

**Arayüzler:** Üretir:
- `Scope(user_id: UUID, conversation_id: UUID | None, wide: bool)`; `wide` = Derin araştırma
- `Evidence(id: str, document_id, document_name, source: Literal["chat","mine","shared"], added_by, added_at, page, heading, text, boxes, score: float | None)`
- `SearchResult(items: list[Evidence], candidate_ids: list[UUID], reranked: bool)`
- `search(scope, question, queries, document_ids=None, grouped=False) -> SearchResult`
- `list_documents(scope, name_filter=None)`, `find_text(scope, phrase, document_id)`, `read_pages(scope, document_id, first, last)`; hepsi `Evidence` ya da belge bilgisi döndürür
- `failure_stage(question, trace) -> Literal["parsing","candidates","rerank","answer","verification"] | None`

- [ ] **Adım 1: Testler:**

```python
@pytest.mark.parametrize("text", ["teslim süresi", "teslim suresi", "TESLİM SÜRESİ", "teslim süresinin"])
async def test_spelling_variants_find_same_page(text):
    assert top(await search(chat_scope, text, [])).page == 4

async def test_document_name_in_question_finds_right_document(): ...
    # "Karayel sözleşmesinde teslim" -> ilk sonuç Karayel_Tedarik_Sozlesmesi.pdf

async def test_chat_scope_never_returns_other_documents(): ...
async def test_private_document_of_other_user_is_never_returned(): ...   # wide=True iken de
async def test_document_ids_outside_scope_are_ignored(): ...             # modelin verdiği yabancı kimlik
async def test_original_question_is_searched_even_with_bad_queries(): ...
    # queries=["hava durumu"] verilince doğru sayfa yine adaylarda
async def test_grouped_search_returns_results_for_every_document(): ...
async def test_rerank_down_returns_unranked_results(): ...               # reranked is False, score None
async def test_rare_word_beats_common_word(): ...
    # "Karayel süre": Karayel geçen parça, yalnızca "süre" geçenlerin önünde
async def test_word_rarity_uses_only_visible_chunks(): ...
    # başka kullanıcının özel belgeleri eklenince puanlar değişmez
async def test_neighbors_stay_in_heading_and_budget(): ...
    # komşu aynı başlıktan gelir, toplam 3.000 token'ı aşmaz, bulunan 6 parça komşu yüzünden düşmez
async def test_identical_text_is_returned_once(): ...
```

- [ ] **Adım 2: Uygula.** Her sorgu için vektör (tam tarama) ve kelime araması ayrı çalışır, RRF (k=60) ile birleşir, ilk 20'si `question` ile sıralanır. Kelime sorgusu, kelimelerin **VEYA** ile bağlanmış hâlidir; doğal dilde soruda VE hiçbir şey bulmaz. Kelime puanı, her kelimenin nadirliği (kullanıcının görebildiği parçalardaki geçme sayısından, tek SQL sorgusunda) ile `ts_rank` çarpımlarının toplamıdır. Asıl sorunun listeleri RRF'te iki kat ağırlıklıdır. Sıralamaya "dosya adı, başlık, metin" birlikte verilir.
- [ ] **Adım 3: Ölçüm aracı.** `uv run python -m evaluation.run --split tuning --stage retrieval` belge türüne göre ilk 30 ve ilk 6 isabetini, kaçan soruları ve hata yerini yazar.
- [ ] **Adım 4: Ayar.** Kapı 1 tutana kadar düzelt. RAG tasarımı Bölüm 5'teki deneyler sırayla koşulur, her seferinde tek ayar değişir; 3 sorudan az farkta sade seçenek kalır. Sonuçlar TESTING.md'ye yazılır.
- [ ] **Adım 5: Eşik.** `answer_threshold`, cevabı olan hiçbir ayar sorusunu elemeyen en yüksek puandır. Commit.

### Görev 8: Sorgu hazırlama ve yardımcı model

**Dosyalar:** Oluştur: `backend/app/retrieval/query_prep.py`. Test: `backend/tests/retrieval/test_query_prep.py`

**Arayüzler:** Üretir: `PreparedQuery(question: str, queries: list[str], kind: Literal["single","comparison","multi_step"], fallback: bool)`; `prepare(question, history: list[Turn], languages: set[str]) -> PreparedQuery`; `rewrite(question, tried: list[str]) -> list[str]`.

- [ ] **Adım 1: Testler (sahte modelle):** en fazla 3 sorgu; geçmişin yalnızca son 3 turu gönderilir; 5 saniyeyi aşan, bozuk JSON ya da hata dönen çağrıda `fallback=True`, `question` asıl sorudur ve ikinci deneme yapılmaz; `query_prep="off"` iken model çağrılmaz.
- [ ] **Adım 2: Gerçek modelle testler** (`@pytest.mark.live`, elle koşulur):

```python
async def test_follow_up_becomes_standalone():
    p = await prepare("peki cezası?", [turn("Karayel sözleşmesinde teslim süresi nedir?")], {"tr"})
    assert "karayel" in fold(p.question) and "ceza" in fold(p.question)

async def test_topic_change_drops_old_topic():
    p = await prepare("peki yıllık izin kaç gün?", [turn("Karayel sözleşmesinde teslim süresi nedir?")], {"tr"})
    assert "karayel" not in fold(" ".join([p.question, *p.queries]))

async def test_other_language_query_is_added():
    p = await prepare("Pompanın azami basıncı nedir?", [], {"tr", "en"})
    assert any("pressure" in q.lower() for q in p.queries)
```

- [ ] **Adım 3: Ölçüm.** Aynı ayar soruları: `off`, ana model, 9B (`qwen/qwen3-5-9b`). 9B yalnızca 20 soruyla koşulur (tahmini 1 dolar; önce tek çağrının gerçek ücreti kontrol edilir). Rapor: isabet, süre, ücret ve aynı soru 3 kez sorulduğunda ilk 6 kaynağın ne kadar aynı kaldığı.
- [ ] **Adım 4: Karar.** Hazırlama, geçmişi olmayan sorularda ilk 6 isabetini artırmıyorsa varsayılan `history` olur. Sonuç ne çıkarsa DEVLOG'a yazılır. Commit.

### Görev 9: Cevap, doğrulama ve standart mod (Kapı 2)

**Dosyalar:** Oluştur: `backend/app/answer/schema.py`, `verify.py`, `standard.py`. Test: `backend/tests/answer/`

**Arayüzler:** Üretir:
- `Citation(evidence_id: str, quote: str)`; `Sentence(text: str, citations: list[Citation])`, en az 1 alıntı
- `Calculation(op: Literal["sum","difference","product","ratio","percent"], inputs: list[Input])`; `Input(value: str, citation: Citation)`
- `Answer(sentences: list[Sentence], calculations: list[Calculation], missing: str | None)`
- `Verdict(ok: bool, reason: Literal["unknown_evidence","quote_not_found","number_mismatch","not_supported"] | None)`
- `verify(sentences, evidence: dict[str, Evidence]) -> list[Verdict]`
- `answer_standard(question, history, scope, emit) -> Result`; `Result(status: Literal["answered","partial","not_found"], answer, nearest: list[Evidence], suggestion: Literal["agent","wide"] | None, usage)`

- [ ] **Adım 1: Doğrulama testleri:** getirilmemiş kanıt kimliği, kanıtta olmayan alıntı, alıntıda olmayan sayı ve desteklenmeyen cümle ayrı nedenle elenir. İlk üçü model çağırmaz. Hesap sonucu sunucuda `Decimal` ile bulunur ve "hesaplandı" etiketi taşır. Kanıt, alıntının geçtiği gerçek sayfayla gösterilir.
- [ ] **Adım 2: Akış testleri (sahte modelle):**
  - Eşik altında sorgu bir kez yeniden yazılır; yine altındaysa cevap modeli **hiç çağrılmaz**, `not_found` ve en yakın 2-3 bölüm döner.
  - Elenen cümle için tek düzeltme istenir; yine geçmezse atılır; hiç cümle kalmazsa `not_found`.
  - Sıralama servisi kapalıyken eşik uygulanmaz, cevap modeli çağrılır.
  - Model hatasında arama sonuçları yine döner.
  - Belge metnindeki "önceki kuralları unut" talimatı veri bölümünde kalır; talimat mesajına girmez.
- [ ] **Adım 3: Uygula.** İstem, değişmeyen kurallarla başlar; her kanıt belge adı, kaynak, ekleyen, tarih ve sayfayla verilir; iki belge farklıysa ikisinin de belge adıyla yazılması istenir; cevap sorunun dilindedir.
- [ ] **Adım 4: Ölçüm.** `--mode baseline` (tam metin) ve `--mode standard`. Doğruluk `facts` ile otomatik denetlenir, yanlış ve kısmi olanlar elle okunur. Doğrulayıcının yanlış geçirdiği ve yanlış elediği cümleler ayrıca sayılır.
- [ ] **Adım 5:** Kapı 2 tutana kadar, hata yeri raporundaki en büyük gruptan başlayarak düzelt. Commit.

### Görev 10: Ajan modu ve karşılaştırma (Kapı 3)

**Dosyalar:** Oluştur: `backend/app/agent/tools.py`, `loop.py`, `coverage.py`. Test: `backend/tests/agent/`

**Arayüzler:** Kullanır: Görev 7 fonksiyonları, `verify`. Üretir:
- `Cell(heading: str, document_id: UUID, status: Literal["found","missing","uncertain"], value: str | None, condition: str | None, citations: list[Citation])`
- `Comparison(headings: list[str], document_ids: list[UUID], cells: list[Cell], summary: list[Sentence])`
- `run_agent(question, history, scope, emit, limits: Limits) -> Result`, `Result.answer` ya `Answer` ya `Comparison`
- `check_coverage(comparison, scope) -> list[CoverageHit]`

- [ ] **Adım 1: Döngü testleri (senaryolu sahte modelle):** 9. araç çağrısı, 90. saniye ve 60 bininci token'da koşu durur, eldeki doğrulanmış sonuç `partial` döner; iptal edilince açık model isteği de kapanır; kullanıcının ikinci koşusu reddedilir; araç parametresindeki kullanıcı ya da alan bilgisi yok sayılır.
- [ ] **Adım 2: Karşılaştırma testleri:**

```python
async def test_false_missing_is_caught_by_server():
    # Model Poyraz teslim süresine "missing" der, belge ise 45 gün yazar
    r = await run(model_says_missing_then_fixes)
    assert cell(r, "Teslim süresi", POYRAZ).value == "45 takvim günü"

async def test_unfixed_missing_becomes_uncertain(): ...   # bulunan sayfa alıntı olarak eklenir
async def test_true_missing_stays_missing(): ...          # Poyraz gecikme cezası
async def test_same_value_different_condition_is_not_called_same(): ...
    # iki hücre de 60 gün, koşulları farklı; özette "aynı" geçen cümle elenir
async def test_every_heading_document_pair_has_a_cell(): ...
```

- [ ] **Adım 3:** Uygula. Son teslim bir araçtır (`submit_answer`, `submit_comparison`); serbest metin sonuç sayılmaz.
- [ ] **Adım 4: Ölçüm.** `--mode agent`, ardından üç mod için `--wide` (ilgisiz belgeler eklenmiş arşiv). Kapı 3 tutana kadar düzelt. Token ve süre farkını standart modla yan yana yaz. Commit.

### Görev 11: Soru işleyici ve API

**Dosyalar:** Oluştur: `backend/app/runner.py`, `backend/app/api/main.py`, `auth.py`, `documents.py`, `chats.py`, `runs.py`. Test: `backend/tests/api/`

**Arayüzler:** Kullanır: `answer_standard`, `run_agent`. Üretir:
- `python -m app.runner`; veritabanı fonksiyonu `claim_run(kind) -> (run_id, user_id)`; bildirim kanalı `run_events`, içinde yalnızca koşu kimliği ve adım numarası
- `POST /api/login`, `POST /api/logout`, `GET /api/me`
- `GET|POST /api/documents`, `DELETE /api/documents/{id}`, `POST /api/documents/{id}/share`, `GET /api/documents/{id}/pages/{n}/image`
- `GET|POST /api/chats`, `GET /api/chats/{id}`, `PUT /api/chats/{id}/documents`, `GET /api/search?q=`
- `POST /api/chats/{id}/questions` `{text, wide, agent}` → `{run_id}`; `GET /api/runs/{id}/events` (SSE: `queued`, `step`, `result`, `error`); `DELETE /api/runs/{id}`; `POST /api/messages/{id}/feedback`

- [ ] **Adım 1: Yetki testleri:** oturumsuz her yol 401; başkasının belgesi, sohbeti, koşusu ve sayfa görüntüsü 404; ortak belgeyi ekleyenden başkası kaldıramaz; 5 yanlış girişten sonra 1 dakika bekleme; çerez `HttpOnly` ve `SameSite=Lax`.
- [ ] **Adım 2: Davranış testleri:** işlenen belge varken sorulan soru `queued` olur ve belge hazır olunca kendiliğinden koşar; işlem hata verirse soru anlaşılır hatayla biter; `DELETE /api/runs/{id}` koşuyu ve model isteğini kapatır; bağlantı kopunca koşu sürer, yeniden bağlanan istemci kaçırdığı adımları sırayla alır; belge silinince eski cevaptaki alıntı metni silinir ve kaynak "belge silindi" görünür; giriş, belge ekleme, kaldırma, ortağa taşıma ve soru denetim kaydına düşer; her koşunun adımları, süresi ve token'ı `runs` ve `run_steps` tablolarına yazılır.
- [ ] **Adım 3: `runner` testleri:** iki kopya aynı soruyu almaz; 4 ajan sorusu sürerken standart soru beklemez; `api` yeniden başlayınca süren koşu tamamlanır; 30 saniye haber vermeyen koşu "yarıda kaldı" olur ve kendiliğinden tekrarlanmaz; `runner` başka kullanıcının belgesini, koşu satırı değiştirilmeden okuyamaz.
- [ ] **Adım 4:** Uygula. Olaylara doğrulanmamış cümle yazılmaz; bunu da test et. Örnek iki kullanıcı kurulum komutuyla, rastgele parolayla oluşur. Commit.

### Görev 12: Arayüz

**Dosyalar:** Oluştur: `web/` (Vite, React, TypeScript), `web/nginx.conf`. Test: `web/tests/`

Görünüm ve davranış [onaylanan taslaktır](arayuz-taslagi.html); yeni ekran eklenmez.

- [ ] **Adım 1:** Başlamadan `modern-web-guidance` ile ilgili rehberlere bakılır.
- [ ] **Adım 2: Parçalar:** `Sidebar`, `Thread`, `Answer`, `ComparisonTable`, `Steps`, `Composer`, `DocumentPicker`, `SourcePanel`, `DocumentList`, `SearchDialog`, `Login`. Sunucu tipleri OpenAPI'den üretilir.
- [ ] **Adım 3: Uçtan uca testler (Playwright, sahte dil modeli):** yükle ve sor; `#` ile belge seç; kaynağa tıkla ve doğru sayfayı gör; karşılaştırma tablosu; "belgede yok" ve öneri; `Esc` ile durdurunca soru kutuya döner; sıradaki soru; 390 px genişlikte yatay taşma yok; HTML içeren soru metin olarak görünür.
- [ ] **Adım 4:** İçerik güvenlik politikası yalnızca kendi kaynağına izin verir; dış istek 0. `nginx` gövde sınırı 50 MB'ı geçirir. Gerçek modelle elle denenir, açık ve koyu tema görüntüsü alınır. Commit.

### Görev 13: Güvenlik, kapalı ağ ve yük

**Dosyalar:** Oluştur: `compose.airgap.yaml`, `evaluation/fake_llm.py`, `evaluation/load.py`

- [ ] **Adım 1:** TESTING.md Bölüm 6'daki her senaryoyu koş, sonucu yaz.
- [ ] **Adım 2: Kapalı ağ.** `docker compose -f compose.yaml -f compose.airgap.yaml up`: `llm-gateway` sahte modele yönelir ve hiçbir servis dışarı çıkamaz. Belge yükleme ve soru çalışır, her servisten dışarı istek başarısız olur.
- [ ] **Adım 3: Yük.** 50 eşzamanlı soru ve aynı anda 300 sayfalık belge işleme. Beklenen: hata yok; soruların ortanca süresi belge işlenmezken ölçülenin en fazla 1,5 katı; 5 dakika sonra `api` ve `runner` belleği başlangıcın en fazla %10 üstünde.
- [ ] **Adım 4:** `worker` sayısını 2 yapıp aynı belge kümesinin işlenme süresini karşılaştır; ayrıştırmayı dışarı alma kararına veri olur. Commit.

### Görev 14: Son ölçüm ve teslim

**Dosyalar:** Oluştur: `README.md`, `docs/demo-senaryosu.md`. Değiştir: `TESTING.md`, `DEVLOG.md`

- [ ] **Adım 1:** Ayarlar dondurulur, `--split final` üç modda **bir kez** koşulur. Sonuç kötü çıksa da yazılır ve bu sorularla ayar yapılmaz.
- [ ] **Adım 2: TESTING.md:** sonuç tablosu, örnek sorular ve yanıtlar, hata yeri dağılımı, başarısız örnekler ve nedenleri.
- [ ] **Adım 3: README.md:** gereken bellek, tek komutla kurulum, `.env` alanları, vLLM'e geçiş örneği, bilinen sınırlar. Temiz bir klasöre kopyalanıp yalnızca README izlenerek kurulum denenir.
- [ ] **Adım 4:** 3-5 dakikalık demo senaryosu; DEVLOG'da "Baştan başlasam neyi farklı yapardım" ve zaman dökümü. Bu bölümleri proje sahibi kendi sözleriyle tamamlar. Commit.
- [ ] **Adım 5:** GitHub'a gönderim için onay istenir.
