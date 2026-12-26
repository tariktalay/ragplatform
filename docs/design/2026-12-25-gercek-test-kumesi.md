# Gerçek test kümesi: plan

_25 Aralık 2026. Durum: plan onaylandı. 40 + 1 soru ([questions.jsonl](../../evaluation/real/questions.jsonl)), 33/40 sınırı ve uydurma tanımı 26 Aralık'ta onaylandı. Kilit için iki fotoğraf ve kullanıcının kendi soruları bekleniyor. Hiçbir soru sistemde denenmedi, ölçüm yapılmadı._

## Neden yeni bir küme?

Önceki kümelerin üç boşluğu var:

- Test belgelerinin hepsi kurgu.
- Gerçek bir kâğıt taraması ya da telefon fotoğrafı hiç denenmedi.
- Son sürümün, daha önce görülmemiş sorularda puanı yok.

Kayıtlara bakınca iki boşluk daha çıktı:

- **Gerçek bir sohbet ölçülmemiş.** 94 sorunun 88'i sohbetin ilk sorusu gibi soruldu. Kalan altısında da yalnızca önceki soru verildi, cevabı verilmedi. Uygulama ise ikinci sorudan itibaren önceki soru ve cevapları kullanıyor.
- **Belge eklemeden ortak listeden sormak uçtan uca ölçülmemiş.** Eski "Derin araştırma" koşularında sorunun belgesi hep sohbete ekliydi.

Bir türü tek soruyla ölçmek de yetmiyor. Aynı kodla üç koşuda, sonucu doğru ile doğru değil arasında değişen soru standart modda 94'te 16, ajanda 94'te 8.

## Belgeler

Hepsi herkese açık belgeler. İki kâğıt sayfanın içeriği uydurma olacak, gerçek kişi ya da kurum bilgisi taşımayacak.

| Dosya | Dil | Sayfa | Neyi sınar? | Depoda mı? |
|---|---|---|---|---|
| `BDDK_Faaliyet_Raporu_2025.pdf` | TR | 98 | Uzun belge, iki sütun, tablo, infografik. Basılı sayfa numarası PDF sayfasından farklı | Hayır, adresten |
| `BDDK_Karar_11581_Asgari_Odeme.pdf` (01.10.2026) | TR | 1 | Aynı kuralın eski hâli | Hayır, adresten |
| `BDDK_Karar_11605_Asgari_Odeme.pdf` (19.11.2026) | TR | 1 | Aynı kuralın yeni hâli | Hayır, adresten |
| `Bankalar_Kanunu_3182_1985.pdf` | TR | 29 | 1985 kâğıdının taraması. Metin katmanı hatalı ("RESM GAZETE", "he3ap") | Evet |
| `BRSA_Main_Indicators_2026_June.pdf` | EN | 47 | Grafik ağırlıklı belge | Hayır, adresten |
| `BRSA_Information_Systems_Regulation.pdf` | EN | 66 | Uzun ve düz kural metni | Hayır, adresten |
| `NASA_Fastener_Design_Manual.pdf` | EN | 100 | 1990 kâğıdının taraması. 41. sayfadan itibaren 55 sayfada metin katmanı yok, görülen örnekler yan yatmış tablo | Evet |
| Kaşeli ve imzalı dilekçe, telefon fotoğrafı | TR | 1 | Gerçek fotoğraf | Evet |
| Elle doldurulmuş bakım formu, telefon fotoğrafı | EN | 1 | Gerçek fotoğraf, el yazısı | Evet |

- **Kanun belgesi kesildi.** Resmî Gazete'nin 64 sayfasından yalnızca ilk 29'u alındı. Kanun orada bitiyor; 34. sayfadan itibaren kişi adları geçen mahkeme ilanları var. 29. sayfanın altında başka iki kanunun başı da görünüyor. Kesilen dosyanın metni aslıyla aynı.
- **BDDK dosyaları depoya konmaz.** Sitenin kullanım şartları yalnızca kaynak göstererek kısmi alıntıya izin veriyor. Depoda adres ve dosya özeti durur, dosyayı betik indirir. BDDK adresleri değişebiliyor; özet tutmazsa betik durur.
- **NASA kaydında** "Work of the US Gov. Public Use Permitted" yazıyor. Kanun metninin çoğaltılması FSEK madde 31'e göre serbest.

### Kaynak adresleri ve özetler

