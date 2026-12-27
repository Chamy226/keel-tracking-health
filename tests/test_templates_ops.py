import json

import pandas as pd

from src.ops.clean import drop_duplicates, fill_or_drop_nulls, normalize_columns
from src.ops.profile import profile_data
from src.ops.quality import run_quality
from src.templates.registry import (
    OPERATION_REGISTRY,
    get_template,
    list_templates,
    validate_registry,
)


def test_registry_lookup_and_persona_filtering():
    engineer = get_template("e5")
    analyst = get_template("C1")

    assert engineer is not None
    assert engineer.title == "Quality Gate"
    assert engineer.reusable_from_keel is True
    assert analyst is not None
    assert analyst.persona == "analyst"
    assert {template.persona for template in list_templates()} == {
        "analyst",
        "scientist",
        "engineer",
    }
    assert len(list_templates("scientist")) == 1


def test_registry_validates_registered_operations():
    validate_registry()
    assert "quality_gate" in OPERATION_REGISTRY

    unknown_template = get_template("C1")
    assert unknown_template is not None
    for step in unknown_template.steps:
        assert step.operation_key in OPERATION_REGISTRY


def test_quality_operation_returns_contract_result(tmp_path):
    dictionary = tmp_path / "dictionary.yaml"
    events = tmp_path / "events.jsonl"
    dictionary.write_text(
        "events:\n"
        "  purchase:\n"
        "    required:\n"
        "      amount: number\n"
        "      currency: string\n",
        encoding="utf-8",
    )
    events.write_text(
        "\n".join(
            [
                json.dumps(
                    {
                        "event": "purchase",
                        "properties": {"amount": "49", "currency": "USD"},
                    }
                ),
                json.dumps(
                    {
                        "event": "legacy_view",
                        "properties": {"path": "/old"},
                    }
                ),
            ]
        ),
        encoding="utf-8",
    )

    result = run_quality(dictionary, events)

    assert result.step_id == "quality_gate"
    assert result.status == "warning"
    assert result.metrics["finding_count"] == 2
    assert result.metrics["health_score"] == 80
    assert result.table_data
    assert result.table_data[0]["label"]
    assert result.table_data[0]["severity"] in {"critical", "warning", "info"}


def test_profile_operation_returns_counts_and_findings(tmp_path):
    source = tmp_path / "customers.csv"
    source.write_text(
        "Email Address,Plan\n"
        "ada@example.com,pro\n"
        ",free\n"
        "ada@example.com,pro\n",
        encoding="utf-8",
    )

    result = profile_data(source)

    assert result.status == "warning"
    assert result.metrics["row_count"] == 3
    assert result.metrics["column_count"] == 2
    assert result.metrics["duplicate_rows"] == 1
    assert result.metrics["finding_count"] == 2


def test_clean_helpers_return_dataframes_and_results():
    source = pd.DataFrame(
        {
            " Customer Name ": ["Ada", "Ada", None],
            "Plan Type": ["pro", "pro", "free"],
        }
    )

    dropped, duplicate_result = drop_duplicates(source)
    assert len(dropped) == 2
    assert duplicate_result.metrics["removed"] == 1

    normalized, normalize_result = normalize_columns(dropped)
    assert list(normalized.columns) == ["customer_name", "plan_type"]
    assert normalize_result.metrics["changed"] == 2

    filled, fill_result = fill_or_drop_nulls(
        normalized,
        columns=["customer_name"],
        action="fill",
        fill_value="unknown",
    )
    assert filled["customer_name"].tolist() == ["Ada", "unknown"]
    assert fill_result.metrics["changed"] == 1
