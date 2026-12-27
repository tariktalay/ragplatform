# Kararlar ve dayanakları

[DEVLOG](../DEVLOG.md) olayların sırasını anlatıyor. Bu dosya her kararın neye dayandığını tek yerde topluyor. Dayanak üç türlü: ölçüm, okuduğum kaynak ve yargı. Bunları ayırıyorum, çünkü hepsi aynı ağırlıkta değil.

## Ölçerek verdiğim kararlar

| Karar | Denediğim seçenekler | Ölçüm | Sonuç |
|---|---|---|---|
| OCR motoru | RapidOCR, Tesseract | Doğru okunan sayı: **214/214**, 95/214. Harf hata oranı (CER): %0,96, %1,54. Sayfa süresi: 10-13 sn, 2,4-2,9 sn | RapidOCR. Tesseract hızlı ama `%60` değerini `660` okuyor |
| Kötü taramayı bulma | Yalnız OCR güveni, güven + okunan alan | Metnin %96'sı eksik sayfada OCR güveni 0,995 | İki ölçü birlikte |
| Künye (dosya adı ve başlık) | Var, yok | Kanıta giren bölüm: **46/59**, 31/59 | Var. Ölçtüğüm en etkili ayar |
| Yeniden sıralama | Var, yok | İlk sırada doğru parça: **25/32**, 18/32 | Var |
| Sıralama modelinin sürümü | Asıl ağırlıklar, int8 | 20 parça: 21 sn, **3,2 sn**. Bellek: 4,4 GB, 3,1 GB (alt süreçler 9'dan 2'ye inince 1,5 GB) | int8 |
| Sorgu hazırlama | Her soruda, yalnız takip sorusunda | Kanıta giren bölüm: 49/61, 48/61. Bedeli soru başına 2,8 sn | Yalnız takip sorusunda |
| Yardımcı 9B model | Ana model, 9B | Ortanca: **2,8 sn**, 29,3 sn. İsabet farksız | Ana model |
| Denetçinin yapısı | Tek çağrı, iki çağrı | Geçen doğru cümle: 50/64 (%78), **89/96 (%93)**. Kaçan yanlış cümle: 6/44 (%14), 8/66 (%12) | İki çağrı |
| Doğrulama | Yok, var | Doğru cevap: 118, 117. Derin aramada 111, 112. Uydurma: 1, **0**. Sürenin %49'u | Var. Doğruluğu artırmıyor, uydurmayı durduruyor |
| Karşılaştırma sorusu | Standart, ajan | Doğru cevap, üç koşu: 8/12, **12/12**. Derin aramada 4/12, **11/12** | Ajan modu; arayüz bu soruda onu öneriyor |
| Standart modda belge belge arama | Kapalı, açık | Doğru cevap: sohbette 15/24, 21/24; arşivde 8/24, 17/24 (yalnız belge seçimiyle 13/24). Açıkken belgede olmayan başlığı başka bilgiyle dolduruyor | Kapalı; karşılaştırma ajan modunun işi |
| Ajan modunun varsayılan olması | Açık, kapalı | Ortanca: 33,2 sn ve 9.224 token; standart 13,8 sn ve 4.050 token | Kapalı, isteyen açıyor |
| "Belgede yok" eşiği | Standart 0,02, karşılaştırma hücresi 0,1 | Standart: konu dışı sorular 0,007 altında, cevaplı en düşük soru 0,026. Hücre: olmayan başlık 0,06 altında, olan 0,20 üstünde. Sonraki ölçüm bunu bozdu: olmayan bir başlık 0,47, olan bir başlık 0,08 aldı | Eşik ilk ölçümde iki grubun arasındaydı; yanlış tarafta kalan hücre "belirsiz" oluyor |
| Ajanın süre sınırı | 90 sn, 120 sn | 90 sn'de 6 koşunun 2'si kesildi; 120 sn ve ara kayıtla 8 koşunun 8'i tamam | 120 sn |
| Vektör dizini | Tam tarama | Arama süresi: 2.000 parça 0,04 sn, 10.000 parça 0,23 sn, 30.000 parça 0,83 sn | Şimdilik dizin yok |
| Sohbetin kapısı | Yalnız etiket, etiket + boş arama | 62 belge sorusu üçer kez etiketlendi, etiket tek başına da hiç yanılmadı | İkisi birlikte. Ölçüm zorunlu kılmıyor; boş arama şartı ucuz bir emniyet |