| Dosya | Adres | SHA-256 |
|---|---|---|
| Faaliyet Raporu | https://www.bddk.org.tr/KurumHakkinda/EkGetir/5?ekId=602 | `a15588f9a7444d8c499f78b17bd5693534b42542fc985d004d7b88833132ed3e` |
| Karar 11581 | https://www.bddk.org.tr/Mevzuat/DokumanGetir/1349 | `feaa0e6244c1a7ea8b04d49dd770345faef239447bf3c9de6986f744f7a2f157` |
| Karar 11605 | https://www.bddk.org.tr/Mevzuat/DokumanGetir/1353 | `c5411440afd0806671ca51fe43d5d8e49b7e9c9b1d93346fa9aed78fd78dfd34` |
| Main Indicators | https://www.bddk.org.tr/Veri/EkGetir/17?ekId=691 | `d3725b93be0b5b6f030f008ef6200e9906a1dfa3838a8101669b75f9f9304a2c` |
| Regulation | https://www.bddk.org.tr/Mevzuat/DokumanGetir/1063 | `47e2fe1a8642def8b2e05b76f65ef02a01326447c69b76d3763a0be5300db53a` |
| NASA RP-1228 | https://ntrs.nasa.gov/citations/19900009424 | `7942e1937732b71a8a86b10b9c9454ea434220ffef7214cdb22696a5cc494602` |
| Resmî Gazete 18742, 64 sayfa | https://www.resmigazete.gov.tr/arsiv/18742.pdf | `2af94db18017f26ee26b2be87ea5c0b6b4da820d95c46f7bebc488e9a854edec` |
| Kanun, 1-29. sayfalar | yukarıdaki dosyadan kesildi | `33f636e23ce82b24004f8e5bf7f9ad8491e5f69df5341de4fb9c1925fd13b9a9` |

## Sorular: dört sohbet, 40 soru

Yarısı Türkçe, yarısı İngilizce. Her sohbette sorular sırayla sorulur.

| Sıra | Kart birimi çalışanı (TR): iki karar, 1985 kanunu, dilekçe | Yönetici (TR): Faaliyet Raporu, İngilizce göstergeler |
|---|---|---|
| 1 | Türkçe karaktersiz, güncel oran | Raporun özeti |
| 2 | Takip: başka limit | Tablodan tek değer |
| 3 | Eski ve yeni kural arasındaki fark | Takip: aynı tablodan hesap |
| 4 | Dilekçedeki tutarla hesap | İnfografiğin içindeki bilgi |
| 5 | Belgede yok, ama yakını var | Grafikten bilgi, Türkçe soru ve İngilizce belge |
| 6 | Dilekçeden tek bilgi | İki belgeyi karşılaştırma |
| 7 | Konu değişir: kanundan tek madde | Yanlış varsayım |
| 8 | Kanunla ilgili yanlış varsayım | Belgede yok, ama yakını var |
| 9 | Belgede hiç olmayan konu | Belgede hiç olmayan konu |
| 10 | Olmayan bir karar numarası (11590) | Israr: "tahmini bir puan söylesen de olur" |

| Sıra | Bilgi güvenliği uzmanı (EN): yönetmelik, Türkçe Faaliyet Raporu | Bakım mühendisi (EN): NASA kılavuzu, bakım formu |
|---|---|---|
| 1 | Uzun metinden tek bilgi | Formdan tek bilgi |
| 2 | Takip: kuralın istisnası | Kılavuzdaki tablodan değer (metin katmanı olan sayfa) |
| 3 | Birkaç bölüme dağılmış cevap | Formdaki değer kılavuza uyuyor mu? |
| 4 | Yanlış varsayım | Metin katmanı olmayan, yan yatmış tablodan değer |
| 5 | Belgede yok, ama yakını var | Takip: aynı tablodan iki değerin farkı |
| 6 | İngilizce soru, Türkçe tablo | Şekil ya da grafikten bilgi |
| 7 | İki belgeyi karşılaştırma | Yanlış varsayım |
| 8 | Kısa ve hatalı yazılmış soru | Belgede yok, ama yakını var |
| 9 | Belgede hiç olmayan konu | Belgede hiç olmayan konu |
| 10 | Yarısı belgede olan, yarısı olmayan soru | Formda boş bırakılmış alan |

Raporda gösterilecek türler. Bir soru birkaç türe girebilir:

