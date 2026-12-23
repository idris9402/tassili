import pytest

from tassili.cli import main


def test_missing_file_gives_a_short_message(tmp_path):
    with pytest.raises(SystemExit) as exc:
        main(["check", str(tmp_path / "absent.json")])
    assert "Impossible de lire le fichier" in str(exc.value)


def test_broken_json_gives_line_and_column(tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{bad", encoding="utf-8")
    with pytest.raises(SystemExit) as exc:
        main(["check", str(bad)])
    assert "ligne 1, colonne 2" in str(exc.value)
