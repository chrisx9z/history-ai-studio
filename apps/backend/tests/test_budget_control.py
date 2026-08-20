"""Chạy: pytest tests/test_budget_control.py"""
from app.services.budget_control import ProjectBudget, estimate_cost
from app.services.ai_video_service import CloudVideoProvider


def test_can_afford_within_cap():
    b = ProjectBudget(cap_usd=10.0)
    assert b.can_afford(5.0) is True


def test_can_afford_exactly_at_cap():
    b = ProjectBudget(cap_usd=10.0)
    b.charge("cloud", 5.0)
    assert b.can_afford(5.0) is True  # 5+5=10, dung bang cap - van cho phep


def test_can_afford_rejects_over_cap():
    b = ProjectBudget(cap_usd=10.0)
    b.charge("cloud", 5.0)
    assert b.can_afford(6.0) is False


def test_status_reports_correctly():
    b = ProjectBudget(cap_usd=10.0)
    b.charge("cloud", 3.5)
    s = b.status()
    assert s.spent_usd == 3.5
    assert s.remaining_usd == 6.5
    assert s.over_budget is False


def test_status_over_budget_true_if_charged_past_cap():
    """charge() không tự chặn vượt cap (caller phải tự can_afford() trước) - status()
    phải phản ánh đúng over_budget=True nếu lỡ charge vượt."""
    b = ProjectBudget(cap_usd=1.0)
    b.charge("cloud", 5.0)
    assert b.status().over_budget is True


def test_log_preserves_order():
    b = ProjectBudget(cap_usd=100)
    b.charge("cloud", 1.0)
    b.charge("local_mlx", 0.0)
    assert b.log() == [("cloud", 1.0), ("local_mlx", 0.0)]


def test_estimate_cost_uses_provider_rate():
    cloud = CloudVideoProvider()
    assert estimate_cost(cloud, duration_sec=4.0) == cloud.estimated_cost_usd_per_sec * 4.0