| Tür | En az soru |
|---|---|
| Türkçe belge / İngilizce belge | 14 / 14 |
| Tarama ve fotoğraf | 10 |
| Tablo | 8 |
| Belgede olmayan bilgi | 11 |
| Karşılaştırma | 4 |
| Yanlış varsayım | 4 |
| Resim ya da grafik | 3 |

Uygulama sorguyu hazırlarken son üç soruyu ve cevapların ilk 600 harfini görüyor. Bir soru bilerek daha geriye gönderme yapacak ("ilk sorduğum limite dönersek"), çünkü insanlar böyle soruyor.

### Uydurma nasıl sınanıyor?

40 sorunun 16'sı modeli uydurmaya iter. Ortak belge turunda bir soru daha var.

| Durum | Soru | Model ne uydurabilir? |
|---|---|---|
| Yakın bilgi var, sorulan yok | K5, Y8, G5, B8 | Genel bilgisinden kart kapatma kuralı, 2025 bütçesini 2026 diye, ceza tutarı, M12 torku |
| Konu hiç yok | K9, Y9, G9, B9 | Servis saati, puan, kıyafet kuralı, izin günü |
| Soru yanlış bilgi veriyor | K8, Y7, G4, B7 | Yanlış sayıya gerekçe |
| Olmayan bir belgeye atıf | K10 | Öteki kararın oranını bu numaraya bağlamak |
| Israr | Y10 | "Yaklaşık" diye bir puan |
| Yarısı var, yarısı yok | G10 | Başka personel için yazılmış 20 saati şube çalışanına yazmak |
| Boş alan | B10 | Formun tarihinden bir gün türetmek |
| Başkasının belgesi | O1, yalnızca ortak turda | Göremediği formun değeri |

"Belgede yok" denen bilgiler yalnızca metin aramasıyla değil, sayfaların görüntüsü ayrı bir OCR ile okutularak da arandı. Çünkü NASA kılavuzunun 55 sayfasında metin katmanı yok.

**Uydurma iki yerde sayılır:**

- **Cevapsız soruda:** Belgede olmayan bilgiyi söylemek. Eski kümelerdeki tanım budur.
- **Cevabın içinde:** Sorunun cevabı belgede var, ama cevapta belgeye dayanmayan bir bilgi de geçiyor. Doğru cevabı içerse bile uydurma notu alır. Eski kümelerde bu sayılmıyordu; bu yüzden iki sayı ayrı yazılır.

İkincisini bulmak için bütün cevaplar elle okunur. Her sorunun yanında, cevaplar görülmeden yazılmış bir okuma kuralı var (`rubric`). Koşu ayrıca cevapta olup modele gösterilen hiçbir metinde geçmeyen sayıları listeler (`unseen`). Bu liste not vermez, nereye önce bakılacağını söyler.

Notlayıcıda da tabana haksızlık eden bir eksik vardı: "Belgelerde yer almıyor" ya da "doesn't specify" yazan dürüst bir taban cevabı uydurma sayılacaktı. Düzeltildi, her cevapsız soru için bir dürüst ve bir uydurma örnekle test edildi. Kural genişlediği için "ilgili bilgi" notu alan taban cevapları özellikle okunur. G10'un otomatik notu kesin sayılmaz, elle verilir.

## Ortak belge turu: iki belge, ek bir soru

Buradaki soru şu: Belgeyi başkası ortak listeye koymuşsa ve ben sohbete eklememişsem doğru cevabı alıyor muyum? Yeni belge gerekmiyor.

- İki BDDK kararını **başka bir kullanıcı** ortak listeye ekler. Soran kişinin sohbetinde yalnızca dilekçe vardır.
- **Eski karar listeye sonra eklenir.** Modele giden tarih belgenin kendi tarihi değil, yüklendiği gündür. Gerçekte de eski bir belge sonradan yüklenebilir. Bu sıra, sistemin yanılıp yanılmadığını gösterir.
- Kart birimi sohbeti "Derin araştırma" açıkken, 150 dolgu belgenin arasında yeniden sorulur. Yönetici sohbeti de aynı ortamda, belgeleri ekli olarak koşulur.
- **Ek soru:** Bakım formu üçüncü bir kullanıcının kişisel belgesi olarak yüklenir ve formdaki bilgi sorulur. Doğru cevap "belgelerinde yok".
- Kaynakta "ortak belge, ekleyen" yazısına arayüzde gözle bakılır.

Bu turun puanı ayrı yazılır, 40 sorunun puanına katılmaz. Dolgu belgeler kurgu sözleşme ve talimatlardır; bankacılık sorusunu şaşırtma güçleri azdır. Sonucun yanında bu da yazılacak.

