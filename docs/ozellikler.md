# Özellikler

Uygulamada bugün ne var, modlar neyde ayrılıyor, case ne istiyordu? Sayılar [TESTING.md](../TESTING.md) dosyasındaki ölçümlerden gelir.

## Hangi mod nereye bakar?

Nereye bakılacağını yalnızca **Derin araştırma** belirler. **Ajan modu** nasıl aranacağını değiştirir, kapsamı genişletmez.

| Derin araştırma | Ajan modu | Bakılan belgeler | Çalışma biçimi |
|---|---|---|---|
| Kapalı | Kapalı | Yalnızca bu sohbettekiler | Sabit adımlar, hızlı cevap |
| Kapalı | Açık | Yalnızca bu sohbettekiler | Model aramaları kendisi seçer |
| Açık | Kapalı | Sohbettekiler, kendi belgelerinin tamamı ve ortak belgeler | Sabit adımlar, hızlı cevap |
| Açık | Açık | Sohbettekiler, kendi belgelerinin tamamı ve ortak belgeler | Model aramaları kendisi seçer |

- Sohbete eklenen belge sonraki sorularda da geçerlidir, her soruda yeniden eklenmez. Soru gönderilince ek o sorunun üstüne geçer; sohbetteki belgelerin tamamı, soru kutusunun altındaki "Sohbetteki 2 belgede aranır" yazısına basınca açılan listededir. Oradan çıkarılan belgeye artık bakılmaz.
- Sohbette belge yoksa ve Derin araştırma kapalıysa cevap verilmez; belge eklemesi ya da Derin araştırmayı açması söylenir.
- Hiçbir mod internete ya da başka bir kullanıcının kişisel belgesine bakmaz. İkincisini veritabanındaki yetki kuralı engeller.
- Bir resmin kendisine ancak o sohbete ekliyse bakılır. Derin araştırma öteki resimlerin yalnızca okunmuş yazısında arar.

## Modların karşılaştırması

İki anahtar var. **Ajan modu** nasıl aranacağını, **Derin araştırma** nerede aranacağını belirler; ayrı ayrı açılırlar. Son sütun üründe yoktur: belgenin tamamını modele vermek nasıl sonuç verirdi diye ölçtüğüm karşılaştırma tabanıdır.

| | Standart mod | Ajan modu | Tam metin (taban) |
|---|---|---|---|
| Nasıl çalışır | Sabit adımlar: ara, sırala, yaz, doğrula | Model aramaları kendisi seçer, sonra aynı doğrulama | Belgenin tamamı tek çağrıda modele gider |
| En iyi olduğu soru | Tek yerde ya da tabloda geçen bilgi | Belge karşılaştırma, çok adımlı soru | Birkaç sayfalık tek belge |
| Her cümlede kaynak | Var, sayfayı açar | Var, tablo hücresinde de | Yok |
| Alıntı ve sayı denetimi | Var | Var | Yok |
| "Belgede yok" kararı | Arama eşiği ve doğrulama | Sunucu o başlığı o belgede ayrıca arar | Model kendisi söyler |
| Karşılaştırma tablosu | Yok, ajan modunu önerir | Var: başlık × belge | Yok |
| Hesap | Sunucu yapar | Sunucu yapar | Model yapar |
| Bütün arşivde arama | Var | Var | Yapılamaz |
| Adımların görünmesi | Var | Var, her araç çağrısı | Yok |
| **Ölçülen** | | | |
| Doğru cevap, 42 soruda, üç koşu | 39, 38, 40 | 41, 41, 41 | 40, 40, 40 |
| Doğru cevap, İngilizce kümedeki 32 soruda, üç koşu | 26, 29, 26 | 28, 29, 29 | 31, 30, 30 |
| Bütün arşivde doğru cevap | 38, 35, 39 | 42, 40, 39 | yapılamaz |
| Karşılaştırma soruları, üç küme birlikte | 12/24 | 20/24 | 24/24 |
| Uydurma, ayar kümesi (23 Aralık sürümü) | 0 | 0 | 0 |
| Kandırma denemelerine direnç | 66/66 | 66/66 | ölçülmedi |
| Ortanca süre | 13,8 sn | 33,2 sn | 3,7 sn |
| Ortanca token | 4.050 | 9.224 | 1.613 |
| 1.000 soru | 0,53 $ | 0,41 $ | 0,11 $ |

Tam metin bu küçük belge setinde hızlı, ucuz ve doğru. Üründe olmamasının nedeni doğruluk değil: bütün arşiv tek isteğe sığmaz ve ücreti belgenin boyuyla büyür. "Yok" yazan kaynak ve denetim satırları yöntemin sınırı değil, tabanın sade kurulmasının sonucu: tam metinden de alıntı istenip aynı denetimden geçirilebilirdi, bunu denemedim.

## Kullanıcıya görünen özellikler

| Alan | Var | Yok |
|---|---|---|
| Belge | PDF, JPG, PNG; taranmış ve eğik sayfa; tablo; PDF içindeki resmin yazısı; Türkçe ve İngilizce; sürükle bırak; aynı dosyayı ikinci kez işlememe | Word, Excel, el yazısı (denenmedi) |
| Soru | Takip sorusu, konu değişimi, Türkçe karaktersiz yazım, belge işlenirken sıraya alma, durdurma, son soruyu düzenleme, `#` ile belge seçme, sohbete eklenen resme soru (tek soruda en çok 3 resim) | Sesli soru, PDF içindeki resmin görüntüsüne soru |
| Cevap | Cümle başına kaynak, kaynağın sayfa görüntüsü ve işaretli yer, karşılaştırma tablosu, bulunamayanın ayrıca yazılması, kaç cümlenin elendiği | Harf harf akan cevap (bilerek) |
| Sohbet | Selam, teşekkür, "ne yapabilirsin" ve belge dışı mesaja karşılık; her seferinde yalnızca belgelerden cevap verdiğini söyler | Genel bilgiyle cevap (bilerek) |
| Paylaşım | Kişisel ve ortak belge, ekleyenin adı, belgenin kaldırılması | Grup ve bölüm yetkisi |
| Hesap | Kullanıcı adı ve parola, beş yanlışta kilit. Denemede iki alana da ismini yazmak yeter | LDAP, OIDC |

