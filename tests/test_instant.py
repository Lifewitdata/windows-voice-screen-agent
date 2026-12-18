from sam_ai.instant import parse_instant_command


def test_scroll_down_and_up():
    assert parse_instant_command("scroll down").params == {"direction": "down", "amount": 5}
    assert parse_instant_command("scroll up 3").params == {"direction": "up", "amount": 3}


def test_hinglish_scroll():
    assert parse_instant_command("neeche scroll karo").params["direction"] == "down"
    assert parse_instant_command("upar karo").params["direction"] == "up"


def test_tabs_and_zoom():
    assert parse_instant_command("next tab").params["keys"] == ["ctrl", "tab"]
    assert parse_instant_command("agla tab").params["keys"] == ["ctrl", "tab"]
    assert parse_instant_command("pichla tab").params["keys"] == ["ctrl", "shift", "tab"]
    assert parse_instant_command("zoom in").params["keys"] == ["ctrl", "="]
    assert parse_instant_command("zoom out").params["keys"] == ["ctrl", "-"]


def test_press_and_type():
    assert parse_instant_command("press ctrl+t").params["keys"] == ["ctrl", "t"]
    assert parse_instant_command("enter dabao").params["keys"] == ["enter"]
    assert parse_instant_command('type "hello world"').params["text"] == "hello world"
    assert parse_instant_command("type hello").params["text"] == "hello"
    assert parse_instant_command("hello likho").params["text"] == "hello"


def test_open_variants():
    assert parse_instant_command("open Notepad").params == {"app": "Notepad"}
    assert parse_instant_command("chrome kholo").params == {"app": "chrome"}
    assert parse_instant_command("open downloads").params == {"folder": "downloads"}
    assert parse_instant_command("open example.com").params == {"url": "https://example.com"}


def test_click_variants_and_unknown():
    assert parse_instant_command("click").type == "click"
    assert parse_instant_command("double click karo").type == "double_click"
    assert parse_instant_command("right click").type == "right_click"
    assert parse_instant_command("summarize this screen for me") is None
    assert parse_instant_command("") is None
