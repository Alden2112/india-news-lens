import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))
from check_fresh import problems, started, updated

NOW = datetime(2026, 12, 27, 3, 47, tzinfo=timezone.utc)


def page(data):
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")      # as build_site.py writes it
    return f'<!doctype html><script type="application/json" id="data">{blob}</script><script>let a = "</x>";</script>'


def test_the_update_time_is_read_from_the_pages_inline_data():
    html = page({"updated": "27 Dec, 6:15 am", "updated_iso": "2026-12-27T00:45:12+00:00", "stories": [{"headline": "A </script> trick"}]})
    assert updated(html) == datetime(2026, 12, 27, 0, 45, 12, tzinfo=timezone.utc)


def test_a_page_without_data_is_an_error():
    with pytest.raises(ValueError):
        updated("<html>Cloudflare error</html>")


def test_only_runs_from_the_past_day_count():
    runs = [{"created_at": "2026-12-27T03:00:00Z"}, {"created_at": "2026-12-26T03:48:00Z"}, {"created_at": "2026-12-26T03:46:00Z"}]
    assert started(runs, NOW) == 2


def test_problems_flag_an_old_page_and_a_stopped_timer():
    fresh, old = datetime(2026, 12, 27, 1, 0, tzinfo=timezone.utc), datetime(2026, 12, 26, 20, 0, tzinfo=timezone.utc)
    assert problems(fresh, 8, NOW) == []
    assert problems(fresh, 6, NOW) == []
    assert ["7.8 hours old" in p for p in problems(old, 8, NOW)] == [True]
    assert ["Only 5 runs" in p for p in problems(fresh, 5, NOW)] == [True]
    assert len(problems(old, 0, NOW)) == 2
    assert problems(None, None, NOW) == []       # what couldn't be read is reported separately
