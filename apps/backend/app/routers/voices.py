"""Voice router - liệt kê giọng đọc có sẵn + trạng thái từng TTS engine (mục 12).

Vì sao cần router riêng: `narrator_voice` của Project trước đây là 1 chuỗi tự do mà người
dùng không có cách nào biết được giá trị hợp lệ (mặc định "default" và không bao giờ đổi
được từ UI). Sau khi tích hợp Piper + kho giọng NGHI-TTS (hơn 20 giọng Việt thật), UI cần
danh sách giọng thật để hiển thị dropdown thay vì bắt gõ tay tên file .onnx.

Endpoint này CỐ TÌNH không raise lỗi khi chưa cài/chưa cấu hình engine nào - trả về
`available: false` + `reason` rõ ràng cho từng engine, để UI hiển thị hướng dẫn setup
(trỏ về docs/OPEN_SOURCE_MODELS_SETUP.md) thay vì hiện lỗi đỏ khó hiểu.
"""
import importlib.util
import os
import platform
import shutil

from fastapi import APIRouter

from app.services.tts_service import LocalPiperTTSProvider

router = APIRouter(prefix="/voices", tags=["voices"])


def _piper_status() -> dict:
    if importlib.util.find_spec("piper") is None:
        return {
            "engine": "piper_nghitts",
            "available": False,
            "reason": "Chưa cài piper-tts (`pip install piper-tts`)",
            "voices": [],
        }
    data_dir = os.environ.get("HISTORY_AI_PIPER_DATA_DIR")
    if not data_dir:
        return {
            "engine": "piper_nghitts",
            "available": False,
            "reason": "Chưa set biến môi trường HISTORY_AI_PIPER_DATA_DIR (thư mục chứa file .onnx)",
            "voices": [],
        }
    voices = LocalPiperTTSProvider.list_voices(data_dir)
    if not voices:
        return {
            "engine": "piper_nghitts",
            "available": False,
            "reason": f"Không tìm thấy file .onnx nào trong {data_dir}",
            "voices": [],
        }
    return {"engine": "piper_nghitts", "available": True, "reason": None, "voices": voices}


def _f5tts_status() -> dict:
    """F5-TTS là voice cloning - không có danh sách giọng cố định, "giọng" chính là file
    audio mẫu người dùng cấu hình, nên `voices` luôn rỗng kể cả khi available=True."""
    if shutil.which("f5-tts_infer-cli") is None:
        return {
            "engine": "f5_tts_vi",
            "available": False,
            "reason": "Chưa cài F5-TTS (`pip install git+https://github.com/SWivid/F5-TTS.git`)",
            "voices": [],
        }
    missing = [
        key
        for key in (
            "HISTORY_AI_F5TTS_REF_AUDIO",
            "HISTORY_AI_F5TTS_REF_TEXT",
            "HISTORY_AI_F5TTS_CKPT",
            "HISTORY_AI_F5TTS_VOCAB",
        )
        if not os.environ.get(key)
    ]
    if missing:
        return {
            "engine": "f5_tts_vi",
            "available": False,
            "reason": f"Thiếu cấu hình: {', '.join(missing)}",
            "voices": [],
        }
    return {"engine": "f5_tts_vi", "available": True, "reason": None, "voices": []}


def _say_status() -> dict:
    if platform.system() != "Darwin" or shutil.which("say") is None:
        return {
            "engine": "say_preview",
            "available": False,
            "reason": "Lệnh `say` chỉ có trên macOS",
            "voices": [],
        }
    from app.services.tts_service import LocalPreviewTTS

    return {
        "engine": "say_preview",
        "available": True,
        "reason": "CHỈ dùng preview timing - giọng hệ thống, không nên dùng cho bản final",
        "voices": LocalPreviewTTS.list_voices(),
    }


@router.get("")
def list_voices():
    """Trả về trạng thái + danh sách giọng của từng engine, THEO ĐÚNG THỨ TỰ ưu tiên mà
    `render_scene_full` sẽ thử (Piper -> F5-TTS -> say). UI nên hiển thị theo thứ tự này và
    chọn giọng từ engine available đầu tiên."""
    engines = [_piper_status(), _f5tts_status(), _say_status()]
    return {
        "engines": engines,
        "recommended_engine": next((e["engine"] for e in engines if e["available"]), None),
        "setup_doc": "docs/OPEN_SOURCE_MODELS_SETUP.md",
    }
