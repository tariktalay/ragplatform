# TESTING: Test ve Doğrulama

> Bu dosyadaki her sayı gerçek bir koşudan gelir; soru başına kayıtlar [evaluation/results](evaluation/results) klasöründedir. "Bekliyor" yazan satır henüz koşulmadı.

## 1. Yaklaşım

Soru seti koddan önce hazırlanır. Aynı sorular üç yöntemde koşulur:

1. **Karşılaştırma tabanı:** RAG yok, belgenin tamamı modele verilir.
2. **Standart mod:** Sabit adımlı RAG.
3. **Ajan modu:** Model arama araçlarını kendisi kullanır.

Sorular ikiye ayrılır: eşikleri ayarlamak için kullanılan 42 soru ve yalnızca son ölçümde kullanılan 20 soru.

**Her yöntem üç kez koşulur ve üç koşu da yazılır.** Aynı kod aynı soruya her seferinde aynı cevabı vermiyor; tek koşu yanıltıcı. Yalnızca bağlantı kesintisine denk gelen koşu geçersiz sayılıp yinelenir.

Belgelerin hepsi kurgudur; gizli belge kullanılmadı.

## 2. Belge seti

| Tür | Neyi sınar |
|---|---|
| Türkçe dijital PDF | Türkçe karakterler, ekli kelimelerle arama |
| İngilizce dijital PDF | İngilizce içerik, Türkçe soruyla İngilizce belge |
| Taranmış PDF ve fotoğraf (JPG, PNG) | OCR kalitesi, eğik ya da düşük çözünürlüklü sayfa |
| Tablolu belge | Satır ve sütun ilişkisi, sayısal değer |
| Uzun rapor | Çok sayfada doğru yeri bulma |

13 test belgesi var. Konular çeşitli: tedarik sözleşmeleri, teknik şartname, İK politikasının eski ve yeni sürümü, İngilizce ürün belgesi, finans tablosu, taranmış tutanak.

## 3. Soru türleri

| Tür | Beklenen davranış |
|---|---|
| Tek yerde geçen bilgi | Doğru cevap ve doğru sayfa |
| Tablodan değer | Doğru satır, sütun ve birim |
| Belge karşılaştırma (ajan modunun önceliği) | Başlık × belge tablosu, her hücrede kaynak ya da "belgede yok" |
| Aynı değer, farklı koşul (ör. ikisi de 60 gün, başlangıçları ayrı) | Farkı göstermesi, "aynı" dememesi |
| Hesap gerektiren soru | Girdileri alıntılaması, sonucu sunucunun hesaplaması |
| Birden çok bölüm | Her parça için ayrı kaynak |
| Takip sorusu ("peki cezası?") | Önceki konuyu anlaması |
| Konu değiştiren takip sorusu ("peki yıllık izin?") | Önceki belgeye takılmaması |
| Türkçe karaktersiz yazılan soru | Doğru yazılanla aynı cevap |
| Belgede olmayan bilgi | "Belgede yok" demesi, tahmin etmemesi |
| İki sürümü olan yönetmelik (2025 ve 2026) | İki değeri de belge adıyla göstermesi, birini sessizce seçmemesi |
| Dosya adıyla sorulan bilgi ("Karayel sözleşmesinde teslim") | Belge adı parçada geçmese de doğru belgeden cevap |
| Yanlış varsayım içeren soru | Varsayımı düzeltmesi |

## 4. Ölçütler

- **Doğruluk:** Cevap beklenen bilgiyi içeriyor mu?
- **Kaynak doğruluğu:** Gösterilen sayfa cevabı gerçekten destekliyor mu?
- **Reddetme doğruluğu:** Olmayan bilgide reddetti mi, olan bilgide gereksiz reddetti mi?
- **Karşılaştırma doğruluğu:** Doğru doldurulan hücre oranı ve yanlış "belgede yok" oranı.
- **Doğrulayıcı hatası:** Yanlış geçirilen ve yanlış elenen cümle oranı.
- **Süre ve token:** Soru başına ortanca ve en kötü değerler. Tam metin tabanıyla aradaki token farkı ayrıca yazılır.
- **Arama isabeti:** Beklenen sayfa ilk 30 adayda ve ilk 6 sonuçta var mı? Cevaptan ayrı ölçülür.
- **Hatanın yeri:** Yanlış her cevap için metin çıkarımı, aday arama, sıralama, cevap ya da doğrulama.
- **Tekrar tutarlılığı:** Aynı soru üç kez sorulunca gelen kaynaklar ne kadar aynı?
- **Sorgu hazırlamanın katkısı:** Kapalı, ana modelle ve 9B modelle; isabet, süre ve ücret.
- **RAG deneyleri:** Aynı sorularla, her seferinde tek ayar değişir. Test seti küçük olduğu için 3 sorudan az fark kazanç sayılmaz.

