"""Config module is UI-aware; core modules are UI-free."""

from pathlib import Path

from src import config


def test_config_imports_streamlit():
    source = (Path(__file__).resolve().parents[1] / "src" / "config.py").read_text(
        encoding="utf-8"
    )
    assert "import streamlit" in source


def test_ai_summary_is_ui_free():
    source = (Path(__file__).resolve().parents[1] / "src" / "ai_summary.py").read_text(
        encoding="utf-8"
    )
    assert "import streamlit" not in source
    assert "st.secrets" not in source
    assert "from src.config import" in source


def test_scorer_is_ui_free():
    source = (Path(__file__).resolve().parents[1] / "src" / "scorer.py").read_text(
        encoding="utf-8"
    )
    assert "import streamlit" not in source
    assert "st." not in source
