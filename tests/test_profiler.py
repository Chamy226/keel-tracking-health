"""A CSV with gaps and repeated rows scores below 100."""

from src.profiler import profile_dataset


def test_profile_flags_missing_values_and_duplicates(tmp_path):
    source = tmp_path / "customers.csv"
    source.write_text(
        "email,plan\n"
        "ada@example.com,pro\n"
        ",pro\n"
        "ada@example.com,pro\n"
        ",free\n",
        encoding="utf-8",
    )

    result = profile_dataset(str(source))

    email = next(column for column in result["columns"] if column["name"] == "email")
    assert email["missing_count"] == 2
    assert email["unique_count"] == 1
    assert email["inferred_type"] == "string"
    assert result["row_count"] == 4
    assert result["duplicate_rows"] == 1
    assert result["health_score"] < 100
    assert result["health_score"] == 65
    details = [finding["detail"] for finding in result["findings"]]
    assert "Column 'email' is missing 50% of values" in details
    assert any(finding["break_type"] == "duplicate_rows" for finding in result["findings"])
