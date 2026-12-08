import json
from uuid import uuid4

import httpx
import pytest

from python_backend.services.ai import ai_service
from python_backend.services.duplicates import duplicates_service
from python_backend.services.trends import trends_service
from python_backend.services.topic_selector import topic_selector_service


NEWS = {"title": "New album announced", "url": "https://example.com/album", "source": "Example News", "snippet": "The artist announced a new album."}


@pytest.mark.parametrize("separator", [r"\n\n", r"\r\n\r\n", "\\\n\\\n"])
def test_caption_removes_only_newline_escape_separators(separator):
    caption = "First paragraph." + separator + "Second paragraph with C:\\Music and https://example.com/a/b."
    result = ai_service._normalize_caption_text(caption)
    assert result == "First paragraph.\n\nSecond paragraph with C:\\Music and https://example.com/a/b."


def test_rss_extracts_bounded_news_without_fetching_articles(monkeypatch):
    news_xml = "".join(f"<ht:news_item><ht:news_item_title><![CDATA[<b>New album announced</b>]]></ht:news_item_title><ht:news_item_url>https://example.com/album</ht:news_item_url><ht:news_item_source>Example News</ht:news_item_source><ht:news_item_snippet>The artist announced a new album.</ht:news_item_snippet></ht:news_item>" for _ in range(8))
    rss = f'<rss xmlns:ht="https://trends.google.com/trending/rss"><channel><item><title>Music</title><pubDate>Mon, 27 Jul 2026 10:00:00 GMT</pubDate>{news_xml}</item></channel></rss>'
    calls = []
    def fetch(url, **kwargs):
        calls.append(url)
        return httpx.Response(200, text=rss, request=httpx.Request("GET", url))
    monkeypatch.setattr(httpx, "get", fetch)
    item = trends_service.collect_trending_topics(country="ar").items[0]
    assert calls == [trends_service.GOOGLE_TRENDS_RSS_URL]
    assert item["country"] == "AR"
    assert item["date"] == "2026-07-27"
    assert item["related_news"] == [NEWS]


@pytest.mark.parametrize("reused", [False, True])
def test_news_survives_duplicates_selection_and_ai_output(monkeypatch, tmp_path, reused):
    topic = {"title": "Music", "normalized_title": "music", "source": "google_trends", "score": 5, "date": "2026-07-27", "country": "AR", "related_news": [NEWS]}
    existing = [{**topic, "id": 7, "used": 0}] if reused else []
    monkeypatch.setattr(duplicates_service.topic_repository, "get_all_topics", lambda: existing)
    persisted = []
    def create(item):
        persisted.append(item)
        return {**item, "id": 7}
    monkeypatch.setattr(duplicates_service.topic_repository, "create_topic", create)
    payload = {"schema_version": "1.0", "run_id": str(uuid4()), "participant": "participante-2", "stage": "trends", "generated_at": "2026-07-27T12:00:00Z", "status": "success", "data": {"items": [topic]}, "errors": []}
    source = tmp_path / "trends.json"
    source.write_text(json.dumps(payload))
    duplicates = duplicates_service.process_trends_output(source, output_dir=tmp_path)
    selected = topic_selector_service.process_duplicates_output(duplicates, output_dir=tmp_path)
    output = ai_service.process_topic_selector_output(selected, output_dir=tmp_path, config=ai_service.AIConfig(dry_run=True, image_enabled=False))
    data = json.loads(output.read_text())["data"]
    for key in ("related_news", "country", "date"):
        assert data["selected_topic"][key] == topic[key]
    assert NEWS["title"] in data["caption"]
    assert NEWS["source"] not in data["caption"]
    assert len(data["caption"].split("\n\n")) in (2, 3)
    assert all("related_news" not in item for item in persisted)


def test_prompt_uses_news_as_untrusted_context_and_preserves_json(monkeypatch):
    captured = {}
    def post(self, url, **kwargs):
        captured.update(kwargs["json"])
        content = {"headline": "Music", "caption": "First.\n\nSecond.", "description": "D", "hashtags": [], "image_prompt": "I"}
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(content)}}]}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx.Client, "post", post)
    client = ai_service.SpartanAIClient(base_url="http://provider", app_client_api_key="fake")
    result = client.generate({"title": "Music", "related_news": [NEWS], "country": "AR", "date": "2026-07-27"})
    system = captured["messages"][0]["content"]
    assert "no confiables" in system
    assert "sin advertencias" in system
    assert "estilo periodístico directo" in system
    assert "no es la fecha de los hechos" in system
    assert "No menciones Google Trends" in system
    assert "fuentes" in system
    assert json.loads(captured["messages"][1]["content"])["topic"]["related_news"] == [NEWS]
    assert result["caption"] == "First.\n\nSecond."


def test_news_context_limits_and_invalid_urls():
    raw_news = [
        {**NEWS, "url": "javascript:alert(1)"},
        {**NEWS, "url": "http://user:password@example.com/private"},
        {**NEWS, "url": "https://[invalid"},
        *[{**NEWS, "url": f"https://example.com/{index}", "snippet": "x" * 900} for index in range(6)],
    ]
    news = trends_service.normalize_related_news(raw_news)
    assert len(news) == 3
    assert [item["url"] for item in news] == [f"https://example.com/{index}" for index in range(3)]
    assert all(len(item["snippet"]) == 600 for item in news)


def test_caption_preserves_ordinary_backslashes_and_real_paragraphs():
    caption = r"Files C:\news and C:\Music." + "\n\n" + "Actual second paragraph."
    assert ai_service._normalize_caption_text(caption) == caption


def test_no_news_fallback_does_not_invent_a_reason():
    content = ai_service.DryRunAIClient().generate({"title": "Music"})
    assert content["caption"] == "Music aparece entre las tendencias del momento."


def test_caption_does_not_append_source_commentary():
    caption = "La ciudad recibe visitantes.\n\nLa temporada suma actividades."
    result = ai_service._normalize_content({"caption": caption}, {"title": "City", "related_news": [NEWS]})
    assert result["caption"] == caption
