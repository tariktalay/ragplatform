# DEVLOG: Geliştirme Günlüğü

Bu dosya kronolojik bir günlüktür. Kararlar alındıkları gün, o gün bilinenlerle yazılır; sonradan yanlış çıkanlar silinmez, altına yeni kayıt eklenir.

## 2026-12-22: Problemi anlama ve mimari arayışı

**Harcanan süre:** _(doldurulacak)_
**Araç notu:** Araştırma ve tasarım görüşmesini Claude Code ile yürüttüm. Yön kararları bana ait.

### Problemi nasıl parçaladım

1. **Belgeyi okuyabilmek:** PDF ve resimden metin, tablo ve sayfa bilgisini doğru çıkarmak (Türkçe ve İngilizce).
2. **Doğru yeri bulmak:** Soruyla ilgili parçaları getirmek.
3. **Uydurmamak:** Cevabı kaynağa bağlamak, kaynak yoksa "belgede yok" demek.
4. **Kullanılabilir ve çalıştırılabilir olmak:** Arayüz, kolay kurulum, tekrarlanabilir test.

İlk tespitim, küçük bir belge kümesinde kaliteyi en çok 1. ve 3. maddelerin belirleyeceği oldu.

### Kendi eklediğim varsayım

Case metninde on-premise ya da internete kapalı çalışma şartı yok. Kurumsal ortamlardaki deneyimime dayanarak sistemi buna hazır kurguluyorum. MVP'de dil modeli OpenAI uyumlu bir API'dan gelecek; kurum içinde yalnızca adres, anahtar ve model adı değişmeli.

### Karar 1: Web uygulaması mı, masaüstü ajan mı?

**Karar:** Web. Belgeler, GPU, yetki ve denetim kaydı merkezde kalıyor. Masaüstü ajan belgeleri her bilgisayara dağıtır ve kapalı ağda güncellenmesi zorlaşır.

### Karar 2: Hangi RAG?

| Seçenek | Değerlendirme |
|---|---|
| Sabit adımlı RAG | Hızlı, öngörülebilir, denetimi kolay. Çok adımlı sorularda zayıf. |
| Ajan tabanlı RAG | Model aramayı kendi yönetir. Karmaşık soruda güçlü, daha pahalı ve değişken. |
| GraphRAG ve ontoloji | Belgeler arası ilişkide güçlü. Kurulum maliyeti birkaç belgelik MVP için fazla. |

İlk düşünce sabit adımlı bir hat ve en fazla bir tekrar aramaydı. Bunu yetersiz buldum: karmaşık soruları ve yeni yaklaşımı göstermiyordu. **Yön değişikliği:** aynı arama çekirdeğini kullanan iki mod olacak, standart mod ve isteğe bağlı açılan ajan modu. GraphRAG hedef mimaride kalıyor.

Bu kararı etkileyen bulgular:

