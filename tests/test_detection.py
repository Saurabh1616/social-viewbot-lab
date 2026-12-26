import math
from dataclasses import fields, replace

import pytest

from detection import DEFAULT_CONFIG, DetectionConfig, SessionFeatures, build_sequence, score_cohort
from detection.signals import (
    Cohort,
    abnormal_timing,
    consistent_watch_time,
    identical_pattern,
    missing_interaction,
    repeated_behaviour,
    repeated_user_agent,
    request_frequency,
)


def session(i: int = 0, **kw) -> SessionFeatures:
    base = dict(session_id=f"s{i}", platform="reels", video_id="v", started_at=1000.0 + i * 7,
                duration_ms=6000, watch_ms=5000, user_agent=f"UA {i}", viewport="1280x720",
                trusted_interactions=3, sequence=(("play", 0), ("pointer", 800 + i * 900)))
    return SessionFeatures(**{**base, **kw})


def strength(signal, sessions, index=0):
    return signal(sessions[index], Cohort(sessions)).strength


def test_detector_never_receives_ground_truth():
    names = {f.name for f in fields(SessionFeatures)}
    assert not names & {"session_type", "profile", "kind", "label", "webdriver", "plan"}


def test_sequence_collapses_gestures_but_keeps_separate_clicks():
    events = [("first_frame", 5), ("play", 0), ("pointer", 100), ("pointer", 350), ("click", 400),
              ("click", 900), ("visible", 950), ("pause", 910)]
    assert build_sequence(events) == (
        ("play", 0), ("pointer", 100), ("click", 400), ("click", 900), ("pause", 910))


class TestIdenticalPattern:
    def test_fires_on_copies_even_with_different_user_agents(self):
        copies = [session(i, sequence=(("play", 0), ("click", 1000 + i * 20))) for i in range(6)]
        assert strength(identical_pattern, copies) == 1

    def test_two_alike_is_not_enough(self):
        pair = [session(i, sequence=(("play", 0),)) for i in range(2)]
        assert strength(identical_pattern, pair) == 0

    def test_different_moments_do_not_match(self):
        assert strength(identical_pattern, [session(i) for i in range(6)]) == 0

    def test_different_watch_times_do_not_match(self):
        s = [session(i, sequence=(("play", 0),), watch_ms=3000 + i * 1000) for i in range(6)]
        assert strength(identical_pattern, s) == 0


def test_repeated_behaviour_needs_one_fingerprint():
    same = [session(i, user_agent="X") for i in range(6)]
    assert strength(repeated_behaviour, same) == 1
    assert strength(repeated_behaviour, [session(i) for i in range(6)]) == 0
    assert strength(repeated_behaviour, same[:2]) == 0


def test_consistent_watch_time():
    steady = [session(i, user_agent="X", watch_ms=5000 + i * 10) for i in range(5)]
    varied = [session(i, user_agent="X", watch_ms=2000 + i * 2000) for i in range(5)]
    assert strength(consistent_watch_time, steady) == 1
    assert strength(consistent_watch_time, varied) == 0
    assert strength(consistent_watch_time, steady[:3]) == 0


@pytest.mark.parametrize(("loads", "duration", "fires"), [
    (1, 1000, False), (2, 1000, False), (4, 6000, True), (3, 60_000, False)])
def test_request_frequency(loads, duration, fires):
    s = [session(page_loads=loads, duration_ms=duration)]
    assert (strength(request_frequency, s) > 0) is fires


def test_missing_interaction():
    assert strength(missing_interaction, [session(trusted_interactions=0)]) == 1
    assert strength(missing_interaction, [session(trusted_interactions=1)]) == 0
    assert strength(missing_interaction, [session(trusted_interactions=0, watch_ms=1000)]) == 0
    scripted = session(trusted_interactions=0, synthetic_interactions=3)
    assert "dispatched by script" in missing_interaction(scripted, Cohort([scripted])).explanation


def test_repeated_user_agent():
    crowd = [session(i, user_agent="X" if i < 8 else f"other {i}") for i in range(10)]
    assert strength(repeated_user_agent, crowd) == 1
    assert strength(repeated_user_agent, crowd, 9) == 0
    assert strength(repeated_user_agent, [session(user_agent="… HeadlessChrome/131")]) == 1


def test_abnormal_timing():
    metronome = [session(i, user_agent="X", started_at=100 + i * 3) for i in range(6)]
    irregular = [session(i, user_agent="X", started_at=t) for i, t in enumerate([0, 1, 14, 16, 45, 47])]
    assert strength(abnormal_timing, metronome) == 1
    assert strength(abnormal_timing, irregular) == 0
    assert strength(abnormal_timing, [session(duration_ms=600)]) > 0


class TestScoring:
    def test_empty_batch(self):
        assert score_cohort([]) == {}

    def test_varied_people_score_as_human(self):
        s = [session(i, watch_ms=2500 + i * 1300) for i in range(8)]
        assert {r.verdict for r in score_cohort(s).values()} == {"human"}

    def test_copied_bots_are_suspicious_with_reasons(self):
        s = [session(i, user_agent="X", trusted_interactions=0, sequence=(("play", 0),))
             for i in range(8)]
        for r in score_cohort(s).values():
            assert r.verdict == "suspicious"
            assert len(r.signals) >= 4
            assert all(c.explanation.endswith(".") for c in r.signals)

    def test_contributions_add_up_to_the_score(self):
        s = [session(i, user_agent="X", trusted_interactions=0) for i in range(6)]
        for r in score_cohort(s).values():
            assert math.isclose(sum(c.contribution for c in r.signals), r.score, abs_tol=1e-3)
            assert 0 <= r.score < 1

    def test_one_signal_at_full_strength_scores_its_weight(self):
        r = score_cohort([session(trusted_interactions=0)])["s0"]
        assert r.score == pytest.approx(DEFAULT_CONFIG.weights["missing_interaction"])
        assert r.verdict == "review"

    def test_zero_weight_switches_a_signal_off(self):
        config = replace(DEFAULT_CONFIG, weights={**DEFAULT_CONFIG.weights, "missing_interaction": 0})
        assert score_cohort([session(trusted_interactions=0)], config)["s0"].signals == ()

    def test_only_limits_output_not_context(self):
        s = [session(i, user_agent="X", trusted_interactions=0) for i in range(6)]
        assert score_cohort(s, only=["s2"]) == {"s2": score_cohort(s)["s2"]}

    @pytest.mark.parametrize("bad", [
        {"weights": {"nope": 0.5}}, {"weights": {"missing_interaction": 1.0}},
        {"review_threshold": 0.7, "suspicious_threshold": 0.6}])
    def test_invalid_config(self, bad):
        with pytest.raises(ValueError):
            DetectionConfig(**bad)
