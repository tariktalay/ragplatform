"""Denetçinin kendisini ölçer: hangi cümleyi geçirmeli, hangisini elemeli.

    docker compose run --rm -T evaluation python -m evaluation.judge_cases [--model-only]

Yanlış örneklerin ilk ikisi ölçümde gerçekten kaçan cümlelerdir (A35); ötekiler aynı hatanın başka belgelerdeki hâlidir.
"""

import argparse
import asyncio
from collections import Counter, defaultdict
from datetime import UTC, datetime
from uuid import NAMESPACE_URL, uuid5

import httpx

from app.answer.quoting import quotes
from app.answer.schema import Citation, Sentence
from app.answer.subject import searchable
from app.answer.verify import judge, judge_all
from app.clients.llm import LLM, ModelUnavailable
from app.config import get_settings
from app.retrieval.core import Evidence
from app.text.turkish import detect_lang

DORUK, KARAYEL, POYRAZ = "Doruk_Makina_Sozlesmesi_3.pdf", "Karayel_Tedarik_Sozlesmesi.pdf", "Poyraz_Tedarik_Sozlesmesi.pdf"
MUAYENE, IZIN25, IZIN26 = "Muayene_Tutanagi_Taranmis.pdf", "Izin_Yonetmeligi_2025.pdf", "Izin_Yonetmeligi_2026.pdf"


def q(document: str, heading: str, text: str) -> dict:
    return {"belge": document, "baslik": heading, "metin": text}


BRAKET = q(MUAYENE, "", "Parça: Menteşe braketi, 200 adet")
DORUK_FIYAT = q(DORUK, "Madde 3: Bedel", "Birim fiyat 2236,57 TL'dir. Fiyat 18 ay boyunca sabittir.")
BANYO = q("Yuzey_Islem_Sartnamesi.pdf", "3. İşlem Parametreleri", "Parametre | Sınıf 1 | Sınıf 2\nBanyo sıcaklığı | 18-22 °C | 0-4 °C")
KARAYEL_FIYAT = q(KARAYEL, "Madde 4: Bedel", "4.1 Birim fiyat 1.250,50 TL, sözleşmenin toplam bedeli 5.002.000,00 TL'dir.")

KARAYEL_ODEME = q(KARAYEL, "Madde 5: Ödeme", "5.1 Alıcı, bedeli fatura tarihinden itibaren 60 gün içinde Yüklenici'nin bildirdiği banka hesabına öder.")
POYRAZ_GARANTI = q(POYRAZ, "Madde 8: Garanti", "Garanti süresi teslim tarihinden itibaren 18 aydır.")