- [Ferrazzi ve ark. (2026)](https://arxiv.org/html/2601.07711v1): Ajan tabanlı RAG iki veri setinde ortalama 2,7 ve 3,9 kat girdi token'ı ve yaklaşık 1,5 kat süre harcamış. İki yaklaşımdan hiçbiri her durumda üstün çıkmamış.
- [Microsoft AgenticRAG (2026)](https://arxiv.org/html/2605.05538): Zor aramalarda büyük kazanç var. Üretim öncesi denemelerinde basit soruyu klasik RAG'e, karmaşık soruyu ajana yönlendirmişler.

### Karar 3: Open WebUI'dan çıkarılan dersler

Çok kullanıcılı ortamda bellek sorunlarını duyduğum için bildirilen kayıtlara baktım. İncelediğim örnekler ajan döngüsünden değil, uygulamanın etrafındaki parçalardan kaynaklanıyor görünüyor (belirtileri okudum, düzeltme kodlarını incelemedim):

- [#23540](https://github.com/open-webui/open-webui/issues/23540): 50 eşzamanlı istekle yük testinde bellek 1 saatte 14,4 GB'tan 27,5 GB'a çıkmış; HTTP oturumlarının kapanmadığı bildirilmiş.
- [#19900](https://github.com/open-webui/open-webui/issues/19900): Yeniden sıralama servisi beklenirken bütün uygulama donmuş.
- [Ölçekleme dokümanı](https://docs.openwebui.com/getting-started/advanced-topics/scaling): PDF çıkarımı ve yerel arama modeli her süreçte ayrı çalışıyor; ikisini de dış servise taşımayı öneriyorlar.

Bundan çıkan tasarım kuralları: belge işleme ayrı süreçte, modeller web sürecinin dışında, tek ortak HTTP istemcisi, ajan için sert sınırlar.

### Model ve kütüphane araştırması

- **Türkçe arama modeli:** [TR-TEB](https://aclanthology.org/2026.lrec-1.862/) tablosunda BGE-M3 arama puanı 59,30, yaklaşık 13 kat büyük Qwen3-Embedding-8B 59,62. BGE-M3 yerelde çalıştırmak için ilk aday.
- **Türkçe OCR:** [OCRTurk](https://arxiv.org/html/2602.03693v1) testinde PaddleOCR-VL düz metinde Docling'den iyi (hata 0,08 ve 0,13), tabloda neredeyse eşit (0,87 ve 0,86). Test GPU'da yapılmış ve değerlendirenin GPU'su olacağını varsayamam. Bu yüzden MVP'de CPU'da çalışan RapidOCR ve Tesseract'ı karşılaştıracağım; PaddleOCR-VL hedef mimaride aday.

### Karar 4: Ajan modunun önceliği belge karşılaştırma

Çok adımlı sorular da adaydı. Karşılaştırmayı seçtim, çünkü iki mod arasındaki farkı en net gösteren senaryo bu.

- **Kapsamı modele bırakmıyorum:** Microsoft'un sistemi çok sayıda belgeden kanıt toplarken zayıf kalmış. Model bir hücreye "belgede yok" derse sunucu o belgeyi kendisi de arayacak.
- **Cevap harf harf akmayacak:** Önce adımlar, sonra doğrulanmış cevap görünecek. Bedeli, ilk kelimeyi daha geç görmek; karşılığı, doğrulanmamış cümlenin ekrana hiç düşmemesi.
- **İnternete tek çıkış noktası:** Dil modeli istekleri küçük bir ara servisten geçecek. API anahtarı yalnızca orada duracak.

### Karar 5: Kullanıcı deneyimi

Taslaktaki deneyim kararlarını tek tek gözden geçirdim. Taslağa göre değişenler:

- **Arama alanı:** İlk taslakta belgeler listeden işaretleniyordu. Bunun yerine soru varsayılan olarak sohbete eklenen belgelerde aranacak. Ayrı bir "Derin araştırma" anahtarı aramayı bütün belgelerime ve ortak belgelere genişletecek.
- **İki ayrı anahtar:** Derin araştırmayı ajan moduyla birleştirmeyi değerlendirdim, ayrı tuttum. Biri nerede, diğeri nasıl aranacağını belirliyor; ortak belgelere basit bir soru sormak için ajan maliyeti ödenmiyor. Bedeli, dört birleşimi test etmek.
- **Ortak Belgeler:** Open WebUI'daki bilgi alanından esinlendim. Koleksiyonlu yapı yerine tek listeyi seçtim, herkes ekleyebilecek. Yanlış belgenin herkesi etkileme riskine karşı her kaynakta ekleyenin adı görünecek.
- **Kötü taramalar:** Taslakta kapalı olan görsel modele okutmayı otomatik yaptım. Kalite artıyor, karşılığında MVP'de bu sayfaların görüntüsü dış API'ya gidiyor.
- **Yerel model çıktı:** Sistem yalnızca API anahtarıyla çalışacak. Kapalı ağ testini sahte bir dil modeliyle yapacağım; bu, internetsiz cevap kalitesini kanıtlamıyor.

Karşılaştırma tablosunun biçimi sabit bir şema, başlıklarını model seçiyor. Yalnızca prompt ile tablo istemeyi eledim, çünkü o zaman hücreler tek tek doğrulanamıyor.

Ayrıntılar: [tasarım dokümanı](docs/design/2026-12-22-belge-analiz-tasarim.md).

### Karar 6: Karar 1'e geri dönüş, hibrit masaüstü ajan

Karar 1'de masaüstü ajanı, belgeler dağılır ve denetim merkezden çıkar diye elemiştim. Bu gerekçe yalnızca her şeyin bilgisayarda çalıştığı ajan için geçerli. Bu yüzden ara bir seçeneği ayrıca değerlendirdim: ajan ve yerel dosyalar kullanıcının bilgisayarında; dil modeli, yetki, ortak belgeler ve denetim kaydı sunucuda.

| | Web | Hibrit |
|---|---|---|
| Gizli talimatın etkisi | Kullanıcının sistemde görebildiği belgeler | Sandbox yoksa kullanıcının bilgisayarda erişebildiği her şey |
| Denetim kaydı | Bütün adımlar sunucuda | Yerel adımlar istemcinin bildirdiği kadar |
| Belge gizliliği | Dosya sunucuya yüklenir | Dosya yerelde kalabilir, okunan parçalar yine modele gider |
| GPU maliyeti | Aynı | Aynı |
| Kurulum ve destek | Tek sunucu | Her bilgisayara paket, imza, güncelleme |

- Yerel ajan, [onu başlatan kullanıcının yetkilerini devralıyor](https://docs.delinea.com/online-help/privilege-manager/admin/best-practice/ai_agents.htm).
- Comet tarayıcısının ajanı [bir takvim davetiyle yerel dosyaları sızdırmaya açıktı](https://www.theregister.com/2026/03/03/perplexity_comet_browser_hole_cal_invite/) ve ilk düzeltme aşılmış.

**Karar:** Web ile devam. Case yüklenen belgelerle soru-cevap istiyor ve ajan yapısını webde kurmak amacımı karşılıyor.

**Ne zaman yeniden düşünürüm:** Ajanın kullanıcının bilgisayarında iş yapması gerekirse (yerel klasör düzenlemek, Excel doldurmak, sunucuya hiç yüklenmemesi gereken dosyalar). O durumda masaüstü uygulaması aynı API'ya ikinci istemci olarak bağlanır; üstüne yerel dosya araçları ve sandbox eklenir.

### Mimariyi zor sorularla sınama

Koda geçmeden önce mimariyi tek şemada çıkardım (şema sonradan sadeleşti: [son hâli](docs/design/mimari.svg)) ve tercihlere "bu nerede kırılır?" diye baktım. Kâğıt üzerinde düzeltmesi ucuz olan şu boşluklar çıktı:

| Soru | Bulunan boşluk | Değişiklik |
|---|---|---|
| Başkasının sohbetini kim okuyabilir? | Satır düzeyi yetki yalnızca belge tablolarındaydı; sohbetler de belgeden alıntı taşıyor | Sohbet ve koşu tabloları da kapsama alındı |
| Sayfa görüntüsünün adresini bilen açabilir mi? | Veritabanı yetkisi diskteki dosyayı korumuyor | Dosyayı yalnızca `api`, yetki denetiminden sonra veriyor |
| Sıralama servisi düşerse ne olur? | "Belgede yok" eşiği onun puanına dayanıyordu | O durumda eşik kullanılmıyor, boş hücre "belirsiz" oluyor |
| İki belgede de 60 gün yazıyorsa şartlar aynı mı? | Arayüz taslağımdaki örnek "aynı" diyordu, oysa sürelerin başlangıcı farklıydı | Hücrede değer ve koşul ayrı alan |
| Hesabı kim yapıyor? | Girdiler doğrulanıyordu, sonucu model hesaplıyordu | Hesabı sunucu yapıyor |
| Biri 300 sayfalık tarama yüklerse öbürleri bekler mi? | Bütün model istekleri aynı sıradaydı | Soru, ajan ve belge okutma için ayrı pay |

Dördüncü boşluk tasarım metninden değil, arayüz taslağına konan gerçekçi örnekten ortaya çıktı.

### Karar 7: Hazır ürün kurmak yerine kendi sistemimi yazmak

10 bin kişilik bir Open WebUI uygulaması sunuyorum. Bu yüzden ilk sorulacak soru belli: neden onu kurmadım? Case'in asıl istediği, cevabın belgeye dayandığını gösterebilmek. Bunu her tablo hücresinde denetlemek, ürünün cevap akışını değiştirmeyi gerektiriyor. Kendi akışımı yazdım, ama tekerleği yeniden icat etmemek için RAG kısmını kaynak kodundan (v0.14.3) ve dokümanından inceledim.

**Aldıklarım:**

- **Arama metnine dosya adı ve başlık eklemek.** "Karayel sözleşmesinde teslim" sorusu, içinde "Karayel" geçmeyen maddeyi de bulabilsin diye.
- **Dış sıralama servisi için `/v1/rerank` biçimi.** Arama modelini de OpenAI uyumlu API ile değiştirilebilir yaptım. Sıralama için OpenAI API'sinde bir uç yok, bu yüzden Open WebUI'ın kullandığı biçimi seçtim.

**Bilerek ayrıldıklarım:**

- **Kısa belgeyi tam metin vermek.** Open WebUI 50.000 karaktere kadar belgeyi olduğu gibi modele veriyor. Kaynak bütçesi önemli olduğu için ben her zaman arama yapıyorum: soru başına en fazla 6 parça. Bedeli, kısa belgede bir yeri kaçırma ihtimali. Tam metni ölçüm tabanı yaptım, farkı TESTING.md gösterecek.
- **Zenginleştirmeyi arama anında yapmak.** Dokümana göre bu ayar açılınca her aramada koleksiyonun bütün parçaları çekiliyor. Ben belge kaydedilirken bir kez yapıyorum.
- **Arka planda başlık, etiket ve takip sorusu üretmek.** Bunların her biri ayrı model çağrısı. Sohbetin adını ilk sorudan alıyorum.

**Çelişen belgeler:** Ortak listede aynı yönetmeliğin iki sürümü bulunabilir. Belge adını, tarihini ve ekleyenini içerikle birlikte modele veriyorum; cevap iki değeri de gösteriyor. Bunu kod değil model sağladığı için test setine ayrı soru türü olarak ekledim.

**Ölçek varsayımı:** 5.000 kullanıcı.

### Karar 8: Sohbet arayüzü

İlk taslağım çalışıyordu ama bir belge ekranına benziyordu, sohbete değil. İkinci taslakta alışılmış sohbet düzenine geçtim ve iki uygulamadan işe yarayan davranışları aldım:

| Kaynak | Alınan davranış |
|---|---|
| Open WebUI | `#` ile belge seçme, belge işlenirken soruyu sıraya alma, `Cmd/Ctrl+K` ile arama, yukarı ok ile son soruyu düzenleme |
| OpenCode | Cevap gelmeden durdurulan sorunun kutuya dönmesi, "Son mesaja git" düğmesi |
| [Cloudscape](https://cloudscape.design/patterns/genai/generative-AI-chat/) | Soru ve cevabın ayrı hizalanması, okurken ekranı kaydırmama, cevap altındaki eylemler |

`#` ile belge seçmek yalnızca kolaylık değil: tek bir ortak belgeyi sormak için bütün arşivi aramak gerekmiyor.

**Değişen karar:** Derin araştırma anahtarının altındaki açıklama, soru kutusunun altında tek satıra taşındı. O satır iki anahtarın birlikte ne yapacağını yazıyor: "Sohbetteki 2 belgede aranır, hızlı cevap".

**Taslağı denerken çıkan hatalar:** Son soruyu düzenlemeye başlayınca eski cevap hemen siliniyordu; vazgeçen kullanıcı cevabını kaybederdi. Artık yeni soru gönderilene kadar duruyor.

### Karar 9: Küçük yardımcı model nerede işe yarar?

Open WebUI'da arama sorgusu ve başlık gibi işler ayrı bir modele verilebiliyor (yeni adıyla sistem modeli). Aynı yapıyı 9B gibi küçük bir modelle eklemek istedim ve bizim akışta işleri tek tek değerlendirdim.

- **Verdiğim işler:** Takip sorusunu tek başına anlaşılır yapmak, arama sorgusu üretmek, ajan modu önerisi için soru türünü belirlemek. Üçü tek kısa çağrıda.
- **Vermediğim işler:** Cevap yazma, ajan döngüsü ve alıntı denetimi. Küçük modelin sorgudaki hatası aramada kalır; denetimdeki hatası uydurma olarak ekrana düşer.

**Beklentimin tersine çıkan bulgu:** Küçük model her yerde ucuz değil. Wiro'da 9B çalışma süresine göre ücretleniyor, tahmini çağrı başına 0,049 dolar. Aynı iş ana modelde yaklaşık 0,00007 dolar. Kazanç, küçük modelin kurumda ayrı servis edilip ana modelin sırasını boşaltmasından gelir. Bu yüzden bağlantıyı ekledim ama varsayılanı boş bıraktım.

**Önlem aldığım risk:** Open WebUI dokümanı, sorgu üretimi açıkken aynı sorunun farklı kaynaklar getirebildiğini yazıyor. Bizde asıl soru her zaman ayrıca aranıyor ve tekrar tutarlılığı ölçülüyor.

### Karar 10: Kurum içi servislerle uyum

- **vLLM:** Arama ve sıralama modellerinin kurum içinde vLLM ile servis edildiği durumu temel aldım. Dokümanı kontrol ettim: `/v1/embeddings` ve `/v1/rerank` yollarını sunuyor, seçtiğim iki modeli de destekliyor. Yani geçişte yalnızca ayar değişiyor.
- **Belge ayrıştırma:** Sohbet servisinden zaten ayrıydı. Tek bir arayüzün arkasına aldım, böylece yük artınca docling-serve gibi harici bir servise geçilebilir. MVP'de yazmıyorum: çok kopyalı düzeni Redis istiyor ve henüz darboğaz olduğunu gösteren bir ölçümüm yok.

### Karar 11: Önce RAG, sonra arayüz

Arayüz taslağı yeterli olduğu için sırayı değiştirdim. Arama ve cevap önce komut satırından ölçülecek, arayüz hedefler tuttuktan sonra yazılacak. Her yanlış cevapta hatanın hangi adımda olduğu kaydedilecek, çünkü arama yanlış sayfayı getirdiyse istemi düzeltmek işe yaramaz. Bedeli, çalışan ekranı daha geç görmek.

Adımlar: [uygulama planı](docs/design/2026-12-22-uygulama-plani.md).

### Karar 12: RAG'in alt parçaları

Parça boyu, örtüşme ve hibrit arama gibi değerleri alışkanlıkla değil, yayımlanmış ölçümlere bakarak seçtim. Türkçe için iki çalışma özellikle işe yaradı: [Türkçe parçalama karşılaştırması](https://arxiv.org/html/2608.26192) ve [RAGTurk](https://arxiv.org/html/2602.03652).

| Konu | Önce | Sonra | Neden |
|---|---|---|---|
| Parça boyu | 512 token | Metin 300, tablo 450 | Çalışmalar 150-300 token öneriyor |
| Örtüşme | Karar yoktu | 0, yerine komşu parça | Bir ölçümde örtüşme kazanç vermemiş, RAGTurk komşu parçayı öneriyor |
| "Belgede yok" eşiği | Cevaplı soruların %95'ini geçiren | Hiçbirini elemeyen | RAGTurk'te sert eşik kanıt kaçırtmış |
| Kelime araması | Postgres'in hazır sıralaması | Nadir kelime ağırlığı ekledim | Hazır sıralama "süre" ile "Karayel"i aynı önemde sayıyor |

**Eleyip nedenini yazdığım:** BM25 eklentisi (pg_textsearch). Kelime sayımları kullanıcının göremediği satırları da kapsıyor. Yetki modelimle çeliştiği için nadirliği yalnızca görünen parçalardan kendim hesaplıyorum.

Çalışmaların çoğu başka veriyle yapılmış. Bu yüzden değerleri koda gömmedim: hepsi `config/rag.toml` dosyasında ve kendi soru setimle tek tek denenecek. Ayrıntı: [RAG tasarımı](docs/design/2026-12-22-rag-tasarimi.md).

### Karar 13: Ajan sohbet servisinden ayrıldı

İlk tasarımda ajan döngüsü `api` içindeydi. "Ajan sohbet podunda mı çalışacak?" sorusu bunu yeniden düşündürdü: 90 saniye süren bir iş, `api` yeniden başlayınca ya da sayfa yenilenince kaybolurdu. İki modu da ayrı bir `runner` servisine taşıdım. İş sırası ve adımlar zaten Postgres'te olduğu için yeni bir altyapı gerekmedi.

**Değişen davranış:** Sayfa kapanınca koşu artık durmuyor, sınırları içinde tamamlanıyor. Yalnızca Durdur düğmesi kesiyor. **Bedeli:** bir servis daha ve adımları `api`'ye taşıyan bir bildirim yolu.

### Ortamda karşılaştığım eksikler

- Tesseract kurulu ama Türkçe dil paketi yok.
- Docker kurulu değil.
- Sistem Python'u 3.9.6; proje için `uv` ile güncel sürüm sabitlenecek.

### Açık sorular

- Seçilen dil modeli araç çağırmada nasıl davranıyor? (Yanıtı: Görev 2)

## Uygulama

### Görev 1: Test belgeleri ve soru seti

Koddan önce neyi doğru sayacağımı yazdım. 13 kurgusal belge ve 60 soru var: 40'ı ayar için, 20'si yalnızca son ölçümde kullanılacak.

- **Belgeleri bir betik üretiyor.** Böylece her sayfadaki doğru metin elimde oluyor; OCR hatasını ve beklenen sayfayı elle değil otomatik denetleyebiliyorum.
- **Belgeler zor yanlara göre yazıldı:** Birbirine benzeyen iki sözleşme, aynı yönetmeliğin iki sürümü, ikinci sayfasında başlığı olmayan tablo, eğik tarama, telefon fotoğrafı, ekranda doğru görünen ama metin katmanı bozuk PDF ve içinde beyaz yazıyla gizli talimat bulunan bir not.
- **Test ilk koşuda işe yaradı:** Bir sorunun beklenen sayfasını yanlış yazmıştım (1 yerine 2). Fark edilmeseydi doğru cevabı hata sayacaktım.

Sınır: Soruları da belgeleri de ben yazdım. Gerçek kurum belgeleri daha düzensizdir, bu yüzden sonuçlar üst sınır gibi okunmalı.

### Görev 2: Ön deneme

Asıl koda geçmeden üç riski atılacak küçük betiklerle sınadım. Bu betikler depoda yok, sonuçları burada.

**OCR motoru.** İki motoru aynı taranmış sayfalarda karşılaştırdım:

| | Harf hatası | Doğru sayı | Doğru yüzde | Sayfa süresi (2 çekirdek) |
|---|---|---|---|---|
| RapidOCR (PP-OCRv6) | %0,96 | 214/214 | 42/42 | 10-13 sn |
| Tesseract | %1,54 | 95/214 | 7/42 | 2,4-2,9 sn |

Planım "fark 1 puandan azsa hızlı olanı seç" diyordu ve bu kural Tesseract'ı seçerdi. Ama Tesseract `%60` değerini `660` okuyordu. Harf hatası ortalaması bunu gizliyor, kullanıcı ise yanlış sayıyı doğru sanardı. Kuralımı bozup RapidOCR'ı seçtim. **Ders:** belge sistemlerinde sayı doğruluğunu ayrı ölçmek gerekiyor.

**Arama ve sıralama modeli.** Asıl ağırlıklar CPU'da 20 parçayı 21 saniyede sıraladı ve 4,4 GB bellek istedi. int8 sürümü aynı işi 3,2 saniyede yaptı, puanlar neredeyse aynı kaldı. Bellek yine de 3,1 GB'dı. Nedeni model değil, metni token'a ayıran 9 alt süreçti; 2'ye indirince 1,5 GB'a düştü.

**Dil modeli.** Şemalı cevap 5/5 geçerli, alıntılar 5/5 birebir. Cevabı olmayan soruda model uydurmadı. 10 istek toplam 0,001 dolar tuttu.

### Görev 3-5: İskelet, yetki ve model bağlantıları

- **Yetki veritabanında.** Uygulama kodu bir filtreyi unutsa bile Postgres başkasının satırını döndürmüyor. Testlerin gerçekten koruduğunu görmek için üç kuralı bilerek bozdum; üçünde de doğru test düştü.
- **Dışarı çıkan tek kapı.** İç ağdaki servislerden internete çıkmayı denedim, hiçbiri çıkamadı. API anahtarı yalnızca çıkış servisinde. Harcama sınırı da orada: sınır dolunca istekler durur.
- **Alıntı denetimi.** İlk planım yalnızca sayıları karşılaştırıyordu. Test yazarken "kabul edilir" ile "kabul edilmez" cümlelerinin %90'dan fazla benzediğini gördüm. Olumsuzluk da artık denetleniyor.

### Görev 6: Belge işleme

Docling başlık yolunu ve tabloları büyük ölçüde doğru çıkardı. Gerçek belgelerle deneyince dört sorun gördüm:

1. **Birleşen sütun başlıkları.** Dar sütunlarda iki başlık tek hücre okunuyordu: `2025 gerçekleşen2026 bütçe`. Böyle kalsa model hangi tutarın hangi yıla ait olduğunu bilemezdi. Harflerin PDF'teki konumuna bakıp başlığı sütunlara ayırıyorum.
2. **Sayfa atlayan tablo.** İkinci sayfadaki ilk veri satırı başlık sanılıyordu. Artık önceki sayfanın başlığı sürdürülüyor.
3. **Yanlış kodlanmış metin.** `alanýna taþýnýr` gibi metinler ayırt ediliyor ve sayfa OCR ile okunuyor.
4. **OCR güveni yanıltıcı.** Taramaları kademeli bozup ölçtüm. Bir sayfada OCR'ın güveni 0,995 iken metnin %96'sı eksikti: motor yalnızca okuduğu kısma puan veriyor. Yanına ikinci bir ölçü ekledim: sayfadaki yazı izlerinin ne kadarı okundu? İkisinden biri düşükse sayfa görsel modele gidiyor.

**Plandan sapma:** Her belgeye ayrı süreç açacaktım. Modellerin yüklenmesi 5-10 saniye sürdüğü için süreç belgeler arasında açık kalıyor ve 20 belgede bir yenileniyor. Bir belge süreci çökertirse yalnızca o süreç düşüyor.

**Sonuç:** 13 belge (61 sayfa) 89 saniyede işlendi. Kaynaktaki 662 sayının hiçbiri kaybolmadı.