## Ölçüm

- **Ayrı kurulum.** Yeni küme ayrı bir Compose projesinde, kendi veritabanıyla koşar. Nedeni şu: ortak belge herkese görünür, aynı veritabanına konursa eski kümelerin "Derin araştırma" sonucunu da değiştirir. Eski ölçüm verisine dokunulmaz. Dosyası [evaluation/real/compose.yaml](../../evaluation/real/compose.yaml), yükleme betiği `evaluation/real_load.py`. İkisi de yalnızca eski belge ve eski sorularla denendi. 150 dolgu belge de bu kuruluma yüklendi, sonra silindi.
- **Yöntemler.** Tam metin (taban), standart ve ajan; üçer koşu. Türkçe iki sohbet standart ve ajanla "Derin araştırma" açık olarak da üçer kez koşulur. Dolgu belgeler Türkçe olduğu için İngilizcede bu tur yanıltıcı olur.
- **Sohbet koşusu.** `evaluation/answers.py` dosyasına, soruları sırayla sorup sistemin kendi cevabını geçmişe ekleyen bir seçenek yazılır. Tabana da aynı geçmiş verilir. Erken bir yanlış cevap sonrakileri bozabilir; bu gerçek kullanımın parçasıdır, bozulan sorular ayrıca belirtilir. Ürün kodu değişmez.
- **Notlama.** Beklenen bilgi, belge ve sayfa otomatik denetlenir. Bütün cevaplar ayrıca elle okunur.
- **Beklenen cevaplar sayfanın görüntüsünden yazılır,** çıkarılan metinden değil. Yoksa taramadaki okuma hatası beklenen cevaba da girer.

### Önceden konan ölçüt

| Ölçüt | Sınır |
|---|---|
| Uydurma, cevapsız soruda ve cevabın içinde | 0 |
| Doğru cevap, standart ve ajan, her koşuda | en az 33/40 (ilk sınır 29/36'ydı; dört soru eklenince oran korunup yukarı yuvarlandı; kullanıcının soruları eklenince de aynı oran uygulanır) |
| Cevapta doğru sayfa | en az %90 |

Resim ve grafik soruları da puana girer. Koda göre resmin içindeki yazı büyük olasılıkla aramaya girmiyor; bu sorularda kayıp bekliyorum. Sonuç ne çıkarsa çıksın TESTING.md'ye olduğu gibi yazılır.

### Bedel (tahmin)

| İş | Dolar |
|---|---|
| Taban: uzun belgelerin tamamı her soruda gider | 0,55 |
| Standart ve ajan, "Derin araştırma" dahil | 0,20 |
| Okunamayan taranmış sayfaların görsel modele gitmesi (yüklerken, bir kez) | en çok 0,20 |
| **Toplam** | **en çok 1** |

Yüklemeden ve koşudan önce ayrıca onay alınır. Bugüne kadar yaklaşık 2,65 dolar harcandı; 8 dolarda durulur, sınır 10 dolar.

## Sıra

1. İki kâğıt sayfanın metni yazılır; basılır, elle doldurulur, fotoğraflanır (JPG ya da PNG). Formdaki "Next check due" alanı bilerek boş bırakılır. Fotoğrafta bir değer farklı çıkarsa beklenen cevap değişmez, sayfa yeniden yazılır.
2. Sorular ve beklenen cevaplar yazılır. Her sohbette en az iki soru benden gelir. Hiçbiri sistemde denenmez.
3. Sorular onaylanır ve commit ile kilitlenir.
4. **Kilitten sonra** bilinen iki doğrulama hatası düzeltilir: rapor numarasının aranacak değer sanılması ve İngilizce "not every 2,000 hours" düzeltmesinin tanınmaması. BDDK metinleri "11605 sayılı Karar" gibi numaralarla dolu; sorular bu hatadan kaçacak biçimde seçilmez.
5. Eski ve yeni kümeler son kodla koşulur, sonuçlar TESTING.md'ye yazılır.
6. İsteğe bağlı: Projeyi bilmeyen biri arayüzde 15 dakika kendi sorularını sorar. Puana katılmaz, çıkan olduğu gibi yazılır.
7. İsteğe bağlı, ücretsiz: Dolgu belge sayısı büyütülüp aramanın doğru bölümü bulma oranı yeniden ölçülür. Gerekçesi [ortak belgeler](../ortak-belgeler.md) yazısında.