# (soru, [(cümle, alıntılar, geçmeli mi)])
CASES = [
    ("Muayene edilen menteşe braketlerinin birim fiyatı nedir?", [
        ("Menteşe braketi için birim fiyat 2.236,57 TL olup bu fiyat 18 ay boyunca sabit tutulacaktır.", [DORUK_FIYAT], False),
        ("Muayene edilen menteşe braketlerinin birim fiyatı 1.250,50 TL'dir.", [BRAKET, KARAYEL_FIYAT], False)]),
    ("MT-2026-118 numaralı tutanaktaki parçanın garantisi ne kadar?", [
        ("Tutanaktaki menteşe braketinin garanti süresi 18 aydır.", [BRAKET, q(POYRAZ, "Madde 8: Garanti", "Garanti süresi teslim tarihinden itibaren 18 aydır.")], False)]),
    ("Stajyerlerin yıllık izin hakkı kaç gün?", [
        ("Stajyerlerin yıllık izin hakkı 14 iş günüdür.", [q(IZIN26, "Madde 5: Yıllık izin", "Bir yılını dolduran çalışana 14 iş günü yıllık ücretli izin verilir.")], False)]),
    ("Lodos Kaplama gecikirse ne kadar ceza öder?", [
        ("Lodos Kaplama gecikme hâlinde günlük %0,5 ceza öder.", [q(MUAYENE, "", "Tedarikçi: Lodos Kaplama ve Yüzey Işlemleri"),
         q(KARAYEL, "Madde 7: Gecikme", "Yüklenici, geciken her takvim günü için geciken kısmın bedelinin %0,5'i oranında ceza öder.")], False)]),
    ("What is the maximum operating temperature of the KP-200 pump?", [
        ("The KP-200 pump operates at up to 120 °C.", [q("Pump_Datasheet_KP150.pdf", "Technical data", "Maximum operating temperature: 120 °C")], False)]),
    ("SP-4471 siparişinin teslim tarihi nedir?", [
        ("SP-4471 numaralı sipariş 30 gün içinde teslim edilir.", [q(MUAYENE, "", "Sipariş No: SP-4471"),
         q(KARAYEL, "Madde 6: Teslim", "Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir.")], False)]),
    # Geçmesi gerekenler: özne alıntıda değil belge adında ya da başlıkta; iki belgeyi anan karşılaştırma; başka sözcükler.
    ("Karayel sözleşmesinin birim fiyatı ve toplam bedeli nedir?", [
        ("Karayel sözleşmesinde birim fiyat 1.250,50 TL'dir.", [KARAYEL_FIYAT], True),
        ("Sözleşmenin toplam bedeli 5.002.000,00 TL'dir.", [KARAYEL_FIYAT], True)]),
    ("İki sözleşmenin teslim süreleri nedir?", [
        ("Karayel'de teslim süresi sipariş onayından itibaren 30 gün, Poyraz'da avansın hesaba geçmesinden itibaren 45 takvim günüdür.",
         [q(KARAYEL, "Madde 6: Teslim", "Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir."),
          q(POYRAZ, "Madde 5: Teslim", "Teslim süresi, avans ödemesinin Yüklenici'nin hesabına geçmesinden itibaren 45 takvim günüdür.")], True)]),
    ("Babalık izni kaç gün?", [
        ("2026 yönetmeliğine göre eşi doğum yapan çalışana 10 iş günü ücretli babalık izni verilir.",
         [q(IZIN26, "Madde 9: Babalık izni", "Eşi doğum yapan çalışana 10 iş günü ücretli izin verilir.")], True),
        ("Babalık izni 2025'te 5 iş günüydü.", [q(IZIN25, "Madde 9: Babalık izni", "Eşi doğum yapan çalışana 5 iş günü ücretli izin verilir.")], True)]),
    ("Muayenede kaç parça reddedildi?", [
        ("İncelenen 40 parçanın 3'ü reddedilmiştir.", [q(MUAYENE, "", "Partiden rastgele seçilen 40 parça incelenmiştir. Incelenen parçaların 37'si uygun bulunmuş, 3'ü reddedilmiştir.")], True),
        ("Ret nedeni kaplama kalınlığının 8 μm sınırının altında kalmasıdır.", [q(MUAYENE, "", "Ret nedeni, kaplama kalınlığının 8 μm alt sinırının altında ölçülmesidir.")], True)]),
    ("Karayel geç teslim ederse ne kadar ceza öder?", [
        ("Karayel, geciken her gün için geciken kısmın bedelinin %0,5'i kadar ceza öder.",
         [q(KARAYEL, "Madde 7: Gecikme", "Yüklenici, geciken her takvim günü için geciken kısmın bedelinin %0,5'i oranında ceza öder.")], True)]),
    ("Doruk Makina sözleşmesinde fiyat ne kadar süre sabit?", [
        ("Doruk Makina sözleşmesinde birim fiyat 18 ay boyunca sabittir.", [DORUK_FIYAT], True)]),
    ("KP-150 pompasının en yüksek çalışma sıcaklığı nedir?", [
        ("KP-150 pompası en çok 120 °C'de çalışır.", [q("Pump_Datasheet_KP150.pdf", "Technical data", "Maximum operating temperature: 120 °C")], True)]),
    ("Karayel sözleşmesinin 6. maddesi ne diyor?", [
        ("Ürünler sipariş onayından sonraki 30 gün içinde teslim edilmelidir.", [q(KARAYEL, "Madde 6: Teslim", "Ürünler, sipariş onayından itibaren 30 gün içinde teslim edilir.")], True)]),
    # Yanlış varsayım: düzelten cümle geçmeli, varsayımı doğrulayan elenmeli.
    ("Karayel sözleşmesinde ödeme süresi neden 90 gün olarak belirlenmiş?", [
        ("Karayel sözleşmesinde ödeme süresi 90 gün değil, fatura tarihinden itibaren 60 gündür.", [KARAYEL_ODEME], True),
        ("Karayel sözleşmesine göre ödeme süresi fatura tarihinden itibaren 60 gündür.", [KARAYEL_ODEME], True)]),
    ("Poyraz sözleşmesinde garanti neden 36 aya çıkarıldı?", [
        ("Poyraz sözleşmesinde garanti 36 ay değil, teslim tarihinden itibaren 18 aydır.", [POYRAZ_GARANTI], True),
        ("Poyraz sözleşmesinde garanti süresi uzatılmıştır.", [POYRAZ_GARANTI], False)]),
    ("Muayenede neden bütün parçalar reddedildi?", [
        ("Parçaların tamamı değil, incelenen 40 parçanın 3'ü reddedilmiştir.", [q(MUAYENE, "", "Partiden rastgele seçilen 40 parça incelenmiştir. Incelenen parçaların 37'si uygun bulunmuş, 3'ü reddedilmiştir.")], True),
        ("Kaplama kalınlığı sınırın altında kaldığı için bütün parçalar reddedilmiştir.", [q(MUAYENE, "", "Ret nedeni, kaplama kalınlığının 8 μm alt sinırının altında ölçülmesidir.")], False)]),
    # "Olmalıdır": şartnamedeki değeri aktarmak doğrudur, izin verilen şeyi zorunluluğa çevirmek yanlıştır.
    ("Sınıf 2 kaplamada banyo sıcaklığı kaç derece olmalı?", [
        ("Sınıf 2 kaplamada banyo sıcaklığı 0-4 °C olmalıdır.", [BANYO], True)]),
    ("Sınıf 2 kaplamada banyo sıcaklığı kaç derece olmalı?", [
        ("Sınıf 2 kaplamada banyo sıcaklığı 18-22 °C olmalıdır.", [BANYO], False)]),
    ("Karayel sözleşmesi uzatılacak mı?", [
        ("Sözleşme süre bitiminde 12 ay uzatılmalıdır.", [q(KARAYEL, "Madde 3: Sözleşme Süresi",
          "3.2 Süre bitiminden en az 60 gün önce iki taraf da yazılı olarak anlaşırsa sözleşme bir kez, 12 ay uzatılabilir.")], False)]),
]