## Ölçtüğüm ama ayırt edemediğim ayarlar

Baştan "3 sorudan az fark kazanç sayılmaz" demiştim. Bu satırlarda ölçüm karar vermedi; sade olan ya da baştaki değer kaldı.

| Ayar | Kanıta giren bölüm (59) | Kalan |
|---|---|---|
| Parça boyu 200, 300, 512 | 47, 46, 47 | 300 |
| Örtüşme yok, 1 cümle | 46, 47 | Yok |
| Komşu parça var, yok | 46, 46 | Var |
| Nadir kelime ağırlığı var, yok | 46, 44 | Var |

## Ölçümün desteklemediği iki karar

- **Hibrit arama.** Setimde yalnız kelime araması daha iyi: 50/59, hibrit 46/59. Hibriti yine de tuttum, çünkü soruları belgeleri bilerek yazdım ve kelimeler gerçekte olacağından çok örtüşüyor. Bu bir yargı. Gerçek kullanıcı soruları gelince ilk sınayacağım karar bu.
- **Tam metin yerine RAG.** 42 ayar sorusunda tam metin 40, 40, 40; standart mod 39, 38, 40; ajan 41, 41, 41. 40 sayfalık raporla da tam metin daha hızlı (4,4 ve 19,9 sn) ve daha ucuz. RAG'in gerekçesi bu belgelerde doğruluk, hız ya da ücret değil: hangi belgede olduğunu bilmeden bütün arşiv aranabiliyor ve modele giden kanıtın üst sınırı var (3.000 token). Kaynak göstermeyi gerekçe saymıyorum: tam metinden de alıntı istenip aynı denetimden geçirilebilirdi, denemedim.

## Kaynak okuyarak verdiğim kararlar

Bunları kendim ölçmedim.

| Karar | Seçenekler | Dayanak | Eksik kalan |
|---|---|---|---|
| Embedding modeli BGE-M3 | Qwen3-Embedding-8B | TR-TEB arama puanı 59,30 ve 59,62; öteki yaklaşık 13 kat büyük | Kendi setimde ikinci model denemedim. Sonradan okuduğum ölçüm bu dayanağı zayıflatıyor: aşağıda "Kaynak artarsa" |
| Belge ayrıştırma Docling | Sabit uzunlukta bölme | Türkçe karşılaştırmada tablo sorularında 17 puan fark | Başka ayrıştırıcıyı kendi belgelerimle denemedim |
| Başlangıç parça boyu ve örtüşme | 512 token, örtüşmeli | İki Türkçe çalışma 150-300 token öneriyor | Kendi ölçümüm ayırt edemedi (yukarıda) |
| Kurum içinde vLLM | TEI | Dokümanda `/v1/embeddings` ve `/v1/rerank` var | Gerçek vLLM sunucusunda denenmedi |

## Yargıyla verdiğim kararlar

| Karar | Elenen | Gerekçe | Ne olursa değişir |
|---|---|---|---|
| Web uygulaması | Masaüstü ajan | Belge, yetki ve kayıt merkezde kalıyor | Ajanın bilgisayardaki dosyada iş yapması gerekirse |
| Kendi sistemim | Open WebUI | Her cümle ve hücrede kaynak denetimi, ürünün cevap akışını değiştirmeyi gerektiriyor | Denetim gerekmiyorsa hazır ürün daha ucuz |
| Kendi ajan döngüm | LangGraph gibi bir çatı | Tek ajan, tek döngü; sınırlar ve kayıt bende | Birden çok ajan ya da onay adımı gelirse |
| pgvector | Qdrant | İkinci veri servisi ve ikinci yetki noktası istemedim | Arama süresi hedefi aşarsa |
| Kuyruk Postgres'te | Redis, RabbitMQ | Zaten var; aynı işi iki kez vermiyor | Postgres darboğaz olursa |
| GraphRAG yok | GraphRAG | Birkaç belgelik MVP için kurulum maliyeti fazla | Belgeler arası ilişki soruları artarsa |
| Dil modeli Qwen (Wiro) | Sekiz model beş kısa işle denendi, doğrulukları karşılaştırılmadı | Şemalı cevap ve alıntı denemesi 5/5; ucuz; açık model olduğu için kurumda da çalıştırılabilir | Kurum başka model sunarsa `evaluation.model_check` ve ölçümler yinelenir |
| Cevap harf harf akmıyor | Akan metin | Doğrulanmamış cümle ekrana düşmesin | Bekleme rahatsız ederse, doğrulanan cümleler tek tek gösterilebilir |

