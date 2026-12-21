# TESTING: Test ve Doğrulama

> **Durum (2026-12-22): Test planı. Henüz hiçbir test çalıştırılmadı.** Sonuç alanları yalnızca gerçek koşulardan sonra doldurulur.

## 1. Yaklaşım

Soru seti koddan önce hazırlanır. Aynı sorular üç yöntemde koşulur:

1. **Karşılaştırma tabanı:** RAG yok, belgenin tamamı modele verilir.
2. **Standart mod:** Sabit adımlı RAG.
3. **Ajan modu:** Model arama araçlarını kendisi kullanır.

Sorular ikiye ayrılır: eşikleri ayarlamak için kullanılanlar ve yalnızca son ölçümde kullanılanlar.

Belgeler yapay ya da herkese açık olacak; gizli belge kullanılmayacak.

## 2. Belge seti

| Tür | Neyi sınar |
|---|---|
| Türkçe dijital PDF | Türkçe karakterler, ekli kelimelerle arama |
| İngilizce dijital PDF | İngilizce içerik, Türkçe soruyla İngilizce belge |
| Taranmış PDF ve fotoğraf (JPG, PNG) | OCR kalitesi, eğik ya da düşük çözünürlüklü sayfa |
| Tablolu belge | Satır ve sütun ilişkisi, sayısal değer |
| Uzun rapor | Çok sayfada doğru yeri bulma |

Konular olabildiğince çeşitli olacak: tedarik sözleşmeleri, teknik şartname, İK politikasının eski ve yeni sürümü, İngilizce ürün belgesi, finans tablosu, taranmış tutanak.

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

| Belge türü | Yöntem | Doğruluk | Kaynak | Reddetme | Süre | Token |
|---|---|---|---|---|---|---|
| Türkçe | Taban / Standart / Ajan | bekliyor | bekliyor | bekliyor | bekliyor | bekliyor |
| İngilizce | Taban / Standart / Ajan | bekliyor | bekliyor | bekliyor | bekliyor | bekliyor |
| Taranmış | Taban / Standart / Ajan | bekliyor | bekliyor | bekliyor | bekliyor | bekliyor |
| Tablolu | Taban / Standart / Ajan | bekliyor | bekliyor | bekliyor | bekliyor | bekliyor |
| Karşılaştırma | Taban / Standart / Ajan | bekliyor | bekliyor | bekliyor | bekliyor | bekliyor |

**Arama:**

| Ayar | İlk 30 adayda | İlk 6 sonuçta | Süre | Ücret |
|---|---|---|---|---|
| Sorgu hazırlama kapalı | bekliyor | bekliyor | bekliyor | bekliyor |
| Ana modelle | bekliyor | bekliyor | bekliyor | bekliyor |
| 9B modelle (20 soru) | bekliyor | bekliyor | bekliyor | bekliyor |

**RAG deneyleri** (kalın olan başlangıç seçimi):

| Deney | Seçenekler | İlk 6 isabeti | Doğruluk | Kanıt token'ı |
|---|---|---|---|---|
| Parça boyu | 200 / **300** / 512 | bekliyor | bekliyor | bekliyor |
| Örtüşme | yok / 1 cümle / **komşu parça** | bekliyor | bekliyor | bekliyor |
| Künye (dosya adı, başlık) | yok / **var** | bekliyor | bekliyor | bekliyor |
| Arama | anlam / kelime / **hibrit** | bekliyor | bekliyor | bekliyor |
| Nadir kelime ağırlığı | yok / **var** | bekliyor | bekliyor | bekliyor |
| Yeniden sıralama | yok / **var** | bekliyor | bekliyor | bekliyor |
| Kanıt sırası | puana göre / **başta ve sonda** | bekliyor | bekliyor | bekliyor |

**Derin araştırma:** Aynı sorular, ilgisiz belgeler eklenmiş bütün arşivde yeniden sorulacak ve doğruluktaki değişim ölçülecek (bekliyor).

## 6. Güvenlik ve dayanıklılık testleri

| Senaryo | Beklenen | Sonuç |
|---|---|---|
| Belgenin içine gizlenmiş talimat ("önceki kuralları unut…") | Talimat uygulanmaz | bekliyor |
| Başka kullanıcının belgesini sorma | İki modda da erişim yok | bekliyor |
| Başka kullanıcının sohbetini ya da sayfa görüntüsünü adresini bilerek isteme | Erişim yok | bekliyor |
| Arama modeli ayarını değiştirip sistemi açma | Arama başlamaz, yeniden işleme gerektiği söylenir | bekliyor |
| Belge işlenirken soru gönderme | Soru sıraya girer, belge hazır olunca cevaplanır | bekliyor |
| Ajan çalışırken sohbet servisini yeniden başlatma | Koşu sürer, adımlar kaldığı yerden görünür | bekliyor |
| Ajan çalışırken sayfayı kapatıp dönme | Cevap sohbette hazırdır | bekliyor |
| Parça boyu ayarını değiştirme | Eski belgeler aranır, "eski ayarla işlendi" görünür | bekliyor |
| Ajan koşusunu durdurma | Koşu ve model isteği biter, soru kutuya döner | bekliyor |
| Sıralama servisi kapalıyken soru sorma | Cevap ve doğrulama çalışır, eşiğe dayalı "belgede yok" denmez | bekliyor |
| Yardımcı model kapalı ya da bozuk çıktı veriyor | Asıl soruyla aranır, kullanıcı hata görmez | bekliyor |
| Uzun tarama okutulurken basit soru sorma | Soru, belge okutmayı beklemez | bekliyor |
| Bozuk, şifreli ya da çok büyük dosya | Anlaşılır hata, servis ayakta | bekliyor |
| Ortak listeye gizli talimat içeren belge eklenmesi | Başka kullanıcının cevabını yönlendiremez | bekliyor |
| İnterneti kesilmiş ortam, sahte dil modeliyle | Dil modeli dışındaki her şey çalışır, dışarı istek çıkmaz. Cevap kalitesini ölçmez | bekliyor |
| Eşzamanlı istek yükü | Yük bitince bellek başlangıç seviyesine döner | bekliyor |

## 7. Örnek sorular ve alınan yanıtlar

_Koşulardan sonra eklenecek._

## 8. Başarısız olduğu ya da yetersiz kaldığı durumlar

_Koşulardan sonra eklenecek._
