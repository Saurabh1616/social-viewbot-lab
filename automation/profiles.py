"""Simulated visitors.

Four profiles imitate people and four imitate common view scripts. Two are
deliberately awkward: `background_viewer` is a person who looks like a bot and
`rotating_script` is a bot that dodges the grouping signals. Without them the
detector would look better than it is.
"""

from __future__ import annotations

from dataclasses import dataclass

HUMAN_LIKE, AUTOMATED = "human_like", "automated"

USER_AGENTS = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Safari/605.1.15",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:133.0) Gecko/20100101 Firefox/133.0",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
    "Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1",
    "Mozilla/5.0 (Linux; Android 10; K) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36",
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0",
)
VIEWPORTS = ((1280, 800), (1366, 768), (1440, 900), (1536, 864), (1100, 820))
LOCALES = ("en-US", "en-GB", "de-DE", "es-ES", "en-IN")

HEADLESS_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "HeadlessChrome/131.0.0.0 Safari/537.36"
)
SCRIPT_UA = (
    "Mozilla/5.0 (Windows NT 6.1; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/109.0.0.0 Safari/537.36"
)
REFRESH_UA = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/112.0.0.0 Safari/537.36"
)


@dataclass(frozen=True, slots=True)
class Profile:
    id: str
    label: str
    kind: str
    description: str
    # Where in the experiment's [min, max] watch range this profile sits.
    watch_low: float = 0.0
    watch_high: float = 1.0
    # Bounded number of pointer/scroll/key actions per session.
    actions: tuple[int, int] = (0, 0)
    pause_chance: float = 0.0
    fixed_user_agent: str | None = None


PROFILES: dict[str, Profile] = {
    p.id: p
    for p in (
        Profile("casual_scroller", "Casual scroller", HUMAN_LIKE,
                "Watches part of the video, moves the pointer and scrolls now and then.",
                0.05, 0.75, (2, 5), 0.1),
        Profile("engaged_viewer", "Engaged viewer", HUMAN_LIKE,
                "Watches most of the video, pauses and skips around.",
                0.5, 1.0, (3, 7), 0.6),
        Profile("skimmer", "Skimmer", HUMAN_LIKE,
                "Glances at the video, nudges the page once or twice and leaves.",
                0.0, 0.3, (1, 2)),
        Profile("background_viewer", "Background viewer", HUMAN_LIKE,
                "A person who starts the video and never touches the page. Easy to mistake for a bot.",
                0.3, 1.0),
        Profile("fixed_timer", "Fixed timer", AUTOMATED,
                "Opens the page, waits a fixed time and closes it. Reports a headless user agent.",
                0.4, 0.4, fixed_user_agent=HEADLESS_UA),
        Profile("synthetic_clicker", "Synthetic clicker", AUTOMATED,
                "Dispatches the same scripted clicks at the same moments in every session.",
                0.55, 0.55, (3, 3), fixed_user_agent=SCRIPT_UA),
        Profile("page_refresher", "Page refresher", AUTOMATED,
                "Reloads the page every couple of seconds to collect plays.",
                0.5, 0.5, fixed_user_agent=REFRESH_UA),
        Profile("rotating_script", "Rotating script", AUTOMATED,
                "Varies its watch time and user agent but never interacts. The hardest bot to catch here.",
                0.1, 1.0),
    )
}


def profiles_of(kind: str) -> list[Profile]:
    return [p for p in PROFILES.values() if p.kind == kind]
