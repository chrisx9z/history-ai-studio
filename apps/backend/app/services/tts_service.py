"""TTS Service - mục 12.
Interface trừu tượng để dễ đổi engine (local preview vs API chất lượng cao) mà không
phải sửa router/DB.

Phase 1: LocalPreviewTTS dùng lệnh `say` có sẵn trên macOS (không cần API key, không cần
model nào cả) — đủ để nghe thử timing/ngắt câu thật trước khi tốn tiền gọi API, KHÔNG nên
dùng cho bản final (giọng hệ thống, không tự nhiên).

Cập nhật (theo yêu cầu thật của người dùng - AI Video đã bỏ khỏi quy trình, giờ tập trung
nâng chất lượng phần còn lại): 2 engine giọng Việt THẬT đã thêm, ưu tiên theo thứ tự:

1. LocalPiperTTSProvider - Piper TTS (https://github.com/OHF-Voice/piper1-gpl, GPL, chạy
   CPU thuần, không cần MLX/GPU, rất nhanh) + kho hơn 20 giọng Việt fine-tune sẵn từ dự án
   NGHI-TTS (https://github.com/nghimestudio/nghitts, weights tại
   https://huggingface.co/doof-ferb/nghitts-copy/tree/main/piper-tts). Đây là model
   PRESET-VOICE bình thường (chọn tên giọng có sẵn, giống hệt cách chọn voice của `say`) -
   KHÔNG cần chuẩn bị ref_audio/ref_text như F5-TTS, nên đây là lựa chọn ưu tiên số 1 (dễ
   setup nhất, nhanh nhất, không cần Apple Silicon).
2. LocalF5TTSVietnameseProvider - giọng THẬT tiếng Việt bằng F5-TTS (voice cloning mã nguồn
   mở, https://github.com/SWivid/F5-TTS) + checkpoint tiếng Việt cộng đồng
   `hynt/F5-TTS-Vietnamese-ViVoice` trên HuggingFace. Khác cơ chế với Piper/`say`: đây là
   model NHÂN BẢN GIỌNG (voice cloning) - cần 1 file audio mẫu (ref_audio, người dùng tự
   ghi/chọn 1 lần cho cả project) + transcript chính xác của audio đó (ref_text). Dùng khi
   muốn 1 giọng cụ thể không có sẵn trong kho Piper/NGHI-TTS.

CloudTTS vẫn là placeholder cho Phase 2 (API trả phí, chưa cắm provider cụ thể).
"""
import importlib.util
import os
import platform
import shutil
import subprocess
from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path


class TTSEngine(ABC):
    name: str = "base"

    @abstractmethod
    def synthesize(self, text: str, voice: str, out_path: Path) -> Path: ...


class LocalPreviewTTS(TTSEngine):
    """Dùng lệnh `say` của macOS. Chỉ chạy được trên macOS — trên Linux/sandbox sẽ raise
    RuntimeError rõ ràng thay vì im lặng thất bại. CHỈ dùng để preview timing, KHÔNG dùng
    cho bản final (xem LocalF5TTSVietnameseProvider bên dưới)."""

    name = "say_preview"

    def synthesize(self, text: str, voice: str, out_path: Path) -> Path:
        if platform.system() != "Darwin":
            raise RuntimeError(
                "LocalPreviewTTS dùng lệnh `say`, chỉ có trên macOS. "
                "Trên máy dev khác, dùng CloudTTS hoặc mock trong test."
            )
        if shutil.which("say") is None:
            raise RuntimeError("Không tìm thấy lệnh `say` trong PATH")
        if shutil.which("ffmpeg") is None:
            raise RuntimeError("ffmpeg không có trong PATH (cần để convert AIFF -> WAV)")

        out_path.parent.mkdir(parents=True, exist_ok=True)
        aiff_path = out_path.with_suffix(".aiff")

        say_cmd = ["say", "-o", str(aiff_path)]
        if voice and voice != "default":
            say_cmd += ["-v", voice]
        say_cmd.append(text)
        subprocess.run(say_cmd, check=True, capture_output=True)

        subprocess.run(
            ["ffmpeg", "-y", "-i", str(aiff_path), str(out_path)],
            check=True,
            capture_output=True,
        )
        aiff_path.unlink(missing_ok=True)
        return out_path

    @staticmethod
    def list_voices() -> list[str]:
        if platform.system() != "Darwin" or shutil.which("say") is None:
            return []
        result = subprocess.run(["say", "-v", "?"], check=True, capture_output=True, text=True)
        return [line.split()[0] for line in result.stdout.splitlines() if line.strip()]


