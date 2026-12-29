"""CLI entry point for Keel. Validates the service boundary."""

from __future__ import annotations

from pathlib import Path

import click

from src import service


@click.group()
def cli():
    """Keel tracking-health audit tool."""


@cli.command()
@click.argument("dictionary", type=click.Path(exists=True, path_type=Path))
@click.argument("events", type=click.Path(exists=True, path_type=Path))
def audit(dictionary: Path, events: Path):
    """Run an audit against a dictionary and events file."""
    try:
        outcome = service.run_audit(
            dictionary.read_bytes(),
            events.read_bytes(),
            events.name,
        )
        click.echo(f"Health Score: {outcome.result['health_score']}/100")
        click.echo(f"Findings: {len(outcome.result['findings'])}")
        click.echo(f"Duration: {outcome.duration_ms}ms")
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        raise SystemExit(1)


@cli.command()
@click.argument("events", type=click.Path(exists=True, path_type=Path))
def profile(events: Path):
    """Profile an events file without a dictionary."""
    try:
        outcome = service.run_profile(
            events.read_bytes(),
            events.name,
        )
        click.echo(
            f"Health Score: {outcome.result.get('health_score', 'N/A')}"
        )
        click.echo(f"Rows: {outcome.event_count}")
    except Exception as exc:
        click.echo(f"Error: {exc}", err=True)
        raise SystemExit(1)


if __name__ == "__main__":
    cli()
