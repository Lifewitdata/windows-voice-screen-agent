import pytest

from sam_ai.capture import demo_screenshot
from sam_ai.config import Settings
from sam_ai.planner import DemoPlanner, GeminiPlanner, PlannerUnavailable, parse_json_response
from sam_ai.uia_tree import demo_elements


def test_parse_plain_and_fenced_json():
    assert parse_json_response('{"action": "done"}') == {"action": "done"}
    assert parse_json_response('```json\n{"action": "scroll"}\n```') == {"action": "scroll"}


def test_parse_json_with_surrounding_text():
    text = 'Here is the action: {"action": "type_text", "text": "a {b} c"} hope it helps'
    assert parse_json_response(text)["text"] == "a {b} c"


def test_parse_invalid_json_raises():
    with pytest.raises(ValueError):
        parse_json_response("no json here")
    with pytest.raises(ValueError):
        parse_json_response("")


def test_demo_planner_search_sequence():
    planner = DemoPlanner()
    elements = demo_elements()
    first = planner.plan("search for data analyst jobs", demo_screenshot(), elements, [])
    assert first.type == "click_element" and first.params["element_id"] == 1
    second = planner.plan("search for data analyst jobs", demo_screenshot(), elements, [{"step": 1}])
    assert second.type == "type_text" and second.params["text"] == "data analyst jobs"


def test_gemini_planner_requires_key():
    with pytest.raises(PlannerUnavailable):
        GeminiPlanner(Settings(gemini_api_key=None))


def test_gemini_prompt_marks_screen_text_untrusted():
    planner = GeminiPlanner(Settings(gemini_api_key="test-only-not-a-real-key"))
    prompt = planner.build_prompt("click search", demo_elements(), [])
    assert "untrusted" in prompt
    assert "password" in prompt.lower()
    # Password element name is withheld from the planner.
    assert "[password field]" in prompt
