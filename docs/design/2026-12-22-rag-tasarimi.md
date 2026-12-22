# RAG Tasarımı: Parçalar, Değerler ve Ayarlar

**Tarih:** 2026-12-22. [Ana tasarımın](2026-12-22-belge-analiz-tasarim.md) RAG ayrıntısıdır; bir değer iki yerde farklıysa bu doküman geçerlidir.

Buradaki sayılar **başlangıç değeridir**. Araştırmaya dayanır, ama son hâlini kendi test setimiz belirler.

## 1. Belge yolu

![Belge yolu: kabul, okuma, parçalama, künye, kayıt](rag-belge-yolu.svg)

### Okuma (parsing)

| Konu | Seçim | Neden |
|---|---|---|
| Araç | Docling, sayfa düzenini tanıyan ayrıştırma | [Türkçe belgelerle yapılan karşılaştırmada](https://arxiv.org/html/2608.26192) tablo sorularında sabit uzunlukta bölmeden 17 puan, anlama göre bölmeden 8,7 puan iyi. Düz metin ağırlıklı belgede fark en fazla 2,1 puan |
| Yöntem | Her sayfa ayrı: metin katmanı, yoksa OCR, o da kötüyse görsel model | Bir belgede dijital ve taranmış sayfa birlikte olabilir |
| Başlık düzeyi | Docling'in başlık düzeyi çıkarımı **açılır** | [Varsayılanda kapalı](https://docling-project.github.io/docling/usage/heading_levels/): bütün başlıklar tek düzeyde kalır ve "Bölüm 3 > Madde 6" yolu kurulamaz |
| Tablo | Satır ve sütunları korunmuş metin tablosu | Değer, başlığından koparsa cevap yanlış olur |
| Sayfa altı ve üstü | Atılır | Her sayfada yineleyen metin aramayı kirletir |

**Sınır:** Grafik ve çizimlerin içindeki bilgi aranmaz. README'de yazılır.

### Parçalama (chunking) ve örtüşme (overlap)

| Konu | Seçim | Neden |
|---|---|---|
| Bölme yeri | Önce başlık ya da madde, sonra paragraf, en son cümle sınırı. Cümle ortasından bölünmez | [36 yöntemli karşılaştırmada](https://arxiv.org/html/2603.06976v1) içeriğe göre bölme, sabit uzunluktan belirgin iyi; hukuk belgelerinde paragraf grupları önde |
| Metin parçası | En fazla **300 token** | Bir çalışma [150-300 token](https://arxiv.org/html/2601.14123v1) öneriyor; Türkçe [RAGTurk](https://arxiv.org/html/2602.03652) 1.000 karakterde karar kılmış, bu da kabaca aynı boy |
| Tablo parçası | En fazla **450 token** | Küçük tablo bütün kalır. Büyük tablo satır gruplarına bölünür, başlık satırı her parçada tekrarlanır |
| Kısa parçalar | Aynı başlık altındaysa birleştirilir | Tek satırlık madde tek başına anlamsız kalabilir |
| Örtüşme | **0** | Aynı çalışmada %10-20 örtüşme ölçülebilir kazanç vermemiş, indeks büyümüş. Ölçüm İngilizce sorularla yapılmış, bu yüzden bizde de denenir |
| Örtüşme yerine | Soru anında **komşu parça** eklenir (önceki ve sonraki, aynı başlıktan) | RAGTurk'ün önerdiği varsayılanın parçası. Metin iki kez saklanmaz, yalnızca gerektiğinde okunur |

Soru, künye ve parça birlikte 512 token'ı aşmaz; sıralama modelinin örnek kullanımındaki sınır budur.

### Künye ve vektör (embedding)

- **Künye:** Her parçanın başına dosya adı ve başlık yolu eklenir; vektöre, kelime aramasına ve sıralamaya girer. Anthropic, parçaya [model yazımı bağlam](https://www.anthropic.com/engineering/contextual-retrieval) ekleyerek arama hatasını %35 azaltmış. Bizimki bunun bedava hâli: bağlamı model değil belgenin yapısı verir. Aynı kazanç varsayılmaz, ölçülür.
- **Arama modeli:** BGE-M3, 1024 boyut. Türkçe karşılaştırmada, düzeni tanıyan ayrıştırma kullanılınca dört modern model arasındaki fark yalnızca 1,3 puan. BGE-M3 o testte yoktu, ama sonuç önceliğin model yarıştırmak değil doğru parçalamak olduğunu gösteriyor.

## 2. Soru yolu

![Soru yolu: sorgu hazırlama, hibrit arama, sıralama, cevap ve doğrulama](rag-soru-yolu.svg)

| Adım | Değer | Neden |
|---|---|---|
| Sorgu hazırlama | Yalnız takip sorusunda ve sonuç zayıfsa. Asıl soru ve en fazla 2 sorgu; asıl soru iki kat ağırlıklı | İlk soruda hazırlamanın katkısı ölçümde görülmedi, bir model çağrısı kazanıldı. Üretilen sorgular asıl soruyu gölgeleyemez |
| Anlam araması | Sorgu başına 30 aday | Farklı kelimelerle anlatılan aynı şeyi bulur |
| Kelime araması | Sorgu başına 30 aday; kelimeler VEYA ile bağlanır, nadir kelime öne geçer | Madde numarası, ürün kodu ve özel adı bulur |
| Birleştirme | RRF, k = 60, en iyi 12 | Puanları değil sıraları birleştirir; iki aramanın puan ölçeği farklıdır |
| Yeniden sıralama | 12 adaydan 6'sı | RAGTurk'te öne çıkarılan üç kurulumun hepsinde var. 20 aday aynı isabeti daha yavaş verdi |
| Komşu ekleme | Aynı başlıktan 1 önceki, 1 sonraki | Cevap parça sınırında kalırsa tamamlar |
| Kanıt bütçesi | En fazla **3.000 token** | Bir çalışmada yaklaşık 2.500 token'dan sonra kalite düşmüş; sınır modele göre değişir. Token tasarrufu da bunu gerektirir |
| Kanıt sırası | Puana göre | RAGTurk'ün önerdiği "başta ve sonda" düzeni de denendi; fark çıkmadı, sade olan kaldı |
| Yinelenen metin | Aynı metin bir kez gider | Aynı belgeyi iki kişi yüklemiş olabilir |

### Hibrit aramanın Türkçe tarafı

- **Kök ve sade yazım:** "sözleşmenin" ve "sozlesme" aynı yeri bulur.
- **Nadir kelime:** PostgreSQL'in hazır sıralaması belgelerin bütününe [bakmaz](https://www.postgresql.org/docs/17/textsearch-controls.html#TEXTSEARCH-RANKING): "süre" ile "Karayel"i aynı önemde sayar. Kelimenin nadirliğini sorgu anında, **yalnızca kullanıcının görebildiği parçalar** üzerinden kendimiz hesaplıyoruz.
- **BM25 eklentisi neden şimdi değil?** [pg_textsearch](https://github.com/timescale/pg_textsearch) açık lisanslı ve büyük veride daha hızlı. Ama kelime sayımları, kullanıcının göremediği satırları da kapsıyor; dokümanı bunun bilinen bir kelimenin sıklığını sezdirebileceğini yazıyor. Hedef mimaride, ölçülerek değerlendirilir.

### Eşik: "belgede yok" kararı

RAGTurk, Türkçede sert eşiklerin kanıt kaçırttığını gösteriyor. Bu yüzden eşik yalnızca açıkça ilgisiz sonucu eler: **cevabı olan hiçbir ayar sorusunu elemeyen** bir puan seçildi (0,02; cevabı olan en düşük soru 0,026, konu dışı sorular 0,007 altında). Arada kalan durumda karar cevabı yazan modele ve doğrulamaya bırakılır.

### Bilerek eklemediklerimiz

| Yöntem | Neden yok |
|---|---|
| HyDE (önce hayali cevap yazdırıp onunla aramak) | RAGTurk'te en iyi kurulumun parçası (85,0), ama taban kurulumun 3,7 katı token harcıyor. Yeniden sıralama ve komşu ekleme 84,6 puana ulaşıyor |
| Her parçaya modelle bağlam yazdırmak | Parça başına bir model çağrısı. Künye yetmezse ilk aday budur |
| Anlama göre bölme | Tablolarda düzeni tanıyan bölmenin gerisinde, işlemesi daha pahalı |
| Çok sayıda model adımı | RAGTurk'te altı modüllü kurulum 79,6'da kalmış; sade kurulum 84,6 almış |

## 3. Ajan modu nerede ve nasıl çalışır?

![Ajan modu: sohbet servisi, soru işleyici ve Postgres](ajan-sureci.svg)

**Ajan sohbet arayüzünün podunda çalışmaz.** İki mod da ayrı bir serviste, soru işleyicide (`runner`) çalışır. Önceki tasarımda bu iş `api` içindeydi; değiştirildi.

| | `api` içinde | Ayrı `runner` (seçilen) |
|---|---|---|
| `api` yeniden başlarsa | Süren soru kaybolur | Soru sürer |
| Yük artınca | Sohbet ve ajan birlikte büyür | Yalnızca `runner` çoğaltılır |
| Bellek sorunu çıkarsa | Herkesin sohbeti etkilenir | Bir `runner` kopyası etkilenir |
| Sayfa yenilenirse | Bağlantı ve iş birlikte kopar | Adımlar veritabanından devam eder |
| Bedeli | Daha basit | Bir servis daha ve adımları taşıyan kısa bir yol |

Süreç:

1. `api` oturumu ve yetkiyi denetler, soruyu `runs` tablosuna yazar ve hemen döner.
2. Boştaki `runner` soruyu alır. Kopya başına aynı anda 8 standart ve 4 ajan sorusu çalışır; standart soru ajan sırasını beklemez.
3. Standart mod Bölüm 2'deki sabit yolu izler. Ajan modunda model hangi aracı çağıracağını kendisi seçer, `runner` aracı **kullanıcının yetkisiyle** çalıştırır.
4. Her adım veritabanına yazılır, Postgres'in bildirim özelliği (`NOTIFY`) `api`'ye haber verir, `api` adımı ekrana iletir.
5. Kapsam denetimi ve doğrulamadan sonra cevap kaydedilir ve gösterilir.

- **Durdur** düğmesi işi ve açık model isteğini keser.
- **Sayfa kapanırsa** iş sınırları içinde sürer; kullanıcı dönünce cevap hazırdır.
- **`runner` çökerse** 30 saniye haber alınamayan soru "yarıda kaldı, yeniden dene" olur. Kendiliğinden yeniden başlamaz, çünkü token'ı ikinci kez harcar.

## 4. Ayarlar

Bütün değerler tek dosyadadır: `config/rag.toml`. Adresler ve anahtarlar `.env` dosyasında kalır.

```toml
[parsing]
ocr_engine = "rapidocr"         # ya da "tesseract"; ön denemede ölçülerek seçildi
vision_fallback = true
min_ocr_confidence = 0.95       # okunan metnin güveni
min_ocr_coverage = 0.30         # sayfadaki yazı izlerinin okunan kısmı
heading_hierarchy = true

[chunking]
text_max_tokens = 300
table_max_tokens = 450
overlap_sentences = 0
context_prefix = true           # dosya adı ve başlık yolu

[retrieval]
query_prep = "history"          # always | history (yalnız takip sorusunda) | off
max_queries = 2
original_query_weight = 2
candidates_per_search = 30
keyword_rarity = true
heading_weight = 1              # dosya adı ve başlıkta geçen kelimenin ağırlığı
rrf_k = 60
rerank_candidates = 12
top_k = 6
neighbors = 1
evidence_max_tokens = 3000
evidence_order = "score"        # score | edges
answer_threshold = 0.02         # ayar sorularıyla seçildi
grouped_candidates = 5          # karşılaştırmada sorgu ve belge başına
grouped_results = 2

[agent]
max_tool_calls = 8
max_seconds = 120
max_tokens = 60000
coverage_threshold = 0.1        # "belgede yok" denetiminin puan sınırı
```

Başlangıç değerlerinden ayrılanlar ölçümle değişti; sonuçlar [TESTING.md](../../TESTING.md) içinde.

Her ayar aynı sonucu doğurmaz:

| Grup | Değişince ne olur? |
|---|---|
| `retrieval`, `agent` | Servis yeniden başlayınca bütün sorularda geçerli olur |
| `parsing`, `chunking` | Yeni belgelere uygulanır. Eskiler çalışmaya devam eder. Her belgenin hangi ayarla işlendiği veritabanında durur; `reindex` komutu eskileri bulup arka planda yeniler |
| Arama modeli (`.env`) | Vektörler uyuşmaz. Yeniden işleme bitene kadar arama açılmaz |
| Yetki, alıntı ve sayı denetimi, asıl sorunun aranması | **Ayar değildir, kapatılamaz** |

Yanlış yazılan ya da sınır dışı bir değer servisi açtırmaz; hata, ayarın adını söyler. Her soru hangi ayarlarla cevaplandığını kaydeder, böylece iki ölçüm karşılaştırılabilir.

**Ayar ekranı MVP'de yok.** Open WebUI'daki gibi bir "Belgeler" ayar sayfası yönetici rolü gerektirir; hedef mimaride aynı dosyanın üstüne kurulur.

## 5. Neyi ölçerek karar vereceğiz?

Aynı ayar sorularıyla, her seferinde yalnızca bir ayar değişir. Önce arama isabeti, sonra cevap doğruluğu ölçülür.

| Deney | Seçenekler |
|---|---|
| Parça boyu | 200, **300**, 512 |
| Örtüşme ve komşu | ikisi de yok; 1 cümle örtüşme; **komşu parça** |
| Künye | yok, **var** |
| Arama | yalnız anlam, yalnız kelime, **hibrit** |
| Nadir kelime ağırlığı | yok, **var** |
| Yeniden sıralama | yok, **var** |
| Kanıt sırası | puana göre, **başta ve sonda** |

**Karar kuralı:** Test seti küçük olduğu için 1-2 soruluk fark kazanç sayılmaz. Fark 3 sorudan azsa daha ucuz ya da daha sade seçenek kalır.
