# Belge Analiz ve Soru-Cevap Sistemi: Tasarım

**Tarih:** 2026-12-22
**Durum:** Onaylandı (2026-12-22). Aynı gün mimari zor sorularla gözden geçirildi, bulunan boşluklar ve Open WebUI incelemesinin sonuçları işlendi. Arayüz taslağı onaylandı; ardından yardımcı model, vLLM uyumu ve harici ayrıştırma eklendi. Ürün kodu yazılmadı. RAG ayrıntısı: [2026-12-22-rag-tasarimi.md](2026-12-22-rag-tasarimi.md). Uygulama planı: [2026-12-22-uygulama-plani.md](2026-12-22-uygulama-plani.md).

## 1. Amaç

Kullanıcı PDF ve resim yükler, doğal dille soru sorar ve cevabı **kaynağıyla birlikte** alır. Belgede olmayan bilgi üretilmez, "belgede yok" denir.

İstenen bir MVP; asıl önemli olan, kararların nasıl verildiği. Bu yüzden tasarım iki katmanlı:

- **MVP:** Çalışan, ölçülen, savunulabilir sistem.
- **Hedef mimari:** Aynı parçaların büyük ve kapalı ağlı bir kurumda nasıl büyüyeceği. Belgelenir, bu aşamada kurulmaz (Bölüm 15).

### Hedefler

1. Türkçe ve İngilizce, dijital, taranmış ve tablolu belgelerden doğru cevap.
2. Her cevapta belge, sayfa ve alıntı.
3. İki mod: hızlı **standart mod** ve soru bazında açılan **ajan modu**.
4. Ajan modunun öncelikli senaryosu: **belge karşılaştırma**.
5. Aramayı bütün belgelere genişleten ayrı bir **Derin araştırma** anahtarı ve herkesin ekleyebildiği **Ortak Belgeler** alanı.
6. Dil modeli değişince kod değişmemesi. Dil modeli dışında hiçbir parçanın internete çıkmadığının testle gösterilmesi.
7. Başkasının kendi API anahtarıyla, tek komutla çalıştırabilmesi.

### Hedef dışı (MVP)

GraphRAG, ontoloji, model eğitimi, yerel dil modeli, otomatik mod seçimi, yönetici ekranı, birim bazlı yetki, kurumsal kimlik (SSO), yüksek erişilebilirlik, PDF/JPG/PNG dışındaki formatlar, belge düzenleme.

### Başarısızlık sayılacaklar

- Kaynağı olmayan ya da kaynağı cevabı desteklemeyen bir yanıtın kullanıcıya gösterilmesi.
- Kullanıcının yetkisi olmayan bir belgeden bilgi sızması.
- Sistemin yalnızca geliştiricinin bilgisayarında çalışması.
- Nasıl çalıştığı açıklanamayan bir parçanın bulunması.

## 2. Kısıtlar ve varsayımlar

- **Kapalı ağ bir varsayımdır.** Proje isterlerinde yok; kurumsal deneyime dayanarak eklendi.
- Dil modeli OpenAI uyumlu API'dan gelir. Denemelerde Wiro, kurumda kendi sunucusu. Arama ve sıralama modelleri de aynı şekilde dışarıdan bağlanabilir (Bölüm 5).
- **Büyük kurum varsayımı:** 5.000 kullanıcı. Buna bağlı çalışma varsayımları: 100 eşzamanlı soru, 100 bin belge, yaklaşık 2 milyon parça. Bunlar ölçüm değil, boyutlandırma başlangıcıdır.
- **Token tasarrufu bir tasarım kısıtıdır:** Kurum içinde token, GPU süresi demektir (Bölüm 12).
- Değerlendiren kişi OpenAI uyumlu bir adres ve kendi anahtarını girer. Anahtarı olmayan sistemi deneyemez; bu bilinçli bir tercih.
- Denemelerde yalnızca yapay ya da herkese açık belge kullanılır; belge parçaları ve kötü okunan sayfa görüntüleri dil modeline gider.
- Proje boyunca Wiro harcaması en fazla 10 dolar. Sınıra yaklaşınca durulup sorulur.
- Python (FastAPI) ve sade bir React arayüzü.
- Geliştirme makinesi 16 GB bellekli Apple M4. Docker henüz kurulu değil.

## 3. Değerlendirilen yaklaşımlar

| Yaklaşım | Artısı | Eksisi | Sonuç |
|---|---|---|---|
| Yalnızca sabit adımlı RAG | Hızlı, ucuz, denetlenebilir | Karşılaştırma ve çok adımlı soruda zayıf | Tek başına yetersiz |
| Yalnızca ajan tabanlı RAG | Karmaşık soruda güçlü | Basit soruda gereksiz süre ve maliyet | Tek başına pahalı |
| **Ortak çekirdek üzerinde iki mod** | Soruya göre doğru maliyet, iki yöntem ölçülebilir | İki akışın bakımı | **Seçildi** |
| Belgeyi parçalamadan modele vermek | En basit akış, kısa belgede hiçbir yeri kaçırmaz | Her soruda bütün belgenin token'ı yeniden ödenir | Yalnızca ölçüm tabanı |
| Hazır ürün (Open WebUI) | Sohbet, belge ve kullanıcı yönetimi hazır | Hücre bazında doğrulama ve sunucu kapsam denetimi, ürünün cevap akışını değiştirmeyi gerektirir | Kurulmadı, referans alındı (Bölüm 7) |
| GraphRAG ve ontoloji | Belgeler arası ilişkide güçlü | Kurulum maliyeti birkaç belge için fazla | Hedef mimaride |
| Tamamen yerel masaüstü ajan | Yerel dosyaya doğrudan erişim | Belgeler dağılır, yetki ve denetim merkezden çıkar | Elendi |
| Hibrit: masaüstü ajan, sunucuda denetim | Yerel dosyayla iş yapabilir, dosya yerelde kalabilir | Risk alanı kullanıcının bilgisayarına genişler, yerel adımların kaydı istemciye bağlıdır, kurulum ve destek maliyeti yüksek | Hedef mimaride ikinci istemci |

Dayanaklar:

