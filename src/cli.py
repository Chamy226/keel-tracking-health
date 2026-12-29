"""CLI entry point for Keel. Validates the service boundary."""

from __future__ import annotations

import os
from pathlib import Path

import click

from src import service


@click.group()
def cli():
    """Keel tracking-health audit tool."""


@cli.command()
@click.argument("dictionary", type=click.Path(exists=True, path_type=Path))
@click.argument("events", type=click.Path(exists=True, path_type=Path))
@click.option("--webhook-url", default=None, help="Webhook to notify after the audit.")
def audit(dictionary: Path, events: Path, webhook_url: str | None):
    """Run an audit against a dictionary and events file."""
    url = webhook_url or os.getenv("KEEL_WEBHOOK_URL")
    secret = os.getenv("KEEL_WEBHOOK_SECRET")
    try:
        outcome = service.run_audit(
            dictionary.read_bytes(),
            events.read_bytes(),
            events.name,
            webhook_url=url,
            webhook_secret=secret,
        )
        click.echo(f"Health Score: {outcome.result['health_score']}/100")
        click.echo(f"Findings: {len(outcome.result['findings'])}")
        click.echo(f"Duration: {outcome.duration_ms}ms")
        click.echo(f"Run: {outcome.run_id}")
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
