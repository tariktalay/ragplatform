"""40 sayfalık kurgusal faaliyet raporu. Her sayfada kendine özgü bilgi bulunur."""

import random

# (bölüm başlığı, [(alt başlık, elle yazılmış bilgi cümleleri), ...]); her alt başlık bir sayfadır.
BOLUMLER = [
    ("1. Yönetim Özeti", [
        ("1.1 Yılın Öne Çıkanları", "Şirket 2025 yılında 1.842 milyon TL net satış gerçekleştirdi. Bu tutar bir önceki yıla göre %27 artış anlamına geliyor."),
        ("1.2 Yönetim Kurulu", "Yönetim kurulu yıl içinde 9 kez toplandı. Kurulda 7 üye bulunuyor, üyelerden 3'ü bağımsızdır."),
        ("1.3 Stratejik Hedefler", "2028 yılına kadar ihracatın satışlardaki payının %40'a çıkarılması hedefleniyor. 2025 yılında bu pay %31 oldu."),
        ("1.4 Risk Yönetimi", "En yüksek öncelikli risk, titanyum tedarikinde tek kaynağa bağımlılıktır. Bu riski azaltmak için ikinci bir tedarikçiyle görüşmeler başlatıldı."),
    ]),
    ("2. Üretim Faaliyetleri", [
        ("2.1 Eskişehir Tesisi", "Eskişehir tesisinde yıl boyunca 214.000 parça üretildi. Tesisin kapasite kullanım oranı %82 olarak gerçekleşti."),
        ("2.2 Ankara Tesisi", "Ankara tesisinde 96.500 parça üretildi. Beş eksenli yeni işleme merkezi mayıs ayında devreye alındı."),
        ("2.3 İzmir Montaj Hattı", "İzmir montaj hattı 11.200 metrekare kapalı alana sahiptir. Hatta günde ortalama 140 alt montaj tamamlandı."),
        ("2.4 Bakım ve Duruşlar", "Plansız duruş süresi 412 saatten 268 saate indi. En uzun duruş, kasım ayında kompresör arızası nedeniyle 31 saat sürdü."),
    ]),
    ("3. Kalite", [
        ("3.1 Uygunsuzluk Oranları", "Milyon parçada hatalı parça sayısı 640'tan 455'e düştü. Hataların %38'i yüzey kaplamasından kaynaklandı."),
        ("3.2 Müşteri Şikâyetleri", "Yıl içinde 27 müşteri şikâyeti alındı. Şikâyetlerin ortalama kapanma süresi 11 gün oldu."),
        ("3.3 Denetimler", "Belgelendirme kuruluşu ekim ayında 4 gün süren bir denetim yaptı. Denetimde 2 küçük uygunsuzluk yazıldı, büyük uygunsuzluk yazılmadı."),
        ("3.4 Laboratuvar", "Laboratuvarda 5.230 deney yapıldı. Çekme deneyi cihazı yenilendi ve yatırım 3,4 milyon TL tuttu."),
    ]),
    ("4. Araştırma ve Geliştirme", [
        ("4.1 Ar-Ge Harcamaları", "Ar-Ge harcaması 96,5 milyon TL oldu ve net satışların %5,2'sine ulaştı."),
        ("4.2 Projeler", "Yıl sonunda 18 proje sürüyordu, 6 proje tamamlandı. En büyük proje, toz metal ile parça üretimini hedefleyen Kardelen projesidir."),
        ("4.3 Patentler", "Yıl içinde 14 patent başvurusu yapıldı, 5 patent tescil edildi."),
        ("4.4 Üniversite İş Birlikleri", "Üç üniversiteyle ortak yürütülen çalışmalarda 22 yüksek lisans öğrencisine burs verildi."),
    ]),
    ("5. İnsan Kaynakları", [
        ("5.1 Çalışan Sayısı", "Yıl sonunda şirkette 1.284 kişi çalışıyordu. Çalışanların 402'si mühendis, 688'i üretim personelidir."),
        ("5.2 Eğitim", "Çalışan başına ortalama 34 saat eğitim verildi. Kaynak ve kaplama ustalığı programını 57 kişi bitirdi."),
        ("5.3 Çalışan Devir Hızı", "Çalışan devir hızı %9,4 oldu. Ayrılanların en sık belirttiği neden şehir değişikliğidir."),
        ("5.4 Çalışan Memnuniyeti", "Memnuniyet anketine çalışanların %81'i katıldı. Genel memnuniyet puanı 5 üzerinden 3,9 çıktı."),
    ]),
    ("6. İş Sağlığı ve Güvenliği", [
        ("6.1 Kaza İstatistikleri", "Kaza sıklık oranı 2,1 olarak hesaplandı. Yıl boyunca 8 iş günü kayıplı kaza yaşandı, ölümlü kaza olmadı."),
        ("6.2 Ramak Kala Bildirimleri", "Çalışanlar 316 ramak kala bildirimi yaptı. Bildirimlerin %88'i 15 gün içinde sonuçlandırıldı."),
        ("6.3 Acil Durum Tatbikatları", "Üç tesiste toplam 12 tatbikat yapıldı. Eskişehir tesisinin boşaltma süresi 4 dakika 20 saniye ölçüldü."),
        ("6.4 Sağlık Hizmetleri", "İş yeri hekimleri 2.940 muayene yaptı. İşitme taramasına gürültülü alanlarda çalışan 510 kişi katıldı."),
    ]),
    ("7. Çevre ve Enerji", [
        ("7.1 Enerji Tüketimi", "Toplam elektrik tüketimi 18.400 MWh oldu. Çatıdaki güneş panelleri bunun 2.350 MWh'lik bölümünü karşıladı."),
        ("7.2 Su Kullanımı", "Su tüketimi 74.000 metreküpe geriledi. Kaplama hattındaki geri kazanım ünitesi yılda 19.000 metreküp suyu yeniden kullanıma soktu."),
        ("7.3 Atık Yönetimi", "Yıl içinde 1.120 ton metal talaşı geri dönüşüme gönderildi. Tehlikeli atık miktarı 86 ton oldu."),
        ("7.4 Karbon Ayak İzi", "Doğrudan ve enerji kaynaklı salım 9.700 ton karbondioksit eşdeğeri olarak hesaplandı. 2030 hedefi 6.500 tondur."),
    ]),
    ("8. Tedarik Zinciri", [
        ("8.1 Tedarikçi Yapısı", "Onaylı tedarikçi listesinde 143 firma bulunuyor. Satın almanın %64'ü yurt içi tedarikçilerden yapıldı."),
        ("8.2 Tedarikçi Performansı", "Tedarikçilerin zamanında teslim oranı ortalama %93 oldu. Oranı %85'in altında kalan 9 tedarikçi izlemeye alındı."),
        ("8.3 Stok Yönetimi", "Ortalama stok devir süresi 71 günden 58 güne indi. Titanyum için 90 günlük güvenlik stoku tutuluyor."),
        ("8.4 Lojistik", "Yurt dışı sevkiyatların %72'si kara yoluyla yapıldı. Hasarlı teslimat sayısı 13 olarak kaydedildi."),
    ]),
    ("9. Bilgi Teknolojileri", [
        ("9.1 Dijital Dönüşüm", "Üretim takip sistemi üç tesiste de devreye alındı. Kâğıt iş emri kullanımı %76 azaldı."),
        ("9.2 Bilgi Güvenliği", "Yıl içinde 2 sızma testi yaptırıldı. Çalışanların %94'ü bilgi güvenliği eğitimini tamamladı."),
        ("9.3 Altyapı", "Veri merkezinin erişilebilirliği %99,95 oldu. Yedekleme sistemi yenilendi ve geri dönüş süresi 6 saatten 90 dakikaya indi."),
        ("9.4 Veri Analitiği", "Takım aşınmasını önceden tahmin eden model, kesici takım giderini %12 azalttı."),
    ]),
    ("10. Finansal Sonuçlar", [
        ("10.1 Gelir Tablosu Özeti", "Faaliyet kârı 268 milyon TL, net kâr 171 milyon TL oldu."),
        ("10.2 Yatırımlar", "Toplam yatırım harcaması 143 milyon TL'dir. Bunun 61 milyon TL'si Ankara tesisindeki işleme merkezi için kullanıldı."),
        ("10.3 Borçluluk", "Net borcun faiz, amortisman ve vergi öncesi kâra oranı 1,4 olarak gerçekleşti."),
        ("10.4 Gelecek Yıl Beklentileri", "2026 yılında net satışların 2.250 milyon TL'ye ulaşması bekleniyor. Yıl içinde 120 yeni çalışan alınması planlanıyor."),
    ]),
]

