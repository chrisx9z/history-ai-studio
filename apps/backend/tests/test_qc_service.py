"""Chạy: pytest tests/test_qc_service.py
Dùng SimpleNamespace để mock Scene (qc_service chỉ cần duck-typing, không cần SQLModel
thật) - nhờ vậy test này chạy được ngay cả khi chưa cài sqlmodel.
"""
from types import SimpleNamespace

from app.services.qc_service import (
    check_claims_coverage,
    check_image_reuse,
    check_scene_files,
    check_subtitle_rules,
    run_qc,
)


def _scene(**kwargs):
    defaults = dict(
        id=1, render_path=None, duration_sec=5.0, narration_text="", image_path=None,
        status="pending", subtitle_path=None,
    )
    defaults.update(kwargs)
    return SimpleNamespace(**defaults)


def test_check_scene_files_flags_missing_render(tmp_path):
    scene = _scene(render_path=str(tmp_path / "khong_ton_tai.mp4"))
    issues = check_scene_files(scene)
    assert any("clip thiếu" in i for i in issues)


def test_check_scene_files_flags_not_rendered():
    scene = _scene(render_path=None)
    issues = check_scene_files(scene)
    assert any("chưa render" in i for i in issues)


def test_check_scene_files_flags_zero_duration():
    scene = _scene(duration_sec=0, render_path="anything")
    issues = check_scene_files(scene)
    assert any("duration_sec <= 0" in i for i in issues)


def test_check_scene_files_passes_when_valid(tmp_path):
    real_file = tmp_path / "clip.mp4"
    real_file.write_bytes(b"fake")
    scene = _scene(render_path=str(real_file), duration_sec=5.0)
    assert check_scene_files(scene) == []


def test_check_subtitle_rules_flags_would_truncate():
    """Regression cho bug đã sửa: check phải dùng would_truncate() so với text gốc,
    không phải tự kiểm bằng chính hàm đã wrap (kiểm tra vô nghĩa cũ). Áp dụng khi scene
    CHƯA có subtitle_path (chưa render) - cảnh báo sớm trước khi render."""
    long_text = (
        "Day la mot cau tuong thuat lich su rat dai de kiem tra quy tac xuong dong "
        "cua subtitle co dung khong"
    )
    scene = _scene(narration_text=long_text, subtitle_path=None)
    issues = check_subtitle_rules(scene)
    assert len(issues) == 1


def test_check_subtitle_rules_passes_for_short_text():
    scene = _scene(narration_text="Cau ngan.")
    assert check_subtitle_rules(scene) == []


def test_check_subtitle_rules_passes_when_srt_correctly_split(tmp_path):
    """Regression cho bug tìm được lúc làm demo video thật: trước đây check LUÔN báo lỗi
    cho mọi narration dài, KỂ CẢ KHI file SRT đã render đúng (split_narration_into_cues()
    đã chia nhiều cue, không mất chữ). Giờ phải kiểm tra trên file SRT thật và KHÔNG báo
    lỗi nếu file đó đã chứa đủ chữ."""
    from app.services.subtitle import cues_to_srt, split_narration_into_cues

    long_text = (
        "Nam 40 sau Cong Nguyen, duoi ach do ho ha khac cua nha Han, nhan dan Giao Chi "
        "chiu nhieu ap buc nang ne, suu cao thue nang"
    )
    srt_path = tmp_path / "scene.srt"
    cues = split_narration_into_cues(long_text, 0.0, 12.0)
    srt_path.write_text(cues_to_srt(cues))

    scene = _scene(narration_text=long_text, subtitle_path=str(srt_path))
    assert check_subtitle_rules(scene) == []


def test_check_subtitle_rules_flags_srt_that_actually_lost_words(tmp_path):
    """Ngược lại: nếu file SRT thật sự thiếu chữ so với narration gốc, phải bị flag -
    check mới không được trở thành 'luôn pass' một cách vô nghĩa."""
    srt_path = tmp_path / "scene_bad.srt"
    srt_path.write_text("1\n00:00:00,000 --> 00:00:02,000\nChỉ một phần câu\n")

    scene = _scene(
        narration_text="Đây là một câu tường thuật lịch sử rất dài với rất nhiều chữ bị cắt mất",
        subtitle_path=str(srt_path),
    )
    issues = check_subtitle_rules(scene)
    assert len(issues) == 1
    assert "THIẾU CHỮ" in issues[0]


def test_check_image_reuse_threshold():
    scenes_8 = [_scene(image_path="/tmp/a.png") for _ in range(8)]
    scenes_9 = [_scene(image_path="/tmp/a.png") for _ in range(9)]
    assert check_image_reuse(scenes_8) == []
    assert len(check_image_reuse(scenes_9)) == 1


def test_check_claims_coverage_flags_missing_claims():
    assert check_claims_coverage(claims_count=0, scenes_with_narration=3) != []
    assert check_claims_coverage(claims_count=1, scenes_with_narration=3) == []
    assert check_claims_coverage(claims_count=0, scenes_with_narration=0) == []


def test_run_qc_aggregates_all_checks(tmp_path):
    good_file = tmp_path / "good.mp4"
    good_file.write_bytes(b"fake")
    scenes = [
        _scene(id=1, render_path=str(good_file), narration_text="Cau ngan."),
        _scene(id=2, render_path=None, narration_text="Cau khac."),
    ]
    result = run_qc(scenes, claims_count=0)
    assert result["issue_count"] > 0
    assert result["passed"] is False
    assert len(result["manual_review_required"]) == 2
