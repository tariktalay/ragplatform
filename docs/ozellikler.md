# Özellikler

Uygulamada bugün ne var, modlar neyde ayrılıyor, case ne istiyordu? Sayılar [TESTING.md](../TESTING.md) dosyasındaki ölçümlerden gelir.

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
| Hesap | Kullanıcı adı ve parola, beş yanlışta kilit | LDAP, OIDC |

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
| Demo videosu | **Çekilecek** | [Senaryo](demo-senaryosu.md) |

Case'in istemediği ama eklediklerim: ajan modu, ortak belgeler, satır düzeyinde yetki, kapalı ağda kurulum, harcama sınırı. Gerekçeleri [DEVLOG](../DEVLOG.md) içinde.

## Hazır bir ürünle karşılaştırma: Open WebUI

"Neden hazırını kurmadın?" sorusunun kısa cevabı bu tablo. Open WebUI sütunu 23 Aralık 2026'da kendi belgelerinden okundu ([belge özellikleri](https://docs.openwebui.com/features/knowledge/), [ayarlar](https://docs.openwebui.com/features/knowledge/document-settings), [yetki](https://docs.openwebui.com/features/authentication-access/)); yan yana koşulmuş bir ölçüm değildir. "Belgelerinde görmedim", özelliğin olmadığını kanıtlamaz. Resim satırları 27 Aralık'ta kaynak kodundan okundu (sürüm 0.14.3).

| | Bu uygulama | Open WebUI |
|---|---|---|
| Cevapta kaynak ve sayfa | Var, her cümlede zorunlu | Var, numaralı işaretler |
| Cümleyi göstermeden önce alıntıyla denetleme | Var | Belgelerinde görmedim |
| Hücre hücre kaynaklı karşılaştırma tablosu | Var | Belgelerinde görmedim |
| Kelime ve anlam araması, yeniden sıralama | Var | Var, baştan kapalı |
| Sohbete eklenen resim | Önce yazısı aranır, cevap yoksa resim modele gider | Her soruda doğrudan modele gider |
| PDF içindeki resmin yazısı | Dizine girer | Ayarı var, baştan kapalı |
| Tam metni modele verme | Yok, yalnızca ölçüm tabanı | Var; 50.000 karaktere kadar kendiliğinden |
| Modelin aramayı kendisinin yönetmesi | Ajan modunda | Var |
| Genel sohbet | Yok, bilerek | Asıl kullanım alanı |
| Word, Excel ve başka biçimler | **Yok** | Var |
| Grup yetkisi, LDAP, OIDC | **Yok** | Var |

Kaynak denetimi gerekmeyen genel bir kurum içi sohbet için Open WebUI daha doğru seçim olurdu. Bu uygulamanın farkı, denetlenmemiş cümleyi göstermemesi.
