from app.text.turkish import detect_lang, fold, lower_tr


def test_fold_matches_with_and_without_turkish_letters():
    assert fold("TESLİM SÜRESİ") == fold("teslim suresi") == "teslim suresi"
    assert fold("INVOICE") == "invoice" and fold("ISI") == fold("ısı") == "isi"
    assert fold("Çağrı ŞÖLEN kâğıt") == "cagri solen kagit"


def test_fold_keeps_length_so_positions_stay_valid():
    text = "İşlem “Şartı” — 8 µm, %0,5’i"
    assert len(fold(text)) == len(text)


def test_lower_tr_follows_turkish_rules():
    assert lower_tr("ISI İŞLEM") == "ısı işlem"


def test_language_of_a_document():
    assert detect_lang("Bu sözleşme iki taraf arasında imzalanır ve bir yıl geçerlidir.") == "tr"
    assert detect_lang("The pump is a hydraulic transfer pump for mineral oil.") == "en"
    assert detect_lang("4471 200") == "tr"
