"""Chạy: pytest tests/test_models_router.py
Router mỏng lộ model_lifecycle.py ra ngoài (GET /models/status, POST /models/unload-all) -
test chủ yếu verify router gọi đúng hàm service, không tự thêm logic nghiệp vụ nào khác."""
from app.routers import models as models_router
from app.services import model_lifecycle
from app.services.model_lifecycle import ModelSlot, use_model


def _reset():
    model_lifecycle.unload_all()


def test_status_empty_when_nothing_resident():
    _reset()
    result = models_router.get_status()
    assert result == {"resident": []}


def test_status_reflects_resident_slot():
    _reset()
    with use_model(ModelSlot.SCRIPT_LLM):
        result = models_router.get_status()
    assert result == {"resident": ["script_llm"]}


def test_unload_all_endpoint_releases_and_reports():
    _reset()
    released = []
    with use_model(ModelSlot.SCRIPT_LLM, loader=lambda: "h", unloader=lambda h: released.append(h)):
        pass  # thoát with KHÔNG tự unload (đúng thiết kế - giữ resident cho lần gọi kế tiếp)
    assert model_lifecycle.status() == ["script_llm"]

    result = models_router.unload_all()
    assert result == {"released": ["script_llm"]}
    assert released == ["h"]
    assert model_lifecycle.status() == []


def test_unload_all_endpoint_noop_when_nothing_resident():
    _reset()
    assert models_router.unload_all() == {"released": []}
