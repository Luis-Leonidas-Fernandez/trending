import json
from datetime import datetime, timezone
from uuid import UUID, uuid4

import pytest

from python_backend.services.pipeline import output_naming
from python_backend.services.trends import trends_service
from python_backend.services.duplicates import duplicates_service
from python_backend.services.topic_selector import topic_selector_service
from python_backend.services.ai import ai_service
from python_backend.services.instagram import instagram_service
from python_backend.services.metrics import metrics_service
from tools.validate_output import validate_output_file


@pytest.fixture
def fixed_clock(monkeypatch):
    class Clock:
        @staticmethod
        def now(tz):
            return datetime(2026, 12, 9, 2, 59, 1, tzinfo=timezone.utc).astimezone(tz)

    monkeypatch.setattr(output_naming, "datetime", Clock)


def test_output_stem_uses_argentina_date_and_run_id(fixed_clock):
    run_id = UUID("12345678-1234-5678-1234-567812345678")
    assert output_naming.output_stem("ai", run_id) == "ai_v1_2026-12-08_23-59-01_12345678"


def test_outputs_in_same_second_keep_unique_run_suffix(fixed_clock):
    stems = {output_naming.output_stem("ai", uuid4()) for _ in range(100)}
    assert len(stems) == 100
    assert all(stem.startswith("ai_v1_2026-12-08_23-59-01_") for stem in stems)


@pytest.mark.parametrize("service,method,stage", [
    (duplicates_service, "process_trends_output", "duplicates"),
    (topic_selector_service, "process_duplicates_output", "topic_selector"),
    (ai_service, "process_topic_selector_output", "ai"),
    (instagram_service, "process_ai_output", "instagram"),
    (metrics_service, "process_instagram_output", "metrics"),
])
def test_error_outputs_use_dated_names_and_keep_utc_metadata(tmp_path, fixed_clock, service, method, stage):
    path = getattr(service, method)(tmp_path / "missing.json", output_dir=tmp_path)
    output = validate_output_file(path)
    assert path.name == f"{stage}_v1_2026-12-08_23-59-01_{str(output.run_id)[:8]}.json"
    assert output.status == "error"
    assert output.generated_at.utcoffset().total_seconds() == 0


def test_trends_output_uses_dated_name_without_overwriting_history(tmp_path, fixed_clock, monkeypatch):
    old = tmp_path / "trends_v1_12345678.json"
    old.write_text("historical", encoding="utf-8")
    monkeypatch.setattr(trends_service, "collect_trending_topics", lambda **kwargs:
                        trends_service.TrendsResult(items=[], country="AR", used_fallback=False, error=None))
    path = trends_service.save_trends_output(output_dir=tmp_path)
    payload = json.loads(path.read_text())
    assert path.name == f"trends_v1_2026-12-08_23-59-01_{payload['run_id'][:8]}.json"
    assert old.read_text() == "historical"


def test_manual_reuse_output_uses_dated_name(tmp_path, fixed_clock):
    topic = {"id": 1, "title": "Topic", "normalized_title": "topic", "source": "google_trends", "score": 1, "used": 1}
    path = topic_selector_service.create_reuse_topic_output(topic, output_dir=tmp_path)
    output = validate_output_file(path)
    assert path.name == f"topic_selector_v1_2026-12-08_23-59-01_{str(output.run_id)[:8]}.json"
    assert output.data["selected_topic"]["used"] == 1


def test_simulated_publication_output_uses_dated_name(tmp_path, fixed_clock, monkeypatch):
    monkeypatch.setattr(instagram_service, "simulate_publication", lambda post_id: {"post": {"id": post_id}})
    path = instagram_service.process_simulated_publication(1, output_dir=tmp_path)
    output = validate_output_file(path)
    assert path.name == f"instagram_v1_2026-12-08_23-59-01_{str(output.run_id)[:8]}.json"
    assert output.status == "success"
