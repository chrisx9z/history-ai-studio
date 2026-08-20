"""Chạy: pytest tests/test_ai_video_orchestrator.py"""
from app.services.ai_video_orchestrator import generate_with_fallback, is_eligible_for_ai_video
from app.services.ai_video_service import MockVideoProvider
from app.services.budget_control import ProjectBudget


def test_is_eligible_detects_keywords():
    assert is_eligible_for_ai_video("Khói bốc lên từ chiến trường") is True
    assert is_eligible_for_ai_video("smoke rising") is True
    assert is_eligible_for_ai_video("Ông nói chuyện với tướng lĩnh") is False


def test_is_eligible_checks_emotion_too():
    assert is_eligible_for_ai_video("", emotion="climax") is True


def test_first_provider_success_skips_second(tmp_path):
    p1, p2 = MockVideoProvider(), MockVideoProvider()
    budget = ProjectBudget(cap_usd=100)
    result = generate_with_fallback("x", 1.0, tmp_path / "out.mp4", [p1, p2], budget)
    assert result.success is True
    assert len(result.attempts) == 1


def test_fallback_to_second_provider_on_failure(tmp_path):
    failing = MockVideoProvider(should_fail=True)
    working = MockVideoProvider(should_fail=False)
    budget = ProjectBudget(cap_usd=100)
    result = generate_with_fallback(
        "x", 1.0, tmp_path / "out.mp4", [failing, working], budget, max_retries_per_provider=1
    )
    assert result.success is True
    assert result.provider_used == "mock"


def test_all_providers_fail_returns_success_false(tmp_path):
    f1, f2 = MockVideoProvider(should_fail=True), MockVideoProvider(should_fail=True)
    budget = ProjectBudget(cap_usd=100)
    result = generate_with_fallback("x", 1.0, tmp_path / "out.mp4", [f1, f2], budget)
    assert result.success is False
    assert result.provider_used is None


def test_over_budget_provider_skipped_without_charging(tmp_path):
    expensive = MockVideoProvider()
    expensive.estimated_cost_usd_per_sec = 1000.0
    budget = ProjectBudget(cap_usd=1.0)
    result = generate_with_fallback("x", 5.0, tmp_path / "out.mp4", [expensive], budget)
    assert result.success is False
    assert budget.status().spent_usd == 0.0


def test_successful_generation_charges_budget_exactly_once(tmp_path):
    provider = MockVideoProvider()
    budget = ProjectBudget(cap_usd=100)
    generate_with_fallback("x", 2.0, tmp_path / "out.mp4", [provider], budget)
    assert budget.status().spent_usd == provider.estimated_cost_usd_per_sec * 2.0
