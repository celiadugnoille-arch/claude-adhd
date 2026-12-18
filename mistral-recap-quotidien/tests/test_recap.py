import mistralai.workflows as workflows
from recap.quotidien import (
    RecapInput,
    RecapOutput,
    build_digest_prompt,
    extract_tool_text,
    parse_json_payload,
    summarize_records,
)


def test_input_defaults():
    inp = RecapInput()
    assert inp.github_owner == "celiadugnoille-arch"
    assert inp.github_repo == "claude-adhd"
    assert inp.lookback_days == 1
    assert inp.notion_page_id is None


def test_input_rejects_bad_lookback():
    import pytest
    from pydantic import ValidationError

    with pytest.raises(ValidationError):
        RecapInput(lookback_days=0)
    with pytest.raises(ValidationError):
        RecapInput(lookback_days=99)


def test_output_model():
    out = RecapOutput(digest="# Recap", generated_at="2026-01-01T00:00:00+00:00", source_status={"github": "ok"})
    assert out.source_status["github"] == "ok"


def test_extract_tool_text_mcp_content():
    result = {"content": [{"type": "text", "text": '{"a": 1}'}, {"type": "image", "data": "..."}]}
    assert extract_tool_text(result) == '{"a": 1}'


def test_extract_tool_text_plain_and_wrapped():
    assert extract_tool_text("hello") == "hello"
    assert extract_tool_text(None) == ""
    assert extract_tool_text({"result": {"x": [1, 2]}}) == '{"x": [1, 2]}'


def test_parse_json_payload_plain_and_fenced():
    assert parse_json_payload('[{"title": "A"}]') == [{"title": "A"}]
    assert parse_json_payload('```json\n[{"title": "B"}]\n```') == [{"title": "B"}]
    assert parse_json_payload("pas du json") is None


def test_summarize_records_projects_fields():
    payload = {"issues": [{"number": 1, "title": "Bug", "body": "secret", "extra": 1}, {"number": 2, "title": "Feature"}]}
    out = summarize_records(payload, limit=10, fields=["number", "title"])
    assert out == [{"number": 1, "title": "Bug"}, {"number": 2, "title": "Feature"}]
    assert summarize_records(None, 5, ["title"]) == []
    assert summarize_records(["x", "y"], 1, ["title"]) == [{"value": "x"}]


def test_build_digest_prompt_contains_data_and_sections():
    prompt = build_digest_prompt({"github": {"status": "ok"}, "lookback_days": 1})
    assert "Projets" in prompt and "Tâches" in prompt and "Aujourd'hui" in prompt
    assert '"lookback_days": 1' in prompt


def test_workflow_is_discoverable():
    classes = workflows.discover_all_workflows_in_package("recap")
    names = {workflows.get_workflow_definition(c).name for c in classes}
    assert "recap-quotidien" in names
