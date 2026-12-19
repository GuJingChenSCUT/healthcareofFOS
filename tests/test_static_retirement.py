"""Offline allowlist for a clean static handover. Does not change any hosting settings."""
from hashlib import sha256
from unittest.mock import patch
import zipfile

import pytest

from deploy import offline, qa_retirement as handover


def test_all_help_copies_match_and_rebuild_identically(tmp_path):
    first, second = tmp_path / "a.zip", tmp_path / "b.zip"
    assert handover.build(first) == handover.build(second) == handover.verify(first)
    assert handover.build(first) == sha256(first.read_bytes()).hexdigest()
    with zipfile.ZipFile(first) as z:
        assert set(z.namelist()) == {
            "404.html", "index.html", "one-thing/index.html", "bedside/index.html",
            "bedside/one-thing/index.html", "healthcareofFOS/index.html",
            "healthcareofFOS/one-thing/index.html"
        }
        assert len(z.namelist()) == 7
        assert all(sha256(z.read(x)).hexdigest()==offline.HELP_SHA256 for x in z.namelist())


@pytest.mark.parametrize("extra", ["worker.js", "assets/entry.js", "old-form.html", "config.json"])
def test_no_unreviewed_files_or_overwrite(tmp_path, extra):
    out = tmp_path / "review.zip"
    handover.build(out)
    with zipfile.ZipFile(out, "a") as z:
        z.writestr(extra, "obsolete")
    prior = out.read_bytes()
    with pytest.raises(ValueError):
        handover.verify(out)
    with pytest.raises(ValueError):
        handover.build(out)
    assert prior == out.read_bytes()


def test_changed_source_does_not_create_a_review_file(tmp_path):
    wrong = tmp_path / "wrong.html"
    wrong.write_bytes(b"<form></form>")
    with patch.object(offline, "SOURCE", wrong), pytest.raises(ValueError):
        handover.build(tmp_path / "bad.zip")
    assert not (tmp_path / "bad.zip").exists()
