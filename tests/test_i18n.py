from bts.i18n import STRINGS, set_language, stem_display_name, tr


def test_tr_and_en_have_identical_keys_and_nonempty_values():
    tr_keys = set(STRINGS["tr"].keys())
    en_keys = set(STRINGS["en"].keys())
    assert tr_keys == en_keys
    for lang, table in STRINGS.items():
        for k, v in table.items():
            assert isinstance(v, str) and v.strip(), f"Empty value for {lang}.{k}"


def test_tr_switching_and_formatting():
    try:
        set_language("tr")
        assert stem_display_name("vocals") == "Vokal"
        assert "test.mp3" in tr("export_done", path="test.mp3")
        set_language("en")
        assert stem_display_name("vocals") == "Vocals"
    finally:
        set_language("tr")
