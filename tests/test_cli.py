"""CLI entry point validates the service boundary."""

from pathlib import Path

from click.testing import CliRunner

from src.cli import cli

FIXTURES = Path(__file__).resolve().parent / "fixtures"


def test_cli_audit_runs():
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["audit", str(FIXTURES / "dictionary.yaml"), str(FIXTURES / "events.jsonl")],
    )
    assert result.exit_code == 0
    assert "Health Score: 50/100" in result.output
    assert "Findings: 5" in result.output


def test_cli_profile_runs(tmp_path):
    csv_file = tmp_path / "data.csv"
    csv_file.write_text("a,b\n1,2\n3,4\n", encoding="utf-8")
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["profile", str(csv_file)],
    )
    assert result.exit_code == 0
    assert "Rows: 2" in result.output


def test_cli_audit_fails_on_missing_file():
    runner = CliRunner()
    result = runner.invoke(
        cli,
        ["audit", "/tmp/missing.yaml", "/tmp/missing.jsonl"],
    )
    assert result.exit_code != 0
