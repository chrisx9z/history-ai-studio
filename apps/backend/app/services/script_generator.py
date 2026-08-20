"""Script Generator - mục 6.

LỊCH SỬ: Phase 1 chỉ có stub cơ học (draft_outline chia đều "Chapter 1/2/3" theo thời lượng,
draft_narration_for_chapter ghép nguyên văn claim, không có văn phong). Bản này thêm
LocalMLXLMWriter - viết outline + lời dẫn bằng LLM local thật qua mlx-lm
(https://github.com/ml-explore/mlx-lm), theo đúng kiến trúc fallback-chain đã dùng ở
image_service.py (ImageProvider/generate_image_with_fallback) và tts_service.py
(TTSEngine/generate_narration_with_fallback) để nhất quán trong codebase:
    ScriptWriter (ABC) -> LocalMLXLMWriter (thật) + StubScriptWriter (lưới an toàn cơ học)
    -> generate_outline_with_fallback() / generate_chapter_narration_with_fallback()

GIỚI HẠN QUAN TRỌNG (giống MLXImageProvider): sandbox dev viết code này là Linux, không có
Apple Silicon/GPU, không tải được model - LocalMLXLMWriter viết đúng interface, gọi THẬT
API mlx-lm, nhưng CHƯA test chạy thực tế được ở đây. Phải verify trên máy Mac thật (xem
docs/OPEN_SOURCE_MODELS_SETUP.md mục 3c). mlx-lm đã xác nhận có sẵn trong venv người dùng
(là dependency của mlx-vlm/mlx-video, thấy trong log cài đặt các bước trước).

Roadmap gốc còn nêu 1 pipeline đầy đủ hơn (Research Planner -> Fact Extractor -> Outline
Writer -> Narrative Writer -> Historical Reviewer -> Audience Retention Editor) - bản này
mới làm 2 vai trò Outline Writer + Narrative Writer bằng 1 LLM chung (đơn giản hoá thực tế,
không phải multi-agent thật); Fact Extractor tương ứng module claims.py đã có sẵn (người
dùng tự nhập claim + nguồn), Historical Reviewer/Audience Retention Editor chưa làm - LLM
được yêu cầu CHỈ dùng đúng claim đã cho, không bịa, để giảm rủi ro sai sự thật thay vì cần
1 reviewer riêng.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.models import Claim


class ScriptWriter(ABC):
    name: str = "base"

    @abstractmethod
    def draft_outline(self, topic: str, claims: list[Claim], target_duration_sec: int) -> list[dict]: ...

    @abstractmethod
    def draft_narration_for_chapter(self, topic: str, chapter_title: str, claims: list[Claim]) -> str: ...


def _parse_json_titles(raw: str, n_expected: int) -> list[str]:
    """LLM đôi khi bọc JSON trong ```json ... ``` hoặc thêm câu mở đầu dù đã dặn không làm
    vậy - cố gắng trích khối [...] đầu tiên trước khi json.loads thay vì tin raw 100%.
    Raise RuntimeError (không phải trả kết quả sai) nếu không parse được hoặc số lượng
    không khớp, để generate_outline_with_fallback() rơi về StubScriptWriter thay vì lưu
    outline rác vào DB."""
    match = re.search(r"\[.*\]", raw, re.DOTALL)
    candidate = match.group(0) if match else raw
    try:
        items = json.loads(candidate)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"LLM trả JSON không hợp lệ: {e}. Raw (rút gọn): {raw[:300]!r}") from e
    if not isinstance(items, list) or len(items) != n_expected:
        raise RuntimeError(
            f"LLM trả {len(items) if isinstance(items, list) else 'không phải list'} chương, "
            f"cần đúng {n_expected}."
        )
    titles = []
    for item in items:
        title = item.get("title") if isinstance(item, dict) else str(item)
        if not title or not str(title).strip():
            raise RuntimeError(f"LLM trả 1 chương thiếu title: {item!r}")
        titles.append(str(title).strip())
    return titles


class LocalMLXLMWriter(ScriptWriter):
    """LLM local qua mlx-lm - thay outline/narration máy móc bằng văn bản LLM thật viết,
    biết dùng claims làm chất liệu, có văn phong kể chuyện.

    Model mặc định: mlx-community/Qwen3-32B-4bit (~18.4GB, đã verify tồn tại thật trên
    HuggingFace lúc viết code này). Đây là lựa chọn NGƯỜI DÙNG TỰ CHỌN sau khi đã được cảnh
    báo rõ đánh đổi: chiếm hơn nửa RAM 32GB của máy, rủi ro chậm/swap giống đúng vấn đề đã
    gặp với Wan2.2 T2V-14B và Qwen Image trước đây nếu chạy sát giờ với tác vụ nặng khác
    (sinh ảnh/giọng đọc cùng lúc) - nhưng script writer chỉ chạy khi bấm nút Generate
    Outline/Draft narration (không chạy nền liên tục như render pipeline), nên rủi ro thấp
    hơn các trường hợp kia. Nếu chậm/OOM trên máy thật, đổi nhẹ hơn qua
    HISTORY_AI_MLXLM_MODEL=mlx-community/Qwen3-14B-4bit (~8GB, cân bằng tốt nhất cho máy
    32GB) hoặc mlx-community/Qwen3-4B-4bit (~2.4GB, nhanh nhất).

    Model chỉ load 1 lần/instance (cache _model/_tokenizer) - load lại từ đĩa mỗi lần gọi sẽ
    rất chậm với model vài GB, khác với LocalPiperTTSProvider (subprocess ngắn hạn OK vì
    Piper nhẹ). Router nên giữ 1 instance LocalMLXLMWriter dùng chung cho cả outline lẫn
    narration của cùng 1 project thay vì tạo mới mỗi request.
    """

    name = "mlx_lm"

    def __init__(self, model: str | None = None, max_tokens: int = 900, temperature: float = 0.7):
        self.model_name = model or os.environ.get(
            "HISTORY_AI_MLXLM_MODEL", "mlx-community/Qwen3-32B-4bit"
        )
        self.max_tokens = max_tokens
        self.temperature = temperature
        self._model = None
        self._tokenizer = None

    def _ensure_loaded(self) -> None:
        if self._model is not None:
            return
        if importlib.util.find_spec("mlx_lm") is None:
            raise RuntimeError(
                "Chưa cài mlx-lm. Cài bằng: pip install mlx-lm (yêu cầu macOS + Apple Silicon). "
                "Xem docs/OPEN_SOURCE_MODELS_SETUP.md."
            )
        from mlx_lm import load  # import trễ - tránh lỗi import ở máy không phải Apple Silicon

        self._model, self._tokenizer = load(self.model_name)

    def unload(self) -> None:
        """Giải phóng model/tokenizer thật khỏi RAM - dùng khi model_lifecycle.py chuyển
        sang slot khác (IMAGE_MODEL/VIDEO_MODEL) hoặc người dùng bấm "Giải phóng RAM" ở
        Model Manager (routers/models.py). Với model mặc định ~18.4GB (Qwen3-32B-4bit),
        không giải phóng đúng lúc sẽ cộng dồn RAM với model ảnh/video chạy sau đó - đúng rủi
        ro đã cảnh báo người dùng lúc chọn model này (xem docs mục 3c). Không raise nếu chưa
        từng load (gọi unload() nhiều lần vô hại, is_loaded() vẫn đúng)."""
        self._model = None
        self._tokenizer = None
        import gc

        gc.collect()

    def is_loaded(self) -> bool:
        return self._model is not None

    def _chat(self, system: str, user: str) -> str:
        self._ensure_loaded()
        from mlx_lm import generate  # import trễ, xem _ensure_loaded

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        chat_template = getattr(self._tokenizer, "chat_template", None)
        if chat_template and hasattr(self._tokenizer, "apply_chat_template"):
            prompt = self._tokenizer.apply_chat_template(
                messages, tokenize=False, add_generation_prompt=True
            )
        else:
            # Model không có chat template (hiếm với các bản -Instruct) - ghép thủ công,
            # vẫn tốt hơn là raise lỗi và mất hẳn khả năng dùng model đó.
            prompt = f"{system}\n\n{user}"
        text = generate(
            self._model,
            self._tokenizer,
            prompt=prompt,
            max_tokens=self.max_tokens,
            verbose=False,
        )
        text = text.strip()
        if not text:
            raise RuntimeError("mlx-lm trả về chuỗi rỗng.")
        return text

    def draft_outline(self, topic: str, claims: list[Claim], target_duration_sec: int) -> list[dict]:
        n_chapters = max(3, min(8, target_duration_sec // 180))
        claim_lines = "\n".join(f"- {c.text}" for c in claims[:40]) or "(chưa có claim nguồn)"
        system = (
            "Bạn là biên kịch phim tài liệu lịch sử tiếng Việt. Trả lời CHỈ bằng JSON hợp lệ, "
            "không thêm giải thích, không markdown code fence, không thêm chữ nào ngoài JSON."
        )
        user = (
            f"Chủ đề: {topic}\n"
            f"Tổng thời lượng video: {target_duration_sec} giây, chia thành đúng {n_chapters} chương.\n"
            f"Các sự kiện/claim đã có nguồn:\n{claim_lines}\n\n"
            f'Trả về JSON dạng list đúng {n_chapters} object: '
            '[{"title": "tên chương ngắn gọn hấp dẫn, tiếng Việt"}, ...]. '
            "Thứ tự chương theo dòng thời gian lịch sử."
        )
        raw = self._chat(system, user)
        titles = _parse_json_titles(raw, n_chapters)
        per = target_duration_sec / n_chapters
        return [{"order": i, "title": titles[i], "duration_sec": per} for i in range(n_chapters)]

    def draft_narration_for_chapter(self, topic: str, chapter_title: str, claims: list[Claim]) -> str:
        if not claims:
            raise RuntimeError("Không có claim nguồn cho chương này - không thể viết lời dẫn có căn cứ.")
        claim_lines = "\n".join(f"- {c.text}" for c in claims)
        system = (
            "Bạn là người viết lời bình (narration) phim tài liệu lịch sử tiếng Việt, giọng văn "
            "kể chuyện, hấp dẫn nhưng bám sát sự kiện đã cho. TUYỆT ĐỐI không bịa thêm chi tiết, "
            "số liệu, hay lời thoại ngoài danh sách sự kiện được cung cấp."
        )
        user = (
            f"Chủ đề phim: {topic}\nChương: {chapter_title}\n"
            f"Các sự kiện/claim đã có nguồn (chỉ dùng đúng các sự kiện này):\n{claim_lines}\n\n"
            "Viết lời dẫn liền mạch thành đoạn văn (không gạch đầu dòng, không tiêu đề, không "
            "chú thích nguồn trong lời dẫn)."
        )
        return self._chat(system, user)


class StubScriptWriter(ScriptWriter):
    """Fallback cơ học, không cần LLM - luôn chạy được, dùng làm lưới an toàn cuối cùng nếu
    mlx-lm chưa cài / model chưa tải / bất kỳ lỗi nào khác. Đây là hành vi gốc của Phase 1
    (chia đều "Chapter N", ghép nguyên văn claim) - giữ nguyên để pipeline không bao giờ vỡ."""

    name = "stub"

    def draft_outline(self, topic: str, claims: list[Claim], target_duration_sec: int) -> list[dict]:
        n_chapters = max(3, min(8, target_duration_sec // 180))
        per = target_duration_sec / n_chapters
        return [
            {"order": i, "title": f"Chapter {i + 1}", "duration_sec": per}
            for i in range(n_chapters)
        ]

    def draft_narration_for_chapter(self, topic: str, chapter_title: str, claims: list[Claim]) -> str:
        if not claims:
            return "[TODO: chưa có claim nguồn cho chapter này]"
        return " ".join(c.text for c in claims)


@dataclass
class OutlineGenerationResult:
    success: bool
    provider_used: str | None
    outline: list[dict] | None
    attempts: list[str]


@dataclass
class NarrationGenerationResult:
    success: bool
    provider_used: str | None
    narration: str | None
    attempts: list[str]


def generate_outline_with_fallback(
    topic: str,
    claims: list[Claim],
    target_duration_sec: int,
    providers: list[ScriptWriter],
) -> OutlineGenerationResult:
    attempts: list[str] = []
    for provider in providers:
        try:
            outline = provider.draft_outline(topic, claims, target_duration_sec)
            attempts.append(f"{provider.name}: OK")
            return OutlineGenerationResult(True, provider.name, outline, attempts)
        except Exception as e:  # noqa: BLE001 - muốn bắt mọi lỗi provider để fallback
            attempts.append(f"{provider.name}: lỗi - {e}")
    return OutlineGenerationResult(False, None, None, attempts)


def generate_chapter_narration_with_fallback(
    topic: str,
    chapter_title: str,
    claims: list[Claim],
    providers: list[ScriptWriter],
) -> NarrationGenerationResult:
    attempts: list[str] = []
    for provider in providers:
        try:
            narration = provider.draft_narration_for_chapter(topic, chapter_title, claims)
            attempts.append(f"{provider.name}: OK")
            return NarrationGenerationResult(True, provider.name, narration, attempts)
        except Exception as e:  # noqa: BLE001
            attempts.append(f"{provider.name}: lỗi - {e}")
    return NarrationGenerationResult(False, None, None, attempts)


# --- Backward-compat: hàm rời cấp module như Phase 1 gốc, giữ lại cho code/test cũ nào còn
# import trực tiếp draft_outline/draft_narration_for_chapter. Luôn dùng StubScriptWriter
# (không gọi LLM) - đây là hành vi y hệt bản gốc, KHÔNG phải đường dẫn khuyến nghị cho code
# mới (dùng generate_outline_with_fallback / generate_chapter_narration_with_fallback thay
# thế, xem routers/script.py).
_stub = StubScriptWriter()


def draft_outline(topic: str, claims: list[Claim], target_duration_sec: int) -> list[dict]:
    return _stub.draft_outline(topic, claims, target_duration_sec)


def draft_narration_for_chapter(claims: list[Claim]) -> str:
    return _stub.draft_narration_for_chapter("", "", claims)
