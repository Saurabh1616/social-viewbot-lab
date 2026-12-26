"""Experiment planning and the local-only guard. No browser needed."""

from collections import Counter
from dataclasses import replace

import pytest
from pydantic import ValidationError

from automation.guard import TargetNotAllowed, is_same_origin, require_loopback, verify_mock_platform
from automation.planner import ExperimentSpec, build_plan
from automation.profiles import PROFILES
from backend.config import LabSettings
from backend.schemas import ExperimentIn
from test_environment.catalog import VIDEOS, videos_by_platform

SPEC = ExperimentSpec(platform="both", session_count=60, concurrency=4, bot_percent=50,
                      min_watch_s=2, max_watch_s=10, profiles=tuple(PROFILES), seed=42)


def plan(**kw):
    return build_plan(replace(SPEC, **kw), videos_by_platform())


def test_same_seed_same_plan():
    assert plan() == plan()
    assert plan() != plan(seed=43)


@pytest.mark.parametrize(("count", "percent", "bots"), [(60, 50, 30), (1, 0, 0), (1, 100, 1), (7, 30, 2)])
def test_session_count_and_mix(count, percent, bots):
    sessions = plan(session_count=count, bot_percent=percent)
    assert len(sessions) == count
    assert Counter(s.kind for s in sessions)["automated"] == bots


def test_randomness_stays_in_bounds():
    for s in plan(session_count=200):
        if s.profile != "page_refresher":  # runs for a fixed number of reloads instead
            assert 2 <= s.watch_s <= 10
        assert s.arrival_s >= 0
        assert VIDEOS[s.video_id].platform == s.platform
        for a in s.actions:
            assert 0 <= a.at <= s.watch_s
            assert 0 <= a.x <= s.viewport[0] and 0 <= a.y <= s.viewport[1]


def test_platform_and_profile_selection():
    sessions = plan(platform="reels", profiles=("skimmer", "fixed_timer"))
    assert {s.platform for s in sessions} == {"reels"}
    assert {s.profile for s in sessions} == {"skimmer", "fixed_timer"}
    assert len({s.watch_s for s in sessions if s.profile == "fixed_timer"}) == 1


@pytest.mark.parametrize("url", [
    "https://www.youtube.com/watch?v=x", "http://instagram.com", "http://192.168.1.10:8000",
    "http://10.0.0.1", "http://0.0.0.0:8000", "http://localhost.example.com", "http://127.0.0.1.nip.io",
    "http://user@127.0.0.1", "http://127.0.0.1@example.com", "https://127.0.0.1", "file:///etc/passwd",
    "http://2130706433", "", "http://127.0.0.1:notaport"])
def test_guard_rejects_everything_but_this_machine(url):
    with pytest.raises(TargetNotAllowed):
        require_loopback(url)


def test_guard_accepts_loopback():
    assert require_loopback("http://127.0.0.1:8000/x") == "http://127.0.0.1:8000"
    assert is_same_origin("http://127.0.0.1:8000/mock/reels", "http://127.0.0.1:8000")
    assert not is_same_origin("http://127.0.0.1:9999/", "http://127.0.0.1:8000")
    assert not is_same_origin("https://example.com/", "http://127.0.0.1:8000")


def test_settings_reject_a_remote_target():
    with pytest.raises(ValidationError):
        LabSettings(_env_file=None, target_url="http://example.com")


def test_guard_needs_the_lab_marker():
    with pytest.raises(TargetNotAllowed):
        verify_mock_platform("http://127.0.0.1:1", timeout=1)


@pytest.mark.parametrize("bad", [
    {"name": "   "}, {"session_count": 0}, {"session_count": 201}, {"concurrency": 9},
    {"min_watch_s": 8, "max_watch_s": 8}, {"profiles": ["nope"]}, {"bot_percent": 101},
    {"profiles": ["skimmer"], "bot_percent": 50}, {"profiles": ["fixed_timer"], "bot_percent": 99},
    {"target_url": "https://www.youtube.com"}])
def test_experiment_validation(bad):
    with pytest.raises(ValidationError):
        ExperimentIn(**{"name": "Test", **bad})
