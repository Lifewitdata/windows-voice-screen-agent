from sam_ai.actions import validate_action
from sam_ai.agent import SamAgent, build_agent
from sam_ai.capture import demo_screenshot
from sam_ai.config import Settings
from sam_ai.executor import Executor
from sam_ai.planner import DemoPlanner
from sam_ai.uia_tree import demo_elements


def _agent(tmp_path, approval=None):
    return SamAgent(
        planner=DemoPlanner(), capture_fn=demo_screenshot, elements_fn=demo_elements,
        approval_callback=approval, log_path=tmp_path / "runs.jsonl", provider_name="demo",
    )


def test_dry_run_executor_acts_nothing():
    executor = Executor(mode="dry-run")
    result = executor.execute(validate_action({"action": "click_xy", "x": 10, "y": 20}))
    assert result.success and result.acted is False
    assert "dry-run" in result.message


def test_guide_executor_acts_nothing():
    executor = Executor(mode="guide")
    executor.set_elements(demo_elements())
    result = executor.execute(validate_action({"action": "click_element", "element_id": 3}))
    assert result.success and result.acted is False
    assert "Export" in result.message


def test_agent_instant_command(tmp_path):
    result = _agent(tmp_path).run("scroll down", mode="dry-run")
    assert result.success and result.source == "instant" and result.steps == 1


def test_agent_demo_search_flow(tmp_path):
    result = _agent(tmp_path).run("search for data analyst jobs", mode="dry-run")
    assert result.success and result.source == "demo"
    assert [a["type"] for a in result.actions] == ["click_element", "type_text", "click_element", "done"]


def test_agent_blocks_password_element(tmp_path):
    class PasswordPlanner:
        source = "demo"
        provider_name = "demo"

        def plan(self, task, screenshot, elements, history):
            return validate_action({"action": "click_element", "element_id": 4})

    agent = SamAgent(planner=PasswordPlanner(), capture_fn=demo_screenshot,
                           elements_fn=demo_elements, log_path=tmp_path / "runs.jsonl")
    result = agent.run("do the thing", mode="drive")
    assert result.success is False and result.safety_blocks == 1


def test_agent_high_risk_denied_without_approval(tmp_path):
    class SendPlanner:
        source = "demo"
        provider_name = "demo"

        def plan(self, task, screenshot, elements, history):
            return validate_action({"action": "click_element", "element_id": 2})

    elements = demo_elements()
    elements[2] = elements[2].__class__(2, "Send email", "Button", (710, 160, 820, 200))
    agent = SamAgent(planner=SendPlanner(), capture_fn=demo_screenshot,
                           elements_fn=lambda: elements, log_path=tmp_path / "runs.jsonl")
    result = agent.run("finish this", mode="drive")
    assert result.success is False and result.safety_blocks == 1


def test_build_agent_demo(tmp_path):
    settings = Settings(log_path=tmp_path / "runs.jsonl")
    agent = build_agent("demo", settings)
    result = agent.run("open notepad please", mode="dry-run")
    assert result.success