- [Ferrazzi ve ark.](https://arxiv.org/html/2601.07711v1): ajan yöntemi iki veri setinde 2,7 ve 3,9 kat girdi token'ı, yaklaşık 1,5 kat süre harcamış; hiçbir yöntem her durumda üstün değil.
- [Microsoft AgenticRAG](https://arxiv.org/html/2605.05538): basit soruyu klasik RAG'e, karmaşığı ajana yönlendirmiş. Zayıf kaldığı yer, çok sayıda belgeden geniş kanıt toplamak. Bu yüzden karşılaştırmada kapsamı modele bırakmıyor, sunucuda denetliyoruz (Bölüm 8).

## 4. Kullanıcının göreceği

```
┌─ Menü ──────────┬─ Sohbet ─────────────────────────────┬─ Kaynak ────────┐
│ [+ Yeni sohbet] │ 📎 Sozlesme_A.pdf ✓  Sozlesme_B.pdf ✓│ Sozlesme_A.pdf  │
│                 │                                      │ sayfa 4         │
│ Sohbetler       │ Teslim şartları nerede ayrışıyor?    │ sohbetten       │
│  · Sözleşmeler  │ ▸ 5 adım · 14 sn                     │ ┌─────────────┐ │
│  · İzin soruları│                                      │ │ sayfa       │ │
│                 │ Teslim süresi ve ceza farklı. [1][2] │ │ görüntüsü   │ │
│ Belgelerim      │ ┌────────┬───────────┬─────────────┐ │ │ ▓▓ vurgu ▓▓ │ │
│ Ortak Belgeler  │ │        │ A         │ B           │ │ │             │ │
│                 │ │ Süre   │ 30 gün [1]│ 45 gün [2]  │ │ └─────────────┘ │
│                 │ │ Ceza   │ %0,5   [3]│ Belgede yok │ │                 │
│                 │ └────────┴───────────┴─────────────┘ │                 │
│                 │ [ Sorunuz…                         ] │                 │
│ Ayşe · Çıkış    │ [+] (○ Derin araştırma) (● Ajan modu)│                 │
└─────────────────┴──────────────────────────────────────┴─────────────────┘
```

### İki bağımsız anahtar

**Derin araştırma nerede aranacağını, ajan modu nasıl aranacağını** belirler. İkisi de varsayılan kapalıdır ve alt seçenekleri yoktur.

| Derin araştırma | Ajan modu | Davranış |
|---|---|---|
| Kapalı | Kapalı | Sohbete eklenen belgelerde hızlı cevap |
| Kapalı | Açık | Sohbetteki belgeleri karşılaştırma, çok adımlı soru |
| Açık | Kapalı | Sohbet, Belgelerim ve Ortak Belgeler'de hızlı arama |
| Açık | Açık | Bütün belgelerde çok adımlı araştırma ve karşılaştırma |

Soru kutusunun altında tek satır, o an ne olacağını hep yazar: "Sohbetteki 2 belgede aranır, hızlı cevap" ya da "Tüm belgelerinde ve ortak belgelerde aranır, adım adım". Böylece iki anahtarın etkisi sormadan önce görülür.

### Sohbet deneyimi

Alışılmış sohbet arayüzü düzeni korunur; kullanıcı yeni bir şey öğrenmek zorunda kalmaz. Yukarıdaki çizim bölümlerin yerini gösterir, son görünüm [arayüz taslağındadır](arayuz-taslagi.html).

| Davranış | Neden | Referans |
|---|---|---|
| Soru sağda balonda, cevap solda tam genişlikte | Kim yazdı hemen belli olur, tabloya yer kalır | [Cloudscape](https://cloudscape.design/patterns/genai/generative-AI-chat/) |
| Soru kutusunda `#` yazınca belge seçilir | Tek bir ortak belge için bütün arşivi aramak gerekmez, token harcanmaz | Open WebUI |
| Belge işlenirken gönderilen soru sıraya girer, belge hazır olunca kendiliğinden sorulur | Kullanıcı bekleyip geri dönmek zorunda kalmaz | Open WebUI |
| Gönder düğmesi çalışırken Durdur olur, `Esc` de durdurur | Uzun ajan koşusu her an kesilebilir | Yaygın standart |
| Cevap gelmeden durdurulan soru, düzeltilmek üzere kutuya döner | Yanlış yazılan soru yeniden yazılmaz | OpenCode |
| Yukarı kaydırınca ekran yeni adımlarla aşağı çekilmez, "Son mesaja git" düğmesi çıkar | Okurken yer kaybolmaz | OpenCode, Cloudscape |
| Cevabın altında Kopyala, Yeniden dene, Yararlı, Yararlı değil | Geri bildirim ileride ölçüm verisi olur | Cloudscape |
| `Ctrl/Cmd+K` ile sohbet ve belge arama, boş kutuda yukarı ok ile son soruyu düzenleme | Sık kullananlar için hız | Open WebUI |
| Sürükle bırak ile belge ekleme, sistem ayarına uyan koyu tema | Beklenen temel davranış | Yaygın standart |

**Bilinçli olarak yok:** Otomatik sohbet başlığı, etiket ve takip sorusu üretimi. Open WebUI bunları [ayrı model çağrılarıyla](https://docs.openwebui.com/faq) yapıyor. Bizde sohbetin adı ilk sorudan alınır. Model seçme menüsü de yok; modelleri kurum ayarlar.

### Belgeler

- Sohbete eklenen belge kişiseldir ve **Belgelerim**'de de görünür. Başka kullanıcı göremez.
- **Ortak Belgeler** tek listedir. Herkes ekler ve okur; yalnızca ekleyen kişi kaldırabilir. Her satırda ekleyenin adı ve tarih yazar.
- Kişisel belge, onay penceresiyle ortak listeye taşınabilir.
- Belge işlenirken durumu görünür. İşlenemeyen belge nedenini söyler.

### Cevaplar

- Karşılaştırma sonucu kısa bir özet ve başlık × belge tablosudur. **Biçim sabit şemadır, başlıkları model soruya göre seçer.** Tabloyu arayüz çizer; karşılaştırma olmayan sorular düz cevap alır.
- Cevap harf harf akmaz. Önce adımlar, sonra **doğrulanmış** cevap görünür; doğrulanmamış cümle ekrana hiç düşmez.
- **Çelişen belgeler:** Her kanıt modele belge adı, kaynağı, ekleyeni, eklenme tarihi ve sayfasıyla verilir. İki belge farklı şey söylüyorsa cevap ikisini de belge adıyla gösterir; sistem geçerli sürümü kendisi seçmez, çünkü eklenme tarihi yürürlük tarihi değildir. Bu davranış modele bırakıldığı için test setinde ayrıca ölçülür.
- Her kaynak nereden geldiğini söyler: sohbet, belgelerim ya da ortak belge. Tıklanınca sayfa görüntüsü açılır, ilgili bölüm vurgulanır.
- Bilgi yoksa net biçimde "Bu bilgi belgelerinde yok" denir. Altında, cevap olmadığı belirtilerek en yakın 2-3 bölüm gösterilir. Genel bilgiyle cevap verilmez.
- Cevap, sorunun dilinde verilir. Arayüz Türkçedir.

### Öneriler

Sistem anahtarları kendisi açmaz, yalnızca önerir:

- Sorgu hazırlama adımı (Bölüm 7) soruyu karşılaştırma ya da çok adımlı diye işaretlerse, sohbet başına bir kez: "Karşılaştırma için ajan modunu deneyebilirsin".
- Standart mod cevap bulamazsa: "Ajan modunda dene".
- Sohbette belge yoksa ya da cevap bulunamadıysa: "Derin araştırma ile ara".

## 5. Mimari

![Uygulamanın yapısı: tarayıcı, sohbet servisi, iş sırası, soru ve belge işleyici, modeller](mimari.svg)

RAG'in belge yolu, soru yolu ve ajan süreci ayrı şemalarla [RAG tasarımında](2026-12-22-rag-tasarimi.md) anlatılır.

| Servis | Görevi | Neden ayrı |
|---|---|---|
| `web` | Arayüzü sunar, istekleri `api`'ye iletir | Dışarı açık tek kapı |
| `api` | Oturum, yetki, soruyu sıraya yazma, adımları canlı iletme | Ağır iş yapmaz, sohbet hep hızlı açılır |
| `runner` | Soruları cevaplar: arama, standart mod, ajan modu, doğrulama | Ajan yükü sohbeti etkilemez, ayrı çoğaltılır. Model yüklemez |
| `worker` | Belge işleme, OCR, parçalama | Ağır ve riskli iş web sürecinden uzak |
| `embed`, `rerank` | Arama ve sıralama modelleri (Text Embeddings Inference) | Model bir kez yüklenir, ayrı ölçeklenir |
| `postgres` | Belge, vektör, kelime araması, yetki, iş kuyruğu, denetim kaydı | Kapalı ağda kurulacak ve güvenliği sağlanacak tek veri servisi |
| `llm-gateway` | Dil modeli isteklerini iletir, API anahtarını ekler | İnternete istek atabilen tek arka uç servisi |

**Ağ:** `api`, `runner`, `worker`, `postgres`, `embed` ve `rerank` yalnızca dışarı çıkışı olmayan iç ağdadır. API anahtarları yalnızca `llm-gateway`'dedir. Varsayılan ayarda yalnızca `/v1/chat/completions` yolunu geçirir. Kuruma geçişte bu servisin hedef adresi değişir. Arama, sıralama ve OCR modellerini ilk kurulumda bir kez çalışıp kapanan ayrı bir kurulum adımı indirir; servisler bu dosyalarla çevrimdışı açılır.

**Öncelik:** `llm-gateway` üç iş türüne ayrı eşzamanlılık payı verir: soru cevaplama, ajan koşusu, belge okutma. Böylece 300 sayfalık bir taramanın okutulması ya da birkaç ajan koşusu, basit soru soranları bekletmez.

**Model bağlantıları:** Dil modeli, yardımcı model, arama modeli ve sıralama modeli birbirinden bağımsız dört bağlantıdır. Her birinin adresi, anahtarı ve model adı ayardır.

| Model | Arayüz | Varsayılan |
|---|---|---|
| Dil modeli | OpenAI `/v1/chat/completions` | Wiro |
| Yardımcı model (isteğe bağlı) | OpenAI `/v1/chat/completions` | Boş; boşken dil modeli kullanılır (Bölüm 7) |
| Arama modeli | OpenAI `/v1/embeddings` | `embed` servisi; TEI bu yolu [doğrudan sunuyor](https://github.com/huggingface/text-embeddings-inference/blob/main/docs/source/en/quick_tour.md) |
| Sıralama modeli | `/v1/rerank` (sorgu, belgeler; sonuçta sıra ve puan) | `rerank` servisi, küçük bir uyarlayıcıyla |

OpenAI API'sinde sıralama ucu yok. Bu yüzden Open WebUI'ın dış sıralama servisi için kullandığı `/v1/rerank` biçimi seçildi; TEI'nin kendi biçimi (`/rerank`) uyarlayıcıyla çevrilir.

**Kurum içi vLLM:** vLLM hem `/v1/embeddings` hem [`/v1/rerank`](https://docs.vllm.ai/en/stable/models/pooling_models/scoring/) yolunu sunuyor ve varsayılan iki modelimizi de destekliyor. Kurumda bu modeller vLLM ile servis ediliyorsa yalnızca adres, anahtar ve model adı değişir, uyarlayıcı gerekmez. Arama modeli `openai` istemcisiyle çağrılır; istemcide sıralama metodu olmadığı için sıralama aynı adrese düz HTTP isteğiyle gider.

- Adres kurum dışındaysa istek yalnızca `llm-gateway` üzerinden geçer ve o yol izin listesine eklenir. Arama modeli dışarıdan bağlanırsa **bütün belge metni** dışarı gider; varsayılanın iç serviste kalmasının nedeni bu.
- Arama modeli değişirse eski vektörler kullanılamaz. Sistem açılışta kayıtlı model adını ve vektör boyutunu ayarla karşılaştırır, uyuşmuyorsa aramayı başlatmaz ve yeniden işleme gerektiğini söyler.
- "Belgede yok" eşiği sıralama modeline özeldir, çünkü puan aralıkları farklıdır. Model değişince eşik yeniden ayarlanır.

**Değiştirilebilir parçalar:** dil modeli, yardımcı model, arama modeli, sıralama modeli, belge ayrıştırma, OCR ve dosya deposu birer küçük arayüzün arkasındadır ve ayarla seçilir.

### Teknoloji seçimleri

| Parça | Seçim | Alternatif ve gerekçe |
|---|---|---|
| Dil modeli | Wiro üzerinde `alibaba/qwen-4-35b-a3b` | Kataloğa göre açık model, görsel okuyor, araç çağırıyor, şemaya uygun JSON üretiyor. |
| Arama modeli | BGE-M3 | [TR-TEB](https://aclanthology.org/2026.lrec-1.862/) arama puanı 59,30; 13 kat büyük Qwen3-Embedding-8B 59,62. |
| Sıralama modeli | `bge-reranker-v2-m3` | Türkçe için bağımsız ölçüm bulunamadı; katkısı kendi testimizde ölçüldü ([TESTING.md](../../TESTING.md)). |
| Belge işleme | Docling | Sayfa ve konum bilgisi veriyor, indirilmiş modellerle çevrimdışı çalışıyor. |
| OCR | RapidOCR | Tesseract ile aynı belgelerde ölçüldü (sonuç [TESTING.md](../../TESTING.md) içinde); ayarla değiştirilebilir. [OCRTurk](https://arxiv.org/html/2602.03693v1) testinin en güçlüsü PaddleOCR-VL, GPU'da ölçülmüş; değerlendirenin GPU'su olacağını varsaymadığımız için hedef mimaride aday. |
| Vektör deposu | pgvector | Qdrant daha hızlı büyür ama ikinci bir veri servisi ve ikinci bir yetki noktası demek. |
| İş kuyruğu | Postgres tablosu (`FOR UPDATE SKIP LOCKED`) | Redis eklenmez. |
| Ajan döngüsü | Kendi kodumuz, `openai` istemcisiyle | LangGraph gibi bir çatı MVP'de gerekmiyor; sınırlar ve kayıt tam kontrolümüzde. |

## 6. Belge işleme

1. **Kabul:** Dosya türü içeriğinden doğrulanır. Sınırlar: 50 MB, 300 sayfa, resimde 40 megapiksel. Aynı kullanıcı aynı dosyayı yeniden yüklerse yeniden işlenmez.
2. **Kuyruk:** `api` işi yazar ve hemen döner. `worker` sıradan alır.
3. **İzole işleme:** Belgeler `worker`'ın içindeki ayrı bir alt süreçte, süre ve bellek sınırıyla işlenir. Modeli yeniden yüklemek 5-10 saniye sürdüğü için alt süreç belgeler arasında açık kalır, 20 belgede bir yenilenir; sızan bellek onunla gider.
4. **Metin çıkarımı, sayfa bazında:**
   - Kullanılabilir metin katmanı varsa o kullanılır.
   - Yoksa OCR yapılır.
   - OCR güveni düşükse sayfa görüntüsü **otomatik olarak** görsel dil modeline okutulur. Bu sayfalar arayüzde "modelle okundu" diye işaretlenir, çünkü görsel model de uydurabilir; kullanıcı sayfa görüntüsünden kontrol eder.
   - Görsel model cevap vermezse OCR metni kullanılır ve sayfa "düşük okuma kalitesi" diye işaretlenir.
   - Otomatik okutma ayarla kapatılabilir. MVP'de görüntü dış API'ya gider; kurumda aynı ayar kurum içi modeli kullanır.
5. **Parçalama:** Başlık yapısına göre; metin en fazla 300, tablo en fazla 450 token, örtüşme yok. Büyük tablo satır gruplarına ayrılır ve başlık satırı her parçada tekrarlanır. Gerekçeler [RAG tasarımında](2026-12-22-rag-tasarimi.md).
6. **Kayıt:** Parça metni, sayfa, konum, başlık yolu, dil, vektör ve kullanılan model sürümü. Sayfa görüntüleri kaynak paneli için saklanır.
7. **Durumlar:** `bekliyor → işleniyor → hazır | hata`. Bazı sayfalar okunamadıysa belge "hazır, 2 sayfa okunamadı" olarak görünür.

**Zenginleştirilmiş arama metni:** Dosya adı ve başlık yolu, parçanın vektörüne ve kelime araması alanına eklenir, sıralama modeline de parçayla birlikte verilir. Böylece "Karayel sözleşmesinde teslim" sorusu, içinde "Karayel" geçmeyen teslim maddesini de bulur. Fikir Open WebUI'dan; farkı Bölüm 7'de.

**Ayrıştırma yükü:** Belge işleme sohbeti yavaşlatmaz, çünkü `api`'de değil ayrı `worker` servisinde çalışır. Yük artınca `worker` sayısı artırılır; iş kuyruğu aynı işi iki kez vermez. Ayrıştırma tek bir arayüzün arkasındadır (dosya girer; sayfa, metin, konum ve güven çıkar). MVP'de bu arayüzün tek karşılığı `worker` içindeki Docling'dir.

**İyileştirme alanı, harici ayrıştırma servisi:** Aynı arayüze [docling-serve](https://github.com/docling-project/docling-serve/blob/main/docs/usage.md) bağlanabilir: dosya gönderilir, iş numarası alınır, sonuç sorulur. Kazancı, ayrıştırmanın kendi GPU'su ve kopyalarıyla büyümesi ve başka uygulamalarla paylaşılabilmesi. Bedeli, çok kopyalı kuyruk düzeni için Redis ve bizim belge başına süre ve bellek sınırlarımızın o serviste yeniden kurulması. Geçmeden önce, sayfa bazında OCR güveninin yanıtta geldiği denenmelidir; kötü sayfayı görsel modele okutma kararı buna dayanıyor.

**Türkçe arama ayrıntısı:** Kelime araması iki alanda yapılır: dilin köklerine ayrılmış hâl ve Türkçe karakterleri sadeleştirilmiş hâl (`ş→s`, `ı→i`). Böylece "sözleşmenin" ve "sozlesme" aynı yeri bulur. Büyük/küçük harf çevrimi (`İ/i`, `I/ı`) uygulamada açıkça yapılır.

## 7. Ortak arama çekirdeği

İki mod da aynı fonksiyonları kullanır. Yetki sunucu oturumundan, arama alanı (sohbet ya da bütün belgeler) Derin araştırma anahtarından gelir ve fonksiyonun içinde uygulanır. Model ikisini de değiştiremez.

| Fonksiyon | Yaptığı |
|---|---|
| `list_documents(ad_filtresi?)` | Arama alanındaki belgelerin adı, dili, sayfa sayısı ve kaynağı (sohbet, belgelerim, ortak) |
| `search(sorgular, belge_ids?)` | Anlam ve kelime araması, birleştirme (RRF), yeniden sıralama. Birden çok sorgu alır; belgeler verilirse sonucu sorgu ve belge bazında gruplar |
| `find_text(ifade, belge_id)` | Birebir ifade ya da sayı arama |
| `read_pages(belge_id, ilk, son)` | En fazla 3 sayfa metin |

Değerler: her aramadan 30 aday, birleşimden 12'si yeniden sıralanır, ilk 6'sı komşu parçalarıyla kullanılır (toplam en fazla 3.000 token). Bütün değerler `config/rag.toml` dosyasındadır; gerekçeleri ve değişince ne olduğu [RAG tasarımında](2026-12-22-rag-tasarimi.md). Gruplu aramada her sorgu ve belge için 5 aday sıralanır, ilk 2'si döner. Değerler ayar sorularıyla seçildi.

### Open WebUI'dan alınanlar ve ayrıldığımız yerler

İnceleme v0.14.3 kaynak kodu ve dokümanı üzerinden yapıldı. Kod alınmadı, fikirler referans alındı.

| Konu | Open WebUI | Bizim seçimimiz |
|---|---|---|
| Arama metnini dosya adı ve başlıkla zenginleştirme | Var, kapalı geliyor. Açılınca [her aramada koleksiyonun bütün parçaları çekiliyor](https://docs.openwebui.com/reference/env-configuration#enable_hybrid_search_enriched_texts) | Fikir alındı. Zenginleştirme belge kaydedilirken bir kez yapılır, arama veritabanındaki indeksle çalışır |
| Kelime araması | Uygulama tarafındaki aramada metni boşluklardan bölüyor | Türkçe köke ayırma ve karakter sadeleştirme (Bölüm 6) |
| Kısa belge | 50.000 karaktere kadar [tam metin veriliyor](https://docs.openwebui.com/features/knowledge/document-settings) | Her zaman arama. En fazla 6 parça ve komşuları, toplam 3 bin token kanıt |
| Yeniden sıralama | Her koleksiyon ve sorgu için ayrı çalışıyor | Standart modda adaylar önce birleşir, sıralama bir kez çalışır |
| Sıralama servisi hata verirse | Belgeler sıralanmadan devam ediyor | Aynı davranış; ayrıca eşik kullanılmaz ve durum kaydedilir (Bölüm 13) |
| Ajanın belge araçları | Listeleme, anlamsal arama, birebir arama, dosya okuma | Aynı dört iş; arama alanı ve yetki sunucuda sabit |

### Sorgu hazırlama ve yardımcı model

Takip sorularında aramadan önce tek bir kısa model çağrısı şunları üretir: tek başına anlaşılır soru, en fazla 2 arama sorgusu ve soru türü (tekil, karşılaştırma, özet). Geçmişi olmayan soru doğrudan aranır, türü basit kurallarla anlaşılır: ayar sorularında hazırlamanın katkısı görülmedi, süre ve token harcıyordu. `query_prep` ayarıyla her soruda açılabilir. Arama alanında iki dilde belge varsa sorgulardan biri öteki dilde yazılır.

Bu iş küçük bir modele (ör. 9B) verilebilir. Open WebUI'da karşılığı [sistem modeli](https://docs.openwebui.com/reference/env-configuration) (eski adıyla görev modeli): başlık, etiket, takip sorusu, otomatik tamamlama ve arama sorgusu üretiyor. Bizdeki yerleri:

| İş | Yardımcı model | Gerekçe |
|---|---|---|
| Soruyu tek başına anlaşılır yapmak ve arama sorguları | **Evet** | Kısa girdi, kısa çıktı. Hatası cevaba değil aramaya yansır ve ölçülebilir |
| Sonuç zayıfsa sorguları yeniden yazmak | **Evet** | Aynı iş |
| Ajan modu önerisi | **Evet**, aynı çağrıda | Yanlışsa yalnızca öneri yanlış olur; mod kendiliğinden değişmez |
| Cevap yazma ve ajan döngüsü | Hayır | Kaliteyi belirleyen iş |
| Alıntı destek denetimi | Hayır | Kaçırdığı hata uydurma olarak ekrana düşer. Denetleyen model ayrı ayardır |
| Kötü taramayı okutma | Hayır | Görsel okuyan model gerekir |
| Belge kaydedilirken tür ve yürürlük tarihi çıkarma | Sonraki aday | Çelişen sürümlerde işe yarar; önce doğruluğu ölçülmeli |
| Başlık, etiket, takip sorusu | Yok | Bu işleri hiç yapmıyoruz |

Kurallar:

- **Asıl soru her zaman ayrıca aranır.** Open WebUI dokümanı, sorgu üretimi açıkken aynı sorunun her seferinde farklı kaynak getirebildiğini yazıyor. Kötü yazılmış bir sorgu böylece doğru parçayı aday listesinden düşüremez.
- Sıralama tek başına anlaşılır soruya göre bir kez yapılır.
- Çağrının süresi 8 saniyeyle, girdisi son 3 soru-cevapla sınırlıdır. Hata verirse asıl soruyla devam edilir, kullanıcı beklemez.
- Yanıt, basit JSON modu ve kendi şema denetimimizle okunur; küçük modellerin hepsi katı şema desteklemiyor.

**Ne zaman kazandırır?** Kurumda ayrı servis edilen küçük model, ana modelin sırasını boşaltır. Wiro'da ise tersi geçerli: `qwen/qwen3-5-9b` çalışma süresine göre ücretleniyor, tahmini çağrı başına 0,049 dolar. Aynı iş ana modelde yaklaşık 0,00007 dolar (500 girdi, 100 çıktı token'ı varsayımıyla). Ana model de zaten token başına modelin küçük bir bölümünü çalıştıran bir uzman karışımı (MoE). Bu yüzden varsayılan boş; kazanç, kurumun kendi donanımında ölçülmeden varsayılmaz.

### Standart mod

1. Takip sorusuysa sorgu hazırlama çalışır.
2. `search`, asıl soruyla ve varsa hazırlanan sorgularla çalışır.
3. En iyi sonuç eşik altındaysa sorgular bir kez yeniden yazılır ve yeniden aranır.
4. Hâlâ eşik altındaysa dil modeline cevap yazdırılmadan "belgede yok" dönülür, en yakın bölümler ve öneri eklenir.
5. Dil modeli cevabı şemaya uygun üretir, doğrulama çalışır.

## 8. Ajan modu ve belge karşılaştırma

Model yukarıdaki dört fonksiyonu araç olarak kullanır ve bitince sonucu şemaya uygun teslim eder: düz cevap ya da karşılaştırma tablosu.

**Karşılaştırma akışı** (MVP'de 2-5 belge):

1. **Plan:** Ajan karşılaştırılacak belgeleri belirler (önce sohbettekiler; Derin araştırma açıksa ötekiler de) ve sorudan başlıkları çıkarır (en fazla 8). Örneğin süre, ceza, fesih.
2. **Toplama:** Bütün başlıkları bütün belgelerde tek gruplu `search` çağrısıyla arar; eksik kalanlar için `find_text` ve `read_pages` kullanır.
3. **Teslim:** Başlık × belge tablosu. Her hücre alıntılı bir **değer ve koşul** ya da "belgede yok"tur. Koşul ayrı alandır, çünkü aynı değer aynı şart demek değildir: iki sözleşmede de ödeme 60 gün olabilir, ama biri faturanın kabulünden, öteki fatura tarihinden başlar. Özet, koşulu farklı hücrelere "aynı" diyemez.
4. **Kapsam denetimi (sunucuda):** "Belgede yok" denen her hücre için sunucu o belgede o başlığı kendisi arar (yalnızca bu hücreler, 5 adayla; sıralama modelini yormamak için). Eşiğin üstünde kanıt bulursa ajana geri verir ve tabloyu bir kez düzelttirir. Düzeltilmezse hücre "belirsiz" olur ve bulunan sayfa gösterilir.
5. **Özet:** Tablonun üstünde en fazla üç cümlelik fark özeti. Özet de aynı doğrulamadan geçer.

**Sınırlar (başlangıç):** 8 araç çağrısı, 120 saniye, 60 bin token, kullanıcı başına aynı anda 1 ajan koşusu. Sunucunun kapsam aramaları çağrı sayısına girmez ama süreye girer. Sınır dolunca eldeki doğrulanmış sonuç "eksik kalmış olabilir" etiketiyle döner.

**Nerede çalışır:** Ajan `api`'de değil, ayrı `runner` servisinde çalışır. Süreç ve gerekçe [RAG tasarımı Bölüm 3'te](2026-12-22-rag-tasarimi.md).

**İptal:** Durdur düğmesi koşuyu ve açık model isteğini keser. Sayfa kapanırsa koşu sınırları içinde tamamlanır ve cevap sohbete yazılır.

## 9. Uydurmayı önleme

Dil modeli serbest metin yerine cümle listesi üretir; her cümle kanıt kimliği (parça ya da sayfa) ve birebir alıntı taşır. Karşılaştırma hücreleri de aynı kurala uyar. Sunucu sırayla denetler:

1. Gösterilen kanıt bu istekte gerçekten getirilmiş mi?
2. Alıntı o kanıtta geçiyor mu? (Boşluk, tireleme ve küçük OCR hataları için toleranslı.)
3. Cümledeki sayı ve tarihler alıntıda var mı? (`1.250,50` ile `1,250.50` aynı sayılır.) Yazıyla yazılan sayılar da eşleştirilir (`otuz gün` ile `30 gün`). Hesabı model yapmaz: işlemi ve alıntılı girdileri bildirir, sonucu sunucu hesaplar ve "hesaplandı" diye etiketler.
4. Değer, sorulan şeye mi ait? Sorudaki ad (ürün kodu ya da yan yana iki sözcük) değerin alındığı belgede hiç geçmiyor ama başka bir belgede geçiyorsa cümle elenir ve kullanıcıya nedeni yazılır. Bu kural ölçümde çıkan bir hatadan doğdu: model, muayene tutanağındaki parçaya başka bir sözleşmenin birim fiyatını bağlamıştı.
5. Alıntı cümleyi gerçekten destekliyor mu, cümle soruyla ilgili mi, "belgede yok" iddiası taşıyor mu? Bütün cümleler için tek bir dil modeli çağrısı.

Geçemeyen cümle için bir düzeltme hakkı verilir, yine geçemezse cümle atılır. Hiç cümle kalmazsa sonuç "belgede yok" olur. Cevabın bir kısmı bulunduysa eksik kısım açıkça yazılır.

Bir şeyin belgede olmadığını söyleyen cümle alıntıyla kanıtlanamaz; bu yüzden cevap cümlesi olarak gösterilmez, eksik kısım notunda durur.

5. adım bir modele dayanır ve yanılabilir; üstelik varsayılan ayarda cevabı yazan modelin aynısıdır. Bu yüzden ilk dört adım modelsizdir, denetleyen model ayrı bir ayardır (başka bir model seçilebilir) ve hata oranı TESTING.md'de ayrıca raporlanır.

## 10. Veri modeli

| Tablo | Özet |
|---|---|
| `users` | Yerel hesaplar, parola özeti (Argon2). İki örnek kullanıcı kurulum komutuyla, rastgele parolayla oluşturulur |
| `documents` | Sahip, görünürlük (`kişisel` ya da `ortak`), ad, dil, durum, dosya özeti. Tür, tarih, birim ve gizlilik isteğe bağlı bilgi alanlarıdır; **MVP'de gizlilik etiketi erişimi kısıtlamaz** |
| `pages` | Metin, okuma yöntemi (metin / OCR / görsel model), güven, görüntü yolu |
| `chunks` | Metin, konum, başlık yolu, arama alanları, vektör(1024), model sürümü |
| `ingestion_jobs` | Kuyruk, deneme sayısı, hata |
| `conversations`, `messages` | Sorular, doğrulanmış cevaplar, kaynaklar, yararlı/yararlı değil işareti |
| `conversation_documents` | Hangi belge hangi sohbete eklendi |
| `runs`, `run_steps` | Mod, adımlar, süre, token; arayüzdeki adım listesi buradan gelir |
| `audit_log` | Kim, ne zaman, hangi işlem, hangi belgeler. Uygulama yalnızca ekleyebilir |

`documents`, `pages` ve `chunks` üzerinde satır düzeyi yetki (RLS) açıktır. Okuma kuralı tektir: belge benimse ya da ortaksa. Sohbet ve koşu tablolarında (`conversations`, `messages`, `conversation_documents`, `runs`, `run_steps`) da RLS açıktır, çünkü cevaplar kişisel belgelerden alıntı taşır; bunları yalnızca sahibi okur. Değiştirme ve silme yalnızca sahibindedir. Uygulama tablo sahibi olmayan bir rolle bağlanır ve her işlemde kullanıcı kimliğini oturumdan yazar. `worker` ayrı bir rol kullanır. `runner` işi dar yetkili tek bir fonksiyonla alır, sonra bütün okumaları soruyu soran kullanıcının kimliğiyle yapar. Uygulama kodunda filtre unutulsa bile veritabanı yabancı satırı döndürmez.

Belge silinince dosyası, sayfaları, parçaları ve vektörleri silinir; denetim kaydında yalnızca kimliği kalır. Eski cevaplardaki alıntıları da silinir ve kaynak "belge silindi" olarak görünür. Ortak bir belge kaldırılınca bu kural onu alıntılayan bütün kullanıcıların sohbetlerine uygulanır.

## 11. Güvenlik

| Tehdit | Önlem |
|---|---|
| Zararlı PDF ya da resim | İçerikten tür doğrulama, sınırlar, yetkisiz kullanıcıyla çalışan ve internete çıkamayan `worker`, belgeyi `worker`'dan ayrı bir alt süreçte açma |
| Belgeye ya da dosya adına gizlenmiş talimat | Belge metni ve bilgileri modele "veri" olarak verilir. Araçlar salt okunur; kod çalıştırma, internet ve yazma aracı yok. En kötü durumda ajan kullanıcının zaten görebildiği bir belgeyi okur |
| Ortak listeye yanlış ya da zararlı belge eklenmesi | Kaynakta "ortak belge, ekleyen: …" yazar, ekleme ve kaldırma denetim kaydına girer. **Kalan risk:** içeriği yanlış bir belge doğru kaynakla alıntılanabilir; onay akışı hedef mimaride |
| Cevap üzerinden veri sızdırma | Arayüz dış görsel ve bağlantı yüklemez, içerik güvenlik politikası yalnızca kendi sunucusuna izin verir |
| Başkasının belgesine erişim | Veritabanında RLS, iki mod için ortak yetkili fonksiyonlar, ayrı test |
| Sayfa görüntüsüne doğrudan adresle erişim | RLS diskteki dosyayı korumaz. Dosyalar `web` üzerinden açık sunulmaz; `api` önce belge satırını kullanıcının yetkisiyle okur, sonra dosyayı verir |
| Oturum çalma | HttpOnly ve SameSite çerez, giriş denemesi sınırı |
| Anahtar sızması | API anahtarı yalnızca `llm-gateway`'de; depoya girmez, örnek ayar dosyası verilir |
| Kaynak tüketme | Dosya, süre, token ve eşzamanlılık sınırları |

**Sandbox:** Model kod çalıştırmadığı için kod sandbox'ı gerekmiyor. İzolasyonu belge işleyen kısma uyguluyoruz.

## 12. Performans, bellek ve maliyet

- **Bellek kuralları:** `api` ve `runner` model yüklemez. Tek ortak eşzamansız HTTP istemcisi kullanılır ve kapanışta kapatılır. Ajan durumu koşu ömrüyle sınırlıdır; geçmiş veritabanındadır. Uzun süren hiçbir çağrı olay döngüsünü bloklamaz. Bu kurallar Open WebUI'da bildirilen sorunlardan çıktı ([#23540](https://github.com/open-webui/open-webui/issues/23540), [#19900](https://github.com/open-webui/open-webui/issues/19900)).
- **Arama:** MVP veri boyutunda yetki filtresiyle birlikte tam tarama kullanılır; isabet kaybı yoktur. Yeterli hızda kaldığı yük testinde ölçülür. Yaklaşık indeks (HNSW), ölçüm gerektirdiğinde eklenir. O geçişte dikkat: pgvector filtreyi [indeks taramasından sonra uygular](https://github.com/pgvector/pgvector#filtering), yani yetki filtresi sonuçları eksiltebilir. Yinelemeli tarama ya da bölümleme gerekir ve isabet, tam taramayla karşılaştırılarak ölçülür. Ham vektör boyutu parça başına yaklaşık 4 KB, 2 milyon parçada yaklaşık 8 GB'tır.
- **Süre:** Standart modda 2 model çağrısı vardır (cevap ve denetim). Takip sorusunda, zayıf sonuçta ve düzeltme gerektiğinde çağrı eklenir. Ölçülen süreler [TESTING.md](../../TESTING.md) içinde.
- **Token tasarrufu kuralları:**
  - Belge hiçbir modda baştan sona modele verilmez; standart modda en fazla 6 parça ve komşuları, toplam 3.000 token gider.
  - Destek denetimine bütün kanıtlar değil, yalnızca cümleler ve alıntıları gönderilir.
  - Sorgu hazırlama yalnızca geçmişi olan ya da sonucu zayıf sorularda çalışır; ilk soruda katkısı ölçümde görülmedi.
  - Başlık, etiket ve takip sorusu gibi arka plan model çağrıları yoktur.
  - Ajan modu yalnızca kullanıcı açınca çalışır. `#` ile belge seçmek aramayı daraltır.
  - Değişmeyen talimatlar isteğin başında durur; kurum içi model sunucusu bu kısmı önbellekten kullanabilir.
- **Maliyet:** API'da soru başına token; kurum içinde aynı GPU'nun kaç eşzamanlı kullanıcıya yettiği. Her koşunun token ve süresi `runs` tablosuna yazılır, iki mod yan yana raporlanır.

## 13. Hata durumları

| Durum | Davranış |
|---|---|
| Dil modeli cevap vermiyor ya da sınır aşıldı | Kısa beklemeyle 2 deneme, sonra anlaşılır hata. Arama sonuçları yine gösterilir |
| Model şemaya uymayan çıktı verdi | Bir düzeltme denemesi, sonra hata. Doğrulanmamış metin gösterilmez |
| `embed` ya da `rerank` kapalı | `rerank` yoksa sıralamasız devam edilir ve kaydedilir. Eşik puanı da olmadığı için "belgede yok" kararı eşikle verilmez: cevabı dil modeli ve doğrulama belirler, karşılaştırmadaki boş hücreler "belirsiz" yazılır. `embed` yoksa soru reddedilir |
| Yardımcı model cevap vermiyor ya da bozuk çıktı verdi | Yeniden denenmez; asıl soruyla aranır ve kaydedilir |
| `runner` soru sırasında çöktü | 30 saniye haber alınamazsa "yarıda kaldı, yeniden dene" denir. Kendiliğinden tekrarlanmaz, token ikinci kez harcanmaz |
| Belge işlenemedi | 2 deneme, sonra nedeni görünen "hata" durumu |
| Şifreli PDF | Parola istenmez; "şifreli belge desteklenmiyor" denir |

## 14. Test ve kapalı ağ kanıtı

Ayrıntı [TESTING.md](../../TESTING.md) dosyasında. Öne çıkanlar:

- **Soru seti koddan önce** hazırlanır ve ikiye ayrılır: eşikleri ayarlamak için kullanılan sorular ve yalnızca son ölçümde kullanılan sorular.
- Aynı sorular üç yöntemde koşulur: RAG'siz, standart, ajan. Derin araştırma ayrıca ölçülür: ilgisiz belgeler eklenince doğruluk ne kadar düşüyor?
- **Arama, cevaptan ayrı ölçülür.** Her soruda beklenen sayfa bellidir. Yanlış cevapta hatanın yeri kaydedilir: metin çıkarımı, aday arama, sıralama, cevap ya da doğrulama. Böylece neyin düzeltileceği tahminle seçilmez.
- **Tekrar tutarlılığı:** Aynı soru üç kez sorulur, gelen kaynaklar karşılaştırılır.
- **Sorgu hazırlama** kapalı, ana modelle ve 9B modelle ölçülür (9B küçük bir örneklemle, çünkü Wiro'da pahalı).
- Belge seti olabildiğince çeşitlidir: sözleşme, teknik şartname, İK politikası, İngilizce ürün belgesi, finans tablosu, taranmış tutanak, telefonla çekilmiş sayfa, uzun rapor.
- Karşılaştırma için ek ölçüt: doğru doldurulan hücre oranı ve yanlış "belgede yok" oranı.
- Birim testleri: Türkçe metin işleme, sayı karşılaştırma, alıntı denetimi, yetki, sınırlar. Dil modeli bu testlerde sahtesiyle değiştirilir.
- **Kapalı ağ testi:** `llm-gateway` iç ağdaki sahte bir dil modeline yönlendirilir. Bütün servisler dışarı çıkışı olmayan ağda başlatılır, belge yüklenir, soru sorulur ve dışarı bağlantı denemesinin başarısız olduğu gösterilir. **Kanıtladığı:** dil modeli dışında hiçbir parça internete ihtiyaç duymuyor. **Kanıtlamadığı:** internetsiz ortamda cevap kalitesi; o, kurumun kendi modeline bağlıdır. İlk kurulumda imaj ve modellerin indirilmesi gerekir.
- **Yük testi:** 50 eşzamanlı istek (sahte dil modeliyle), ardından belleğin başlangıç seviyesine dönmesi.

## 15. Hedef mimari (belgelenir, kurulmaz)

| Konu | MVP | Büyük kurum |
|---|---|---|
| Dil modeli | OpenAI uyumlu API (Wiro) | Kurum içi GPU'da vLLM, birden çok kopya; arama ve sıralama modelleri de vLLM'de olabilir |
| Yardımcı model | Boş, işi dil modeli yapar | Ayrı servis edilen küçük model (ör. 9B), kendi sırasıyla |
| Belge ayrıştırma | `worker` içinde Docling, sayısı artırılabilir | docling-serve, kendi GPU'su ve kopyalarıyla |
| Çalıştırma | Docker Compose | Kubernetes, kapalı imaj deposu, imzalı imajlar |
| İstemci | Web | Ajanın bilgisayarda iş yapması gerekirse aynı API'ya bağlanan masaüstü uygulaması; yerel araçlar sandbox içinde |
| Kimlik | Yerel hesap | Active Directory / OIDC, grup bazlı yetki |
| Yetki | Kişisel ve ortak | Birim, grup ve gizlilik seviyesi |
| Ortak belgeler | Tek liste, herkes ekler | Birim koleksiyonları, ekleme onayı |
| Dosya deposu | Disk | S3 uyumlu depo (ör. MinIO), diskte şifreleme |
| Arama | Tam tarama; kelime nadirliği sorgu anında hesaplanır | HNSW, bölümleme, BM25 indeksi (pg_textsearch); gerekirse Qdrant |
| RAG ayarları | `config/rag.toml` dosyası | Yönetici rolüyle açılan ayar ekranı |
| OCR | CPU'da çalışan motor | GPU'da PaddleOCR-VL |
| Mod seçimi | Kullanıcı, sistem önerir | Yardımcı modelin soru türüne göre otomatik yönlendirme; önce öneri kayıtlarıyla doğruluğu ölçülür |
| Belge ilişkileri | Tür, tarih, birim, gizlilik alanları | Küçük bir ontoloji ve GraphRAG; ajana yeni bir araç olarak eklenir |
| Veritabanı sürekliliği | Tek Postgres, tek hata noktası | Yedek kopya, düzenli yedek ve geri dönüş denemesi |
| Arama modelini değiştirme | Parçada model sürümü yazılı | Yeni vektörler ayrı alanda arka planda üretilir, ölçülür, sonra geçilir |
| Kapalı ağa kurulum | İlk kurulumda internetten indirme | İmaj ve modelleri özetleriyle (checksum) taşıyan çevrimdışı paket |
| İzleme | Koşu ve denetim tabloları | Prometheus, Grafana, kurum log sistemi |

**Derin öğrenme:** OCR, arama, sıralama ve dil modelinin hepsinde hazır modeller olarak kullanılıyor. MVP'de model eğitilmez; veri biriktikçe ilk aday sıralama modelinin kurum belgeleriyle ince ayarıdır.

## 16. Uygulama sırası

Bu doküman ve arayüz taslağı onaylandıktan sonra uygulama kesintisiz ilerler. Yalnızca şu durumlarda durup sorulur: harcama 10 dolara yaklaşırsa, bir sonuç bu dokümandaki bir kararı değiştirecekse ya da dışarıya bir şey gönderilecekse (ör. GitHub).

Öncelik RAG'in doğru çalışmasıdır. Bu yüzden arayüz, iki mod komut satırından ölçülüp hedefleri tutturduktan sonra yapılır.

1. **Arayüz taslağı:** Tamamlandı ve onaylandı.
2. **Test belgeleri ve soru seti.**
3. **Ön deneme (atılacak):** Modelde araç çağırma ve şemalı JSON; iki OCR motorunun Türkçe karşılaştırması; servislerin 16 GB makinedeki bellek ve hızı.
4. **İskelet:** Compose, veritabanı, yetki, `llm-gateway`, model bağlantıları.
5. **Belge işleme.**
6. **Arama çekirdeği ve sorgu hazırlama.** Arama hedefi tutmadan cevaba geçilmez.
7. **Standart mod ve doğrulama.**
8. **Ajan modu, karşılaştırma ve Derin araştırma.**
9. **API ve arayüz.**
10. **Güvenlik, kapalı ağ ve yük testi; ayrılmış sorularla son ölçüm.**
11. **README, demo videosu senaryosu, son DEVLOG kaydı.**

Kapsam daraltmak gerekirse sırayla şunlar çıkar: kişisel belgeyi ortağa taşıma, yük testi, öneriler. Test ölçümleri ve istenen dokümanlar çıkmaz.

DEVLOG her adımın sonunda, TESTING yalnızca gerçek koşulardan sonra güncellenir.

## 17. Riskler

| Risk | Karşılığı |
|---|---|
| Sıralama modeli CPU'da yavaş kalır | Ön denemede ölçülür; aday sayısı azaltılır ya da geliştirmede yerel çalıştırılır |
| 16 GB bellek bütün servislere yetmez | Ön denemede ölçülür; modellerin küçültülmüş sürümleri. Gereken bellek README'ye yazılır |
| Derin araştırma açıkken ilgisiz belgeler cevabı karıştırır | Yeniden sıralama, kaynak etiketi ve ayrı ölçüm |
| Seçilen model araç çağırmada kararsız | Aynı arayüzle başka bir açık model denenir |
| Kısa belgede tam metin aramadan belirgin iyi çıkar | Taban ölçümü bunu gösterir. Karar değişmez, ama fark TESTING.md'ye yazılır ve parça sayısı ayarlanır |
| Türkçe OCR düşük kalitede | Görsel modele otomatik okutma ve sayfanın işaretlenmesi |
| Hazırlanan sorgu sorudan sapar ya da her seferinde değişir | Asıl soru hep aranır, tekrar tutarlılığı ölçülür |
| TEI'nin x86 ve ARM imajları ayrı etiketli | Kurulum doğru imajı işlemciye göre seçer; iki etiket de README'de yazar |
| Doğrulama doğru cümleleri de eler | Yanlış reddetme oranı ölçülür, tolerans ayarlanır |

## 18. Uygulayıcıya bırakılanlar

Eşiklerin son değerleri, OCR motoru (ölçüme göre), kütüphane sürümleri, klasör içi modül adları. Arayüzün görünümü onaylanan taslağa uyar.

## 19. Kararlar

### Proje sahibinin kararları

| Konu | Karar |
|---|---|
| Platform | Web. Hibrit masaüstü ajan hedef mimaride |
| Yaklaşım | Standart RAG ve isteğe bağlı ajan modu |
| Ajan modunun önceliği | Belge karşılaştırma |
| Karşılaştırma görünümü | Özet ve tablo |
| Cevap akışı | Önce doğrula, sonra göster |
| Ajan modu | Kullanıcı anahtarı, sistem önerir |
| Arama alanı | Varsayılan sohbetteki belgeler; ayrı "Derin araştırma" anahtarı hepsine genişletir, alt seçeneği yok |
| Kullanıcılar | Giriş var, kişisel belgeler özel |
| Ortak belgeler | Sol menüde tek liste, herkes ekleyebilir |
| Bilgi yoksa | "Belgede yok" ve en yakın bölümler |
| Kötü tarama | Otomatik olarak görsel modele okut |
| Çalıştırma | Yalnızca API anahtarıyla |
| Test belgeleri | Olabildiğince çeşitli tür ve senaryo |
| Çalışma düzeni | Sorular önden, sonra kesintisiz uygulama; arayüzden önce taslak |
| API bütçesi | En fazla 10 dolar |
| Kısa belge | Tam metin verilmez, token tasarrufu öncelikli |
| Çelişen belgeler | Belge bilgileri modele verilir, iki değer de gösterilir |
| Kurum ölçeği | 5.000 kullanıcı varsayımı |
| Model bağlantıları | Dil, arama ve sıralama modelleri API ile değiştirilebilir; kurum içi vLLM ile uyumlu, varsayılan bizim servislerimiz |
| Yardımcı model | Sorgu üretimi gibi işler için ayrı, küçük model bağlanabilir |
| Belge ayrıştırma | Harici servise alınabilir; iyileştirme alanı |
| Öncelik | Arayüzden önce RAG'in doğru çalışması |
| RAG ayarları | Parçalama, örtüşme, hibrit arama gibi değerler koddan bağımsız ayarlanabilir |
| Hazır ürün | Open WebUI kurulmadı; RAG ve deneyim fikirleri referans alındı |

### Tasarımda önerilen, itiraza açık kararlar

- Karşılaştırma hücresinde değer ve koşul ayrı alanlar; hesapları model değil sunucu yapar.
- Karşılaştırmada en fazla 5 belge ve 8 başlık; ajan için 8 araç çağrısı, 120 saniye, 60 bin token.
- Ortak belgeyi yalnızca ekleyen kaldırabilir.
- Belge silinince eski cevaplardaki alıntıları da silinir.
- Dosya sınırı 50 MB ve 300 sayfa.
- Arayüz yalnızca Türkçe.
- Anahtarların açıklaması altlarında ayrı ayrı değil, soru kutusunun altındaki tek satırda.
- Cevaplara yararlı/yararlı değil işareti; otomatik başlık ve takip sorusu üretimi yok.
- Yardımcı model varsayılan olarak boş; cevap ve doğrulamada kullanılmaz. Asıl soru her zaman ayrıca aranır.
- Harici ayrıştırma için MVP'de yalnızca arayüz var, docling-serve bağlantısı yazılmaz.
- İki mod da `api` yerine ayrı `runner` servisinde çalışır; sayfa kapanınca koşu durmaz.
- RAG ayarları MVP'de dosyadan yapılır, ekran yok. Örtüşme 0, yerine komşu parça.
- Postgres tek veri servisi; ajan döngüsü hazır bir çatı yerine kendi kodumuz.
