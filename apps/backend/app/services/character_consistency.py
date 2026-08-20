"""Character Consistency - mục 7 & 8 (Phase 2).

Prompt Compiler: ghép Character Bible + scene description + style preset + camera thành
1 prompt text theo đúng thứ tự pipeline ở mục 8 (Scene Description -> Historical Visual
Constraints -> Character References -> Style Preset -> Prompt Compiler).

Similarity Scoring: bản kế hoạch gốc dùng "similarity scoring" như một bước AI (thường
cần embedding model). Ở Phase 2 này CHƯA có image/embedding model local (đó là Phase 4+),
nên dùng phương pháp không cần AI: mean absolute pixel difference (grayscale, downsample
64x64) giữa 2 ảnh bằng Pillow - cho điểm 0..1, đủ để cảnh báo lệch màu/bố cục rõ rệt (vd
đổi hẳn trang phục/bối cảnh), KHÔNG đủ tinh vi để phát hiện sai khác khuôn mặt nhỏ như
embedding model thật. Ghi rõ giới hạn này để không ai hiểu nhầm đây là face-consistency
AI thật.
"""
import json
from pathlib import Path

from PIL import Image


def build_character_prompt(
    character,
    scene_description: str,
    style_preset: str | None = None,
    camera: str = "medium shot",
) -> str:
    """character: đối tượng có các attribute như Character model (name, era, visual_style,
    face_shape, face_eyes, face_hair, wardrobe_sets_json)."""
    wardrobe = json.loads(character.wardrobe_sets_json or "[]")
    parts = [
        f"Character: {character.name}",
    ]
    if character.era:
        parts.append(f"Era: {character.era}")
    face_bits = [b for b in [character.face_shape, character.face_eyes, character.face_hair] if b]
    if face_bits:
        parts.append("Face: " + ", ".join(face_bits))
    if wardrobe:
        parts.append(f"Wardrobe: {wardrobe[0]}")
    parts.append(f"Style: {style_preset or character.visual_style}")
    parts.append(f"Camera: {camera}")
    parts.append(f"Scene: {scene_description}")
    return " | ".join(parts)


def _grayscale_pixels(image_path: Path, size: int = 64) -> list[int]:
    img = Image.open(image_path).convert("L").resize((size, size))
    return list(img.getdata())


def image_similarity(path_a: Path, path_b: Path, size: int = 64) -> float:
    """Tra ve diem 0..1 (1 = giong het, 0 = hoan toan khac).

    LƯU Ý (bug tìm được lúc dry-run, đã sửa): bản đầu dùng cosine similarity trên
    histogram 256-bucket. Hai màu GẦN GIỐNG NHAU (vd (125,82,38) vs (120,80,40)) rơi vào
    2 bucket khác nhau -> không có overlap -> similarity = 0.0, dù mắt thường thấy gần
    như y hệt. Đổi sang so sánh sai khác từng pixel (mean absolute difference) sau khi
    downsample về grayscale 64x64 - ổn định hơn nhiều với sai khác nhỏ, đã verify bằng
    test riêng (ảnh giống hệt ~1.0, đen/trắng ~0.0, 2 màu gần nhau ~0.98)."""
    p1 = _grayscale_pixels(path_a, size)
    p2 = _grayscale_pixels(path_b, size)
    mean_abs_diff = sum(abs(a - b) for a, b in zip(p1, p2)) / len(p1)
    return max(0.0, 1 - mean_abs_diff / 255)


def is_consistent(score: float, threshold: float = 0.75) -> bool:
    return score >= threshold
