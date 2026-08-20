"""Chạy: pytest tests/test_script_generator.py

Trong sandbox dev (Linux, không cài mlx-lm, không có Apple Silicon) LocalMLXLMWriter LUÔN
raise RuntimeError khi thiếu package - đây là hành vi ĐÚNG cần test, để đảm bảo
generate_outline_with_fallback()/generate_chapter_narration_with_fallback() không bao giờ
làm vỡ pipeline mà luôn rơi về StubScriptWriter (khớp với mẫu đã test ở test_tts_service.py
cho generate_narration_with_fallback())."""
import pytest

from app.models import Claim
from app.services.script_generator import (
    LocalMLXLMWriter,
    StubScriptWriter,
    _parse_json_titles,
    draft_narration_for_chapter,
    draft_outline,
    generate_chapter_narration_with_fallback,
    generate_outline_with_fallback,
)


def _claims(*texts: str) -> list[Claim]:
    return [Claim(project_id=1, text=t) for t in texts]


def test_stub_draft_outline_divides_evenly():
    outline = StubScriptWriter().draft_outline("Hai Bà Trưng", [], target_duration_sec=900)
    assert len(outline) == 5  # 900 // 180 = 5, trong khoảng [3, 8]
    assert abs(sum(item["duration_sec"] for item in outline) - 900) < 1e-9
    assert [item["title"] for item in outline] == [f"Chapter {i + 1}" for i in range(5)]


def test_stub_draft_outline_clamps_between_3_and_8():
    short = StubScriptWriter().draft_outline("x", [], target_duration_sec=60)
    assert len(short) == 3
    long_ = StubScriptWriter().draft_outline("x", [], target_duration_sec=1_000_000)
    assert len(long_) == 8


def test_stub_draft_narration_joins_claims():
    claims = _claims("Sự kiện A.", "Sự kiện B.")
    narration = StubScriptWriter().draft_narration_for_chapter("x", "Chương 1", claims)
    assert narration == "Sự kiện A. Sự kiện B."


def test_stub_draft_narration_empty_claims_returns_todo_marker():
    narration = StubScriptWriter().draft_narration_for_chapter("x", "Chương 1", [])
    assert "TODO" in narration


def test_backward_compat_module_functions_still_work():
    """Hàm rời cấp module (chữ ký Phase 1 gốc) phải còn hoạt động cho code cũ còn import
    trực tiếp - không có tham số topic/chapter_title."""
    outline = draft_outline("x", [], target_duration_sec=540)
    assert len(outline) == 3
    narration = draft_narration_for_chapter(_claims("A.", "B."))
    assert narration == "A. B."


def test_parse_json_titles_happy_path():
    raw = '[{"title": "Mở đầu"}, {"title": "Cao trào"}, {"title": "Kết thúc"}]'
    assert _parse_json_titles(raw, 3) == ["Mở đầu", "Cao trào", "Kết thúc"]


def test_parse_json_titles_strips_markdown_fence():
    raw = '```json\n[{"title": "A"}, {"title": "B"}]\n```'
    assert _parse_json_titles(raw, 2) == ["A", "B"]


def test_parse_json_titles_raises_on_invalid_json():
    with pytest.raises(RuntimeError, match="JSON"):
        _parse_json_titles("không phải json", 3)


def test_parse_json_titles_raises_on_count_mismatch():
    raw = '[{"title": "A"}, {"title": "B"}]'
    with pytest.raises(RuntimeError, match="3"):
        _parse_json_titles(raw, 3)


def test_parse_json_titles_raises_on_missing_title():
    raw = '[{"title": "A"}, {}]'
    with pytest.raises(RuntimeError, match="title"):
        _parse_json_titles(raw, 2)


def test_mlxlm_writer_raises_clear_error_when_package_missing():
    """Regression: đảm bảo lỗi thiếu mlx-lm là RuntimeError có thông báo cài đặt rõ ràng,
    không phải ModuleNotFoundError mập mờ - khớp mẫu test_piper_raises_clear_error_when_package_missing."""
    writer = LocalMLXLMWriter()
    with pytest.raises(RuntimeError, match="mlx-lm"):
        writer.draft_outline("Hai Bà Trưng", _claims("A."), target_duration_sec=600)


def test_mlxlm_writer_narration_raises_without_claims_before_touching_llm():
    """Phải raise NGAY khi claims rỗng, không cần đợi tới lúc gọi mlx-lm - tránh sinh lời
    dẫn không căn cứ."""
    writer = LocalMLXLMWriter()
    with pytest.raises(RuntimeError, match="claim"):
        writer.draft_narration_for_chapter("x", "Chương 1", [])


def test_generate_outline_with_fallback_falls_back_to_stub():
    result = generate_outline_with_fallback(
        "Hai Bà Trưng", _claims("A."), target_duration_sec=600,
        providers=[LocalMLXLMWriter(), StubScriptWriter()],
    )
    assert result.success is True
    assert result.provider_used == "stub"
    assert len(result.outline) == 3
    assert any("mlx_lm" in a and "lỗi" in a for a in result.attempts)
    assert any("stub: OK" in a for a in result.attempts)


def test_generate_outline_with_fallback_all_fail_returns_no_outline():
    class AlwaysFails:
        name = "always_fails"

        def draft_outline(self, topic, claims, target_duration_sec):
            raise RuntimeError("boom")

        def draft_narration_for_chapter(self, topic, chapter_title, claims):
            raise RuntimeError("boom")

    result = generate_outline_with_fallback(
        "x", [], target_duration_sec=600, providers=[AlwaysFails()]
    )
    assert result.success is False
    assert result.provider_used is None
    assert result.outline is None


def test_mlxlm_writer_is_loaded_false_before_any_chat_call():
    """Chưa gọi _chat() lần nào (vd chưa từng generate outline thành công) -> is_loaded()
    phải là False, để model_lifecycle/Model Manager UI không báo nhầm là đang giữ RAM."""
    writer = LocalMLXLMWriter()
    assert writer.is_loaded() is False


def test_mlxlm_writer_unload_clears_cached_model_and_is_safe_when_not_loaded():
    """unload() phải set _model/_tokenizer về None (giải phóng RAM thật khi model_lifecycle
    chuyển slot) và không được raise nếu gọi khi chưa từng load - Model Manager UI có thể
    bấm "Giải phóng RAM" bất kỳ lúc nào, kể cả khi model_lifecycle chưa từng cần tới nó."""
    writer = LocalMLXLMWriter()
    writer.unload()  # không raise dù chưa từng load
    assert writer.is_loaded() is False

    # Giả lập đã load xong (không gọi mlx-lm thật) để verify unload() dọn đúng field.
    writer._model = object()
    writer._tokenizer = object()
    assert writer.is_loaded() is True
    writer.unload()
    assert writer.is_loaded() is False
    assert writer._model is None
    assert writer._tokenizer is None


def test_generate_chapter_narration_with_fallback_falls_back_to_stub():
    result = generate_chapter_narration_with_fallback(
        "Hai Bà Trưng", "Chương 1", _claims("A.", "B."),
        providers=[LocalMLXLMWriter(), StubScriptWriter()],
    )
    assert result.success is True
    assert result.provider_used == "stub"
    assert result.narration == "A. B."
    assert any("mlx_lm" in a and "lỗi" in a for a in result.attempts)
