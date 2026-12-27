"""Unit tests for MatchSimulator pacing (demo cadence & eng-aus-live variable delays)."""

import random
from types import SimpleNamespace

from app.services.simulator import MatchSimulator


def test_demo_simulator_uses_elapsed_time_compensation() -> None:
    sim = MatchSimulator(match_id="demo", interval_seconds=2.8)
    assert abs(sim.compute_next_delay(None, elapsed=0.0) - 2.8) < 1e-6
    assert abs(sim.compute_next_delay(None, elapsed=0.5) - 2.3) < 1e-6
    assert sim.compute_next_delay(None, elapsed=3.5) == 0.2


def test_eng_aus_variable_pacing_and_break_pauses() -> None:
    sim = MatchSimulator(
        match_id="eng-aus-live",
        variable_pacing=True,
        min_interval_seconds=12.0,
        max_interval_seconds=20.0,
        break_extra_min_seconds=8.0,
        break_extra_max_seconds=12.0,
        rng=random.Random(42),
    )

    normal_ball = SimpleNamespace(
        ball_in_over=3, extra_type=None, is_legal=True, is_wicket=False
    )
    sixth_legal_ball = SimpleNamespace(
        ball_in_over=6, extra_type=None, is_legal=True, is_wicket=False
    )
    sixth_wide_ball = SimpleNamespace(
        ball_in_over=6, extra_type="wide", is_legal=False, is_wicket=False
    )
    wicket_ball = SimpleNamespace(
        ball_in_over=2, extra_type=None, is_legal=True, is_wicket=True
    )

    for _ in range(50):
        d = sim.compute_next_delay(normal_ball, elapsed=0.1)
        assert 12.0 <= d <= 20.0

    for _ in range(50):
        d = sim.compute_next_delay(sixth_legal_ball, elapsed=0.1)
        assert 20.0 <= d <= 32.0

    for _ in range(50):
        d = sim.compute_next_delay(sixth_wide_ball, elapsed=0.1)
        assert 12.0 <= d <= 20.0

    for _ in range(50):
        d = sim.compute_next_delay(wicket_ball, elapsed=0.1)
        assert 20.0 <= d <= 32.0
