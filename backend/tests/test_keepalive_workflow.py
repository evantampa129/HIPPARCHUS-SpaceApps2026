"""The keep-alive workflow only does a plain GET of the Space home page (no secrets, no other host, no write)."""
import re
from pathlib import Path

W = (Path(__file__).resolve().parents[2] / ".github/workflows/keepalive.yml").read_text()
HOST = "https://evantampa129-hipparchus.hf.space/"


def test_it_runs_every_six_hours_and_by_hand():
    assert re.search(r"cron:\s*\"\d+ \*/6 \* \* \*\"", W) and "workflow_dispatch:" in W


def test_it_only_gets_the_one_host_and_uses_no_secret():
    urls = set(re.findall(r"https?://[^\s'\"]+", W))
    assert urls == {HOST}, urls
    assert "secrets." not in W and "${{" not in W
    assert "permissions: {}" in W
    for bad in ("-X ", "--request", "-d ", "--data", "-F ", "--form", "-T ", "POST", "PUT", "DELETE", "-H ", "--header"):
        assert bad not in W, bad


def test_it_retries_three_times_and_fails_on_a_non_2xx():
    assert "for try in 1 2 3" in W and "sleep" in W and "2??)" in W and "exit 1" in W
