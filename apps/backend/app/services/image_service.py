"""Image Provider - tích hợp model sinh ảnh mã nguồn mở thật (mflux / FLUX.1 trên MLX),
theo yêu cầu "sử dụng model mã nguồn mở để sinh ảnh và video".

GIỚI HẠN QUAN TRỌNG CẦN BIẾT: sandbox dev dùng để viết/test code này là Linux, không có
GPU Apple Silicon, không có mạng để tải model. mflux (https://github.com/filipstrand/mflux)
CHỈ chạy được trên macOS + Apple Silicon qua framework MLX. Vì vậy:

- MLXImageProvider: viết đúng interface, gọi THẬT CLI `mflux-generate` qua subprocess (đã
  verify cú pháp CLI chính xác từ README chính thức của mflux, không suy đoán) - nhưng CHƯA
  test chạy thực tế được ở đây vì sandbox không có mflux/GPU. Phải test trên máy Mac thật
  (xem docs/OPEN_SOURCE_MODELS_SETUP.md).
- PlaceholderImageProvider: bọc lại generate_placeholder_image() hiện có (Pillow, luôn chạy
  được, không cần model) - dùng làm fallback đảm bảo pipeline không bao giờ vỡ nếu máy chưa
  cài mflux hoặc model chưa tải xong.

Kiến trúc theo đúng mẫu đã dùng ở ai_video_service.py (VideoProvider/generate_with_fallback)
để nhất quán trong codebase - ImageProvider không cần budget/cost vì chạy local (miễn phí,
chỉ tốn thời gian máy).
"""
from __future__ import annotations

import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path

from app.services.storyboard import generate_placeholder_image


class ImageProvider(ABC):
    name: str = "base"

    @abstractmethod
    def generate(self, prompt: str, out_path: Path, size: tuple[int, int] = (1920, 1080)) -> Path: ...


DEFAULT_NEGATIVE_PROMPT = (
    "blurry, low quality, distorted, deformed, modern clothing, cars, smartphones, "
    "electricity, plastic, anachronistic objects, watermark, text, signature"
)