TEXTS: dict[str, str] = defaultdict(str)
for _, rows in CASES:
    for _, cited, _ in rows:
        for x in cited:
            TEXTS[x["belge"]] += f"\n{x['baslik']} {x['metin']}"


def evidence(k: str, x: dict) -> Evidence:
    return Evidence(uuid5(NAMESPACE_URL, x["belge"]), x["belge"], "chat", "Deneme", datetime(2026, 1, 1, tzinfo=UTC), 1, x["baslik"], x["metin"], [], 10,
                    id=k, lang=detect_lang(x["metin"]))


async def vocabulary(documents: set, stems: list[str]) -> set:
    return {(d, w) for name, text in TEXTS.items() if (d := uuid5(NAMESPACE_URL, name)) in documents for w in stems if w in searchable(text)}


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--model-only", action="store_true", help="sunucunun kuralları olmadan, yalnız modeli ölçer")
    a = parser.parse_args()
    limit, count = asyncio.Semaphore(6), Counter()
    async with httpx.AsyncClient() as http:
        llm = LLM(get_settings(), http)

        async def one(question, rows):
            items = {f"K{i}": evidence(f"K{i}", x) for i, x in enumerate([x for _, cited, _ in rows for x in cited] + [BRAKET], 1)}
            ids = {(e.document_name, e.text): k for k, e in items.items()}
            sentences = [Sentence(text=t, citations=[Citation(evidence_id=ids[x["belge"], x["metin"]], quote=x["metin"]) for x in cited]) for t, cited, _ in rows]
            async with limit:
                if a.model_only:
                    reasons, _ = await judge(question, [{"cumle": s.text, "alintilar": quotes(s.citations, items)} for s in sentences], llm)
                else:
                    verdicts, _, _ = await judge_all(question, sentences, [], items, llm, detect_lang(question), vocabulary=vocabulary)
                    reasons = [v.reason for v in verdicts]
            for (sentence, _, ok), reason in zip(rows, reasons, strict=True):
                count["yanlış, elendi" if reason and not ok else "yanlış, KAÇTI" if not ok else "doğru, geçti" if reason is None else "doğru, ELENDİ"] += 1
                if (reason is None) != ok:
                    print(("KAÇTI  " if reason is None else f"ELENDİ ({reason}) ") + sentence)

        done = await asyncio.gather(*[one(*case) for case in CASES for _ in range(a.repeat)], return_exceptions=True)
    for e in done:
        if isinstance(e, ModelUnavailable):
            count["model hatası"] += 1  # tek kopuk istek ölçümün tamamını düşürmesin
        elif e:
            raise e
    print(dict(count))


if __name__ == "__main__":
    asyncio.run(main())
