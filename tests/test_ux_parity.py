"""Profile mode gets the same first-class treatment as audit mode."""

from pathlib import Path

import pytest


def test_demo_available_reflects_generated_data(tmp_path, monkeypatch):
    from src import service

    monkeypatch.setattr(service, "ROOT", tmp_path)
    assert service.demo_available() is False
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "massive_dictionary.yaml").write_text("events: {}\n")
    (tmp_path / "data" / "massive_events.jsonl").write_text("")
    assert service.demo_available() is True


def test_run_demo_raises_when_data_missing(tmp_path, monkeypatch):
    from src import service

    monkeypatch.setattr(service, "ROOT", tmp_path)
    with pytest.raises(FileNotFoundError):
        service.run_demo()


def test_profile_results_show_profile_header(tmp_path):
    from streamlit.testing.v1 import AppTest

    root = Path(__file__).resolve().parents[1]
    at = AppTest.from_file(str(root / "app.py"), default_timeout=30)
    at.run()
    uploaders = list(at.sidebar.file_uploader)
    uploaders[1].upload("events.csv", b"a,b\n1,2\n3,4\n").run()
    next(
        b for b in at.sidebar.button if b.label == "Profile without a dictionary"
    ).click().run()
    assert not at.exception
    assert at.session_state["view"] == "results"
    visible = " ".join((item.value or "") for item in at.markdown)
    assert "Data quality profile" in visible
