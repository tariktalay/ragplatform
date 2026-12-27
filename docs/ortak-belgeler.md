# Ortak belgeler çoğalınca doğruluk düşmez mi?

Kısa cevap: **Evet, önlem alınmazsa düşer.** Birbirine benzeyen belge arttıkça arama yanlış belgeyi getirmeye başlar. Kendi ölçümümde de gördüm. Bugünkü sistem bu etkiyi "Derin araştırma" ile sınırlıyor. Kurum ölçeğinde ise ortak listenin kendisini yönetmek gerekir.

Ortak belgeler case'in istediği bir şey değildi, ben ekledim. Bu yazı neyi ölçtüğümü, neyi okuduğumu ve neyi yalnızca önerdiğimi ayırıyor.

## Kullanıcı sayısı değil, aranan belge sayısı önemli

| Soru nerede aranıyor? | Ortak liste büyüyünce |
|---|---|
| Sohbete eklenen belgeler (varsayılan) | Aranan yer değişmez |
| `#` ile seçilen ortak belge | Aranan yer değişmez |
| "Derin araştırma": kendi belgelerim ve ortak belgeler | **Büyür, sorun buradadır** |

Başkasının kişisel belgesi hiçbir aramaya girmez; bunu veritabanının yetki kuralı sağlar. Yani 10 bin kullanıcının kişisel belgeleri birbirinin sonucunu bozmaz. Bozabilecek olan, herkesin gördüğü listedir.

## Ne ölçtüm?

Arşive, test belgelerine 150 benzer sözleşme ve talimat ekledim:

| | Dar alan | 163 belge |
|---|---|---|
| Kanıta giren gerekli bölüm | 57/59 (13 belge) | **46/59** |
| Doğru cevap, standart mod | 117/126 (sohbetteki belgeler) | 112/126 |
| Doğru cevap, ajan modu | 123/126 (sohbetteki belgeler) | 121/126 |
| Karşılaştırma, standart mod | 8/12 | **4/12** |
| Karşılaştırma, ajan modu | 12/12 | 11/12 |

- **Arama belirgin biçimde zorlanıyor.** Gerekli bölümlerin 11'i daha kanıta giremedi.
- **Toplam doğru cevap az değişti.** Fark, baştan koyduğum "koşu başına 3 soru" sınırının altında.
- **Asıl kayıp karşılaştırmada ve nedeni yanlış belge.** "İki sözleşmeyi karşılaştır" deyince standart mod arşivdeki ilgisiz sözleşmeleri alabiliyor. Aramayı önce doğru belgelerle sınırlayınca, üç kümedeki karşılaştırma sorularında doğru cevap 8/24'ten 13/24'e çıktı.

Bu ölçümün sınırları:

- 163 belgeden fazlasında doğruluğu ölçmedim. 30.000 parçaya kadar yalnızca **süreyi** ölçtüm (0,83 saniye).
- Dolgu belgeler kurgu ve tek tip.
- Doğru cevap satırlarında sorunun belgesi sohbete ekliydi ve ona sonuçlarda yer ayrılıyordu. Hiçbir belge eklemeden ortak listeden sormayı uçtan uca ölçmedim. [Yeni test kümesi](design/2026-12-25-gercek-test-kumesi.md) bunu iki gerçek belgeyle denemek için hazırlandı, henüz koşulmadı.
- Çok sayıda kullanıcının kişisel belgesi varken arama süresini ölçmedim.

Sayıların kaynağı [TESTING.md](../TESTING.md) bölüm 5 ve [DEVLOG.md](../DEVLOG.md) Görev 7.

## Başkaları ne bulmuş?

Bu çalışmaların yalnızca özetlerini okudum:

