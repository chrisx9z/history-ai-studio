"""Budget Control - mục 21 Phase 4, mục 26 (Rủi ro & Pháp lý - chi phí cloud API).

Hoàn toàn không cần AI/model - logic thuần, test được 100% trong mọi môi trường. Đây là
phần Phase 4 duy nhất có thể "chạy thật" ý nghĩa trong sandbox không có GPU/mạng, nên viết
kỹ và test kỹ hơn phần provider (vốn chỉ là interface/stub).
"""
from dataclasses import dataclass, field


@dataclass
class BudgetStatus:
    cap_usd: float
    spent_usd: float
    remaining_usd: float
    over_budget: bool


@dataclass
class ProjectBudget:
    """Theo dõi chi tiêu cloud API cho 1 project. KHÔNG theo dõi chi phí local (chạy
    local = 0 USD nhưng tốn RAM/thời gian máy, xem model_lifecycle.py cho phần đó)."""

    cap_usd: float
    _spent_usd: float = field(default=0.0, init=False)
    _log: list[tuple[str, float]] = field(default_factory=list, init=False)  # (provider_name, cost)

    def can_afford(self, estimated_cost_usd: float) -> bool:
        return self._spent_usd + estimated_cost_usd <= self.cap_usd

    def charge(self, provider_name: str, cost_usd: float) -> None:
        """Ghi nhận chi tiêu THẬT SỰ đã xảy ra (sau khi generate thành công) - không gọi
        hàm này trước khi biết chắc request đã đi qua, tránh đếm nhầm."""
        self._spent_usd += cost_usd
        self._log.append((provider_name, cost_usd))

    def status(self) -> BudgetStatus:
        return BudgetStatus(
            cap_usd=self.cap_usd,
            spent_usd=round(self._spent_usd, 4),
            remaining_usd=round(self.cap_usd - self._spent_usd, 4),
            over_budget=self._spent_usd > self.cap_usd,
        )

    def log(self) -> list[tuple[str, float]]:
        return list(self._log)


def estimate_cost(provider, duration_sec: float) -> float:
    return provider.estimated_cost_usd_per_sec * duration_sec
