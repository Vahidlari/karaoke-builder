from karaoke.engine.romanize import MMS_LABELS, romanize

ALLOWED = set(MMS_LABELS) - {"-", "*"}


def test_persian_words_give_label_tokens():
    result = romanize(["سلام", "دنیا", "می\u200cخوام"], "fa")
    assert len(result) == 3
    assert all(tokens and set(tokens) <= ALLOWED for tokens in result)


def test_digits_and_punctuation_give_no_tokens():
    assert romanize(["123", "۱۲۳", "...", "'", "-"], "fa") == [[], [], [], [], []]


def test_german_and_english_lowercase_into_labels():
    for words, lang in ((["Grüße", "Haus"], "de"), (["Hello", "Don't"], "en")):
        result = romanize(words, lang)
        assert all(tokens and set(tokens) <= ALLOWED for tokens in result)
    assert romanize(["Hello"], "en") == [list("hello")]
