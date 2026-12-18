import pytest

from sam_ai.actions import ActionValidationError, validate_action
from sam_ai.safety import classify_risk, needs_approval


def test_valid_actions_normalize():
    action = validate_action({"action": "press_keys", "keys": "ctrl+t"})
    assert action.params["keys"] == ["ctrl", "t"]
    action = validate_action({"action": "click_element", "element_id": 2, "reason": "Search"})
    assert action.params == {"element_id": 2}


def test_unknown_action_rejected():
    with pytest.raises(ActionValidationError):
        validate_action({"action": "run_shell", "command": "del everything"})


def test_unsafe_values_rejected():
    with pytest.raises(ActionValidationError):
        validate_action({"action": "open_app", "app": "notepad; shutdown"})
    with pytest.raises(ActionValidationError):
        validate_action({"action": "open_url", "url": "file:///etc/passwd"})
    with pytest.raises(ActionValidationError):
        validate_action({"action": "click_xy", "x": -5, "y": 10})
    with pytest.raises(ActionValidationError):
        validate_action({"action": "wait", "ms": 999999})


def test_high_risk_needs_approval_in_drive_only():
    action = validate_action({"action": "click_element", "element_id": 1})
    assert classify_risk(action, element_name="Send email") == "high"
    assert needs_approval(action, "drive", element_name="Send email") is True
    assert needs_approval(action, "dry-run", element_name="Send email") is False
    assert needs_approval(action, "guide", element_name="Send email") is False


def test_close_shortcuts_are_high_risk():
    assert classify_risk(validate_action({"action": "press_keys", "keys": ["alt", "f4"]})) == "high"
    assert classify_risk(validate_action({"action": "press_keys", "keys": ["ctrl", "w"]})) == "high"


def test_low_and_medium_risk():
    assert classify_risk(validate_action({"action": "scroll", "direction": "down"})) == "low"
    assert classify_risk(validate_action({"action": "type_text", "text": "hello"})) == "medium"
    # Typing the word send in a document is not sending.
    assert classify_risk(validate_action({"action": "type_text", "text": "please send the report"})) == "medium"
