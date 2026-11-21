from notify.optout import OptOutList


def test_optout_file_format(tmp_path):
    path = tmp_path / "optout.txt"
    path.write_text("# comment\n\nAda@Example.com  # asked by email\n+44 (7700) 900-123\n*@Example.NET\n")
    optouts = OptOutList.load(path)
    assert "ada@example.com" in optouts
    assert " ADA@example.COM " in optouts
    assert "+447700900123" in optouts
    assert "anyone@example.net" in optouts
    assert "grace@example.com" not in optouts
    assert len(optouts) == 3


def test_missing_file_means_empty(tmp_path):
    assert len(OptOutList.load(tmp_path / "nope.txt")) == 0
