# Belge Analiz

Belgelerine Türkçe ya da İngilizce soru sorarsın. Cevap yalnızca belgelerden gelir ve her cümle kaynağındaki sayfayı açar; tek istisna, resme bakılarak verilen cevaptır. Belgede olmayan bilgi için "belgelerinde yok" der.

- PDF, JPG ve PNG okur, taranmış sayfaları tanır.
- **Standart mod** hızlı cevaplar. **Ajan modu** belgeleri kendisi araştırır ve tablo hâlinde karşılaştırır. [Bütün özellikler](docs/ozellikler.md)
- Kendi bilgisayarında ya da kurumunda çalışır. Dil modelini sen bağlarsın: OpenAI uyumlu her adres olur.

![Ajan modunda iki sözleşmenin karşılaştırması; kaynağa basınca sayfadaki yeri işaretli açılıyor](docs/ekran.png)

**Demo videosu** (4 dakika 52 saniye, [hangi dakikada ne var](docs/demo-senaryosu.md)):

https://github.com/user-attachments/assets/3e687e46-4996-4b99-a7dc-9b4df750240b

Arayüzde uygulamanın adı Belge Asistanı. Video görünmezse [buradan indir](docs/demo.mp4?raw=true).

## Ne gerekir

| | |
|---|---|
| **Docker** | [Docker Desktop](https://docs.docker.com/get-started/get-docker/) ya da Linux'ta Docker Engine ve Compose |
| **Bilgisayar** | 16 GB bellek (en az 6, tercihen 8 GB'ı Docker'a ayrılmış) ve 12 GB boş disk. Ekran kartı gerekmez |
| **Dil modeli** | OpenAI uyumlu bir adres, model adı ve varsa API anahtarı |

Dışarıdan gereken tek servis dil modelidir. Arama, sıralama, OCR ve veritabanı kurulumun içinden gelir; bunlar için hesap ya da anahtar gerekmez.

## Kurulum

**1. Projeyi indir.** ZIP olarak aldıysan bir klasöre çıkar.

```bash
git clone https://github.com/tariktalay/ragplatform.git belge-analiz
```

**2. Dil modelinin bilgilerini hazırla.** Kurulum bu üçünü sorar:

| Model nerede? | Adres | Model adı | API anahtarı |
|---|---|---|---|
| OpenAI | `https://api.openai.com/v1` | ör. `gpt-6-luna` | OpenAI anahtarın |
| Bu bilgisayarda (Ollama, LM Studio, vLLM) | ör. `http://localhost:11434/v1` | sunucudaki adı | boş bırak |
| Kurumun sunucusunda | ör. `http://vllm.kurum.local:8000/v1` | sunucudaki adı | istemiyorsa boş bırak |
| Wiro | Enter'a bas, hazır gelir | Enter'a bas, hazır gelir | [projenin anahtarı](docs/kurulum.md#başka-bir-model-ya-da-sağlayıcı) |

**3. Başlat.** Docker Desktop kapalıysa betik açar.

- **Windows:** `baslat.cmd` dosyasına çift tıkla.
- **macOS, Linux:** proje klasöründe çalıştır:

```bash
./baslat.sh
```

Linux'ta bu bilgisayardaki modeli bağlıyorsan önce [şu ayara](docs/kurulum.md#başka-bir-model-ya-da-sağlayıcı) bak: model sunucusu yalnızca `127.0.0.1`'i dinliyorsa uygulama ona ulaşamaz. macOS'ta gerekmez.

Betik bağlantıyı indirmeden önce denetler. İlk kurulum internet ister ve birkaç GB indirir; sonraki açılışlar kısa sürer.

**4. Gir.** Betiğin yazdığı adresi aç (genellikle `http://localhost:8080`). Kullanıcı adına da parolaya da ismini yaz; hesap ilk girişte açılır. Denemek için hazır, kurgu belgeler [evaluation/documents](evaluation/documents) klasöründedir.

**5. Modelin uygun mu, bak.** Yedi kısa denemeyle hangi özelliğin çalışacağını yazar; dış adreste küçük bir ücreti olur:

```bash
docker compose run --rm evaluation python -m evaluation.model_check
```

> **Belgelerin nereye gider?** Dil modeli adresi dışarıdaysa soruyla ilgili belge bölümleri, iyi okunamayan sayfaların görüntüleri ve sohbete eklenen resimler o adrese gider. Gizli belgeleri yalnızca kendi bilgisayarındaki ya da kurum içindeki modelle kullan.

Bütün ölçümler Wiro'daki `qwen-4-35b-a3b` ile yapıldı. OpenAI'nin kendi adresi, Ollama ve vLLM henüz denenmedi; ayrıntı ve olası ayarlar [kurulum ayrıntılarında](docs/kurulum.md#başka-bir-model-ya-da-sağlayıcı).

### Windows

- "Windows kişisel bilgisayarınızı korudu" uyarısı çıkarsa "Ek bilgi", sonra "Yine de çalıştır" de; betik imzalı değildir.
- Betik belleği yetersiz bulursa `%UserProfile%\.wslconfig` dosyasına `[wsl2]` ve altına `memory=8GB` yaz, PowerShell'de `wsl --shutdown` çalıştır, Docker Desktop'ı yeniden aç.
- Gerçek bir Windows bilgisayarda baştan sona kurulum henüz denenmedi; [neyin denendiği](TESTING.md#windows-ve-linux).

## Bilgisayarına ne kurulur

Docker dışında hiçbir program kurulmaz; Python, Node ya da veritabanı gerekmez.

| Ne | Nerede | Boyut |
|---|---|---|
| Uygulamanın görüntüleri | Docker | yaklaşık 5 GB |
| Derlemeden kalan önbellek ve temel görüntüler | Docker | birkaç GB; silinebilir |
| Arama, sıralama ve OCR modelleri | proje klasöründe `models/` | 1,5 GB |
| Belgeler, sohbetler, hesaplar | Docker birimleri | yüklediğin kadar |
| Ayarlar ve parolalar | proje klasöründe `.env` | |

Uygulama yalnızca bu bilgisayardan açılır, ağa kapalıdır.

## Günlük kullanım

Komutlar proje klasöründe çalıştırılır.

| İş | Komut |
|---|---|
| Kapat (veriler kalır) | `docker compose stop` |
| Yeniden aç | `./baslat.sh` ya da `baslat.cmd` |
| Modeli ya da bir ayarı değiştir | `.env` dosyasını düzenle, sonra `docker compose up -d --wait` |
| Yeni sürüme geç | `git pull` (ZIP'te yeni dosyaları klasörün üstüne çıkar), sonra `./baslat.sh` ya da `baslat.cmd`, sonra `docker compose exec worker python -m app.ingest.reindex` |
| Parolalı hesap aç | `docker compose run --rm migrate python -m app.users ayse "Ayşe Yılmaz"` |

**Tümüyle kaldırmak için** aşağıdaki komutu çalıştır, sonra proje klasörünü sil. Belgeler, sohbetler ve hesaplar da silinir, geri getirilemez. Aynı bilgisayarda ikinci bir kurulum varsa `--rmi all` yazma; görüntüler ortaktır.

```bash
docker compose down --volumes --rmi all
```

Docker'da derlemeden kalan önbelleği de silmek istersen (öteki projelerin önbelleği de silinir, verilerine dokunmaz):

```bash
docker builder prune
```

## Bilinen sınırlar

- **Giriş deneme içindir:** ismi bilen herkes o hesaba girer. Ağa açmadan önce [yapılacaklar](docs/kurulum.md#ağa-açmadan-önce).
- Word ve Excel dosyaları okunmaz. Uzun taramalar yavaş okunur ve sırayı tutar.
- Doğrulama bazen doğru bir cümleyi eler. Böyle durumda ekranda kaç cümlenin gösterilmediği yazar.
- Bir belge silinince ondan alınan alıntılar da silinir, ama eski sohbetlerdeki cevap cümleleri kalır. Sohbet silme henüz yok.
- Ölçümde kalan hatalar [TESTING.md](TESTING.md#8-başarısız-olduğu-ya-da-yetersiz-kaldığı-durumlar) içinde.

## Belgeler

| Dosya | İçerik |
|---|---|
| [Kurulum ayrıntıları](docs/kurulum.md) | Model seçimi, bütün ayarlar, ağa açma, internetsiz kurulum |
| [Özellikler](docs/ozellikler.md) | Modların, proje isterlerinin ve hazır bir ürünün karşılaştırması |
| [Geliştirme rehberi](docs/gelistirme.md) | Kodun haritası, yerel çalışma, testler, ölçüm |
| [Tasarım](docs/design/2026-12-22-belge-analiz-tasarim.md), [RAG tasarımı](docs/design/2026-12-22-rag-tasarimi.md) | Mimari, belge işleme ve arama |
| [Kararlar ve dayanakları](docs/kararlar.md) | Her kararın ölçümü, kaynağı ya da gerekçesi |
| [TESTING.md](TESTING.md) | Ölçümler, örnek cevaplar, başarısız durumlar |
| [DEVLOG.md](DEVLOG.md) | Geliştirme günlüğü: kararlar, denemeler, hatalar |