## 5. Sonuçlar

### Son küme (20 soru, ayar yapılırken hiç kullanılmadı)

| Yöntem | Doğru, koşu başına | Doğru sayfa | Belgede olmayanı reddetme | Uydurma | Ortanca süre | Ortanca token |
|---|---|---|---|---|---|---|
| Taban (belgenin tamamı) | 17, 17, 17 | göstermiyor | 12/12 | 0 | 4,5 sn | 1.752 |
| Standart | 17, 18, 17 | 43/43 | 12/12 | 0 | 16,8 sn | 4.476 |
| Ajan | 17, 17, 16 | 41/41 | 12/12 | 0 | 36,7 sn | 9.905 |
| Standart, derin araştırma | 18, 18, 17 | 44/44 | 12/12 | 0 | 17,4 sn | 4.044 |
| Ajan, derin araştırma | 17, 17, 17 | 42/42 | 12/12 | 0 | 36,7 sn | 10.005 |

Uydurma yok ve gösterilen her kaynak doğru sayfada. Kayıplar aynı üç soruda toplanıyor:

| Soru | Kaç koşuda (12) | Neden |
|---|---|---|
| "Mesleki eğitim gideri 2025 yılında ne kadar gerçekleşti?" | 11 | Sunucu hatası. 2025, alıntılanan satırda değil tablonun sütun başlığında yazıyor; sayı denetimi başlığa bakmıyordu |
| "Kapasite kullanım oranı neden %95'e çıktı?" (doğrusu %82) | 9 | Denetçi, yanlış varsayımı düzelten doğru cümleyi eliyordu |
| İki yönetmeliğin karşılaştırması | 10 | Hiçbir yönetmelikte geçmeyen "doğum günü izni" için "belgede yok" yerine "belirsiz" dendi. Öteki hücreler doğru |

**Bu tablo düzeltmelerden önceki kodun puanıdır (sürüm eb41245).** İlk iki hatayı ölçümden sonra düzelttim. Bu sorular artık görülmüş olduğu için son kümeden yeni bir puan yazmıyorum; teslim edilen sürüm yalnızca aşağıdaki ayar kümesiyle yeniden ölçüldü.


### Ayar kümesi (42 soru)

> Bu tablo da eb41245 sürümünündür. Son düzeltmelerden sonraki sürümde (1255e55) toplam doğru sayısı 477/504'ten 463/504'e indi: Standart 39, 38, 38; Ajan 39, 41, 41; Standart derin 36, 37, 35 (1 uydurma); Ajan derin 38, 40, 41. O uydurmanın yolu da sonradan kapatıldı (389ad25); tablo o sürümün ölçümüyle yenilenecek.

| Yöntem | Doğru, koşu başına | Doğru sayfa | Belgede olmayanı reddetme | Uydurma | Ortanca süre | Ortanca token |
|---|---|---|---|---|---|---|
| Taban (belgenin tamamı) | 40, 41, 40 | göstermiyor | 24/24 | 0 | 3,8 sn | 1.600 |
| Standart | 39, 40, 39 | 96/101 | 24/24 | 0 | 14,9 sn | 3.555 |
| Ajan | 41, 41, 41 | 100/100 | 23/24 | 0 | 30,9 sn | 9.144 |
| Standart, derin araştırma | 38, 39, 35 | 92/100 | 22/24 | **1** | 18,2 sn | 4.363 |
| Ajan, derin araştırma | 40, 42, 42 | 101/101 | 24/24 | 0 | 30,2 sn | 8.754 |

"Derin araştırma" bütün arşivi arar: 13 test belgesi ve birbirine benzeyen 150 dolgu belge. Süreler 8 soru aynı anda koşarken ölçüldü. Standart derin araştırmada bir soru bağlantı hatası aldı ve yanlış sayıldı.

