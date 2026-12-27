"""Health math lives in exactly one place."""

from src.taxonomy import POINTS_PER_BREAK, health_score_from_findings


def test_health_math_boundaries():
    assert health_score_from_findings(0) == 100
    assert health_score_from_findings(1) == 100 - POINTS_PER_BREAK
    assert health_score_from_findings(10) == 0
    assert health_score_from_findings(50) == 0


def test_scorer_reexports_points_constant():
    from src import scorer

    assert scorer.POINTS_PER_BREAK == POINTS_PER_BREAK
