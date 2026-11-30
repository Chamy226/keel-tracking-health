from html import unescape
from pathlib import Path

from src.scorer import score

ROOT = Path(__file__).resolve().parents[1]

EXPECTED = {
    ("unknown_event", "page_view", None),
    ("missing_property", "purchase", "amount"),
    ("type_mismatch", "purchase", "amount"),
    ("missing_property", "signup", "email"),
    ("pii", "signup", "email"),
}


def test_detects_exactly_five_planted_bugs(tmp_path):
    report_path = tmp_path / "report.html"
    result = score(
        ROOT / "data" / "dictionary.yaml",
        ROOT / "data" / "events.jsonl",
        report_path,
    )

    found = {
        (finding["break_type"], finding["event_name"], finding["property_name"])
        for finding in result["findings"]
    }

    assert found == EXPECTED
    assert len(result["findings"]) == 5
    assert result["health_score"] == 50
    assert result["indicator"] == "red"

    html = report_path.read_text()
    visible = unescape(html)
    assert "50" in visible
    assert "red" in html
    for _break_type, event_name, property_name in EXPECTED:
        assert event_name in visible
        if property_name is not None:
            assert property_name in visible
    for finding in result["findings"]:
        assert finding["summary"] in visible
