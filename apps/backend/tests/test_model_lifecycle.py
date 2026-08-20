"""Chạy: pytest tests/test_model_lifecycle.py
Verify quy tắc mục 17: không được có 2 model nặng (LLM/image/video) resident cùng lúc
trên máy 36GB RAM."""
import app.services.model_lifecycle as model_lifecycle
from app.services.model_lifecycle import ModelSlot, _loaded, unload_all, use_model


def _reset():
    """Test khác trong cùng file/suite để lại state ở `_loaded`/`_unloaders` (module-level,
    không có fixture teardown trong mini harness) - dọn sạch đầu mỗi test để không phụ thuộc
    thứ tự chạy."""
    unload_all()


def test_only_one_heavy_model_resident_at_a_time():
    _reset()
    with use_model(ModelSlot.SCRIPT_LLM):
        assert ModelSlot.SCRIPT_LLM.value in _loaded
        with use_model(ModelSlot.IMAGE_MODEL):
            assert ModelSlot.IMAGE_MODEL.value in _loaded
            assert ModelSlot.SCRIPT_LLM.value not in _loaded, (
                "script_llm phải được unload trước khi load image_model - "
                "vi phạm quy tắc RAM ở mục 17"
            )
        with use_model(ModelSlot.VIDEO_MODEL):
            assert ModelSlot.VIDEO_MODEL.value in _loaded
            assert ModelSlot.IMAGE_MODEL.value not in _loaded


def test_reusing_same_slot_does_not_reload():
    _reset()
    with use_model(ModelSlot.SCRIPT_LLM) as handle_1:
        with use_model(ModelSlot.SCRIPT_LLM) as handle_2:
            assert handle_1 is handle_2


def test_use_model_calls_custom_loader_once():
    """LocalMLXLMWriter (script_generator.py) truyền loader riêng thay vì dùng stub
    _load_impl - phải được gọi đúng 1 lần cho lần load đầu, KHÔNG gọi lại khi tái dùng
    cùng slot (khớp test_reusing_same_slot_does_not_reload nhưng cho custom loader)."""
    _reset()
    calls = []

    def loader():
        calls.append(1)
        return "fake-model-handle"

    with use_model(ModelSlot.SCRIPT_LLM, loader=loader) as handle_1:
        assert handle_1 == "fake-model-handle"
        with use_model(ModelSlot.SCRIPT_LLM, loader=loader) as handle_2:
            assert handle_2 == "fake-model-handle"
    assert len(calls) == 1


def test_use_model_calls_custom_unloader_when_evicted_by_other_slot():
    """Đây là quy tắc RAM QUAN TRỌNG NHẤT sau khi thêm loader/unloader: nếu router script.py
    để LocalMLXLMWriter resident (custom unloader = handle.unload(), giải phóng RAM thật),
    router khác chiếm slot khác PHẢI trigger đúng unloader đó - không phải _unload_impl stub
    (chỉ log, không đụng object thật)."""
    _reset()
    released = []

    def loader():
        return "real-handle"

    def unloader(handle):
        released.append(handle)

    with use_model(ModelSlot.SCRIPT_LLM, loader=loader, unloader=unloader):
        assert released == []
        with use_model(ModelSlot.IMAGE_MODEL):
            assert released == ["real-handle"], (
                "unloader thật phải được gọi ngay khi slot khác chiếm chỗ, "
                "không phải im lặng rơi về _unload_impl stub"
            )


def test_unload_all_releases_everything_and_calls_unloaders():
    _reset()
    released = []
    with use_model(ModelSlot.SCRIPT_LLM, loader=lambda: "h", unloader=lambda h: released.append(h)):
        assert model_lifecycle.status() == ["script_llm"]
    names = unload_all()
    assert names == ["script_llm"]
    assert released == ["h"]
    assert model_lifecycle.status() == []


def test_unload_all_with_nothing_resident_is_a_noop():
    _reset()
    assert unload_all() == []
    assert model_lifecycle.status() == []


def test_status_lists_resident_slots():
    _reset()
    assert model_lifecycle.status() == []
    with use_model(ModelSlot.VIDEO_MODEL):
        assert model_lifecycle.status() == ["video_model"]
