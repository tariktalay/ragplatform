# Demo senaryosu (yaklaşık 4 dakika)

Case, uygulamanın bir **müşteriye tanıtıldığı** 3-5 dakikalık bir video istiyor. Bu yüzden önce müşterinin derdi, sonra ürün, en sonda kazanç anlatılır. Teknik ayrıntı yalnızca güven sorusuna cevap verdiği yerde geçer. "Söylenecek" sütunu ezberlenmez, kendi sözlerinle söylenir.

## Çekimden önce

- `./baslat.sh` çalışmış (girişte iki alana da isim yazılır), tarayıcı 1280 piksel genişlikte.
- Can'ın hesabında `Izin_Yonetmeligi_2025.pdf` ve `Izin_Yonetmeligi_2026.pdf` ortak listede.
- Ayşe'nin hesabı boş; sözleşmeler ve tutanak ekranda yüklenecek.
- Bütün sorular çekimden önce bir kez sorulup cevapları görülmüş olsun.

## Akış

| Süre | Ekranda | Söylenecek |
|---|---|---|
| 0.00-0.30 | Klasörde sözleşmeler ve taranmış tutanak | "Satın almada çalıştığınızı düşünün. Tedarikçi teslimatı geciktirdi, cezası var mı? Cevap elinizdeki sözleşmelerden birinde, ama hangisinde ve hangi sayfada? Bugün belgeleri tek tek açıp okuyorsunuz. Size bunu soru sorarak yapmayı göstereceğim." |
| 0.30-1.00 | `Karayel`, `Poyraz` ve `Muayene_Tutanagi_Taranmis.pdf` sürüklenir. Beklerken "Karayel sözleşmesinde teslim süresi kaç gün?" gönderilir | "Belgeleri sürüklüyorum. Biri taranmış kâğıt, onu da okuyor. Hazır olmalarını beklemeden soruyu yazıyorum." |
| 1.00-1.30 | Cevap gelir, kaynak numarasına tıklanır, sayfada işaretli yer görünür | "30 gün. Ama bana inanmanız gerekmiyor: numaraya basınca cevabın alındığı satır sayfanın üstünde işaretli açılıyor." |
| 1.30-1.50 | "Peki gecikirse cezası ne?" | "Bir arkadaşınıza sorar gibi devam ediyorum, hangi sözleşmeden söz ettiğimi hatırlıyor." |
| 1.50-2.15 | "Poyraz sözleşmesinde gecikme cezası ne kadar?" | "En önemli yer burası. Poyraz sözleşmesinde böyle bir madde yok ve uygulama bunu açıkça söylüyor, bir oran uydurmuyor. Kendiniz de bakabilesiniz diye en yakın bölümleri gösteriyor." |
| 2.15-3.00 | Ajan modu açılır: "Bu iki sözleşmeyi teslim, garanti, ödeme ve ceza açısından karşılaştır" | "Şimdi elle yapması uzun süren bir iş isteyeceğim: iki sözleşmeyi madde madde karşılaştırmak. Ajan modu belgeleri kendisi araştırıyor, ne yaptığını adım adım görüyorsunuz. Sonuç bir tablo ve her hücrenin kaynağı var." |
| 3.00-3.25 | Yeni sohbet, Derin araştırma açık: "Yıllık izin sonraki yıla devrediyor mu?" | "Hangi belgeye bakacağımı bilmiyorsam erişebildiğim bütün belgelerde aratıyorum. Eski ve yeni yönetmeliği ayrı ayrı, adıyla gösteriyor." |
| 3.25-3.45 | Giriş ekranı ya da belge listesi | "Belgeleriniz kendi sunucunuzda kalabilir. Dışarı açılan tek bağlantı yapay zekâ modelidir, o da kurum içindeki bir modele çevrilebilir. Kullandığınız modele de sağlayıcıya da bağlı değilsiniz. Herkes yalnızca kendi yetkisi olan belgeyi görür." |
| 3.45-4.00 | Karşılaştırma tablosu yeniden | "Kısacası: aradığınız bilgi saniyeler içinde, kaynağıyla birlikte önünüzde. Belgede yoksa bunu da söylüyor. Teşekkürler." |

## Söylerken dikkat

- Bu videoda dışarıdaki bir model kullanılıyor ve belgeler kurgu. "Belgeleriniz dışarı çıkmıyor" denmez; "kurum içi modele çevrilebilir" denir.
- "Hiç yanılmaz" denmez. Ölçüm sonuçları sorulursa `TESTING.md` gösterilir.

Yedek: Model yavaş kalırsa ajan sorusu önceden sorulmuş sohbetten gösterilir ve bu söylenir.