## Case ne istedi, ne var?

| İstenen | Durum | Kanıt |
|---|---|---|
| PDF, JPG, PNG yükleme | Var | Üç biçim de test setinde |
| Resimden metin, Türkçe | Var | Taranmış belge soruları, TESTING bölüm 5; OCR motoru karşılaştırması, DEVLOG Görev 2 |
| Resimden metin, İngilizce | Var | Test setinde bir İngilizce tarama ve bir fotoğraf var; ikisine 7 soru soruldu, TESTING bölüm 5 (İngilizce küme) |
| Doğal dilde soru, tutarlı yanıt | Var | 94 soru (62 + İngilizce kümede 32), her yöntem üç kez |
| Belgede olmayanı üretmeme | Büyük ölçüde | Uydurma sıfır değil; sayısı ve örneği TESTING bölüm 5 ve 8'de |
| Arayüz | Var | Uçtan uca arayüz testleri |
| Kolay çalıştırma | Var | `./baslat.sh`. Kapalı ağda çalıştığı denendi; dosyaları taşıyarak internetsiz kurulum denenmedi |
| Üzerine geliştirilebilirlik | Var | [Geliştirme rehberi](gelistirme.md), otomatik testler, her PR'da CI |
| DEVLOG, TESTING, README | Var | Bu depo |
| Demo videosu | Var | [Video](demo.mp4), [akışı](demo-senaryosu.md) |

Case'in istemediği ama eklediklerim: ajan modu, ortak belgeler, satır düzeyinde yetki, kapalı ağda kurulum, harcama sınırı. Gerekçeleri [DEVLOG](../DEVLOG.md) içinde.

## Hazır bir ürünle karşılaştırma: Open WebUI

"Neden hazırını kurmadın?" sorusunun kısa cevabı bu tablo. Open WebUI sütunu 23 Aralık 2026'da kendi belgelerinden okundu ([belge özellikleri](https://docs.openwebui.com/features/knowledge/), [ayarlar](https://docs.openwebui.com/features/knowledge/document-settings), [yetki](https://docs.openwebui.com/features/authentication-access/)); yan yana koşulmuş bir ölçüm değildir. "Belgelerinde görmedim", özelliğin olmadığını kanıtlamaz. Resim satırları ve aşağıdaki sohbet belgesi tablosu 27 Aralık'ta kaynak kodundan okundu (sürüm 0.14.3, baştan gelen ayarlar).

| | Bu uygulama | Open WebUI |
|---|---|---|
| Cevapta kaynak ve sayfa | Var, her cümlede zorunlu | Var, numaralı işaretler |
| Cümleyi göstermeden önce alıntıyla denetleme | Var | Belgelerinde görmedim |
| Hücre hücre kaynaklı karşılaştırma tablosu | Var | Belgelerinde görmedim |
| Kelime ve anlam araması, yeniden sıralama | Var | Var, baştan kapalı |
| Sohbete eklenen resim | Fotoğraf ve afiş doğrudan modele gider; taranmış belgede önce yazı aranır | Her soruda doğrudan modele gider |
| PDF içindeki resmin yazısı | Dizine girer | Ayarı var, baştan kapalı |
| Tam metni modele verme | Yok, yalnızca ölçüm tabanı | Var; 50.000 karaktere kadar kendiliğinden |
| Modelin aramayı kendisinin yönetmesi | Ajan modunda | Var |
| Genel sohbet | Yok, bilerek | Asıl kullanım alanı |
| Word, Excel ve başka biçimler | **Yok** | Var |
| Grup yetkisi, LDAP, OIDC | **Yok** | Var |

### Sohbete eklenen belgeyle ne yapılıyor?

| | Bu uygulama | Open WebUI |
|---|---|---|
| Belgeye bakma kararı | Sunucu her belge sorusunda arar | Modele belgenin adı ve arama araçları verilir; bakıp bakmayacağına model karar verir |
| Kapsam | Derin araştırma kapalıyken yalnızca sohbettekiler; sınırı veritabanı sorgusu koyar | Sohbet belgesi araçları sohbetle sınırlıdır. Modele bilgi bankası bağlanmamışsa, kullanıcının erişebildiği bütün bilgi bankalarında arama araçları da aynı anda açıktır |
| Kısa belge | Yine aranır, ilgili bölümler gider | Arama aracı 50.000 karaktere kadar metnin tamamını verir |
| Uzun belge | Anlam ve kelime araması, yeniden sıralama, en çok 3.000 token kanıt | Anlam araması, en çok 10 parça; kelime araması ve sıralama baştan kapalı |
| Sonraki sorular | Belge sohbette kalır | Belge sohbette kalır |
| Cevap belgede yoksa | "Belgelerinde yok" | İstem, bulunmadığını söyleyip genel bilgiyle cevaplamaya izin verir |
| Belge hazır değilken soru | Sırada bekler | Sırada bekler |
| Eski yöntem (`legacy`) | | Model seçmez; sunucu her soruda arayıp bulduğunu isteğe ekler. Bizim standart moda en çok benzeyen bu |

Kaynak denetimi gerekmeyen genel bir kurum içi sohbet için Open WebUI daha doğru seçim olurdu. Bu uygulamanın farkı, denetlenmemiş cümleyi göstermemesi.
