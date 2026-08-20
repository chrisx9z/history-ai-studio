"""Model Manager - mục 17. Trước bản này, model_lifecycle.py chỉ là cơ chế nội bộ (router
khác tự `use_model()`, không ai đọc/điều khiển được từ bên ngoài) - không có cách nào để
UI biết model nào đang resident, hay để người dùng chủ động giải phóng RAM (vd trước khi
chạy 1 batch sinh ảnh/video sau khi vừa viết kịch bản xong, mà không muốn đợi tự động unload
khi request tiếp theo chạm IMAGE_MODEL/VIDEO_MODEL). Router mỏng này lộ đúng 2 việc:
xem trạng thái + giải phóng thủ công - không tự thêm logic nghiệp vụ nào khác."""
from fastapi import APIRouter

from app.services import model_lifecycle

router = APIRouter(prefix="/models", tags=["models"])


@router.get("/status")
def get_status():
    """Danh sách slot model nặng đang resident (script_llm/image_model/video_model) - rỗng
    nếu chưa có gì được load. Dùng cho UI hiện "đang giữ 18.4GB RAM cho LLM viết kịch bản"
    kiểu vậy, để người dùng biết vì sao máy chậm/nóng."""
    return {"resident": model_lifecycle.status()}


@router.post("/unload-all")
def unload_all():
    """Giải phóng mọi model đang resident ngay lập tức (nút "Giải phóng RAM" ở Model
    Manager). An toàn gọi khi không có gì resident (trả `released: []`, không lỗi)."""
    released = model_lifecycle.unload_all()
    return {"released": released}