class MLXImageProvider(ImageProvider):
    """Qua mflux (https://github.com/filipstrand/mflux), chạy native trên MLX.

    LỊCH SỬ QUYẾT ĐỊNH CHỌN MODEL (quan trọng, đọc trước khi đổi default):
    Ban đầu default là Qwen Image (20B - model LỚN NHẤT mflux hỗ trợ, mô tả chính thức
    "strong prompt understanding and world knowledge"). Nhưng đo THẬT trên máy M4 Max 32GB
    RAM của người dùng: quantize 4-bit, 1920x1080, tốc độ chỉ ~82 giây/step, 30 steps = xấp
    xỉ 40+ phút CHO 1 ẢNH - không thực tế cho việc sinh hàng chục ảnh storyboard/scene. Máy
    32GB không đủ RAM để Qwen Image chạy trong unified memory mà không bị swap ra ổ đĩa, dù
    đã quantize. Vì vậy default đổi sang Z-Image Turbo (6B, 9 steps) - nhanh hơn nhiều lần,
    chất lượng vẫn tốt theo mô tả chính thức của mflux ("very good quality and realism").

    Nếu muốn quay lại Qwen Image (chấp nhận chờ lâu, hoặc máy RAM lớn hơn 32GB): truyền
    command="mflux-generate-qwen", steps=30. FLUX.1 schnell (legacy, nhẹ nhất) vẫn dùng được
    qua command="mflux-generate", cần thêm --model schnell (xem docs).

    Cài đặt (chỉ chạy được trên macOS + Apple Silicon):
        uv tool install --upgrade mflux
    Lần chạy đầu tiên, mflux tự tải model từ HuggingFace (cần mạng, có thể cần đăng nhập
    `hf auth login` nếu model ở dạng gated repo).
    """

    name = "mlx_image"

    def __init__(
        self,
        command: str = "mflux-generate-z-image-turbo",
        model: str | None = "filipstrand/Z-Image-Turbo-mflux-4bit",
        steps: int = 9,
        quantize: int | None = None,
        seed: int | None = None,
        negative_prompt: str | None = None,
    ):
        # command="mflux-generate-z-image-turbo" + model đã pre-quantize 4-bit sẵn trên
        # HuggingFace (filipstrand/Z-Image-Turbo-mflux-4bit) là default THỰC TẾ cho máy
        # 32GB unified memory (đã đo trên M4 Max 32GB: Qwen Image quá chậm, xem docstring
        # lớp). Dùng repo đã pre-quantize thay vì --quantize on-the-fly vì đây là tổ hợp đã
        # được verify trong README chính thức (tải nhẹ hơn, không cần tự quantize lúc chạy).
        # negative_prompt mặc định None vì --negative-prompt CHƯA được verify là flag hợp lệ
        # của lệnh z-image-turbo CLI (chỉ chắc chắn verify cho mflux-generate-qwen) - truyền
        # DEFAULT_NEGATIVE_PROMPT thủ công nếu dùng command="mflux-generate-qwen".
        self.command = command
        self.model = model
        self.steps = steps
        self.quantize = quantize
        self.seed = seed
        self.negative_prompt = negative_prompt

    def generate(self, prompt: str, out_path: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
        if shutil.which(self.command) is None:
            raise RuntimeError(
                f"Chưa cài mflux hoặc thiếu lệnh `{self.command}` trong PATH. Cài bằng: "
                "`uv tool install --upgrade mflux` (yêu cầu macOS + Apple Silicon). "
                "Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )
        out_path.parent.mkdir(parents=True, exist_ok=True)
        width, height = size
        cmd = [
            self.command,
            "--prompt", prompt,
            "--steps", str(self.steps),
            "--height", str(height),
            "--width", str(width),
            "--output", str(out_path),
        ]
        if self.model:
            cmd += ["--model", self.model]
        if self.quantize:
            cmd += ["--quantize", str(self.quantize)]
        if self.negative_prompt:
            cmd += ["--negative-prompt", self.negative_prompt]
        if self.seed is not None:
            cmd += ["--seed", str(self.seed)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"{self.command} lỗi (exit {result.returncode}): {result.stderr[-800:]}")
        if not out_path.exists():
            raise RuntimeError(f"{self.command} chạy xong nhưng không thấy file output - kiểm tra log stderr.")
        return out_path


class PlaceholderImageProvider(ImageProvider):
    """Fallback LUÔN chạy được (Pillow, không cần model/mạng) - dùng khi MLXImageProvider
    chưa sẵn sàng (chưa cài mflux, hoặc đang chạy trong môi trường không phải Mac)."""

    name = "placeholder"

    def generate(self, prompt: str, out_path: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
        return generate_placeholder_image(prompt, out_path, size=size)


@dataclass
class ImageGenerationResult:
    success: bool
    provider_used: str | None
    out_path: Path | None
    attempts: list[str]


def generate_image_with_fallback(
    prompt: str,
    out_path: Path,
    providers: list[ImageProvider],
    size: tuple[int, int] = (1920, 1080),
) -> ImageGenerationResult:
    """Thử từng provider theo thứ tự (caller sắp AI thật trước, placeholder cuối cùng làm
    lưới an toàn). Không cần budget như video (ảnh local không tốn tiền), chỉ cần bắt lỗi
    và log lại attempt giống ai_video_orchestrator.generate_with_fallback() cho nhất quán."""
    attempts: list[str] = []
    for provider in providers:
        try:
            provider.generate(prompt, out_path, size=size)
            attempts.append(f"{provider.name}: OK")
            return ImageGenerationResult(True, provider.name, out_path, attempts)
        except Exception as e:  # noqa: BLE001 - muốn bắt mọi lỗi provider để fallback
            attempts.append(f"{provider.name}: lỗi - {e}")
    return ImageGenerationResult(False, None, None, attempts)


def build_scene_image_prompt(
    narration_text: str,
    style: str | None = None,
    character_prompt: str | None = None,
    location: str | None = None,
    camera: str | None = None,
) -> str:
    """Ghép narration + style + (tuỳ chọn) character prompt đã build sẵn từ
    character_consistency.build_character_prompt() + location/camera thành 1 prompt text
    cho model sinh ảnh. Nếu có character_prompt (đã chứa mô tả nhân vật chi tiết), ưu tiên
    dùng nó thay vì tự đoán nhân vật từ narration."""
    parts = []
    if character_prompt:
        parts.append(character_prompt)
    if location:
        parts.append(f"Location: {location}")
    if camera:
        parts.append(f"Camera: {camera}")
    parts.append(f"Style: {style or 'flat historical cartoon'}")
    parts.append(f"Scene: {narration_text[:300]}")
    return " | ".join(parts)
