from karaoke.lyrics.normalize import normalize_text, tokenize

ZWNJ = "\u200c"


def test_arabic_yeh_and_kaf_converted_for_fa_only():
    assert normalize_text("يك", "fa") == "یک"
    assert normalize_text("يك", "en") == "يك"


def test_tatweel_and_diacritics_removed():
    assert normalize_text("سَـلّامًٰ", "fa") == "سلام"


def test_zwnj_word_stays_one_word():
    words = tokenize(f"می{ZWNJ}خوام برم", "fa")
    assert words == [[f"می{ZWNJ}خوام", "برم"]]
    assert ZWNJ in words[0][0]


def test_double_zwnj_collapses_and_edge_zwnj_dropped():
    assert tokenize(f"{ZWNJ}می{ZWNJ}{ZWNJ}روم{ZWNJ} {ZWNJ}", "fa") == [[f"می{ZWNJ}روم"]]


def test_bom_direction_marks_and_nbsp():
    assert normalize_text("\ufeff\u200fone\u200e\u00a0\u00a0 two  \n  three ", "en") == "one two\nthree"


def test_empty_lines_dropped():
    assert tokenize("a b\r\n\r\n   \nc\n", "en") == [["a", "b"], ["c"]]


def test_german_umlauts_kept():
    assert tokenize("schöne Grüße", "de") == [["schöne", "Grüße"]]
