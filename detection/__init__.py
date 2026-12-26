"""Bot detection. Pure functions over session features: no database, no web server."""

from detection.features import SessionFeatures, build_sequence
from detection.scoring import (
    DEFAULT_CONFIG,
    DetectionConfig,
    DetectionResult,
    SignalContribution,
    score_cohort,
)
from detection.signals import SIGNALS

__all__ = [
    "DEFAULT_CONFIG",
    "DetectionConfig",
    "DetectionResult",
    "SIGNALS",
    "SessionFeatures",
    "SignalContribution",
    "build_sequence",
    "score_cohort",
]