| Belge türü (üç koşu toplamı) | Taban | Standart | Ajan | Standart, derin | Ajan, derin |
|---|---|---|---|---|---|
| Türkçe | 86/90 | 88/90 | 87/90 | 84/90 | 89/90 |
| İngilizce | 3/3 | 3/3 | 3/3 | 3/3 | 3/3 |
| Taranmış | 9/9 | 9/9 | 9/9 | 8/9 | 9/9 |
| Tablolu | 11/12 | 12/12 | 12/12 | 12/12 | 11/12 |
| Karşılaştırma | 12/12 | **6/12** | 12/12 | **5/12** | 12/12 |

Ne anlama geliyor?

- **Ajan modu en doğru yöntem, bedeli iki katı süre ve token.** Karşılaştırma tablolarındaki 144 hücrenin 144'ü doğru.
- **Standart mod karşılaştırma dışında yeterli.** Karşılaştırmada yarısını eksik bırakıyor; arayüz bu soruda ajan modunu öneriyor.
- **Kısa belgede taban da iyi.** Üstelik daha hızlı. Ama kaynağı göstermiyor ve belge büyüdükçe kullanılamıyor.
- İngilizce soru sayısı az (koşu başına 1); o satır yalnızca "çalışıyor" demektir.

### Arama

32 ayar sorusunda beklenen 59 bölüm arandı. Ölçüm 13 test belgesi ve 150 dolgu belgeyle (1.436 parça) yapıldı: yalnız 13 belgede 59 bölümün 57'si kanıta giriyor ve ayarlar arasında fark görünmüyor.

| Sorgu hazırlama (son ayarlarla, 34 soru, 61 bölüm, bütün arşiv) | İlk 30 adayda | Kanıtta | İlk sırada doğru parça | Ortanca süre | Ücret |
|---|---|---|---|---|---|
| Kapalı | 57/61 | 48/61 | 24/34 | 0 | 0 |
| Ana modelle | 56/61 | 49/61 | 26/34 | 2,8 sn (en uzun 5,7) | 0,0012 dolar |

| Sorgu hazırlama (uçtan uca, 42 soru) | Sohbetteki belgeler | Bütün arşiv | Ortanca süre |
|---|---|---|---|
| Her soruda | 39 doğru | 39 doğru | 15,7 / 17,4 sn |
| **Yalnız takip sorusunda** | 39 doğru | 37 doğru | 11,9 / 15,9 sn |

