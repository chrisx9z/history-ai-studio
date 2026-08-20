"""AI Video Hybrid - mục 11, 21 Phase 4.

GIỚI HẠN QUAN TRỌNG CẦN BIẾT: sandbox dev này là Linux, không có GPU Apple Silicon,
không có MLX, không có mạng để tải model hay gọi cloud API thật. Vì vậy:

- LocalMLXVideoProvider: gọi Wan2.2 T2V-14B (package Blaizzy/mlx-video) qua subprocess, chạy
  THẲNG `python -m mlx_video.models.wan_2.generate` (không cần script ghép/monkeypatch nữa -
  xem bước 4 lịch sử dưới đây).

  LỊCH SỬ QUYẾT ĐỊNH CHỌN MODEL (đọc trước khi đổi lại - đã thử qua nhiều bước, theo đúng
  phản hồi thực tế của người dùng mỗi lần):
  1. LTX-2 (19B, "mạnh nhất" mlx-video hỗ trợ) - TEST THẬT trên máy Mac M4 Max 32-36GB RAM:
     pipeline "distilled" mất 55 phút cho 4 giây video, peak memory 36.35GB (vượt RAM vật
     lý) - CHẠY ĐƯỢC nhưng người dùng đánh giá "quá chậm và không phù hợp".
  2. Thử Wan2.2 T2V-14B quantize 4-bit (~8GB lúc chạy, nhẹ hơn LTX-2 nhiều lần) - nhưng
     KHÔNG có bản MLX pre-converted sẵn trên HuggingFace (khác LTX-2), phải tự convert từ
     checkpoint PyTorch gốc. Bước convert T5 text-encoder (11GB .pth) liên tục bị hệ điều
     hành kill vì hết RAM (đã thử `sudo purge` + đóng hết app khác, vẫn kill). ĐÃ TÌM RA
     NGUYÊN NHÂN CHÍNH XÁC (đọc source code thật của mlx-video trên GitHub): hàm
     `load_torch_weights()` trong `mlx_video/models/wan_2/convert.py` ép MỌI tensor về
     fp32 (`value.detach().float().numpy()`) trước khi convert - tạo ra transient ~22GB
     fp32 trong RAM chỉ để convert 1 file .pth vốn đã ở dạng bf16. Đây chính là bước OOM.
  3. QUAY LẠI LTX-2 tạm thời - nhưng người dùng từ chối luôn vì quá chậm.
  4. Tìm trên GitHub bản Wan2.2 MLX pre-converted giống LTX-2: KHÔNG có (2 fork
     `osama-ata/Wan2.2-mlx` và `antonpetrovmain/Wan2.2-mlx` đều tự ghi là "Failed attempt",
     `mlx-community` trên HuggingFace chỉ có mỗi VAE, không có transformer 14B). Tìm được
     `sb1992/mlx-umt5` (T5 pre-converted riêng lẻ) và viết `scripts/wan22_patched_generate.py`
     để ghép vào - nhưng đây là 2 package độc lập CHƯA được verify chạy chung.
  5. Người dùng tự tìm ra `SceneWorks/wan2.2-t2v-a14b-mlx` trên HuggingFace - bản MLX
     pre-converted ĐẦY ĐỦ (transformer + T5 + VAE, toàn bộ .safetensors, KHÔNG có file .pth
     nào) do SceneWorks tự convert và đăng công khai. Nặng hơn (209GB tải về, bf16 dense,
     chưa quantize) nhưng an toàn hơn hẳn: không cần torch ở bước nào, không cần ghép 2
     package độc lập như mục 4. Chỉ cần `mlx_video.models.wan_2.convert --quantize-only`
     để nén riêng 2 file transformer xuống 4-bit (T5 + VAE giữ nguyên bf16/fp32, copy y
     nguyên, không convert lại). ĐANG DÙNG HƯỚNG NÀY LÀM MẶC ĐỊNH (chọn bởi người dùng).
     Xem docs/OPEN_SOURCE_MODELS_SETUP.md mục 2. Vẫn CHƯA verify trên phần cứng thật (mình
     không có Mac), nhưng rủi ro thấp hơn nhiều mục 4 vì không có phần "ghép 2 package độc
     lập" nữa - toàn bộ pipeline vẫn là code gốc của mlx-video.
  Script ghép mlx-umt5 ở mục 4 (`scripts/wan22_patched_generate.py`) vẫn giữ lại trong repo
  làm phương án dự phòng nếu tải 209GB không khả thi - xem docs mục 4 "Các lựa chọn khác".

  Bài học chung: ưu tiên tìm bản đã PRE-CONVERTED sẵn trên HuggingFace thay vì bản cần tự
  convert từ checkpoint PyTorch gốc - việc tự convert có rủi ro RAM riêng, tách biệt hoàn
  toàn với việc model đó nhẹ hay nặng lúc chạy suy luận (inference).
- CloudVideoProvider: tương tự, cần API key thật + gọi mạng thật, chưa cắm provider cụ
  thể.
- MockVideoProvider: sinh 1 clip mp4 THẬT bằng ffmpeg (màu chuyển động đơn giản, không
  phải AI) - dùng để test logic ĐIỀU PHỐI xung quanh (routing, budget, retry/fallback)
  chạy đúng, KHÔNG phải để giả vờ đây là video AI thật.

Chiến lược mục 11: 80-90% ảnh+2D, 5-15% local AI video, 2-5% cloud hero shot - orchestrate
() ở dưới hiện thực đúng thứ tự ưu tiên này (thử local trước, cloud sau, có budget cap). AI
video local rất chậm dù dùng model nào - chỉ nên dùng cho số ít cảnh quan trọng nhất, không
dùng đại trà cho mọi cảnh.
"""
import importlib.util
import os
import shutil
import subprocess
from abc import ABC, abstractmethod
from pathlib import Path