- [When More Documents Hurt RAG](https://arxiv.org/abs/2606.11350) (2026): Belge sayısı 54'ten 1.128'e çıkınca ilk 10 sonucun isabeti %63, cevabın bulunduğu belgeyi getirme oranı %23 düşmüş. Hem anlama hem kelimeye göre arama kullanıldığında da düşüş görülmüş. Belgeleri kesin duvarlarla ayırmayı güvenli bulmamışlar; ilgili alana **öncelik vermek** güvenli çıkmış.
- [The Curse of Dense Low-Dimensional Information Retrieval](https://arxiv.org/abs/2012.14210) (2020): Belge arttıkça anlama göre arama, kelimeye göre aramadan daha hızlı kötüleşiyor. Bu, iki aramayı birlikte tutma kararımı destekliyor.
- [AMAQA](https://arxiv.org/abs/2505.13557) (2025): Tarih ve kaynak gibi bilgiler kullanılınca doğruluk bir modelde 0,50'den 0,86'ya çıkmış. Veri Telegram mesajları ve otel yorumları; kurum belgesinde aynı kazancı beklemek doğru olmaz.

## Bugün ne var, ne yok?

**Var:**

- Varsayılan arama yalnızca sohbetteki belgelerde.
- "Derin araştırma"da sonuçların üçte biri, konuyla ilgiliyse, sohbete eklenen belgelere ayrılıyor.
- Her parçanın başında dosya adı ve başlık var. Ölçtüğüm en etkili ayar: kanıta giren bölüm 31'den 46'ya çıktı.
- Aynı belgenin kopyaları tek sayılıyor.
- Kaynakta belgeyi kimin eklediği yazıyor.

**Yok:**

- Ekip ya da birim ayrımı yok, ortak belgeyi herkes görür.
- Herkes ekleyebilir, onay yok.
- Sistem hangi sürümün geçerli olduğunu bilmiyor. Modele giden tarih belgenin tarihi değil, yüklendiği gün.
- Tür, tarih, birim ve gizlilik alanları veritabanında var ama boş; arama kullanmıyor.

## Kurum ölçeğinde ne yapardım?

Bunlar öneri, hiçbiri kurulmadı. Sıra, önce belge sayısını azaltmak, sonra aramayı iyileştirmek:

| Sıra | Önlem | Ne kazandırır? | Dayanak | Bedeli |
|---|---|---|---|---|
| 1 | **Ekip bazlı paylaşım.** Belge herkese değil, ilgili ekibe açılır | Kişinin aradığı liste küçülür, yetki de düzelir | Yargı | Yeni yetki kuralı ve ekip bilgisinin kurum dizininden gelmesi |
| 2 | **Herkese açık liste küçük kalır.** Yalnızca yetkili kişi ekler; her belgenin sahibi ve gözden geçirme tarihi olur | Yanlış, eski ve yinelenen belge azalır | Yargı | Birinin bu işi üstlenmesi |
| 3 | **Geçerli sürüm.** "Bu belge şunun yerini aldı" bilgisi tutulur; eski sürüm ancak sorulunca gelir | Eski kuralın cevap olarak verilmesi önlenir | Yargı; yeni kümede iki BDDK kararıyla sınanması planlandı | Yüklerken bir alan daha |
| 4 | **Belge bilgisiyle öncelik.** Tür, tarih ve birimi sistem önerir, ekleyen onaylar. Arama uygun belgeleri öne alır, ötekileri tümüyle elemez | Benzer belgeler birbirinden ayrılır | Birinci ve üçüncü çalışma | Yanlış bilgi yanlış öncelik verir; ölçmek gerekir |
| 5 | **Önce belge, sonra bölüm.** Arama önce doğru belgeleri seçer, sonra içlerinde arar | Yanlış belgeden gelen cevap azalır | Kendi ölçümüm: 8/24'ten 13/24'e | Belge yanlış seçilirse cevap hiç bulunmaz |
| 6 | **Sürekli ölçüm.** Sabit bir soru kümesi belge sayısı arttıkça yeniden koşulur | Düşüş kullanıcıdan önce görülür | Kendi ölçümüm: 13 belgede hiçbir ayar farkı görünmüyordu, 163'te göründü | Soru kümesini güncel tutmak |

Ekip ayrımının ilk faydası yetkidir. Doğruluğu ne kadar artıracağını ölçmeden söyleyemem: aynı ekibin belgeleri de birbirine çok benzeyebilir.

## Sorulursa kısa cevap

> Evet, ortak belge arttıkça doğruluk düşer; 13 belgeden 163'e çıkınca bunu aramada ölçtüm. Bu yüzden varsayılan arama yalnızca sohbetteki belgelerde, başkasının kişisel belgesi de aramaya hiç girmiyor. Kurum ölçeğinde önce listeyi küçültürdüm: ekip bazlı paylaşım, az sayıda ve onaylı genel belge, geçerli sürüm bilgisi. Sonra belge bilgisini aramada öncelik olarak kullanırdım. Bin belgenin üstünde ne olacağını ölçmedim, yayımlanmış çalışmalar belirgin düşüş gösteriyor.
