from datetime import date
from decimal import Decimal

import pytest

from app.text.numbers import same_values as same
from app.text.numbers import values


@pytest.mark.parametrize("a, b", [
    ("1.250,50 TL", "1250,50"), ("1,250.50", "1.250,50"), ("5.002.000,00 TL", "5002000"),
    ("otuz gün", "30 gün"), ("yüzde beş", "%5"), ("yirmi beş gün", "25 gün"), ("haftada bir gün", "haftada 1 gün"),
    ("thirty days", "30 gün"), ("yüzde yetmişi", "%70"), ("iki iş günü", "2 iş günü"),
    ("01.03.2026", "1 Mart 2026"), ("March 1, 2026", "1 Mart 2026"), ("1 March 2026", "2026-03-01"),
    ("96,5 milyon TL", "96.500.000 TL"), ("09:00", "09.00"), ("-10 °C", "eksi 10 °C"), ("18-22 °C", "18 ile 22 °C"),
    ("2,000 hours", "2.000 saat"),
])
def test_same_value_in_different_formats(a, b):
    assert same(a, b), (values(a), values(b))


@pytest.mark.parametrize("a, b", [
    ("30 gün", "80 gün"), ("%0,5", "%5"), ("%60", "660"), ("1.250,50", "1.250,05"), ("1 Mart 2026", "1 Mayıs 2026"),
    ("96,5 milyon TL", "96,5 bin TL"), ("30 gün", "30 gün, 5 ay"), ("0,013 mm", "13 mm"), ("-10 °C", "10 °C"),
])
def test_different_values_do_not_match(a, b):
    assert not same(a, b), (values(a), values(b))


def test_ambiguous_thousand_separator_keeps_both_values():
    assert values("1.250") == [{Decimal("1250"), Decimal("1.250")}]


def test_date_is_one_value():
    assert values("Tarih: 17 Şubat 2026") == [{date(2026, 2, 17)}]


@pytest.mark.parametrize("text", [
    "Bu bir sözleşmedir.", "The pump is on the base.", "yüzeyin altı temizlenir", "tes1im edilir", "başka bir taraf",
])
def test_ordinary_words_and_ocr_noise_are_not_numbers(text):
    assert values(text) == []


def test_suffixes_after_numbers_are_ignored():
    assert values("parçaların 37'si uygun, 3'ü reddedilmiş, %10'unu aşamaz") == [{Decimal(37)}, {Decimal(3)}, {Decimal(10)}]


def test_number_glued_to_a_unit_is_read_but_a_misread_letter_is_not():
    assert values("en geç45gün içinde") == [{Decimal(45)}] and values("tes1im") == []


def test_ratio_is_two_numbers_and_does_not_crash():
    """"2,5:1" saat sanılıp hata veriyordu; böyle bir oran geçen belge parçası cevabı düşürürdü."""
    assert values("dişli oranı 2,5:1") == [{Decimal("2.5")}, {Decimal(1)}]
    assert values("a ratio of 1.78:1") == [{Decimal("1.78")}, {Decimal(1)}] and values("1:1.5") == [{Decimal(1)}, {Decimal("1.5")}]
    assert values("09:00") == values("09.00") and values("saat 14:30'da") == [{Decimal("14.30")}]
    assert not same("oran 2,5:1", "oran 2,5:3")