class CloudTTS(TTSEngine):
    """Placeholder cho API TTS chất lượng cao dùng cho bản final."""

    name = "cloud"

    def synthesize(self, text: str, voice: str, out_path: Path) -> Path:
        raise NotImplementedError(
            "Cắm API TTS thật ở Phase 2 (ví dụ ElevenLabs/OpenAI/Azure) — LocalPreviewTTS "
            "đã đủ dùng cho preview timing ở Phase 1."
        )


class LocalPiperTTSProvider(TTSEngine):
    """Piper TTS (github.com/OHF-Voice/piper1-gpl, GPL - engine gốc, MIT-ish dùng rộng rãi
    trong Home Assistant...) chạy CPU thuần qua module `piper`, KHÔNG cần MLX/GPU/Apple
    Silicon - nhẹ và nhanh hơn hẳn F5-TTS/AI video local đã thử trước đó. Dùng kho hơn 20
    giọng Việt fine-tune sẵn từ dự án NGHI-TTS (github.com/nghimestudio/nghitts, dựa trên
    Piper English checkpoint, fine-tune bằng giọng người Việt/celebrity) - weights .onnx tải
    từ huggingface.co/doof-ferb/nghitts-copy/tree/main/piper-tts (mỗi giọng 1 file .onnx
    ~63.5MB, dùng CHUNG 1 file config.json trong cùng thư mục).

    Đây là model PRESET-VOICE (không phải voice cloning) - tham số `voice` của
    synthesize() chính là tên file .onnx (không kèm đuôi), vd "banmai", "deepman3909",
    "mytam2794"... Nếu `voice` rỗng/"default", dùng `self.model` mặc định.

    model: tên giọng mặc định (không path đầy đủ, Piper tự tìm trong data_dir). data_dir:
    thư mục chứa các file .onnx/.onnx.json đã tải (mặc định đọc biến môi trường
    HISTORY_AI_PIPER_DATA_DIR, khớp pattern HISTORY_AI_WAN_MODEL_DIR đã dùng trước đây)."""

    name = "piper_nghitts"

    def __init__(
        self,
        model: str = "banmai",
        data_dir: str | Path | None = None,
        sentence_silence: float = 0.2,
    ):
        self.model = model
        self.data_dir = data_dir or os.environ.get("HISTORY_AI_PIPER_DATA_DIR")
        self.sentence_silence = sentence_silence

    def synthesize(self, text: str, voice: str, out_path: Path) -> Path:
        if importlib.util.find_spec("piper") is None:
            raise RuntimeError(
                "Chưa cài Piper TTS (import piper thất bại). Cài bằng: `pip install "
                "piper-tts`. Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )
        if not self.data_dir:
            raise RuntimeError(
                "Chưa set data_dir/HISTORY_AI_PIPER_DATA_DIR - trỏ tới thư mục chứa các file "
                ".onnx/.onnx.json đã tải từ kho giọng NGHI-TTS. "
                "Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )

        model_name = voice if voice and voice != "default" else self.model
        out_path.parent.mkdir(parents=True, exist_ok=True)
        cmd = [
            "python3", "-m", "piper",
            "-m", model_name,
            "-f", str(out_path),
            "--data-dir", str(self.data_dir),
            "--sentence-silence", str(self.sentence_silence),
            "--", text,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"piper lỗi (exit {result.returncode}): {result.stderr[-800:]}")
        if not out_path.exists():
            raise RuntimeError("piper chạy xong nhưng không thấy file output - kiểm tra log stderr.")
        return out_path

    @staticmethod
    def list_voices(data_dir: str | Path) -> list[str]:
        """Liệt kê tên giọng có sẵn trong data_dir (dựa vào file *.onnx, bỏ đuôi) - dùng cho
        UI Model Manager/Project settings để người dùng chọn narrator_voice."""
        data_dir = Path(data_dir)
        if not data_dir.is_dir():
            return []
        return sorted(p.stem for p in data_dir.glob("*.onnx"))


class LocalF5TTSVietnameseProvider(TTSEngine):
    """F5-TTS (github.com/SWivid/F5-TTS, MIT) + checkpoint cộng đồng tiếng Việt
    `hynt/F5-TTS-Vietnamese-ViVoice` trên HuggingFace - giọng THẬT, không phải giọng hệ
    thống. Đây là model VOICE CLONING (zero-shot): không có danh sách voice cố định như
    Kokoro/say, mà "nhân bản" giọng từ 1 file audio mẫu do người dùng cung cấp.

    Cần cấu hình trước (1 lần cho cả project, xem docs/OPEN_SOURCE_MODELS_SETUP.md):
    - ref_audio: file audio mẫu ~5-12 giây, có khoảng lặng ngắn (~1s) ở cuối câu để tránh
      cắt giữa từ (khuyến nghị chính thức từ F5-TTS README) - đây chính là giọng "người kể
      chuyện" sẽ dùng xuyên suốt video.
    - ref_text: transcript CHÍNH XÁC của ref_audio (sai transcript sẽ làm giọng sinh ra bị
      lệch/nhiễu).
    - ckpt_file/vocab_file: 2 file tải từ `hynt/F5-TTS-Vietnamese-ViVoice` (model_last.pt,
      vocab.txt).
    Có thể set qua constructor hoặc biến môi trường HISTORY_AI_F5TTS_REF_AUDIO/
    HISTORY_AI_F5TTS_REF_TEXT/HISTORY_AI_F5TTS_CKPT/HISTORY_AI_F5TTS_VOCAB (khớp pattern
    HISTORY_AI_WAN_MODEL_DIR đã dùng cho video trước đây).

    `infer_cli` tự động chunk văn bản dài (không giới hạn ~30s như 1 lần generate đơn lẻ),
    nên dùng thẳng được cho narration cả scene, không cần tự cắt câu trước."""

    name = "f5_tts_vi"

    def __init__(
        self,
        ref_audio: str | Path | None = None,
        ref_text: str | None = None,
        ckpt_file: str | Path | None = None,
        vocab_file: str | Path | None = None,
        model: str = "F5TTS_Base",
        vocoder_name: str = "vocos",
        speed: float = 1.0,
    ):
        self.ref_audio = ref_audio or os.environ.get("HISTORY_AI_F5TTS_REF_AUDIO")
        self.ref_text = ref_text or os.environ.get("HISTORY_AI_F5TTS_REF_TEXT")
        self.ckpt_file = ckpt_file or os.environ.get("HISTORY_AI_F5TTS_CKPT")
        self.vocab_file = vocab_file or os.environ.get("HISTORY_AI_F5TTS_VOCAB")
        self.model = model
        self.vocoder_name = vocoder_name
        self.speed = speed

    def synthesize(self, text: str, voice: str, out_path: Path) -> Path:
        if shutil.which("f5-tts_infer-cli") is None:
            raise RuntimeError(
                "Chưa cài F5-TTS (lệnh `f5-tts_infer-cli` không có trong PATH). Cài bằng: "
                "`pip install git+https://github.com/SWivid/F5-TTS.git`. "
                "Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )
        if not self.ref_audio or not Path(self.ref_audio).exists():
            raise RuntimeError(
                "Chưa cấu hình ref_audio (file audio mẫu giọng người kể chuyện) hoặc file "
                "không tồn tại. Set qua constructor hoặc biến môi trường "
                "HISTORY_AI_F5TTS_REF_AUDIO. Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )
        if not self.ref_text:
            raise RuntimeError(
                "Chưa cấu hình ref_text (transcript chính xác của ref_audio) - bắt buộc để "
                "F5-TTS nhân bản giọng đúng. Set qua constructor hoặc biến môi trường "
                "HISTORY_AI_F5TTS_REF_TEXT."
            )
        if not self.ckpt_file or not self.vocab_file:
            raise RuntimeError(
                "Chưa cấu hình ckpt_file/vocab_file (checkpoint tiếng Việt tải từ "
                "hynt/F5-TTS-Vietnamese-ViVoice trên HuggingFace). Set qua constructor hoặc "
                "biến môi trường HISTORY_AI_F5TTS_CKPT/HISTORY_AI_F5TTS_VOCAB. "
                "Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )

        out_path.parent.mkdir(parents=True, exist_ok=True)
        # infer_cli chỉ ghi .wav thật (qua soundfile) - nếu out_path yêu cầu đuôi khác, sinh
        # ra .wav trước rồi convert bằng ffmpeg (giống cách LocalPreviewTTS xử lý .aiff).
        wav_name = out_path.name if out_path.suffix.lower() == ".wav" else f"{out_path.stem}.wav"
        cmd = [
            "f5-tts_infer-cli",
            "--model", self.model,
            "--ref_audio", str(self.ref_audio),
            "--ref_text", self.ref_text,
            "--gen_text", text,
            "--vocab_file", str(self.vocab_file),
            "--ckpt_file", str(self.ckpt_file),
            "--vocoder_name", self.vocoder_name,
            "--speed", str(self.speed),
            "--output_dir", str(out_path.parent),
            "--output_file", wav_name,
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            raise RuntimeError(f"f5-tts_infer-cli lỗi (exit {result.returncode}): {result.stderr[-800:]}")

        produced_path = out_path.parent / wav_name
        if not produced_path.exists():
            raise RuntimeError("f5-tts_infer-cli chạy xong nhưng không thấy file output - kiểm tra log stderr.")

        if produced_path != out_path:
            if shutil.which("ffmpeg") is None:
                raise RuntimeError(f"ffmpeg không có trong PATH để convert WAV -> {out_path.suffix}")
            subprocess.run(["ffmpeg", "-y", "-i", str(produced_path), str(out_path)], check=True, capture_output=True)
            produced_path.unlink(missing_ok=True)
        return out_path


@dataclass
class NarrationGenerationResult:
    success: bool
    provider_used: str | None
    out_path: Path | None
    attempts: list[str]


def generate_narration_with_fallback(
    text: str,
    voice: str,
    out_path: Path,
    providers: list[TTSEngine],
) -> NarrationGenerationResult:
    """Giống hệt pattern generate_image_with_fallback (image_service.py) / generate_with_
    fallback (ai_video_orchestrator.py) - thử từng provider theo đúng thứ tự, dừng lại ở
    provider đầu tiên thành công. Mặc định nên xếp LocalF5TTSVietnameseProvider (chất lượng
    cao) trước, LocalPreviewTTS (`say`, chỉ để không bị trắng audio) sau cùng làm lưới an
    toàn - KHÔNG nên đảo ngược thứ tự này cho bản final."""
    attempts: list[str] = []
    for provider in providers:
        try:
            provider.synthesize(text, voice, out_path)
            attempts.append(f"{provider.name}: OK")
            return NarrationGenerationResult(True, provider.name, out_path, attempts)
        except Exception as e:  # noqa: BLE001 - muốn bắt mọi lỗi provider để fallback
            attempts.append(f"{provider.name}: lỗi - {e}")
    return NarrationGenerationResult(False, None, None, attempts)


def get_engine(mode: str = "preview") -> TTSEngine:
    """Giữ lại cho tương thích ngược (chỉ trả về 1 engine, KHÔNG fallback) - code mới nên
    dùng generate_narration_with_fallback() ở trên, đặc biệt cho bản final (mode="final")."""
    return LocalPreviewTTS() if mode == "preview" else CloudTTS()