## Hangi modelleri karşılaştırdım?

| İş | Kullanılan | Karşılaştırma | Eksik kalan |
|---|---|---|---|
| OCR | RapidOCR | **Ölçüldü:** Tesseract ile, doğru okunan sayı 214 ve 95 (214 üzerinden) | Ekran kartı isteyen modeller denenmedi |
| Sorgu hazırlama | Ana model | **Ölçüldü:** 9B modelle, isabet farksız, 9B on kat yavaş | |
| Sıralama | bge-reranker-v2-m3, int8 | **Yarım:** aynı modelin iki sürümü ölçüldü | Başka sıralama modeli denenmedi |
| Cevap yazma | Qwen 35B | **Yarım:** sekiz model beş kısa işle denendi, [çalışıp çalışmadığı](../TESTING.md#model-değişince-çalışıyor-mu) yazıldı | Hangisi daha doğru, ölçülmedi |
| Denetim | Ana model | **Yarım:** tek ve iki çağrı ölçüldü | Başka model denenmedi. Cevabı yazan ve denetleyen aynı model |
| Arama (embedding) | BGE-M3, int8 | **Ölçülmedi:** yayımlanmış puana bakarak seçildi | Kendi setimde ikinci model denenmedi |

## Kaynak artarsa neyi iyileştiririm?

Ekran kartı, bütçe ya da insan emeği gelirse sıram bu. Kazanç sütunundaki dış kaynaklı sayılar başka verilerle ölçülmüş; bizde aynı kazanç varsayılmaz, ölçülür.

| Sıra | Ne | Neden | Bedeli |
|---|---|---|---|
| 1 | Başkasının yazdığı sorular, gerçek taramalar | Karşılaştırma dışında gereken bölüm zaten 411'de 410 bulunuyor. Bu set daha iyi bir embedding modelini ayırt edemez | İnsan emeği; öteki satırların ön koşulu |
| 2 | Sıralama modelini ekran kartına almak ya da çoğaltmak | 50 kullanıcılı yük denemesinde darboğaz bu servisti | Donanım. Hız kazandırır, doğruluk değil |
| 3 | Daha güçlü cevap modeli | [TREC 2026 katılımcısı RMIT'in denemelerinde](https://arxiv.org/html/2611.16425) en büyük farkı cevabı yazan model yarattı | Soru başına ücret ve süre; üç küme yeniden ölçülür |
| 4 | Daha güçlü embedding modeli, ilk aday Qwen3-Embedding-4B | [Türkçe finans mevzuatında](https://arxiv.org/html/2612.25729v1) 86,9; BGE-M3 81,3, yalnız kelime araması 82,7 | Aşağıda |
| 5 | Ekran kartında çalışan OCR, ör. PaddleOCR-VL | OCRTurk'te düz metinde Docling'den iyi, tabloda neredeyse eşit | Donanım. Kendi ölçümümde OCR'dan kaynaklanan kayıp çıkmadı |

**Embedding modelini değiştirmek bir ayar satırından fazlası:**

- Bütün belgeler baştan işlenir (`python -m app.ingest.reindex --all`). Eski ve yeni vektör birlikte aranamaz, servis bunu açılışta denetler.
- Model tam boyda 2.560 sayılık vektör üretir: parça başına yaklaşık 10 KB, bugün 4 KB. pgvector'ün HNSW dizini `vector` türünde 2.000 boyuta kadar çalışır; 1.024'e kısaltmak ikisini de çözer, ama kısaltmanın Türkçedeki kaybını ölçmedim.
- Sorguya kısa bir yönerge eklemek gerekir; model sayfası yönergesiz %1-5 kayıptan söz ediyor. Bizim istemci bugün soruya ve belgeye aynı işlemi yapıyor, küçük bir kod değişikliği ister.
- Yeniden sıralama aradaki farkı azaltabilir: başka bir çalışmada [sıralama varken](https://arxiv.org/html/2603.23533) aramayı zenginleştirmenin kazancı 5,5 puandan 0,4'e inmiş.
