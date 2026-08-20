"""Automatic Shot Selection + Retry/Fallback - mục 11, 21 Phase 4.

Chiến lược mục 11: 80-90% ảnh+2D, 5-15% local AI video, 2-5% cloud hero shot. Module này
quyết định (1) scene có ĐỦ ĐIỀU KIỆN dùng AI video không (eligibility - dựa keyword đơn
giản, KHÔNG phải AI classifier thật), và (2) thử provider theo thứ tự ưu tiên local trước
- cloud sau, có budget cap, có retry giới hạn.
"""
from dataclasses import dataclass
from pathlib import Path

from app.services.ai_video_service import VideoProvider
from app.services.budget_control import ProjectBudget, estimate_cost

# Từ khóa cảnh phù hợp AI video theo mục 11 - đơn giản, không phải NLP thật. Người dùng
# vẫn có thể tự đánh dấu scene.visual_type="ai_video" thủ công bất kể eligibility này;
# đây chỉ là gợi ý tự động, không phải luật cứng.
ELIGIBLE_KEYWORDS = [
    "khói", "smoke", "lửa", "fire", "cờ", "flag", "mây", "cloud",
    "chiến tranh", "war", "battle", "hero", "cao trào", "climax", "intro",
]


def is_eligible_for_ai_video(narration_text: str, emotion: str | None = None) -> bool:
    text = f"{narration_text} {emotion or ''}".lower()
    return any(kw in text for kw in ELIGIBLE_KEYWORDS)


@dataclass
class GenerationResult:
    success: bool
    provider_used: str | None
    out_path: Path | None
    attempts: list[str]  # log dạng "provider_name: lỗi..." hoặc "provider_name: OK"
    cost_usd: float


def generate_with_fallback(
    prompt: str,
    duration_sec: float,
    out_path: Path,
    providers: list[VideoProvider],
    budget: ProjectBudget,
    max_retries_per_provider: int = 1,
) -> GenerationResult:
    """Thử từng provider theo đúng thứ tự trong `providers` (caller tự sắp xếp local
    trước - cloud sau theo mục 11). Bỏ qua provider nếu vượt budget TRƯỚC khi thử (không
    lãng phí gọi API sẽ bị từ chối). Không thử provider tiếp theo nếu provider hiện tại
    thành công."""
    attempts: list[str] = []
    for provider in providers:
        cost = estimate_cost(provider, duration_sec)
        if not budget.can_afford(cost):
            attempts.append(f"{provider.name}: bỏ qua - vượt budget (cần ${cost:.2f}, còn ${budget.status().remaining_usd:.2f})")
            continue

        last_error = None
        for attempt in range(1, max_retries_per_provider + 1):
            try:
                provider.generate(prompt, duration_sec, out_path)
                budget.charge(provider.name, cost)
                attempts.append(f"{provider.name}: OK (lần thử {attempt})")
                return GenerationResult(True, provider.name, out_path, attempts, cost)
            except NotImplementedError as e:
                # Provider chưa cắm thật (Local MLX/Cloud ở Phase 4 hiện tại) - không nên
                # retry vì retry cũng sẽ raise y hệt, lãng phí vòng lặp.
                attempts.append(f"{provider.name}: chưa triển khai ({e})")
                last_error = e
                break
            except Exception as e:  # noqa: BLE001 - muốn bắt mọi lỗi provider để fallback
                last_error = e
                attempts.append(f"{provider.name}: lỗi lần {attempt} - {e}")
        if last_error is not None:
            continue  # sang provider tiếp theo

    return GenerationResult(False, None, None, attempts, 0.0)
