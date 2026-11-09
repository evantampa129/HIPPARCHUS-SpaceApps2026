"""No silent limits: every limit the live image sets is declared with the place where a visitor is told about it, and each place is checked.

Adding a HIPPARCHUS_*RATE*, *MAX* or *LIVE_MAX* setting to Dockerfile.live without declaring it here fails the first test."""
import re
from pathlib import Path

from hipparchus import budget, epoch_select

ROOT = Path(__file__).resolve().parents[2]

# setting -> (what the visitor sees, checked below)
SURFACES = {
    "HIPPARCHUS_RATE_ANALYZE": "429 detail names the limit and how long to wait; retry-after header",
    "HIPPARCHUS_RATE_SEARCH": "429 detail and retry-after header",
    "HIPPARCHUS_MAX_ANALYSES": "429/503 detail 'already running' / 'server is busy'",
    "HIPPARCHUS_MAX_EPOCHS": "epoch_cap {used, available, first_date, last_date} in the analysis and the notice in the page",
    "HIPPARCHUS_LIVE_MAX_ANALYSES_PER_DAY": "503 detail names the daily budget and the reset time",
    "HIPPARCHUS_LIVE_MAX_SEARCHES_PER_DAY": "503 detail names the daily budget and the reset time",
    "HIPPARCHUS_LIVE_MAX_DOWNLOAD_MB_PER_DAY": "503 detail names the daily budget and the reset time",
}


# The names of the rate and size limit settings that the live image sets.
def _limit_settings():
    text = (ROOT / "deploy" / "Dockerfile.live").read_text()
    return set(re.findall(r"\b(HIPPARCHUS_(?:RATE_\w+|MAX_\w+|LIVE_MAX_\w+))=", text))


def test_every_limit_setting_of_the_live_image_is_declared_as_surfaced():
    assert _limit_settings() == set(SURFACES), (_limit_settings() ^ set(SURFACES))


def test_rate_and_busy_refusals_say_what_and_when():
    src = (ROOT / "backend/hipparchus/guard.py").read_text()
    assert "Try again in {seconds} s." in src and 'b"retry-after"' in src
    assert "already have a request running" in src and "The server is busy" in src


def test_the_daily_budget_refusal_names_the_budget_and_the_reset():
    d = budget.LiveBudget.__new__(budget.LiveBudget)
    d.seconds_to_reset = lambda: 123
    dec = d._exhausted("analyses")
    assert dec.ok is False
    assert "daily live analyses budget" in dec.message and "00:00 UTC" in dec.message and dec.retry_after == 123


def test_the_epoch_cap_is_reported_with_used_available_and_the_date_span():
    assert hasattr(epoch_select, "date_range")
    pipeline_src = (ROOT / "backend/hipparchus/pipeline.py").read_text()
    assert '"cap_dates"' in pipeline_src
    assert "epoch_cap" in pipeline_src and all(k in pipeline_src for k in ("first_date", "last_date", "available"))


def test_the_page_shows_each_surface():
    app = (ROOT / "frontend/src/App.tsx").read_text()
    assert "capNotice(" in app and "retrySeconds" in app
    cap = (ROOT / "frontend/src/epochCap.ts").read_text()
    assert "epochs used" in cap
