"""Quality Control - mục 15 Bước 12.
Chỉ triển khai các kiểm tra có thể tự động hóa thật (file tồn tại, duration hợp lệ, quy
tắc subtitle, ảnh lặp lại quá nhiều, claim/nguồn thiếu). Hai mục "sai tên nhân vật" và
"vật thể hiện đại" trong bản kế hoạch gốc KHÔNG thể tự động hóa đáng tin cậy ở Phase 1 -
trả về như một cảnh báo cần người review, không giả vờ đã kiểm tra được.
"""
from collections import Counter
from pathlib import Path
from typing import Iterable

from app.services.subtitle import srt_covers_all_words, would_truncate


def check_scene_files(scene) -> list[str]:
    issues = []
    if scene.render_path and not Path(scene.render_path).exists():
        issues.append(f"scene {scene.id}: render_path khai báo nhưng file không tồn tại (clip thiếu)")
    if not scene.render_path:
        issues.append(f"scene {scene.id}: chưa render (status={scene.status})")
    if scene.duration_sec <= 0:
        issues.append(f"scene {scene.id}: duration_sec <= 0")
    return issues


def check_subtitle_rules(scene, max_chars: int = 42) -> list[str]:
    """Ưu tiên kiểm tra TRÊN FILE SRT THẬT (nếu scene đã render, xem `subtitle_path`) bằng
    `srt_covers_all_words()` - so khớp trực tiếp với file đã sinh ra, không đoán.

    BUG TÌM ĐƯỢC LÚC LÀM DEMO VIDEO THẬT (đã sửa): bản cũ CHỈ dùng `would_truncate()` đoán
    trên `narration_text` gốc mà không hề biết pipeline render thật đã dùng
    `split_narration_into_cues()` đúng cách hay chưa - kết quả là MỌI scene có narration
    dài hơn ~84 ký tự đều bị QC báo "có thể mất chữ", KỂ CẢ KHI file SRT đã được chia cue
    đúng hoàn toàn (100% false positive trong demo thực tế - render_scene_full ở
    routers/render.py LUÔN dùng split_narration_into_cues() nên cảnh báo này gần như luôn
    sai). Giờ nếu đã có subtitle_path thật, verify trực tiếp trên file đó; chỉ dùng
    would_truncate() làm cảnh báo SỚM (trước khi render) khi scene CHƯA có subtitle_path."""
    issues = []
    if not scene.narration_text:
        return issues

    if scene.subtitle_path and Path(scene.subtitle_path).exists():
        srt_content = Path(scene.subtitle_path).read_text()
        if not srt_covers_all_words(scene.narration_text, srt_content):
            issues.append(
                f"scene {scene.id}: file SRT ({scene.subtitle_path}) THIẾU CHỮ so với "
                f"narration gốc - kiểm tra lại pipeline render subtitle cho scene này"
            )
    elif would_truncate(scene.narration_text, max_chars=max_chars):
        issues.append(
            f"scene {scene.id}: narration dài hơn 2 dòng x {max_chars} ký tự và CHƯA render "
            f"subtitle - khi render phải dùng split_narration_into_cues(), nếu không sẽ mất chữ"
        )
    return issues


def check_image_reuse(scenes: Iterable) -> list[str]:
    """Cảnh báo nếu 1 ảnh bị dùng lặp quá nhiều lần trong cùng project - khác với việc
    tái sử dụng asset có chủ đích (mục 23), đây là phát hiện lặp KHÔNG kiểm soát."""
    counts = Counter(s.image_path for s in scenes if s.image_path)
    return [
        f"image {path} dùng lại {n} lần trong project - kiểm tra có phải cố ý tái sử dụng asset không"
        for path, n in counts.items()
        if n > 8
    ]


def check_claims_coverage(claims_count: int, scenes_with_narration: int) -> list[str]:
    if scenes_with_narration > 0 and claims_count == 0:
        return ["Project có narration nhưng KHÔNG có claim nào đã lưu - narration chưa được kiểm chứng nguồn."]
    return []


def run_qc(scenes: list, claims_count: int) -> dict:
    issues: list[str] = []
    for scene in scenes:
        issues += check_scene_files(scene)
        issues += check_subtitle_rules(scene)
    issues += check_image_reuse(scenes)
    scenes_with_narration = sum(1 for s in scenes if s.narration_text)
    issues += check_claims_coverage(claims_count, scenes_with_narration)

    manual_review_required = [
        "Kiểm tra tên nhân vật có nói/viết đúng không (không tự động hóa được ở Phase 1).",
        "Kiểm tra vật thể hiện đại lọt vào khung hình lịch sử (không tự động hóa được ở Phase 1).",
    ]

    return {
        "issue_count": len(issues),
        "issues": issues,
        "manual_review_required": manual_review_required,
        "passed": len(issues) == 0,
    }
