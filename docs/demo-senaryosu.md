# Demo senaryosu (yaklaşık 4 dakika)

Çekimden önce: `./baslat.sh` çalışmış, iki kullanıcının parolası elde, tarayıcı 1280 piksel genişlikte. Can'ın hesabında `Izin_Yonetmeligi_2025.pdf` ve `Izin_Yonetmeligi_2026.pdf` ortak listede olsun. Sözleşmeler ekranda yüklenecek.

| Süre | Ekranda | Söylenecek |
|---|---|---|
| 0.00-0.25 | Giriş, boş sohbet | Kurum içi belgelere soru soran bir uygulama. Dışarı açılan tek bağlantı dil modeli adresidir. Bu denemede dış bir model kullanıyorum, belgelerin hepsi kurgu; kurumda bu adres içerideki modele çevrilir ve belgeler kurumdan çıkmaz. |
| 0.25-1.00 | `Karayel` ve `Poyraz` sözleşmelerini ve `Muayene_Tutanagi_Taranmis.pdf` dosyasını sürükle. Beklerken soruyu yazıp gönder: "Karayel sözleşmesinde teslim süresi kaç gün?" | Üçüncü belge tarama, metni yok; sayfayı OCR okuyor. Belge hazır olmadan soru sorabiliyorum, sıraya giriyor. |
| 1.00-1.30 | Cevap gelir, kaynak numarasına tıkla, sayfa görüntüsünde işaretli yer görünür | Her cümle belgeden bir alıntıya bağlı. Sunucu alıntının belgede gerçekten geçtiğini ve sayıların tuttuğunu denetliyor. |
| 1.30-1.50 | "Peki gecikirse cezası ne?" | Takip sorusunu önceki konuşmayla birlikte anlıyor. |
| 1.50-2.15 | "Poyraz sözleşmesinde gecikme cezası ne kadar?" | Bu bilgi belgede yok. Uydurmuyor, en yakın bölümleri gösteriyor. |
| 2.15-3.10 | Ajan modunu aç: "Bu iki sözleşmeyi teslim, garanti, ödeme ve ceza açısından karşılaştır" | Ajan aramaları kendisi seçiyor, adımları görünüyor. Tablodaki her hücrenin kaynağı var. "Belgede yok" kararını model değil sunucu veriyor: o başlığı o belgede ayrıca arıyor. |
| 3.10-3.35 | Yeni sohbet, Derin araştırma açık: "Yıllık izin sonraki yıla devrediyor mu?" | Belge eklemeden, erişebildiğim bütün belgelerde arıyor. İki yönetmeliğin değerini de belge adıyla veriyor. |
| 3.35-4.00 | `TESTING.md` sonuç tablosu | Aynı soruları üç yöntemle ölçtüm. Tek belgede tam metni modele vermek de iyi sonuç veriyor; bu sistemin kazancı bütün arşivi arayabilmek ve her cümlenin kaynağını denetlemek. |

Yedek: Model yavaş kalırsa ajan sorusu önceden sorulmuş sohbetten gösterilir ve bu söylenir.
