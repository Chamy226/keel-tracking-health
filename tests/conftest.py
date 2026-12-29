"""Global test configuration."""

import pytest

from src import config


@pytest.fixture(autouse=True)
def _enable_ai_for_tests(monkeypatch):
    """Enable remote AI for all tests by default, preserving existing test behavior."""
    monkeypatch.setattr(config, "AI_ENABLED", True)