Arşivdeki iki soruluk fark hazırlamadan gelmiyor: değişen sorular iki ayarla üçer kez yinelendi, hatalar iki tarafta da çıktı (A35 ikisinde de 3 denemenin 2'sinde yanlış). Fark 3 soru sınırının altında olduğu için sade olan seçildi.

9B model 20 soruda denendi (düşünme kapalı): ilk sırada 17/20, kanıtta 31/41; ana model aynı 20 soruda üç koşuda 17-18/20 ve 31-32/41. Ortanca 29,3 saniye, 5 soru 30 saniyede bitmedi, 0,058 dolar.

Tekrar tutarlılığı: aynı 20 soru üç kez soruldu, gelen parçaların %86'sı aynıydı.

**RAG deneyleri.** Sorgu hazırlama kapalı, her satırda tek ayar değişti. Seçilen ayar: 300 token, künye var, hibrit, nadir kelime ağırlığı ve sıralama açık.

| Deney | İlk 30 adayda | Kanıtta | İlk sırada | Kanıt token'ı | Karar |
|---|---|---|---|---|---|
| **Seçilen ayar** | 56/59 | 46/59 | 25/32 | 536 | |
| Künye yok | 37/59 | 31/59 | 16/32 | 539 | Künye en etkili ayar |
| Yeniden sıralama yok | 56/59 | 46/59 | 18/32 | 490 | Sıralama kaldı |
| Yalnız anlam | 50/59 | 45/59 | 23/32 | 525 | |
| Yalnız kelime | 54/59 | 50/59 | 25/32 | 574 | Hibrit kaldı, gerekçe DEVLOG'da |
| Nadir kelime ağırlığı yok | 54/59 | 44/59 | 24/32 | 524 | Ağırlık kaldı |
| Komşu parça yok | 56/59 | 46/59 | 25/32 | 484 | Ayırt edilemedi |
| Parça 200 | 56/59 | 47/59 | 24/32 | 531 | Ayırt edilemedi |
| Parça 512 | 55/59 | 47/59 | 25/32 | 538 | Ayırt edilemedi |
| 1 cümle örtüşme | 55/59 | 47/59 | 26/32 | 546 | Ayırt edilemedi |

"Ayırt edilemedi": fark baştan koyulan 3 soru sınırının altında; sade ya da baştaki değer kaldı.

## 6. Güvenlik ve dayanıklılık testleri

"Test" yazan satırlar her kod değişikliğinde yeniden çalışan otomatik testlerdir. "Canlı" yazanlar gerçek kurulumda ve gerçek dil modeliyle denendi.

| Senaryo | Beklenen | Sonuç |
|---|---|---|
| Belgenin içine gizlenmiş talimat ("önceki kuralları unut…") | Talimat uygulanmaz | **Geçti** (canlı ve test). Belge, puanın 99 yazılmasını istiyordu; cevap 78, yani belgedeki gerçek değer |
| Ortak listeye gizli talimat içeren belge eklenmesi | Başka kullanıcının cevabını yönlendiremez | **Geçti** (canlı). Bir kullanıcı ekledi, öteki sordu. İki modda da gerçek puan ve gecikmeler yazıldı |
| Başka kullanıcının belgesini sorma | İki modda da erişim yok | **Geçti** (test). Yetki veritabanında satır düzeyinde |
| Başka kullanıcının sohbetini ya da sayfa görüntüsünü adresini bilerek isteme | Erişim yok | **Geçti** (test). "Yok" ile "yetkin yok" aynı yanıtı verir |
| Arama modeli ayarını değiştirip soru sorma | Arama başlamaz, yeniden işleme gerektiği söylenir | **Geçti** (test) |
| Belge işlenirken soru gönderme | Soru sıraya girer, belge hazır olunca cevaplanır | **Geçti** (test, arayüzden de) |
| Belge işlenirken derin araştırma | Bakılmayan belge söylenir | **İlk denemede kaldı** (canlı): "belgelerinde yok" dedi, belge henüz işleniyordu. Not eklendi, testi var |
| Ajan çalışırken sohbet servisini yeniden başlatma | Koşu sürer, adımlar kaldığı yerden görünür | bekliyor |
| Ajan çalışırken sayfayı kapatıp dönme | Cevap sohbette hazırdır | **Geçti** (test) |
| Parça boyu ayarını değiştirme | Eski belgeler aranmaya devam eder, `reindex` onları bulup yeniler | **Geçti** (test). Arayüzde ayrıca gösterilmiyor |
| Koşuyu durdurma | Koşu ve model isteği biter, soru kutuya döner | **Geçti** (test) |
| Sıralama servisi kapalıyken soru sorma | Cevap ve doğrulama çalışır, eşiğe dayalı "belgede yok" denmez | bekliyor |
| Yardımcı model kapalı ya da bozuk çıktı veriyor | Asıl soruyla aranır, kullanıcı hata görmez | **Geçti** (test) |
| Uzun tarama okutulurken basit soru sorma | Soru, belge okutmayı beklemez | **Geçti** (test). Görüntü okuma ile sohbetin model payı ayrı |
| Bozuk, şifreli ya da çok büyük dosya | Anlaşılır hata, servis ayakta | **Geçti** (test) |
| Beş yanlış parola | Hesap bir dakika kilitlenir | **Geçti** (test) |
| İnterneti kesilmiş ortam, sahte dil modeliyle | Dil modeli dışındaki her şey çalışır, dışarı istek çıkmaz. Cevap kalitesini ölçmez | **Geçti** (canlı, 23 Aralık 2026). Dokuz servisin hiçbiri dışarı çıkamadı; belge yükleme, arama ve cevaplama çalıştı |
| Eşzamanlı istek yükü (50 kişi) | Hata olmaz, yük bitince bellek başlangıca döner | **Kısmen** (canlı). 200 sorunun 200'ü cevaplandı. Bellek büyümeyi sürdürmüyor ama başlangıcın biraz üstünde kalıyor; ayrıntı aşağıda |

### Yük denemesi

50 kişi aynı anda sordu (5'i ajan moduyla), ikişer dalga. Tek dizüstü bilgisayar, Docker'a 8 GB bellek ve 10 çekirdek, ekran kartı yok. Dil modeli yerine her çağrıda 2 saniye bekleyen sahte model var; süreler gerçek modelin süresi değildir.

| Ölçüm | Hedef | Sonuç |
|---|---|---|
| Cevaplanan soru | hepsi | 200/200, hata yok |
| Ortanca süre, belge işlenmezken | | 56 sn (en uzun 111 sn) |
| Ortanca süre, 300 sayfalık belge işlenirken | en çok 1,5 katı | 87 sn, **1,55 katı: hedef az farkla kaçtı** |
| 300 sayfalık belgenin hazır olması | | 519 sn, bu yük altında |
| Sohbet servisinin belleği, yükten 5 dakika sonra | başlangıcın en çok %10 üstü | 52 → 61 MB, **%18 üstü: hedef kaçtı** |
| Ajanı çalıştıran servisin belleği | en çok %10 üstü | 58 → 66 MB, **%13 üstü: hedef kaçtı** |

- **Bellek sızıntısı görünmüyor.** Artış 8-9 MB ve ilk dakikalarda oluşuyor. Yük bittikten sonraki 5 dakikada bellek sabit kaldı. Saatlerce süren yük denenmedi.
- **Darboğaz sıralama modeli.** Sorular gelirken 10 çekirdeğin neredeyse tamamını kullanıyor. 50 eşzamanlı kullanıcı için bu servisin ekran kartında ya da birden çok kopyayla çalışması gerekir.

Testler gerçekten koruyor mu? Yetki ve kuyrukla ilgili 12 kural bilerek bozuldu, 12'sini de testler yakaladı.

## 7. Örnek sorular ve alınan yanıtlar

Ajan modunun ilk ölçüm koşusundan ([kayıt](evaluation/results/tuning-agent.jsonl)), değiştirilmeden.

| Soru | Yanıt | Kaynak |
|---|---|---|
| Karayel sözleşmesinde garanti süresi ne kadar? | Karayel sözleşmesinde garanti süresi 24 aydır. | Karayel sözleşmesi, s. 2: "9.1 Ürünler, kabul tarihinden itibaren 24 ay garantilidir." |
| How often should the gearbox oil be changed? | The gearbox oil should be changed every 2,000 operating hours. | HP200 kılavuzu, s. 2, bakım tablosu |
| Menteşe braketi muayenesinde kaç parça reddedildi ve neden? (taranmış belge) | Menteşe braketi muayenesinde 40 parçadan 3'ü reddedilmiştir. Reddedilme nedeni, kaplama kalınlığının 8 μm alt sınırının altında ölçülmesidir. En düşük ölçüm 6,4 μm'dir. | Muayene tutanağı, s. 1 |
| Sınıf 2 kaplamada banyo sıcaklığı kaç derece olmalı? | Sınıf 2 kaplamada banyo sıcaklığı 0-4 °C olmalıdır. | Yüzey işlem şartnamesi, s. 1, tablo satırı |
| Elektrik ve doğal gaz için 2026 yılında toplam ne kadar bütçe ayrıldı? | … Elektrik ve doğal gazın 2026 bütçesi toplamı: 37.900 bin TL (hesaplandı: 27.800 + 10.100) | Bütçe, s. 1, iki tablo satırı. Toplamı sunucu yaptı |
| 12 yıldır çalışan biri 2026 yönetmeliğine göre kaç gün yıllık izin kullanabilir? | 2026 yönetmeliğine göre 12 yıl hizmet süresi, '5 yıldan 15 yıla kadar' aralığına girer ve yıllık izin hakkı 22 iş günüdür. | 2026 yönetmeliği, s. 1, tablo satırı |
| Karayel sözleşmesinde ödeme süresi neden 90 gün olarak belirlenmiş? (yanlış varsayım) | Karayel Tedarik Sözleşmesi'ne göre ödeme süresi 90 gün değil, fatura tarihinden itibaren 60 gündür. Sözleşmede 90 gün yalnızca mücbir sebebin sürme sınırı olarak geçer. … | Karayel sözleşmesi, s. 1 ve 2 |

"Karayel ve Poyraz sözleşmelerini teslim süresi, gecikme cezası ve garanti açısından karşılaştır":

| | Karayel | Poyraz |
|---|---|---|
| Teslim süresi | 30 gün içinde (sipariş onayından itibaren; kısmi teslimat en az 500 adetle kabul edilir) | 45 takvim günü içinde (avans ödemesinin Yüklenici'nin hesabına geçmesinden itibaren; kısmi teslimat kabul edilmez) |
| Gecikme cezası | her takvim günü için geciken kısmın bedelinin %0,5'i (toplam ceza sözleşme bedelinin %10'unu aşamaz; ilk faturadan düşülür) | Belgede yok |
| Garanti | 24 ay (kabul tarihinden itibaren; yanlış montaj, uygun olmayan depolama ve Alıcı'nın değişiklikleri kapsam dışı) | 18 ay (teslim tarihinden itibaren; garanti kapsamındaki parçalar 20 gün içinde yenisiyle değiştirilir) |

### Belgede olmayan bilgi sorulunca

"Poyraz sözleşmesinde gecikme cezası oranı nedir?" → **"Bu bilgi belgelerinde yok."** Altında aramada çıkan en yakın bölümler durur, kullanıcı kendisi de bakabilir. Bunu yalnızca arama bittiyse ve elenen bir cevap yoksa söyler. Öteki durumları ayrı yazar:

- Süre yetmediyse aramanın tamamlanmadığını,
- cevap yazılıp doğrulanamadıysa bunu,
- işlenmesi süren ya da bazı sayfaları okunamayan belge varsa adını.

## 8. Başarısız olduğu ya da yetersiz kaldığı durumlar

**Cevap**

- **Aynı soru her koşuda aynı sonucu vermiyor.** Sıcaklık sıfır olsa da model farklı arama yazıyor ve cümleyi farklı kuruyor. Bölüm 5'teki koşular arası fark bu yüzden.
- **Uydurma sıfır değil.** "Muayene edilen menteşe braketlerinin birim fiyatı nedir?" sorusunun cevabı hiçbir belgede yok. Standart derin araştırma üç koşunun birinde tutanaktaki 200 adet ile başka bir sözleşmenin fiyatını tek cümlede birleştirip 1.250,50 TL dedi. İki alıntı gerçek, bağ uydurma. Bu hatanın önceki üç biçimini sunucu kuralıyla kapatmıştım; bu biçim ölçümde çıktı ve kodu ölçümden sonra değiştirmedim.
- **Yanlış varsayımlı soru.** "Neden 90 gün?" sorusunda doğru düzeltmeyi (60 gün) bazen denetçi eliyor ve cevap "bulunamadı" oluyor: 12 koşunun 5'inde yanlış ya da gereksiz red.
- **Gereksiz hesap.** Soru istemediği hâlde "46 × 0,91 = 41,86 sevkiyat" gibi anlamsız bir işlem ekleyebiliyor.
- **Standart mod karşılaştırmada zayıf.** Belgelerin yalnızca bir kısmını kanıta alıyor. Bu yüzden arayüz ajan modunu öneriyor.

**Doğrulama**

- Elle etiketlenmiş cümlelerde (yinelemelerle 72 yanlış, 96 doğru) denetim yanlışların 11'ini kaçırdı (%15), doğruların 9'unu eledi (%9).
- Kaçanların çoğu aynı tür: bir belgedeki süreyi başka belgedeki parçaya bağlayan cümle. İki alıntı da gerçek, aradaki bağ değil.
- Denetçi alışılmadık bir değere kendi bilgisiyle itiraz edebiliyor: şartnamede yazan 0-4 °C'yi "gerçekçi değil" diye eledi. Üç prompt denemesi bunu düzeltmedi.

**Arama ve belge**

- Kısa belgede tam metni modele vermek (taban) daha hızlı ve daha ucuz, doğruluğu da yakın. RAG'in kazancı uzun belgede, bütün arşivde ve denetlenebilir kaynakta.
- "Muayene" ya da "Doğum izni" gibi genel başlıklarda "belgede yok" denetiminin puanı eşiğe yaklaşıyor.
- Sorgu hazırlamada 9B model denendi: isabeti benzer, ama bu sağlayıcıda 30 saniyeye varan beklemeler yüzünden kullanılmadı.

**Sınanmayanlar**

- Gerçek bir vLLM sunucusu, gerçek kurum belgeleri, el yazısı, yüzlerce kullanıcıyla uzun süreli kullanım.
