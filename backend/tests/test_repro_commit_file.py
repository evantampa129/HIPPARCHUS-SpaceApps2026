"""Round A8, item 6: the Reproduce card gets the commit from the COMMIT file the staging script writes (the image has no git)."""
from hipparchus import repro_card


def test_commit_file_is_read_when_the_environment_is_not_set(monkeypatch, tmp_path):
    monkeypatch.delenv("HIPPARCHUS_COMMIT", raising=False)
    fake = tmp_path / "backend" / "hipparchus" / "repro_card.py"
    fake.parent.mkdir(parents=True)
    (tmp_path / "COMMIT").write_text("0123456789abcdef0123456789abcdef01234567\n")
    monkeypatch.setattr(repro_card, "__file__", str(fake))
    assert repro_card.repo_commit() == "0123456789abcdef0123456789abcdef01234567"


def test_a_garbage_commit_file_is_ignored(monkeypatch, tmp_path):
    monkeypatch.delenv("HIPPARCHUS_COMMIT", raising=False)
    fake = tmp_path / "backend" / "hipparchus" / "repro_card.py"
    fake.parent.mkdir(parents=True)
    (tmp_path / "COMMIT").write_text("not a hash")
    monkeypatch.setattr(repro_card, "__file__", str(fake))
    monkeypatch.setattr(repro_card.manifest, "git_commit", lambda: None)
    assert repro_card.repo_commit() is None
