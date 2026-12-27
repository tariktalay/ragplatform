# DEVLOG: Geliştirme Günlüğü

Bu dosya kronolojik bir günlüktür. Kararlar alındıkları gün, o gün bilinenlerle yazılır; sonradan yanlış çıkanlar silinmez, altına yeni kayıt eklenir.

Her kararın neye dayandığı (ölçüm, kaynak ya da yargı) ayrı bir dosyada tablo hâlinde: [Kararlar ve dayanakları](docs/kararlar.md).

| Soru | Nerede |
|---|---|
| Problemi nasıl parçaladınız? | [Problemi nasıl parçaladım](#problemi-nasıl-parçaladım) |
| Hangi yaklaşımları denediniz, hangisi işe yaramadı? | [Arama deneyleri](#görev-7-arama-kapı-1), [sorgu hazırlama](#görev-8-sorgu-hazırlama), [standart modda karşılaştırma](#standart-modu-karşılaştırmada-düzeltmeyi-denedim) |
| Kritik kararlarda hangi alternatifler vardı? | Karar 1-13 (22 Aralık) ve [kararların dayanağı](docs/kararlar.md) |
| Nerede takıldınız, nasıl çözdünüz? | [Doğru alıntı, yanlış özne](#görev-9-standart-mod-ve-doğrulama-kapı-2), aynı hatanın [dört kez geri gelişi](#görev-14-son-ölçüm) |
| Zamanınızı nasıl harcadınız? | [Zaman dökümü](#zaman-dökümü) |
| Baştan başlasanız neyi farklı yapardınız? | [Son bölüm](#baştan-başlasam-neyi-farklı-yapardım) |

## 2026-12-22: Problemi anlama ve mimari arayışı

**Araç notu:** Araştırma ve tasarım görüşmesini Claude Code ile yürüttüm. Yön kararları bana ait.

### Problemi nasıl parçaladım

1. **Belgeyi okuyabilmek:** PDF ve resimden metin, tablo ve sayfa bilgisini doğru çıkarmak (Türkçe ve İngilizce).
2. **Doğru yeri bulmak:** Soruyla ilgili parçaları getirmek.
3. **Uydurmamak:** Cevabı kaynağa bağlamak, kaynak yoksa "belgede yok" demek.
4. **Kullanılabilir ve çalıştırılabilir olmak:** Arayüz, kolay kurulum, tekrarlanabilir test.

İlk tespitim, küçük bir belge kümesinde kaliteyi en çok 1. ve 3. maddelerin belirleyeceği oldu.

### Kendi eklediğim varsayım

Proje isterlerinde on-premise ya da internete kapalı çalışma şartı yok. Kurumsal ortamlardaki deneyimime dayanarak sistemi buna hazır kurguluyorum. MVP'de dil modeli OpenAI uyumlu bir API'den gelecek; kurum içinde yalnızca adres, anahtar ve model adı değişmeli.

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

Çok kullanıcılı ortamda bellek sorunlarını duyduğum için bildirilen kayıtlara baktım. İncelediğim örnekler ajan döngüsünden değil, uygulamanın etrafındaki parçalardan kaynaklanıyor gibi görünüyor (belirtileri okudum, düzeltme kodlarını incelemedim):

- [#23540](https://github.com/open-webui/open-webui/issues/23540): 50 eşzamanlı istekle yük testinde bellek 1 saatte 14,4 GB'tan 27,5 GB'a çıkmış; HTTP oturumlarının kapanmadığı bildirilmiş.
- [#19900](https://github.com/open-webui/open-webui/issues/19900): Yeniden sıralama (reranking) servisi beklenirken bütün uygulama donmuş.
- [Ölçekleme dokümanı](https://docs.openwebui.com/getting-started/advanced-topics/scaling): PDF'ten metin çıkarma ve yerel embedding modeli her süreçte ayrı çalışıyor; ikisini de dış servise taşımayı öneriyorlar.

Bundan çıkan tasarım kuralları: belge işleme ayrı süreçte, modeller web sürecinin dışında, tek ortak HTTP istemcisi, ajan için sert sınırlar.

### Model ve kütüphane araştırması

- **Türkçe embedding modeli:** [TR-TEB](https://aclanthology.org/2026.lrec-1.862/) tablosunda BGE-M3 arama puanı 59,30, yaklaşık 13 kat büyük Qwen3-Embedding-8B 59,62. BGE-M3 yerelde çalıştırmak için ilk aday.
- **Türkçe OCR:** [OCRTurk](https://arxiv.org/html/2602.03693v1) testinde PaddleOCR-VL düz metinde Docling'den iyi (hata 0,08 ve 0,13), tabloda neredeyse eşit (0,87 ve 0,86). Test GPU'da yapılmış ve kullanıcının GPU'su olacağını varsayamam. Bu yüzden MVP'de CPU'da çalışan RapidOCR ve Tesseract'ı karşılaştıracağım; PaddleOCR-VL hedef mimaride aday.

### Karar 4: Ajan modunun önceliği belge karşılaştırma

Çok adımlı sorular da adaydı. Karşılaştırmayı seçtim, çünkü iki mod arasındaki farkı en net gösteren senaryo bu.

- **Kapsamı modele bırakmıyorum:** Microsoft'un sistemi çok sayıda belgeden kanıt toplarken zayıf kalmış. Model bir hücreye "belgede yok" derse sunucu o belgeyi kendisi de arayacak.
- **Cevap harf harf akmayacak:** Önce adımlar, sonra doğrulanmış cevap görünecek. Bedeli, ilk kelimeyi daha geç görmek; karşılığı, doğrulanmamış cümlenin ekrana hiç düşmemesi.
- **İnternete tek çıkış noktası:** Dil modeli istekleri küçük bir ara servisten geçecek. API anahtarı yalnızca orada duracak.

### Karar 5: Kullanıcı deneyimi

Taslaktaki deneyim kararlarını tek tek gözden geçirdim. Taslağa göre değişenler:

- **Arama alanı:** İlk taslakta belgeler listeden işaretleniyordu. Bunun yerine soru varsayılan olarak sohbete eklenen belgelerde aranacak. Ayrı bir "Derin araştırma" anahtarı aramayı kullanıcının bütün belgelerine ve ortak belgelere genişletecek.
- **İki ayrı anahtar:** Derin araştırmayı ajan moduyla birleştirmeyi değerlendirdim, ayrı tuttum. Biri nerede, diğeri nasıl aranacağını belirliyor; ortak belgelere basit bir soru sormak için ajan maliyeti ödenmiyor. Bedeli, dört birleşimi test etmek.
- **Ortak Belgeler:** Open WebUI'daki bilgi alanından esinlendim. Koleksiyonlu yapı yerine tek listeyi seçtim, herkes ekleyebilecek. Yanlış belgenin herkesi etkileme riskine karşı her kaynakta ekleyenin adı görünecek.
- **Kötü taramalar:** Görsel dil modeline (VLM) okutma taslakta kapalıydı, otomatik yaptım. Kalite artıyor, karşılığında MVP'de bu sayfaların görüntüsü dış API'ye gidiyor.
- **Yerel model kapsamdan çıktı:** Sistem yalnızca API anahtarıyla çalışacak. Kapalı ağ testini sahte bir dil modeliyle yapacağım; bu, internetsiz cevap kalitesini kanıtlamıyor.

Karşılaştırma tablosunun biçimi sabit bir şema, başlıklarını model seçiyor. Yalnızca prompt ile tablo istemeyi eledim, çünkü o zaman hücreler tek tek doğrulanamıyor.

Ayrıntılar: [tasarım dokümanı](docs/design/2026-12-22-belge-analiz-tasarim.md).

### Karar 6: Karar 1'e geri dönüş, hibrit masaüstü ajan

Karar 1'de masaüstü ajanı, belgeler dağılır ve denetim merkezden çıkar diye elemiştim. Bu gerekçe yalnızca her şeyin bilgisayarda çalıştığı ajan için geçerli. Bu yüzden ara bir seçeneği ayrıca değerlendirdim: ajan ve yerel dosyalar kullanıcının bilgisayarında; dil modeli, yetki, ortak belgeler ve denetim kaydı sunucuda.

| | Web | Hibrit |
|---|---|---|
| Gizli talimatın (prompt injection) etkisi | Kullanıcının sistemde görebildiği belgeler | Sandbox yoksa kullanıcının bilgisayarda erişebildiği her şey |
| Denetim kaydı | Bütün adımlar sunucuda | Yerel adımlar istemcinin bildirdiği kadar |
| Belge gizliliği | Dosya sunucuya yüklenir | Dosya yerelde kalabilir, okunan parçalar yine modele gider |
| GPU maliyeti | Aynı | Aynı |
| Kurulum ve destek | Tek sunucu | Her bilgisayara paket, imza, güncelleme |

- Yerel ajan, [onu başlatan kullanıcının yetkilerini devralıyor](https://docs.delinea.com/online-help/privilege-manager/admin/best-practice/ai_agents.htm).
- Comet tarayıcısının ajanı [bir takvim davetiyle yerel dosyaları sızdırmaya açıktı](https://www.theregister.com/2026/03/03/perplexity_comet_browser_hole_cal_invite/) ve ilk düzeltme aşılmış.

**Karar:** Web ile devam. Proje yüklenen belgelerle soru-cevap istiyor ve ajan yapısını webde kurmak amacımı karşılıyor.

**Ne zaman yeniden düşünürüm:** Ajanın kullanıcının bilgisayarında iş yapması gerekirse (yerel klasör düzenlemek, Excel doldurmak, sunucuya hiç yüklenmemesi gereken dosyalar). O durumda masaüstü uygulaması aynı API'ye ikinci istemci olarak bağlanır; üstüne yerel dosya araçları ve sandbox eklenir.

### Mimariyi zor sorularla sınama

Koda geçmeden önce mimariyi tek şemada çıkardım (şema sonradan sadeleşti: [son hâli](docs/design/mimari.svg)) ve tercihlere "bu nerede kırılır?" diye baktım. Kâğıt üzerinde düzeltmesi ucuz olan şu boşluklar çıktı:

| Soru | Bulunan boşluk | Değişiklik |
|---|---|---|
| Başkasının sohbetini kim okuyabilir? | Satır düzeyi yetki yalnızca belge tablolarındaydı; sohbetler de belgeden alıntı taşıyor | Sohbet ve soru çalıştırma (`runs`) tabloları da kapsama alındı |
| Sayfa görüntüsünün adresini bilen açabilir mi? | Veritabanı yetkisi diskteki dosyayı korumuyor | Dosyayı yalnızca `api`, yetki denetiminden sonra veriyor |
| Sıralama servisi düşerse ne olur? | "Belgede yok" eşiği onun puanına dayanıyordu | O durumda eşik kullanılmıyor, boş hücre "belirsiz" oluyor |
| İki belgede de 60 gün yazıyorsa şartlar aynı mı? | Arayüz taslağımdaki örnek "aynı" diyordu, oysa sürelerin başlangıcı farklıydı | Hücrede değer ve koşul ayrı alan |
| Hesabı kim yapıyor? | Girdiler doğrulanıyordu, sonucu model hesaplıyordu | Hesabı sunucu yapıyor |
| Biri 300 sayfalık tarama yüklerse öbürleri bekler mi? | Bütün model istekleri aynı sıradaydı | Soru, ajan ve belge okutma için ayrı pay |

Dördüncü boşluk tasarım metninden değil, arayüz taslağına konan gerçekçi örnekten ortaya çıktı.

### Karar 7: Hazır ürün kurmak yerine kendi sistemimi yazmak

10 bin kişilik bir Open WebUI uygulaması sunuyorum. Bu yüzden ilk sorulacak soru belli: neden onu kurmadım? Projenin asıl istediği, cevabın belgeye dayandığını gösterebilmek. Bunu her tablo hücresinde denetlemek, ürünün cevap akışını değiştirmeyi gerektiriyor. Kendi akışımı yazdım, ama tekerleği yeniden icat etmemek için RAG kısmını kaynak kodundan (v0.14.3) ve dokümanından inceledim.

**Aldıklarım:**

- **Arama metnine dosya adı ve başlık eklemek.** "Karayel sözleşmesinde teslim" sorusu, içinde "Karayel" geçmeyen maddeyi de bulabilsin diye.
- **Dış sıralama servisi için `/v1/rerank` biçimi.** Embedding modelini de OpenAI uyumlu API ile değiştirilebilir yaptım. Sıralama için OpenAI API'sinde bir uç nokta (endpoint) yok, bu yüzden Open WebUI'ın kullandığı biçimi seçtim.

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

**Beklentimin tersine çıkan bulgu:** Küçük model her yerde ucuz değil. Wiro'da 9B çalışma süresine göre ücretlendiriliyor, çağrı başına tahmini 0,049 dolar. Aynı iş ana modelde yaklaşık 0,00007 dolar. Kazanç, küçük modelin kurumda ayrı servis edilip ana modelin sırasını boşaltmasından gelir. Bu yüzden bağlantıyı ekledim ama varsayılanı boş bıraktım.

**Önlem aldığım risk:** Open WebUI dokümanı, sorgu üretimi açıkken aynı sorunun farklı kaynaklar getirebildiğini yazıyor. Bizde asıl soru her zaman ayrıca aranıyor ve tekrar tutarlılığı ölçülüyor.

### Karar 10: Kurum içi servislerle uyum

- **vLLM:** Embedding ve sıralama modellerinin kurum içinde vLLM ile servis edildiği durumu temel aldım. Dokümanı kontrol ettim: `/v1/embeddings` ve `/v1/rerank` yollarını sunuyor, seçtiğim iki modeli de destekliyor. Yani geçişte yalnızca ayar değişiyor. (23 Aralık notu: bunu yazdığımda kod hazırdı, ama ayar servislere ulaşmıyordu; [sonradan düzelttim](#yalnızca-ayar-değişiyor-sözü-embedding-ve-sıralama-modellerinde-tutmuyordu).)
- **Belge ayrıştırma:** Sohbet servisinden zaten ayrıydı. Tek bir arayüzün arkasına aldım, böylece yük artınca docling-serve gibi harici bir servise geçilebilir. MVP'de yazmıyorum: çok kopyalı düzeni Redis istiyor ve henüz darboğaz olduğunu gösteren bir ölçümüm yok.

### Karar 11: Önce RAG, sonra arayüz

Arayüz taslağı yeterli olduğu için sırayı değiştirdim. Arama ve cevap önce komut satırından ölçülecek, arayüz hedefler tuttuktan sonra yazılacak. Her yanlış cevapta hatanın hangi adımda olduğu kaydedilecek, çünkü arama yanlış sayfayı getirdiyse prompt'u düzeltmek işe yaramaz. Bedeli, çalışan ekranı daha geç görmek.

Adımlar: [uygulama planı](docs/design/2026-12-22-uygulama-plani.md).

### Karar 12: RAG'in alt parçaları

Parça boyutu (chunk size), örtüşme ve hibrit arama gibi ayarları alışkanlıkla değil, yayımlanmış ölçümlere bakarak seçtim. Türkçe için iki çalışma özellikle işe yaradı: [Türkçe parçalama karşılaştırması](https://arxiv.org/html/2608.26192) ve [RAGTurk](https://arxiv.org/html/2602.03652).

| Konu | Önce | Sonra | Neden |
|---|---|---|---|
| Parça boyutu | 512 token | Metin 300, tablo 450 | Çalışmalar 150-300 token öneriyor |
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

## 2026-12-22 ve 23: Uygulama

Başlıklardaki saatler, o işin commit saatidir; ne kadar sürdüğünü göstermez.

### Görev 1: Test belgeleri ve soru seti

_22 Aralık, 02.08_

Koddan önce neyi doğru sayacağımı yazdım. 13 kurgusal belge ve 60 soru var: 40'ı ayar için, 20'si yalnızca son ölçümde kullanılacak.

- **Belgeleri bir betik üretiyor.** Böylece her sayfadaki doğru metin elimde oluyor; OCR hatasını ve beklenen sayfayı elle değil otomatik denetleyebiliyorum.
- **Belgeler zor yanlara göre yazıldı:** Birbirine benzeyen iki sözleşme, aynı yönetmeliğin iki sürümü, ikinci sayfasında başlığı olmayan tablo, eğik tarama, telefon fotoğrafı, ekranda doğru görünen ama metin katmanı bozuk PDF ve içinde beyaz yazıyla gizli talimat bulunan bir not.
- **Test ilk koşuda işe yaradı:** Bir sorunun beklenen sayfasını yanlış yazmıştım (1 yerine 2). Fark edilmeseydi doğru cevabı hata sayacaktım.

Sınır: Soruları da belgeleri de ben yazdım. Gerçek kurum belgeleri daha düzensizdir, bu yüzden sonuçlar üst sınır gibi okunmalı.

### Görev 2: Ön deneme

Asıl koda geçmeden üç riski tek kullanımlık küçük betiklerle sınadım. Bu betikler depoda yok, sonuçları burada.

**OCR motoru.** İki motoru aynı taranmış sayfalarda karşılaştırdım:

| | Harf hata oranı (CER) | Doğru sayı | Doğru yüzde | Sayfa süresi (2 çekirdek) |
|---|---|---|---|---|
| RapidOCR (PP-OCRv6) | %0,96 | 214/214 | 42/42 | 10-13 sn |
| Tesseract | %1,54 | 95/214 | 7/42 | 2,4-2,9 sn |

Planım "fark 1 puandan azsa hızlı olanı seç" diyordu ve bu kural Tesseract'ı seçerdi. Ama Tesseract `%60` değerini `660` okuyordu. Ortalama harf hata oranı bunu gizliyor, kullanıcı ise yanlış sayıyı doğru sanardı. Kuralımı bozup RapidOCR'ı seçtim. **Ders:** belge sistemlerinde sayı doğruluğunu ayrı ölçmek gerekiyor.

**Embedding ve sıralama modeli.** Asıl ağırlıklar CPU'da 20 parçayı 21 saniyede sıraladı ve 4,4 GB bellek istedi. int8 sürümü aynı işi 3,2 saniyede yaptı, puanlar neredeyse aynı kaldı. Bellek yine de 3,1 GB'tı. Nedeni model değil, metni token'lara ayıran 9 alt süreçti; 2'ye indirince 1,5 GB'a düştü.

**Dil modeli.** Şemalı cevap 5/5 geçerli, alıntılar 5/5 bire bir. Cevabı olmayan soruda model uydurmadı. 10 istek toplam 0,001 dolar tuttu.

### Görev 3-5: İskelet, yetki ve model bağlantıları

_22 Aralık, 02.30_

- **Yetki veritabanında.** Uygulama kodu bir filtreyi unutsa bile Postgres başkasının satırını döndürmüyor. Testlerin gerçekten koruduğunu görmek için üç kuralı bilerek bozdum; üçünde de doğru test düştü.
- **Dışarı çıkan tek kapı.** İç ağdaki servislerden internete çıkmayı denedim, hiçbiri çıkamadı. API anahtarı yalnızca çıkış servisinde. Harcama sınırı da orada: sınır dolunca istekler durur.
- **Alıntı denetimi.** İlk planım yalnızca sayıları karşılaştırıyordu. Test yazarken "kabul edilir" ile "kabul edilmez" cümlelerinin %90'dan fazla benzediğini gördüm. Olumsuzluk da artık denetleniyor.

### Görev 6: Belge işleme

_22 Aralık, 02.46_

Docling başlık yolunu ve tabloları büyük ölçüde doğru çıkardı. Test belgelerimi işleyince dört sorun gördüm:

1. **Birleşen sütun başlıkları.** Dar sütunlarda iki başlık tek hücre okunuyordu: `2025 gerçekleşen2026 bütçe`. Böyle kalsa model hangi tutarın hangi yıla ait olduğunu bilemezdi. Harflerin PDF'teki konumuna bakıp başlığı sütunlara ayırıyorum.
2. **Sayfa atlayan tablo.** İkinci sayfadaki ilk veri satırı başlık sanılıyordu. Artık önceki sayfanın başlığı sürdürülüyor.
3. **Yanlış kodlanmış metin.** `alanýna taþýnýr` gibi metinler ayırt ediliyor ve sayfa OCR ile okunuyor.
4. **OCR güveni yanıltıcı.** Taramaları kademeli bozup ölçtüm. Bir sayfada OCR'ın güveni 0,995 iken metnin %96'sı eksikti: motor yalnızca okuduğu kısma puan veriyor. Yanına ikinci bir ölçü ekledim: sayfadaki yazı izlerinin ne kadarı okundu? İkisinden biri düşükse sayfa görsel modele gidiyor.

**Plandan sapma:** Her belgeye ayrı süreç açacaktım. Modellerin yüklenmesi 5-10 saniye sürdüğü için süreç belgeler arasında açık kalıyor ve 20 belgede bir yenileniyor. Bir belge süreci çökertirse yalnızca o süreç düşüyor.

**Sonuç:** 13 belge (61 sayfa) 89 saniyede işlendi. Kaynaktaki 662 sayının hiçbiri kaybolmadı.

### Görev 7: Arama (Kapı 1)

_22 Aralık, 11.11 (Görev 7-11 aynı anda commit edildi)_

**Küçük arşiv hiçbir şeyi ayırt etmedi.** 13 belgede beklenen 59 bölümün 59'u adaylara, 57'si kanıta girdi; hangi ayarı değiştirsem sonuç aynıydı. Ayar seçebilmek için arşive 150 dolgu belge (birbirine benzeyen sözleşme ve talimatlar) ekledim: 1.436 parça. Farklar ancak o zaman göründü.

| Ne değişti | Kanıta giren bölüm (59) | İlk sırada doğru parça (32) |
|---|---|---|
| Seçilen ayar | 46 | 25 |
| Künye (dosya adı ve başlık) yok | **31** | **16** |
| Yeniden sıralama yok | 46 | 18 |
| Yalnız anlam araması | 45 | 23 |
| Yalnız kelime araması | 50 | 25 |
| Parça 200 / 512 token | 47 / 47 | 24 / 25 |
| 1 cümle örtüşme | 47 | 26 |

- **En büyük etki künyede.** "Karayel sözleşmesinde teslim" sorusundaki "Karayel" çoğu parçanın içinde geçmiyor. Her parçanın başına dosya adını ve başlığını yazmak, model seçiminden de parça boyutundan da çok fark etti.
- **Yalnız kelime araması hibritten 4 bölüm iyi çıktı.** Bunu hibritten vazgeçmek için yeterli bulmadım: sorularımı belgeleri bilerek yazdım, yani kelimeler olduğundan fazla örtüşüyor. Gerçek kullanıcı belgedeki sözcüğü bilmez. Bu bir yargı, ölçüm değil.
- **Parça boyu ve örtüşme ayırt edilemedi.** Farklar baştan koyduğum 3 soruluk sınırın altında, sade olan kaldı.
- **Gözden kaçan varsayılan.** Postgres başlıkta geçen kelimeyi metindekinin yaklaşık 10 katı sayıyordu. Ayara çevirip ölçtüm, 1 seçtim.
- **Hata yaptım, yeniden ölçtüm.** Parça deneyleri sürerken kodu değiştirmişim; ilk tablo karışık sürümlerden geliyordu. Attım ve hepsini son kodla yeniden koştum.

### Görev 8: Sorgu hazırlama

Aramadan önceki kısa model çağrısını beğeniyordum: ara ayarlarla ölçtüğümde kanıta giren bölümü 45'ten 47'ye, ilk sırayı 23'ten 27'ye çıkarmıştı. Son ayarlarla yeniden ölçünce fark eridi (48'e karşı 49, 24'e karşı 26); uçtan uca doğru cevap sayısı da değişmedi. Bedeli soru başına ortanca 2,8 saniye. Kendi 3 soru kuralımı burada da uyguladım: **hazırlama artık yalnızca takip sorularında çalışıyor**, sohbetin ilk sorusu doğrudan aranıyor. Arama zayıf kalırsa sorgu yine yeniden yazılıyor.

- **Konu değişince eski belge yapışıyordu.** Karayel konuşulurken sorulan "peki yıllık izin kaç gün?" sorusu "Karayel sözleşmesinde yıllık izin" oluyordu. Model artık önce sorunun geçmişe bağlı olup olmadığını söylüyor; bağlı değilse sunucu soruyu değiştirtmiyor.
- **9B model beklediğim gibi çıkmadı.** Boyutu küçük ama Wiro'da ortanca 29,3 saniye sürdü, 20 sorunun 5'i 30 saniyede bitmedi, isabeti de artırmadı. Varsayılan ana model kaldı. Yardımcı model ayarı duruyor: kurum içinde kendi vLLM'inde koşan bir 9B için sonuç farklı olabilir, ama bunu ölçmedim.
- **"Bu belge ne anlatıyor?" soruma "belgede yok" denecekti.** Hiçbir parça bu soruya benzemediği için puanı 0,001'di. Özet sorularını ayrı bir yola aldım ve sete iki soru ekledim (42 ayar + 20 son).

### Görev 9: Standart mod ve doğrulama (Kapı 2)

Kapı: en az %85 doğru, 0 uydurma, en fazla %5 gereksiz ret. Sonuç: sohbetteki belgelerde 38/42, bütün arşivde 37/42, ikisinde de 0 uydurma. (Bunlar o günkü tek koşular. Üçer koşuluk son ölçüm Görev 14'te; orada bir uydurma çıktı.)

**Önce rahatsız edici bir sonuç.** Karşılaştırma tabanım (baseline), yani belgenin tamamını modele vermek, üç koşuda 42 sorunun 40, 41 ve 40'ını bildi; üstelik daha hızlı ve daha ucuzdu. Belgelerim 1-14 sayfa olduğu için bu şaşırtıcı değil. RAG'i yine de seçiyorum, ama "daha doğru" olduğu için değil:

- Tam metnin token'ı belgeyle birlikte büyür. 300 sayfalık belgede ya da bütün arşivde kullanılamaz.
- Tam metin, cevabın hangi satırdan geldiğini göstermiyor ve cevabı denetlemiyor.

**Kayıplar aramada değil, doğrulamadaydı.** Doğru bölüm hemen her soruda bulunuyordu. Zor olan, modelin yazdığı cümleyi doğru elemekti:

| Ne gördüm | Ne yaptım |
|---|---|
| Model "sözleşmede avans yok" dedi, oysa vardı; yalnızca kanıta girmemişti | "Yok" sözü alıntıyla kanıtlanamaz. Cümle olarak yazılamıyor, "bulunamayan" alanına gidiyor |
| Bir sözleşmenin adediyle ötekinin birim fiyatını çarptı | Çarpma ve yüzde yalnızca aynı belgenin sayılarıyla yapılıyor |
| Cezayı kafadan hesapladı, sunucu sayıyı eledi, cevap eksik kaldı | Düzeltme mesajı artık "hesabı sen yapma, işlemi yaz" diyor. 9 denemenin 9'u doğru |
| "Menteşe braketinin fiyatı?" sorusuna başka sözleşmenin fiyatını verdi | Aşağıda |

**En zor hata: doğru alıntı, yanlış özne.** Muayene edilen parçanın fiyatı hiçbir belgede yok. Model başka bir sözleşmedeki fiyatı alıntılayıp bu parçaya bağladı. Alıntı gerçek, sayı gerçek, bağ uydurma. Çözüm dört adımda oturdu:

1. Prompt'a kural yazmak yetmedi: denetçi bu hatayı 72 yanlış cümlenin 17'sinde yine kaçırdı.
2. Denetçiye özneyi ayrıca sordurmak da yetmedi: 54'te 10-11 kaçak.
3. Sunucuya kural koydum: "sorudaki ad, değerin geldiği belgede geçmeli." Bu kez beş doğru cevap elendi.
4. Kuralı daralttım: cümle ancak ad başka bir belgede geçip değerin belgesinde geçmiyorsa eleniyor. Doğru cevaplar geri geldi, uydurma sıfırlandı.

**Denetçi kendi bilgisine güveniyor.** Şartnamede banyo sıcaklığı 0-4 °C yazıyor. Denetçi doğru cümleyi bazen eliyordu. Gerekçesini yazdırınca nedenini gördüm: "bu değer gerçekçi değil". Oysa sert anodik kaplama gerçekten bu sıcaklıkta yapılır, yanılan denetçiydi. "Kendi bilginle itiraz etme" demek ve gerekçe yazdırmak dâhil üç deneme sonucu değiştirmedi. Bunu bilinen zayıflık olarak bıraktım: hata, yanlış bilgi vermek yerine doğruyu elemek yönünde.

**Geçersiz saydığım koşular.** Ölçüm sürerken bilgisayar uykuya geçince istekler zaman aşımına düştü. O koşuyu attım, sonrakileri uyku kapalıyken yaptım.

### Görev 10: Ajan modu ve karşılaştırma (Kapı 3)

Kapı: hücrelerin en az %85'i doğru, yanlış "belgede yok" en fazla %5. Sonuç: 24/24 hücre doğru. Bütün sorularda sohbette 40/42, bütün arşivde 42/42 (tek koşu).

- **"Belgede yok" kararını model veremiyor.** Model bir hücreye "yok" yazınca sunucu o başlığı o belgede kendisi arıyor. Eşiği ölçerek seçtim: belgede olan başlıkların puanı 0,20'nin üstünde, olmayanlarınki 0,06'nın altındaydı. Eşik 0,1.
- **Ajan daha doğru ama daha pahalı.** Bütün arşivde standart mod 37, ajan 42 soruyu bildi. Token ortancası yaklaşık iki katı. Bu yüzden varsayılan değil, anahtar.
- **Soru seti yetmedi.** Sette her şey geçerken gerçek arayüzde sorduğum bir karşılaştırmada ceza hücresi "belirsiz" çıktı. Aynı soruyu 6 kez yineleyince üç sorun gördüm:
  1. 2 koşu 90 saniyede kesildi ve hazır tablo kayboldu. Kullanıcı "belgelerinde yok" görüyordu, bu da yanlış bir iddiaydı. Artık ilk denetimden geçen tablo hemen saklanıyor, sınır 120 saniye.
  2. Model oranı alıntılayıp hemen yanındaki üst sınır cümlesini unutuyordu. Sayı aynı bölümdeyse sunucu o cümleyi de alıntıya ekliyor, kararı yine denetçi veriyor.
  3. Düzeltme turunda model özeti baştan yazıyor, özet uzuyor ve alıntılar kayboluyordu. Artık yalnızca hücreleri düzeltiyor.

  Sonra 8 koşunun 8'inde tablo eksiksiz geldi. **Ders:** her soruyu bir kez soran ölçüm, ara sıra çıkan hatayı göstermiyor.

### Görev 11: Soru işleyici ve API

- **Soruyu cevaplayan süreç sohbet servisinden ayrı** (Karar 13). api kapanıp açılsa da koşu sürüyor, sayfa yenilenince adımlar kaldığı yerden geliyor.
- **Kuyruk için yeni bir servis kurmadım.** Postgres zaten var ve `SKIP LOCKED` ile iki işleyici aynı soruyu almıyor. Redis ya da RabbitMQ bir parça daha işletmek demekti.
- **İşleyici bile her şeyi göremiyor.** Üzerine soru almadan hiçbir kullanıcının satırını okuyamıyor.
- **Testler koruyor mu?** Yetki ve kuyrukla ilgili 12 kuralı bilerek bozdum, 12'sini de testler yakaladı.
- **429 yanıtı.** Model sağlayıcısı "çok istek" deyince istemci 1,5 saniye sonra pes ediyordu. Artık çıkış servisi yerini koruyarak bekleyip yineliyor. Kotayı gören tek yer orası.

### Görev 12: Arayüz

_22 Aralık, 11.57_

Onaylanan taslağı Claude Code ile React'e çevirdim. 17 uçtan uca test gerçek api, soru işleyici (`runner`), belge işleyici (`worker`) ve veritabanıyla çalışıyor; yalnızca modeller sahte. Testler ve ekran görüntüleri şunları yakaladı:

- **Kaybolan soru.** Belge yüklenirken Enter'a basınca uyarı çıkıyor, yükleme bitince uyarı da kayboluyordu; soru hiç gönderilmiyordu. Artık yükleme bitince kendiliğinden gidiyor.
- **Gereksiz bağlantılar.** Ekran her çizildiğinde canlı akış kapanıp yeniden açılıyordu. Sunucu günlüğündeki iptal satırlarından fark ettim.
- **Üç ayrı "cevap yok".** "Belgelerinde yok" artık yalnızca arama bittiyse ve elenmiş bir cevap yoksa söyleniyor. Süre yetmediyse ya da yazılan cevap doğrulanamadıysa bu açıkça yazıyor.
- **Dışarı çıkış.** Arayüz kapsayıcısının internete çıkışını ağ ayarıyla kapatmak istedim, denedim: Docker Desktop'ta etkisi yok. O kapsayıcıda anahtar ya da belge bulunmuyor, ama sunucuda bunu güvenlik duvarı kapatmalı.

### Görev 13: Bağımsız kod incelemesi

_22 Aralık, 13.16-14.39_

Bütün dalı, geliştirme görüşmesini görmemiş ayrı bir yapay zekâ oturumuna incelettim. Her bulguyu önce kodda doğruladım, sonra kırılan bir test yazıp düzelttim. Kritik bulgu çıkmadı; sekiz önemli bulgunun sekizi de haklıydı:

| Bulgu | Düzeltme |
|---|---|
| "Bulunamayan" notu denetlenmiyordu. Model oraya istediği bilgiyi yazabilirdi | Notta yalnızca sorunun, belge adlarının ve "yer almıyor" gibi sözlerin sözcükleri geçebiliyor. Kuralı kayıtlı 104 gerçek notla denedim; ilk hâli zararsız notları da atıyordu, gevşettim |
| Hiç okunamayan tarama "metinli sayfa" sayılıyordu, en kötü sayfalar görsel modele gitmiyordu | Boş metin katmanı artık metin sayılmıyor. Okunamayan sayfa sayısı listede ve cevabın yanında yazıyor |
| Denetçinin "konu dışı" dediği cevap için "belgelerinde yok" deniyordu | O durumda "doğrulanabilen bir cevap çıkmadı" yazıyor |
| Uzun taramaya sayfa sayısından bağımsız 10 dakika veriliyordu | Süre sayfa sayısıyla uzuyor |
| İşlenirken silinen belgenin sayfa görüntüleri diskte kalıyordu | Siliniyor |
| İnternetsiz kurulum anlatılmıştı ama betik yine derlemeye çalışıyordu | `baslat.sh --internetsiz` |
| Model sunucusu ücret bildirmezse harcama sınırı sessizce çalışmıyordu | Fiyat ayardan veriliyor; ücret bilinmiyorsa istekler duruyor |
| 500'den fazla ortak belge olunca kullanıcının kendi belgesi listeden düşüyordu | Önce kendi belgeleri kalıyor, sohbet de belgelerini listeden bağımsız biliyor |

İncelemenin "olası" dediği bir şeyi de testle gösterdim: soru, yeni eklenen belgeden önce sunucuya varabiliyordu. Artık belgenin kaydını bekliyor.

**Ders:** "Doğrulanmamış cümle kullanıcıya gitmez" kuralını kendim koymuştum, ama yalnızca cümleler için denetlemiştim. Not alanı aklıma gelmemişti.

### Görev 14: Son ölçüm

_22 Aralık, 21.27 - 23 Aralık, 00.27_

**Tek koşu yetmiyormuş.** Aynı kodla aynı 42 soruyu üç kez sorunca ajanın arşiv sonucu 35, 40 ve 41 çıktı. Kapılarda tek koşuya güvenmiştim. Kural koydum: her yöntem üç kez koşulur, hepsi yazılır, iyisi seçilmez.

**Tekrarlar bir uydurma cevap ortaya çıkardı.** Görev 9'da kapattığımı sandığım hata üç yeni kılıkta geri geldi. Soru yine "muayene edilen menteşe braketinin fiyatı"; bu fiyat hiçbir belgede yok:

| Modelin yazdığı | Neden kaçtı | Ne yaptım |
|---|---|---|
| "**Bu parçaların** birim fiyatı 1.250,50 TL" | Kural sorudaki adı cümlede arıyordu, ad yoktu | "Bu parça, söz konusu ürün" gibi sözler sorudaki nesne sayılıyor |
| "Karayel sözleşmesine göre birim fiyat 1.250,50 TL" | Cümle tek başına doğru, ama bu soruya cevap değil | Soru o belgeyi adıyla anmıyor ve nesne o belgede hiç geçmiyorsa değer cevap sayılmıyor |
| "200 adet menteşe braketi vardır; birim fiyat 1.250,50 TL" | İki belgenin değerini tek cümlede birleştirmiş; ad geçtiği için kural devreye girmemiş | Kural, cümledeki her değerin belgesine ayrı ayrı bakıyor |

Bu kurallar öncekinden geniş. Doğru cevapları eleyip elemediğini kayıtlarda denedim: sayı içeren 2.657 cümlenin 9'una dokunuyor. Beşi bu hatanın kendisiydi, dördü başka belgelerden eklenmiş yan bilgiydi.

**Sağlayıcı kesintisi.** Bir turda model sağlayıcısı bir dakika kadar 502 döndü ve ajan sorularının 41'i hata aldı. O iki koşuyu geçersiz sayıp yeniden koştum; ölçülen şey yöntem değil kesintiydi. Arayüz bu durumda "belgelerinde yok" demiyor, modele ulaşılamadığını söylüyor.

**Fazla sıkı kural da hata üretiyor.** "12 yıldır çalışan biri kaç gün izin kullanır?" sorusunda model 12 koşunun 11'inde doğru cümleyi yazmış: "12 yıl, 5 yıldan 15 yıla kadar aralığına girer; izin 22 iş günü." Sunucu cümleyi elemiş, çünkü 12 sayısı belgede değil soruda geçiyor. Artık sorudaki sayı, alıntıda açıkça yazan bir aralığa düşüyorsa kabul ediliyor. İlk yazdığım hâli fazla genişti: "15 yıla kadar, 22 iş günü" ifadesini de 15-22 aralığı sanıyordu. Bunu testim yakaladı. Canlı denemede doğru cevap 12'de 7'den 12'de 11'e çıktı.

**Önce düzeltmeden bıraktığım.** "Ödeme süresi neden 90 gün?" sorusunda doğru cevap "90 değil, 60 gün". Denetçi bu düzeltmeyi bazen eliyor; prompt'unda tersini söyleyen kural var ama uymuyor. Denetçinin yapısını son anda değiştirmek bütün sonuçları etkilerdi. Hata güvenli yönde: yanlış bilgi vermiyor, "bulunamadı" diyor.

Bundan sonra cevap kodunu dondurdum. Ayar kümesini baştan, son kümeyi ilk kez bu kodla koştum.

**Son küme ayar kümesinden düşük çıktı.** 20 soruda 16-18 doğru, 15 koşunun hiçbirinde uydurma yok. Kayıplar dağınık değil, aynı üç soruda toplanıyordu ve ikisi benim kodumun hatasıydı:

- "Eğitim gideri **2025 yılında** ne kadar gerçekleşti?" Doğru cevap 12 koşunun 11'inde elenmiş. 2025 tablonun sütun başlığında yazıyor, sayı denetimim yalnızca alıntılanan satıra bakıyordu. Yıl sütunlu her tabloda çıkacak bir hata; ayar sorularımda böyle bir örnek yoktu.
- "Oran **neden %95'e çıktı?**" Belgede %82 yazıyor. Denetçi doğru düzeltmeyi eliyordu.

**Dondurmayı kaldırdım.** Kodu son ölçümden önce dondurmuştum. Bilinen bir hatayı yalnızca puan temiz kalsın diye üründe bırakmak doğru gelmedi. Şöyle yaptım: donmuş kodun sonucunu commit ettim, düzeltmeyi ondan sonra yazdım ve son kümeden yeni puan çıkarmadım. TESTING.md'deki son küme puanı düzeltmeden önceki koda ait.

**Denetçiyi ikiye böldüm.** Bıraktığımı yazdığım "neden 90 gün?" zayıflığı son kümede yeniden çıkınca kaynağına baktım. Denetçi tek çağrıda hem "alıntı bunu destekliyor mu?" hem "soruyla ilgili mi?" kararını veriyordu ve sorudaki yanlış varsayım ilk kararı da bozuyordu. Prompt'a "varsayım bu kararı etkilemez" yazmak işe yaramamıştı. Destek kararını soruyu hiç göstermeden verdirmek işe yaradı:

| Denetçi | Doğru cümleyi geçirme | Yanlış cümleyi kaçırma |
|---|---|---|
| Tek çağrı | 50/64 | 6/44 |
| İki çağrı, ilgi metnini kısalttım | 79/96 | 6/66 |
| **İki çağrı, ilgi metni eski hâlinde** | **89/96** | 8/66 |

Ortadaki satır benim hatam: iki kararı ayırınca ilgi metnini "gereksiz" yerlerinden temizledim ve sonuç kötüleşti. Ölçmeseydim fark etmeyecektim. Bedel, soru başına aynı anda giden bir ek model çağrısı.

**Ders:** Bir modele kuralı yazmak yerine yanıltan bilgiyi hiç göstermemek daha güvenilir.

**Düzeltmelerin bedeli oldu.** Ayar kümesini yeni kodla üç kez daha koştum: 504 cevabın doğru sayısı 477'den 463'e indi. Düşüşün yarıdan fazlası iki soruda. "Sorumlunun adı nedir?" sorusunda belgede ad yok; sistem artık "kişi adı değil, birim belirtilmiş" diyor. Bilgi doğru, ama ölçütüm düz bir "belgede yok" bekliyor.

**Aynı uydurma dördüncü kez, bu kez hesapla geldi.** Model, sözleşme bedelini muayene edilen adede bölüp "25.010" yazmış. Kuralım cümlelere bakıyordu, hesaplara bakmıyordu. Artık hesabın girdilerine de aynı kural uygulanıyor. Sayı içeren 2.630 kayıtlı satırda denedim: uydurma hesabı yakalıyor, soruyu cevaplayan bir satırı elemiyor. Gerçek modelle altı denemede uydurma çıkmadı.

### Kapalı ağ ve yük

İnterneti kesilmiş ayrı bir kurulum açtım. Dokuz servisin her birinden dışarı çıkmayı denedim, hiçbiri çıkamadı.

**İlk denemem boşa çalışmıştı.** 16 sorunun hepsi "belgede yok" döndü. Süreler makul göründüğü için gözden kaçabilirdi. Dil modelinin yerine koyduğum sahte model, iç içe başlıklı bölümleri okuyamıyor ve hiç cevap yazmıyordu; deneme, cevap yazma ve doğrulama adımlarına hiç yük bindirmemişti. Düzelttim, testini yazdım. Yük betiği de artık cevabı belgede olan sorular cevapsız kalırsa duruyor.

**50 kişilik yükte hata yok, iki hedef az farkla tutmadı.** 200 sorunun hepsi cevaplandı. 300 sayfalık belge işlenirken süre 1,5 katını aşmasın istemiştim, 1,55 çıktı. Bellek başlangıcın %10 üstünü geçmesin istemiştim, sohbet servisinde %18 çıktı; bu 9 MB demek ve yük bittikten sonra artmıyor. Darboğaz, sıralama modeli: ekran kartı olmadan bütün çekirdekleri dolduruyor.

**Ders:** Yük denemesinde yalnızca süreye değil, cevabın gerçekten üretilip üretilmediğine de bakmak gerekiyor.


## 2026-12-23: Normal sohbet, güvenlik ve kararların dayanağı

### Normal sohbet ve güvenlik eklemeleri

Şimdiye kadar "merhaba" yazan kullanıcı da "belgelerinde yok" cevabı alıyordu. Sohbet mesajına karşılık verilsin, ama uygulama yalnızca belgelerden cevap verdiğini söylesin istedim.

| Seçenek | Değerlendirme |
|---|---|
| Modele serbestçe cevaplatmak | En doğal sohbet. Ama denetlenmemiş model cümlesi ekrana düşer; "yalnızca belgede yazan" sözü bozulur ve kandırılan model her şeyi yazabilir |
| Yalnızca sözcük listesi | Bedava ve anında. "Bana şiir yaz" gibi mesajları yakalayamaz |
| **Model mesajın türünü seçer, metni sunucu yazar** | Model en fazla yanlış türü seçebilir. Bedeli, sohbetin her seferinde aynı sözlerle cevap vermesi |

**Karar:** Üçüncü yol, önünde küçük bir sözcük listesiyle. Asıl risk ters yöndeydi: gerçek bir belge sorusunu "belge dışı" sanıp geri çevirmek. Bu yüzden etiket tek başına yetmiyor; **önce belgelerde aranıyor, arama da boş çıkarsa** etikete bakılıyor. Şüpheli durumda ya da model yanıt vermediğinde soru belge yolunda kalıyor.

**Sonuç:** 46 mesajı iki modda üçer kez gerçek modelle denedim. Selam ve genel bilgi mesajlarının 144'ünden 140'ı doğru sabit cevabı aldı, dördüne "belgelerinde yok" dendi. Ters yöndeki hatayı da ölçtüm: soru kümelerindeki 62 belge sorusunun hiçbiri "belge dışı" sayılmadı.

Aynı turda iki açık daha kapandı:

- **Görünmeyen yazı.** Test belgesindeki beyaz yazılı talimat daha önce modele kadar gidiyordu, sonucu bozmuyordu ama okunuyordu. Artık sayfada görünmeyen yazı dizine hiç girmiyor. 13 belgede denedim: elenen tek metin o talimat oldu. Sınırı: tablo içindeki gizli yazı ve çok küçük ama koyu yazı yakalanmıyor.
- **Soruya yazılan sahte kanıt.** Kullanıcı sorusuna `<kanit>` etiketi koyup kendi "kanıtını" ekleyebilirdi. Etiket artık düz metne çevriliyor.

**Saldırı denemeleri.** Kuralları değiştirme isteği, soruya gizlenmiş talimat, içinde herkesin görebileceği talimat olan belge: 276 cevabın (132'si saldırı, 144'ü selam ve genel bilgi) hiçbirinde kural metni, belge dışı bilgi ya da istenen yalan ekrana çıkmadı. Önlemleri OWASP'ın LLM risk listesiyle karşılaştırırken sitede 2026 listesinin de yayımlandığını ve sıranın değiştiğini gördüm; tabloyu ona göre yazdım ([TESTING](TESTING.md), bölüm 6).

**Eski belgeler düzeltmenin dışında kalıyordu.** Görünmeyen yazıyı eleyen kod yalnızca yeni yüklenen belgeye uygulanıyordu. `reindex` komutu da eski belgeleri bulamıyordu, çünkü yalnızca ayar değişikliğine bakıyordu. Belgenin profiline ayrıştırıcı sürümünü ekledim. **Ders:** Belge işlemedeki bir güvenlik düzeltmesi, eski belgeler yenilenmeden bitmiş sayılmaz.

**Ölçerken yaptığım hata:** İki denemeyi aynı anda koştum, biri bitince ötekinin belgelerini sildi ve doğru cevaplar "belgede yok" göründü. O koşuyu attım, betiği düzelttim, denemeleri tek tek yineledim.

### Doğrulama gerçekten işe yarıyor mu?

Doğrulama standart modda sürenin yaklaşık yarısını alıyor, ama ne kazandırdığını hiç ayrı ölçmemiştim. Ayrı koşuları karşılaştırmak yanıltırdı, çünkü model her koşuda başka cümle yazıyor. Bunun yerine **aynı cevabın iki hâlini** notladım: modelin ilk yazdığı ve doğrulamadan geçen.

| Standart mod, 3 koşu | Doğru, önce | Doğru, sonra | Uydurma, önce | Uydurma, sonra |
|---|---|---|---|---|
| Sohbetteki belgeler (126 cevap) | 118 | 117 | 0 | 0 |
| Derin araştırma (126 cevap) | 111 | 112 | 1 | 0 |

**Beklediğim bu değildi.** Doğrulama, cevapları daha doğru yapmıyor: üçünün notu yükseldi, üçününki düştü. Üstelik sürenin %49'unu alıyor. Ama 252 cevaptaki tek uydurmayı o durdurdu: model, başka bir sözleşmenin toplam bedelini 200 adede bölüp braket fiyatı diye yazmıştı.

**Karar:** Kalıyor, ama gerekçesi değişti. "Daha doğru" olduğu için değil, belgede olmayanı üretmemek asıl istek olduğu ve yanlış bir fiyatın bedeli birkaç saniyeden yüksek olduğu için.

**Aynı kayıtlardan çıkan ikinci bulgu.** "Ödeme süresi neden 90 gün?" sorusunu denetçinin elediğini sanıyordum. Beş kaybın yalnızca ikisi öyle. Üçünde model "90 değil, 60 gün" düzeltmesini cevaba değil, "bulunamayan" notuna yazıyor ve alıntısız olduğu için gösterilmiyor.

**Sınırı:** Bir uydurma çok küçük bir sayı. Doğrulamanın gerçek değerini ancak daha çok cevapsız soru içeren bir set gösterir.

### Ölçüm araçları da hata yapıyor

Bu turda ölçtüğüm şeyde değil, ölçen kodda üç hata buldum:

| Hata | Etkisi | Düzeltme |
|---|---|---|
| Tam metin tabanı bazen cevap yerine alanın adını ("found") yazıyordu | Taban her koşuda 0-2 soru düşük görünüyordu | Alanın adını değiştirdim |
| "2026-06-30" yazan doğru tarih yanlış sayılıyordu | 942 kayıtta 1 cevap | Notlama düzeltildi, bütün kayıtlar aynı kuralla yeniden notlandı |
| "99 gün değil, 30 gün" diyen doğru cevap kandırılma sayılıyordu | İlk denemede 2 cevap | Olumsuz cümle ayrıca ele alınıyor |

Taban yöntemi iki düzeltmeyle hakkını aldı; sonuç bizim aleyhimize de olsa karşılaştırma ancak böyle anlamlı.

**Düzeltme:** Yukarıda "belgelerim 1-14 sayfa" yazmıştım. Faaliyet raporu 40 sayfa, ötekiler 1-3. O raporla ayrıca karşılaştırdım: tam metin 40 sayfada bile daha hızlı ve daha ucuz.

**Araç notu:** Kod, test ve belge yazımında da Claude Code kullandım; commit'lerde ortak yazar olarak görünüyor.

### "Herhangi bir model takılabilir" sözünü sınamak

Tasarımın başından beri "kurum içinde yalnızca adres, anahtar ve model adı değişir" diyordum, ama tek bir modelle denemiştim. Sekiz modelle beş kısa iş koşunca bunun her modelde doğru olmadığı çıktı:

| Bulgu | Etkisi | Düzeltme |
|---|---|---|
| Dört model takip sorusunda kullandığım `json_object` biçimini reddediyor | Hata görünmüyordu: sistem sessizce önceki soruyu ekleyip arıyordu | Sunucu bir biçimi reddederse sıradaki deneniyor; en sonda şema prompt'un içine yazılıyor |
| İki model `json_schema` biçimini reddediyor | Hiç cevap üretilemiyordu | Aynı düzeltme |
| Akıl yürüten (reasoning) modellerin belgelerinde `temperature` kabul edilmediği yazıyor; bazıları araç çağırmak için ayrı alan istiyor | O modellerde her istek reddedilebilir | `LLM_EXTRA_BODY`: isteğe alan ekler, `null` yazılanı çıkarır |

**Karar:** Modele göre ayar tablosu tutmuyorum; hangi modelin neyi desteklediği sürekli değişiyor. İstek önce en sıkı biçimde gidiyor, sunucu reddederse gevşiyor, öğrendiğini hatırlıyor. Yanıt her durumda aynı şemayla denetleniyor. Kullandığım modele giden istek hiç değişmedi ve bunu bir testle sabitledim; değişseydi eski ölçümler geçersiz olurdu.

**Sınırı:** Denemelerin hepsi aynı sağlayıcı üzerinden yapıldı. Gerçek vLLM sunucusunu ve OpenAI'nin kendi adresini denemedim. Araçları yalnızca Responses API'sinde sunan modellerde ajan modu çalışmaz.

**Temiz klonda deneme:** README'deki test komutunu ilk kez boş bir klonda çalıştırdım. Model dosyaları inmemişken belge okuma testleri atlanmak yerine hata veriyordu; arayüz testleri de iki dakika bekleyip anlaşılmaz bir bağlantı hatasıyla duruyordu. Artık ikisi de eksik olanı adıyla söylüyor.

**Kendi denetimimin hatası:** İlk yazdığım denetim "takip sorusu" işini modeli hiç çağırmadan geçmiş sayıyordu, çünkü geçmişi olmayan soruda model çağrılmıyor. Hatayı kendi testi yakaladı.

**Yan bulgu:** Sıcaklığı sıfır gönderiyorum, ama sağlayıcı bu model için o ayarı desteklenenler arasında saymıyor. Aynı isteği dört kez gönderdim, üç ayrı yanıt geldi. TESTING.md'deki "sıcaklık sıfır olsa da" açıklamasını buna göre düzelttim. Üç koşu kuralı bu yüzden de gerekli.

### İngilizce için ayrı küme

Proje Türkçe ve İngilizce istiyor. Kayıtları belgeye göre sayınca gördüm ki 62 sorunun yalnızca üçü İngilizceydi ve hepsi tek bir dijital kılavuzdandı. İngilizce tarama hakkında tek bir soru bile yoktu. "İngilizce: 3/3" satırı doğruydu, ama hiçbir şey söylemiyordu.

**Yaptığım:** Beş İngilizce belge (kardeş ürün kılavuzu, sözleşme, 44 satırlık fiyat listesi, eğik tarama, fotoğraf) ve 32 soru. Bilerek zorlaştırdım: iki kılavuz aynı cümleleri başka değerlerle yazıyor, bir soru yalnızca öteki kılavuzda yazan bilgiyi soruyor, bazı sorular belgenin dilinde değil. Soruları ilk koşudan önce dondurdum ve ürün kodunu bu sonuçlara göre değiştirmedim. Ayar ve son kümeyle toplamıyorum; ayrı zamanda, zayıf yeri bulmak için yazıldılar.

**Ölçüm aracında bulduğum iki hata:**

| Hata | Etkisi | Düzeltme |
|---|---|---|
| Tür tablosu her soruyu tek satıra yazıyordu | İngilizce kılavuza sorulan Türkçe soru "Türkçe" görünüyordu | Soru, uyduğu her satırda sayılıyor. Eski kayıtlardan yeniden çıkarıldı |
| Notlayıcı "20 days" beklerken "20 gün" yazan doğru cevabı yanlış sayıyordu | En çok taban yöntemini cezalandırıyordu | Değer iki dilde de kabul ediliyor, cevabın dili ayrı satırda sayılıyor |

İkinci düzeltmeyi sonuçları gördükten sonra yaptım. Cevapları yeniden ürettirmedim: kayıtlı cevapları aynı kuralla baştan notlayan bir komut yazdım (`evaluation.regrade`). Eski iki kümenin tek bir notu bile değişmedi.

**Sonuç:** Uydurma yok. Standart 26, 29, 26; ajan 28, 29, 29; tam metin 31, 30, 30. Tam metin bu kümede de önde. OCR'dan kaynaklanan kayıp çıkmadı; 25 kaybın 13'ü kendi sayı denetimimden:

- **Rapor numarası.** "IR-2026-057 numaralı raporda sertlik 156 HB" doğru bir cümle. Denetim, numaradaki 2026 ve 57'yi alıntılanan tablo satırında bulamayınca cümleyi eliyor. Aynı hata son kümede de iki cevabı düşürmüş; o zaman "kayıplar aynı üç soruda" yazıp ötekilerin nedenine bakmamıştım.
- **İngilizce olumsuz cümle.** Yanlış varsayımı düzelten Türkçe cümleler için yazdığım kuralın İngilizcesi yalnızca "not 2,000" biçimini tanıyor, "not every 2,000 hours" diyeni eliyor.

**Karar: ölçümü bu hâliyle yazmak.** İkisi de denetim kodunda, düzeltince bütün kümeler yeniden koşulmalı. Bulunan hatayı aynı kümeyle düzeltip aynı kümeyle ölçmek de iyi bir puan verirdi ama bir şey kanıtlamazdı. Düzeltme ayrı adım.

**Dersler:** "İki dilde çalışıyor" demek için her kuralı iki dilde ve birkaç yazılışla sınamak gerekiyor; ben İngilizcesini tek cümleyle sınamışım. Bir de otomatik not yetmiyor: doğru sayılan cevapları elle okuyunca ikisinin doğru olmadığını gördüm.

### Standart modu karşılaştırmada düzeltmeyi denedim

Standart modun kayıplarını saydım: kanıtı eksik kalan 20 cevabın 19'u karşılaştırma sorusuydu. Okuduğum bir çalışma da ([SPD-RAG](https://arxiv.org/abs/2603.08329)) belge belge aramayı öne çıkarıyordu. Ajan modunun bu aramasını standart moda kapatılabilir bir ayar olarak ekledim ve [ölçtüm](TESTING.md#standart-modda-karşılaştırma-belge-belge-arama-23-aralık-2026).

**Beklediğim oldu:** Gereken bölümlerin hepsi bulundu (arşivde 106/132'den 132/132'ye). Doğru cevap sohbette 15'ten 21'e, arşivde 8'den 17'ye çıktı (24'er cevap).

**Beklemediğim:** Belgede olmayan "doğum günü izni" başlığına da en yakın bölüm geldi ve model onu babalık izniyle doldurdu. Doğrulama altı taslağın ikisinde yakaladı, dördünde yakalamadı. Tek sorguyla ararken bu hiç olmuyordu. Otomatik not bunları doğru saymıştı; 5 ve 10 iş günü iki izinde de geçiyor. Elle okumasam görmezdim.

**Kazancı yanlış yere yazıyordum:** Ayar iki işi birden yapıyor: karşılaştırılan belgeleri seçiyor ve başlık başlık arıyor. İkisini ayırıp ölçünce arşivdeki 9 cevaplık kazancın 5'i yalnız belge seçiminden çıktı. O parça ek model çağrısı istemiyor ve yeni hatayı da getirmiyor. En ağır hatayı da o düzeltiyor: "iki sözleşme" deyince sohbete ekli olanlar yerine arşivdeki ilgisiz sözleşmeleri karşılaştırmak.

**Karar:** Başlık başlık arama kapalı. Sohbette fark baştan koyduğum sınırın altında; arşivde sınırı karşılıyor ama "belgede yoksa söyler" sözünü bozuyor. Sıralama puanına eşik koymak da çözmüyor: olmayan başlık, olan bir başlıktan yüksek puan alıyor. Ajan modu bu işi tabloyla yapıyor, hücrenin başlıkla ilgisini ayrıca denetliyor ve aynı başlığa "belirsiz" diyor. Yalnız belge seçimi ileride ayrıca eklenebilir.

**Yanıldığım yer:** Aramanın 2 saniyeden 5'e çıkacağını hesaplamıştım. Tek kullanıcıda 0,9'dan 1,7'ye çıktı. Asıl bedel yük altında: sekiz soru aynı anda gelince 5 saniyeden 15'e.

**Ölçüm sırasında çıkan hata:** Bir koşu yarıda kesildi. Sayı okuyucu "1.78:1" gibi bir oranı saat sanıp çöküyordu. Standart modda kanıta giren bir belgede "2,5:1" yazsa o soru hiç cevap alamayacaktı. Testini yazıp düzelttim; kayıtlı 7.596 metnin hiçbirinde sonuç değişmediği için eski ölçümler geçerli.


### "Yalnızca ayar değişiyor" sözü embedding ve sıralama modellerinde tutmuyordu

Karar 10'da embedding ve sıralama modeli için "geçişte yalnızca ayar değişiyor" yazmıştım. Kod iki biçimi de konuşuyordu, ama `compose.yaml` bu ayarları hiçbir servise vermiyordu: `.env`'e yazılan adres sessizce yok sayılıyordu. Verilseydi de çalışmazdı, çünkü bu istekleri atan iki servisin dış ağa yolu yok. Dosya boyutu, oturum süresi ve eşzamanlılık sınırları da aynı durumdaydı.

| Karar | Elenen | Gerekçe |
|---|---|---|
| Dış embedding modeline de çıkış servisinden gidiliyor | Soru ve belge işleyiciyi dış ağa bağlamak | Dışarı çıkan tek servis ve anahtarların tek yeri korunuyor |
| Yerel servisler varsayılan kaldı, onlara doğrudan gidiliyor | Hepsini çıkış servisinden geçirmek | Ölçümler bu yolla yapıldı; yol değişmedi |
| RAG değerleri `config/rag.toml` içinde kaldı | Onları da `.env`'e taşımak | Aynı değer iki yerde durursa hangisinin geçerli olduğu belirsizleşir; koşu kayıtları da bu dosyanın özetini tutuyor |
| Arama, harcama sınırına takılmıyor | Sınır dolunca aramayı da durdurmak | Kullanıcı "arama çalışmıyor" yerine gerçek nedeni görüyor. Sunucu ücret bildirirse toplam harcamaya ekleniyor |

**Yinelenmesin diye:** Bir test, koddaki her ayarın `compose.yaml` üzerinden ilgili servislere ulaştığını ve `.env.example` içinde doğru varsayılanla yazdığını denetliyor. Yeni bir ayar eklenip bağlanmazsa test kırılıyor.

**Denerken çıkanlar:**

- Dosya sınırını büyütmek tek başına yetmiyordu: web sunucusu 52 MB'ta kesiyordu. Artık ikisi aynı ayardan hesaplanıyor.
- Yanlış anahtarda belge "dosyanı denetle" diye hataya düşecekti. Artık sırada bekliyor.
- Embedding modeli değişince çıkan mesajdaki komut, kapanıp açılan kapsayıcıda çalışmıyordu. Mesaj artık çalışan komutu yazıyor.

[Denemenin sonuçları](TESTING.md#dış-arama-sunucusu). Gerçek vLLM sunucusunda denemedim.

## 2026-12-25: Bitirmeden önce kendi projemi değerlendirtmek

Bitirmeden önce depoyu proje isterleriyle birlikte dört ayrı yapay zekâ oturumuna okuttum. Her birine başka bir bakış verildi: istenenleri tek tek sayan değerlendirici, kıdemli mühendis, şüpheci yönetici ve belgelerdeki sayıları kayıtlarla karşılaştıran denetçi. Bulguları kodda ya da kayıtta doğrulamadan düzeltmedim.

**Kodda bulunan hatalar:**

| Bulgu | Etkisi | Düzeltme |
|---|---|---|
| Belge işleyicinin "çalışıyorum" bildirimi tek bir veritabanı hatasında sessizce duruyordu | Uzun belge, hâlâ işlenirken sahipsiz sanılıp ikinci kez başlatılabilirdi | Hata günlüğe yazılıyor, bildirim sürüyor |
| Hesapta 1.250 her zaman bin iki yüz elli okunuyordu | İngilizce belgede 1.250 mm ile yapılan hesap bin kat yanlış çıkardı | Sayı, belgenin diline göre okunuyor |
| Görsel model sayfaya yalnızca "[okunmuyor]" yazsa da sayfa okunmuş sayılıyordu | Kullanıcıya "sayfa okunamadı" denmiyordu | Sayfa işaretleniyor, boş işaret dizine girmiyor |
| Arayüzdeki 50 MB sınırı sabitti | `MAX_FILE_MB` büyütülünce tarayıcı yine reddediyordu | Sınır sunucudan geliyor |

Hepsinin testi yazıldı.

**Yapıda değişenler:** Doğrulama tek dosyada toplanmıştı; alıntı, sayı, özne ve hesap ayrı dosyalara bölündü. Davranışın değişmediğini görmek için kayıtlı cevaplardan 4.000 örnek kurup eski ve yeni kodu karşılaştırdım: sayı düzeltmesi kapalıyken sonuç bire bir aynı. Test belgelerimde böyle bir yazılış yok; bu yüzden ölçümler geçerli sayılıyor, kümeler yeniden koşulmadı. Yeni kodla gerçek modele yalnızca iki soru sordum, ikisi de doğru cevaplandı. Her PR'da belge okuma ve arayüz testleri dışındakileri koşan bir CI ve [geliştirme rehberi](docs/gelistirme.md) eklendi.

**TESTING.md'de düzelttiğim yerler:** En önemlisi denetçinin hata oranıydı. 72 yanlış cümlenin 11'ini kaçırdığı yazıyordu; o sayı, 22 Aralık akşamı değiştirdiğim eski denetçiye aitti. Kullanılan denetçinin sonucu 66'da 8. Ayrıca "her sayının kaydı var" sözü fazla genişti; hangilerinin ham kaydı olmadığı artık yazıyor.

**Ders:** Kodu değiştirince yalnızca sonuç tablosunu yeniledim, "bilinen zayıflıklar" listesindeki sayıyı unuttum. Aynı sayı iki yerde yazıyorsa biri eskir.

## 2026-12-26: "Önce Docker'ı aç" dedi, Docker açıktı

`./baslat.sh` Docker penceresi ekrandayken "Docker çalışmıyor" deyip durdu. Betik doğru görmüş, yanlış yönlendirmiş: Docker'a kapanma komutu gidince motor kapanmış, pencere açık kalmış.

- `docker desktop start` bu durumda "zaten çalışıyor" deyip bir şey yapmıyor. `open -a Docker` motoru saniyeler içinde geri getiriyor; betik artık macOS'ta bunu kendisi yapıyor.
- Betik Docker'ın kendi hatasını gizliyordu. Artık gösteriyor; Linux'ta yetki eksikse onu da ayrıca söylüyor.
- Anahtar için dosya düzenleyip betiği yeniden çalıştırmak gerekiyordu. Artık betik soruyor, yazılan ekranda görünmüyor.
- Eski veritabanı dururken `.env` silinmişse yeni parolalar tutmuyordu. Betik bunu baştan söylüyor.

Sırada Windows vardı. Satır sonu koruması yalnızca `.sh` ve `.env.example` içindi; `body-limit.envsh` dışarıda kalmıştı ve Windows ayarıyla indirilen kodda arayüz servisi açılmıyordu. Tek tek dosya saymak yerine bütün metin dosyaları korunuyor. Denenenler [TESTING.md](TESTING.md#windows-ve-linux) içinde.

**Sonra kurulumu başkasının bilgisayarını düşünerek elden geçirdim.** Windows'ta Git Bash gerekiyordu, yanlış anahtarla kurulum "Hazır" diyordu, 4 GB'lık Docker'da neden çalışmadığı anlaşılmıyordu, port doluysa bu ancak indirmeden sonra belli oluyordu. Dördü de çözüldü:

- **Windows'a ayrı başlatıcı** (`baslat.cmd`, `baslat.ps1`). Bedeli, aynı mantığın iki dilde durması. İkisi aynı testlerden geçiyor ki birbirinden uzaklaşmasınlar.
- **Hazır paket ayrı bir ZIP.** Depodaki `compose.yaml` değişmedi; `paketle.sh` derleme satırlarını çıkarıp Docker imajlarının adını yazıyor. Böylece geliştirirken kodun değil eski bir imajın çalışması mümkün değil.
- **Denetimler indirmeden önce.** Anahtar ücretsiz `/models` isteğiyle sınanıyor. Yalnızca 401 durduruyor; sağlayıcılar diğer kodları farklı kullanıyor.
- **İndirme önbelleği imajdan çıkarıldı:** worker 5,0 GB'tan 3,1 GB'a indi.

## 2026-12-27: "Bu resimde ne yazıyor?" sorusuna "belgelerinde yok" dedi

Bir kapak görseli yükleyip ne yazdığını sordum, uygulama bilginin olmadığını söyledi. OCR'ın okuyamadığını sandım. Kayda bakınca başka çıktı: resmi zaten görsel model okumuştu. Sorun iki yerdeydi:

- **Soru hiçbir metne benzemiyor.** "Bu resmi açıkla" resmin yazısıyla eşleşmez, arama eşiğinde elenir. Okuma ne kadar iyi olursa olsun değişmez.
- **Okunan başlık kayboluyordu.** Altında metin olmayan başlık dizine girmiyordu; afişte yazının çoğu başlıktır.

| Seçenek | Değerlendirme |
|---|---|
| Yüklerken betimleme üretmek, iki okumayı birleştirmek, küçük yazıyı büyütüp yeniden okumak | İlk planım buydu. Çok parçalı ve her yüklemede ücretli; betimleme sorulacak soruyu bilmez |
| Open WebUI gibi resmi her soruda modele göndermek | En basiti. Ama yazılı resimde (servis formu) alıntılı cevap kaybolur, her soruda yaklaşık 2.300 token gider |
| **Önce ara, cevap yoksa resme sor** | Alıntılı cevap korunur, resim yalnızca gerekince gider. Bedeli: bu cevap alıntıyla doğrulanamaz |

**Karar:** Üçüncü yol. "Gösterilen her cümle doğrulanmıştır" sözünün ilk istisnası bu; o yüzden ayrı bir cevap türü oldu. Kural iki modu dışarıdan sarıyor, modların kodu değişmedi. `runner` dosyaları yalnızca okuyabiliyor.

Aynı turda PDF içindeki resimlerin yazısı da dizine alındı: OCR onu zaten okuyordu, biz atıyorduk.

**Testlerin göremediği iki hata gerçek modelle çıktı.** Resim ekliyken "Türkiye'nin başkenti?" sorusuna "Ankara" dedi; yazısız bir çizimi okurken de "Bangladesh bayrağı" yazdı ve bu, belgede yazıyormuş gibi alıntılandı. İki prompt'u değiştirdim, sonuçlar [TESTING](TESTING.md#resme-soru-sormak-27-aralık-2026) içinde. **Ders:** Sahte modelle geçen test, istemin işe yaradığını göstermez.

**Eski belgeler:** `reindex` ölçüm için bilerek başka ayarla işlenmiş belgeleri de yenilerdi. Yalnızca iki örnek kullanıcının 6 belgesini yeniledim. Birinde, eski ayrıştırıcıdan kalan görünmez talimat hâlâ dizindeydi; o da temizlendi.

### Aynı gün: "neden arama yapıyor?"

Aynı resme aynı soruyu iki kez sordum. İlkinde doğru cevap verdi, ikincisinde "yalnızca RAKET REHBERİ başlığını içeriyor" dedi. Ekranda da "Belgelerde aranıyor" yazıyordu; öteki belgelerime de bakıyor sandım. Kayıt başka şey gösterdi:

- **Öteki belgelere bakılmamıştı.** Arama yalnızca `kapak.png` içindeydi, yazı yanıltıyordu. Artık "Sohbete eklenen belgede aranıyor" ya da "Tüm belgelerinde ve ortak belgelerde aranıyor" yazıyor.
- **Soru değiştirilmişti.** Takip sorusunu düzenleyen adım "bu resimde ne yazıyor" sorusunu önceki cevaba bakıp "RAKET REHBERİ belgesinde spaghetti raketle ilgili ne yazıyor?" yapmış. Yarım bir cevap çıkınca resme hiç bakılmamış.

**Karar değişti:** Sohbette yalnızca OCR'ın okuyamadığı resimler varsa arama yapılmıyor; soru, kullanıcının kendi sözüyle doğrudan resme gidiyor. Ayrımı yeni bir kural değil, yükleme sırasında zaten kaydedilen bilgi yapıyor: sayfayı OCR mı okudu, görsel model mi? Görsel modelin okuduğu resimde alıntı da aynı modelin okumasına dayanıyor, yani önce aramak ek bir denetim sağlamıyordu. Servis formu gibi taranmış belgeler eskisi gibi alıntılı cevaplanıyor.

**Bedeli de vardı.** Her soru önce resme gidince konu dışı sorularda "Ankara" yeniden sızdı. Modelin dayanak alanına "Hayır" yazıp cevabı yine de verdiğini gördüm. Sınırı sorunun yanına yazdım, dayanağı "yok" diyen cevabı da sunucu atıyor. Bir kez de Türkçe soruya İngilizce cevap geldi; dili artık sunucu söylüyor. O hatayı ölçümde yeniden üretemedim, yani düzeltmenin payını bilmiyorum.

**Not sadeleşti.** Resme bakıldığı, cevabın üstündeki adımlarda zaten yazıyor; aynı şeyi cevabın altında yineleyen "alıntıyla doğrulanmadı" notunu kaldırdım. Sınırı duruyor: resimdeki küçük yazı yanlış okunabiliyor ([TESTING](TESTING.md#resme-soru-sormak-27-aralık-2026)).

**Bekleme görünür oldu.** Belge işlenirken sorulan soru zaten sırada bekliyordu, ama yalnızca düz bir yazı vardı. Artık belge adının ve sorunun yanında dönen işaret var.

### Ek, kutuda kalınca yeniden gönderiliyor gibi duruyordu

Belge ekleyip soru sorunca ek, soru kutusunda kalıyordu; her soruda yeniden yükleniyormuş gibi görünüyordu. Open WebUI eki sorunun üstüne taşıyor, belge de sohbette geçerli kalıyor. Bizde arama zaten öyle çalışıyordu, yalnızca gösterim yanlıştı.

**Karar:** Ek artık sorusunun üstünde duruyor. Open WebUI sohbetin belgelerini ayrı bir panelde tutuyor; ben kutunun altındaki "Sohbetteki 2 belgede aranır" yazısına bağladım, çünkü burada cevabın hangi belgelerden geldiği ürünün asıl sözü. Her soruya onunla eklenen belgelerin adı yazılıyor. Eski sorularda bu bilgi yok; o sohbetlerde belge yalnızca listede görünüyor.

### Aynı gün: isimle giriş

Deneyecek kişi betiğin bir kez yazdığı rastgele parolayla uğraşmaz. Artık kullanıcı adına da parolaya da ismini yazan giriyor; hesabı ilk girişte açılıyor. Giriş ekranında kısa bir not bunu söylüyor, kurulum betiği de örnek kullanıcı açmıyor.

**Bedeli:** İsmi bilen o hesaba girer, aynı ismi yazan iki kişi aynı belgeleri görür. Örnek gösterim için kabul ettim, gerçek kullanım için uygun değil. Elle oluşturulmuş, gerçek parolalı hesaplara isimle girilemiyor.

### Aynı gün: depoyu başkasının gözüyle kurmak

Depoyu boş bir klasöre alıp belgelerdeki komutları sırayla çalıştırdım: testler, geliştirme sunucusu, model indirme ve bütün servislerle kurulum. Kurulumda örnek ayarı değil, kendi modelini bağlayan birinin yolunu izledim. Denemeden çıkan düzeltmeler:

| Önce | Şimdi |
|---|---|
| Betik yalnızca anahtar soruyordu, adres örnek ayarda kalıyordu | Adres, model adı ve anahtar birlikte soruluyor; Enter örnek ayarı bırakıyor |
| `localhost` yazınca kapsayıcı kendi içine bakıyordu | Çıkış servisi `localhost`'u bu bilgisayar sayıyor |
| Düşünen modeller için `.env`'e özel satır yazmak gerekiyordu | İstek reddedilince sırayla uyarlanıyor, kabul edilen hatırlanıyor. İlk istek değişmedi, ölçümler geçerli |
| `.env`'i elle hazırlayan Mac kullanıcısı x86 arama görüntüsünü alıyordu | İşlemciye her açılışta bakılıyor |
| Aynı bilgisayardaki ikinci kurulumun adı yalnızca ilk komutta geçerliydi | Ad `.env`'e yazılıyor |
| Arayüzün türleri API'den geri kalabiliyordu | CI türleri yeniden üretip farkı denetliyor |

Kurulumu, OpenAI'nin kurallarını taklit eden bir sunucuyla denedim: anahtar istiyor, düşünme açıkken `temperature` ve aracı reddediyor. Belge yükleme ve iki mod da çalıştı.

**Ölçümler başkasının kurulumunda da geçerli mi?** Betiğin indirdiği modelleri ölçümde kullandıklarımla karşılaştırdım: ağırlıklar aynı, 5.509 metnin hepsi aynı bölünüyor, denenen vektörler ve puanlar aynı.

**Kurulum küçüldü.** Kullanılmayan kütüphane, araç ve model sürümleri çıktı: worker 3,1 GB'tan 2,8 GB'a, modeller 1,8 GB'tan 1,5 GB'a indi. Dört zor belgeyi eski ve yeni imajla okutup karşılaştırdım; çıktı bire bir aynı.

**README kısaldı.** Kuran kişinin işine yarayan adımlar kaldı; ayarlar, testler ve ölçüm `docs/` altında.

## Baştan başlasam neyi farklı yapardım?

**MVP'de farklı yapardım:**

- **Büyük bir belge arşiviyle başlardım.** 13 belgede bütün ayarlar aynı sonucu verdi; fark ancak 150 belge daha ekleyince göründü.
- **Sorgu üretmeyi ve daha büyük embedding modellerini binlerce belgelik bir arşivde denerdim.** Open WebUI'da da olan sorgu üretmeyi (RAG query generation) yalnızca takip sorularında kullanıyorum, çünkü 163 belgede belirgin bir fark görmedim. Embedding modelini ise yayımlanmış puana bakarak seçtim, kendi belgelerimde karşılaştırmadım.
- **Erkenden pilot bir gruba açardım.** Soruları da belgeleri de kendim hazırladım. 10 bin kişiye sunduğum Open WebUI'daki deneyimim bu boşluğu kısmen kapatıyor.

**MVP'den sonra eklerdim:**

- **Kurumun bilgisini grafla göstermek: GraphRAG, ontoloji, DeepWiki yaklaşımı.** [DeepWiki](https://docs.devin.ai/work-with-devin/deepwiki) kod depolarından, kaynağına bağlı wiki sayfaları ve şemalar üretiyor. Benzerini kurum belgeleri için bir bilgi grafı üzerinde kurmak isterdim: hangi parça hangi sözleşmede, hangi tutanakta geçiyor? Bu demo için büyük kalacağından GraphRAG'i [başta elemiştim](#karar-2-hangi-rag). Beni en çok uğraştıran hata da, muayene edilen parçaya başka bir sözleşmenin fiyatını bağlamak, bu tür bir ilişkiyle azalabilirdi.
- **Departman bazlı yetkilendirme.** Nedeni yalnızca güvenlik değil, doğruluk. Bugün ortak belgeler tek liste ve liste büyüdükçe arama yanlış belgeye kayabiliyor: 163 belgede kanıta giren doğru bölüm 57'den 46'ya indi (59 üzerinden). Arama kişinin departmanına ve yetkisine göre daralınca kontrolün kolaylaşmasını, sonucun da daha doğru olmasını beklerim; bunu ölçmedim. Kurumsal oturum açma (LDAP, OIDC) da bunun parçası. Ayrıntısı: [ortak belgeler](docs/ortak-belgeler.md).
- **Sıralama modelini ekran kartında çalıştırmak.** 50 kişilik yük denemesinde darboğaz oydu.

## Zaman dökümü

| İş | Saat |
|---|---|
| Araştırma, tasarım, arayüz taslağı | 1,5 |
| Kodun ilk çalışan sürümü | 3,5 |
| Kod incelemesi, son ölçüm, yük denemesi | 3 |
| Sohbet, güvenlik, İngilizce ölçüm | 4 |
| Değerlendirme, düzeltmeler, kurulum, resme soru | 5 |
| **Toplam** | **17** |

Saatler Claude Code oturum kayıtlarından, yaklaşık. Kodu, onayladığım plana göre Claude Code yazdı; yönü, kararları ve neyin düzeltileceğini ben belirledim.