GIRIS = [
    "Bu bölümde {konu} başlığındaki gelişmeler ve sonuçları özetlenmektedir.",
    "Aşağıdaki bilgiler {konu} konusunda yıl boyunca yürütülen çalışmaları kapsar.",
    "{konu} ile ilgili göstergeler, ilgili birimlerin aylık raporlarından derlenmiştir.",
]
DOLGU = [
    "Çalışmalar {birim} birimi tarafından yürütüldü ve sonuçlar {ay} ayında yönetime sunuldu.",
    "{ay} ayında yapılan değerlendirmede, sürecin adımları yeniden tanımlandı ve sorumluluklar netleştirildi.",
    "İzleyen dönemde ölçüm sıklığının artırılması ve sonuçların ortak panoda paylaşılması kararlaştırıldı.",
    "Uygulama önce pilot olarak denendi, alınan geri bildirimlere göre düzeltilip yaygınlaştırıldı.",
    "Birimler arasındaki bilgi akışını hızlandırmak için haftalık kısa toplantılar düzenlendi.",
    "{birim} birimi, karşılaşılan sorunları ve alınan önlemleri {ay} ayı raporunda ayrıntılı olarak paylaştı.",
    "Elde edilen deneyim, benzer çalışmalarda kullanılmak üzere yazılı hâle getirildi.",
    "Planlanan işlerin bir bölümü, önceliklerin değişmesi nedeniyle bir sonraki yıla bırakıldı.",
    "Sürecin tamamlanmasında {birim} ile {birim2} birimlerinin birlikte çalışması belirleyici oldu.",
    "İyileştirme önerileri çalışanlardan toplandı, uygun bulunanlar {ay} ayından itibaren uygulandı.",
]
BIRIMLER = ["üretim planlama", "kalite güvence", "satın alma", "bakım", "insan kaynakları", "bilgi işlem", "mühendislik", "lojistik", "mali işler"]
AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]


def rapor_sayfalari():
    """Sayfa başına (bölüm başlığı ya da None, alt başlık, paragraflar) üretir."""
    rng = random.Random(2025)
    for bolum, altlar in BOLUMLER:
        for i, (alt, bilgi) in enumerate(altlar):
            konu = alt.split(" ", 1)[1]
            cumle = []
            for sablon in rng.sample(DOLGU, 8):
                b1, b2 = rng.sample(BIRIMLER, 2)
                c = sablon.format(birim=b1, birim2=b2, ay=rng.choice(AYLAR))
                cumle.append(c[0].replace("i", "İ").upper() + c[1:])
            yield (bolum if i == 0 else None), alt, [
                rng.choice(GIRIS).format(konu=konu) + " " + " ".join(cumle[:2]),
                " ".join(cumle[2:4]) + " " + bilgi + " " + cumle[4],
                " ".join(cumle[5:]),
            ]