class VideoProvider(ABC):
    name: str = "base"
    estimated_cost_usd_per_sec: float = 0.0

    @abstractmethod
    def generate(self, prompt: str, duration_sec: float, out_path: Path) -> Path: ...


def _num_frames_for_duration(duration_sec: float, fps: float = 24.0) -> int:
    """LTX-2 CLI có flag --fps thật (mặc định 24 theo README mlx-video), nên số khung hình
    tính trực tiếp = duration * fps, làm tròn về dạng 4n+1 cho an toàn (một số pipeline
    video diffusion trong họ mlx-video vẫn ràng buộc 4n+1 khi dùng VAE nén thời gian 4x).

    --num-frames bắt buộc thoả 4n+1 (5, 9, 13, ..., 41, 81, ...)."""
    raw = max(5, round(duration_sec * fps))
    n = round((raw - 1) / 4)
    return max(5, n * 4 + 1)


class LocalMLXVideoProvider(VideoProvider):
    """Wan2.2 T2V-14B (Blaizzy/mlx-video), model đã convert sẵn từ repo pre-converted
    `SceneWorks/wan2.2-t2v-a14b-mlx` trên HuggingFace (transformer + T5 + VAE đều đã là
    .safetensors, không có file .pth nào) - xem docstring module ở đầu file về lịch sử đầy
    đủ. Gọi THẲNG `python -m mlx_video.models.wan_2.generate`, không cần script ghép nào vì
    T5 đã pre-converted sẵn trong chính repo model, không phải tự convert hay ghép từ package
    khác. CHƯA VERIFY TRÊN PHẦN CỨNG THẬT (mình không có Mac để test) nhưng rủi ro thấp hơn
    hẳn phương án ghép mlx-umt5 trước đó, vì toàn bộ pipeline vẫn là code gốc của mlx-video.

    model_dir: thư mục model Wan2.2 T2V-14B đã quantize (sau bước `--quantize-only` từ repo
    SceneWorks, xem docs/OPEN_SOURCE_MODELS_SETUP.md mục 2) - mặc định đọc từ biến môi
    trường HISTORY_AI_WAN_MODEL_DIR. width/height/steps: mặc định 832x480, steps=10 theo gợi
    ý tốc độ chính thức của mlx-video cho model 14B (README: "significant speedup, minimal
    quality loss")."""

    name = "local_mlx"
    estimated_cost_usd_per_sec = 0.0

    def __init__(
        self,
        model_dir: str | None = None,
        width: int = 832,
        height: int = 480,
        steps: int = 10,
        fps: float = 16.0,
        seed: int | None = None,
    ):
        self.model_dir = model_dir or os.environ.get("HISTORY_AI_WAN_MODEL_DIR")
        self.width = width
        self.height = height
        self.steps = steps
        self.fps = fps
        self.seed = seed

    def generate(self, prompt: str, duration_sec: float, out_path: Path) -> Path:
        if importlib.util.find_spec("mlx_video") is None:
            raise RuntimeError(
                "Chưa cài mlx-video (import mlx_video thất bại). Cài bằng: "
                "`pip install git+https://github.com/Blaizzy/mlx-video.git` "
                "(yêu cầu macOS + Apple Silicon, Python >= 3.11). "
                "Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )
        if not self.model_dir:
            raise RuntimeError(
                "Chưa set model_dir/HISTORY_AI_WAN_MODEL_DIR - trỏ tới thư mục Wan2.2 "
                "T2V-14B đã quantize từ SceneWorks/wan2.2-t2v-a14b-mlx. "
                "Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )

        out_path.parent.mkdir(parents=True, exist_ok=True)
        num_frames = _num_frames_for_duration(duration_sec, self.fps)
        cmd = [
            "python", "-m", "mlx_video.models.wan_2.generate",
            "--model-dir", self.model_dir,
            "--prompt", prompt,
            "--width", str(self.width),
            "--height", str(self.height),
            "--num-frames", str(num_frames),
            "--steps", str(self.steps),
            "--output-path", str(out_path),
        ]
        if self.seed is not None:
            cmd += ["--seed", str(self.seed)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"mlx_video.models.wan_2.generate lỗi (exit {result.returncode}): {result.stderr[-800:]}")
        if not out_path.exists():
            raise RuntimeError("mlx_video chạy xong nhưng không thấy file output - kiểm tra log stderr.")
        return out_path


class CloudVideoProvider(VideoProvider):
    """Cloud video provider cho hero shot (mục 11: 2-5% budget). Cần API key + endpoint
    thật - chưa chọn provider cụ thể, để giá ước lượng làm placeholder cho Budget Control
    test được logic mà không cần gọi API thật."""

    name = "cloud"
    estimated_cost_usd_per_sec = 0.5  # placeholder - THAY bằng giá thật của provider đã chọn

    def generate(self, prompt: str, duration_sec: float, out_path: Path) -> Path:
        raise NotImplementedError("Chưa cắm cloud video API thật (cần API key + provider cụ thể ở Phase 2 triển khai thật).")


class MockVideoProvider(VideoProvider):
    """CHỈ dùng để test pipeline điều phối (routing/budget/retry). Sinh video màu chuyển
    động thật bằng ffmpeg lavfi - không phải AI, không nên dùng trong sản phẩm thật."""

    name = "mock"
    estimated_cost_usd_per_sec = 0.1

    def __init__(self, should_fail: bool = False):
        self.should_fail = should_fail

    def generate(self, prompt: str, duration_sec: float, out_path: Path) -> Path:
        if self.should_fail:
            raise RuntimeError(f"[mock] giả lập lỗi provider cho prompt: {prompt[:50]}")
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg không có trong PATH")
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "ffmpeg", "-y", "-f", "lavfi",
            "-i", f"testsrc=duration={duration_sec}:size=640x360:rate=15",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", str(duration_sec), str(out_path),
        ]
        subprocess.run(cmd, check=True, capture_output=True)
        return out_path
