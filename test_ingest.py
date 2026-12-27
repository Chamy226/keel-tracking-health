"""CSV rows become JSONL events with a nested properties object."""

import json

from src.ingest import normalize_to_jsonl


def test_csv_nests_properties(tmp_path):
    source = tmp_path / "events.csv"
    source.write_text(
        "event_name,user_id,amount\n"
        "purchase,user-1,49\n"
        "purchase,user-2,oops\n",
        encoding="utf-8",
    )
    output = tmp_path / "events.jsonl"

    normalize_to_jsonl(str(source), str(output))

    rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["event"] == "purchase"
    assert rows[0]["properties"] == {"user_id": "user-1", "amount": 49}
    assert "event_name" not in rows[0]["properties"]
    assert rows[1]["properties"]["amount"] == "oops"
