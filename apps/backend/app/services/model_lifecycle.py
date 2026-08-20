"""Model Lifecycle Manager - mục 17.
Trên máy 32-36GB RAM, KHÔNG được load đồng thời LLM + image model + video model.

LỊCH SỬ: bản đầu chỉ là khung (_load_impl/_unload_impl luôn trả `object()` giả, không đụng
tới model thật nào) - đủ để aivideo.py gọi use_model(VIDEO_MODEL) mang tính SỔ SÁCH (video/
image dùng subprocess CLI, RAM sống trong tiến trình con riêng, tự giải phóng khi subprocess
kết thúc - "unload" ở đây chỉ là kế toán, không thật sự cần giải phóng gì). Script LLM
(LocalMLXLMWriter, script_generator.py) thì KHÁC HẲN: model + tokenizer được giữ thật trong
RAM của chính tiến trình backend (`self._model`/`self._tokenizer`) để tránh load lại ~18GB
mỗi lần bấm nút - đây là rủi ro RAM THẬT nếu người dùng vừa viết kịch bản xong (LLM còn
resident) rồi chuyển sang sinh ảnh/video ngay mà không giải phóng. `use_model()` giờ nhận
thêm `loader`/`unloader` tuỳ chọn để router nào giữ model thật trong RAM (hiện chỉ có
script.py) có thể đăng ký cách giải phóng thật (`LocalMLXLMWriter.unload()`) thay vì để
`_unload_impl` giả vờ. Thêm `unload_all()` - hàm đã được nhắc tới trong docstring cũ
("caller chủ động unload_all() khi xong") nhưng chưa từng viết - dùng cho nút "Giải phóng
RAM" ở Model Manager UI (routers/models.py) khi người dùng muốn chủ động nhường RAM cho việc
khác mà không cần đợi slot khác chiếm chỗ.
"""
from __future__ import annotations
import gc
import logging
from contextlib import contextmanager
from enum import Enum
from typing import Callable, Optional

logger = logging.getLogger("model_lifecycle")


class ModelSlot(str, Enum):
    SCRIPT_LLM = "script_llm"
    IMAGE_MODEL = "image_model"
    VIDEO_MODEL = "video_model"


_loaded: dict[str, object] = {}
_unloaders: dict[str, Callable[[object], None]] = {}


def _load_impl(slot: ModelSlot):
    logger.info(f"[stub] loading {slot.value}")
    return object()


def _unload_impl(slot: ModelSlot, handle: object) -> None:
    logger.info(f"[stub] unloading {slot.value}")
    del handle
    gc.collect()


def _release(slot_name: str) -> None:
    handle = _loaded.pop(slot_name)
    unloader = _unloaders.pop(slot_name, None)
    if unloader is not None:
        logger.info(f"[real] unloading {slot_name} qua unloader đã đăng ký")
        unloader(handle)
        gc.collect()
    else:
        _unload_impl(ModelSlot(slot_name), handle)


@contextmanager
def use_model(
    slot: ModelSlot,
    loader: Optional[Callable[[], object]] = None,
    unloader: Optional[Callable[[object], None]] = None,
):
    """Đảm bảo chỉ một loại model nặng (LLM/image/video) resident tại một thời điểm.

    `loader`/`unloader` tuỳ chọn: nếu caller giữ 1 object thật cần giải phóng RAM thật (như
    LocalMLXLMWriter), truyền vào đây thay vì để mặc định `_load_impl`/`_unload_impl` (chỉ
    log + gc.collect(), không đụng tới object thật nào). Không truyền -> giữ nguyên hành vi
    stub gốc (tương thích ngược với test/router cũ như aivideo.py)."""
    for other in list(_loaded.keys()):
        if other != slot.value:
            _release(other)
    if slot.value not in _loaded:
        _loaded[slot.value] = loader() if loader is not None else _load_impl(slot)
        if unloader is not None:
            _unloaders[slot.value] = unloader
    try:
        yield _loaded[slot.value]
    finally:
        pass  # giữ resident cho lần gọi kế tiếp trong cùng batch; caller chủ động unload_all() khi xong


def unload_all() -> list[str]:
    """Giải phóng mọi model đang resident, dù dùng loader/unloader thật hay stub - dùng cho
    nút "Giải phóng RAM" ở Model Manager UI. Trả về danh sách tên slot vừa giải phóng (để
    router/UI hiện thông báo rõ đã giải phóng gì, rỗng nếu không có gì đang resident)."""
    released = list(_loaded.keys())
    for slot_name in released:
        _release(slot_name)
    return released


def status() -> list[str]:
    """Danh sách slot đang resident hiện tại - dùng cho GET /models/status."""
    return list(_loaded.keys())
