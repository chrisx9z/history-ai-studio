"""Subtitle Editor - mục 13, Phase 5. Thao tác THỦ CÔNG trên cue phụ đề đã persist
(`SubtitleCueRow`, xem models.py) — khác với `services/subtitle.py` (auto-sinh cue từ
narration, dữ liệu tạm không persist). Người dùng cần sửa tay vì auto-split theo ký tự
không phải lúc nào cũng ngắt câu tự nhiên, hoặc TTS đọc sai timing cần dịch tay.

Toàn bộ hàm ở đây THUẦN (không đụng DB/Session) — router (`routers/subtitles.py`) chịu
trách nhiệm đọc/ghi `SubtitleCueRow`, module này chỉ tính toán. Giữ pattern này để test
được không cần ORM giả, giống `subtitle.py` gốc."""
from dataclasses import dataclass


@dataclass
class EditableCue:
    order: int
    start_sec: float
    end_sec: float
    text: str


def validate_no_overlap(cues: list[EditableCue]) -> list[str]:
    """Trả về danh sách lỗi (rỗng nếu hợp lệ) — cue phải sắp theo order tăng dần, không
    chồng lấn thời gian, start < end. Dùng để chặn user lưu 1 chỉnh sửa làm hỏng SRT."""
    errors = []
    sorted_cues = sorted(cues, key=lambda c: c.order)
    for c in sorted_cues:
        if c.start_sec >= c.end_sec:
            errors.append(f"Cue #{c.order}: start_sec ({c.start_sec}) phải < end_sec ({c.end_sec})")
    for a, b in zip(sorted_cues, sorted_cues[1:]):
        if a.end_sec > b.start_sec:
            errors.append(
                f"Cue #{a.order} (kết thúc {a.end_sec}s) chồng lấn với cue #{b.order} (bắt đầu {b.start_sec}s)"
            )
    return errors


def split_cue(cue: EditableCue, split_at_char: int) -> tuple[EditableCue, EditableCue]:
    """Tách 1 cue thành 2 tại vị trí ký tự `split_at_char` trong `cue.text` (làm tròn tới
    ranh giới từ gần nhất để không cắt đôi 1 từ). Thời gian chia theo tỉ lệ số ký tự của
    2 nửa, giống nguyên tắc `split_narration_into_cues` trong subtitle.py."""
    text = cue.text.replace("\n", " ").strip()
    if not text:
        raise ValueError("Không thể tách cue rỗng")
    if split_at_char <= 0 or split_at_char >= len(text):
        raise ValueError(f"split_at_char ({split_at_char}) phải trong khoảng (0, {len(text)})")

    # Tim ranh gioi tu gan split_at_char nhat (khong cat doi 1 tu)
    left = text[:split_at_char]
    last_space = left.rfind(" ")
    if last_space == -1:
        # khong co khoang trang o nua trai -> tim khoang trang dau tien sau split_at_char
        next_space = text.find(" ", split_at_char)
        if next_space == -1:
            raise ValueError("Cue chỉ có 1 từ, không thể tách")
        boundary = next_space
    else:
        boundary = last_space

    part_a = text[:boundary].strip()
    part_b = text[boundary:].strip()
    if not part_a or not part_b:
        raise ValueError("Tách tại vị trí này tạo ra 1 nửa rỗng - chọn vị trí khác")

    total_dur = cue.end_sec - cue.start_sec
    total_chars = len(part_a) + len(part_b)
    share_a = len(part_a) / total_chars
    mid = cue.start_sec + total_dur * share_a

    cue_a = EditableCue(order=cue.order, start_sec=cue.start_sec, end_sec=mid, text=part_a)
    cue_b = EditableCue(order=cue.order + 1, start_sec=mid, end_sec=cue.end_sec, text=part_b)
    return cue_a, cue_b


def merge_cues(cue_a: EditableCue, cue_b: EditableCue) -> EditableCue:
    """Gộp 2 cue liền kề thành 1 - text nối bằng khoảng trắng, thời gian lấy min(start)
    và max(end) của cả 2 (không giả định cue_a đứng trước cue_b theo thời gian)."""
    return EditableCue(
        order=min(cue_a.order, cue_b.order),
        start_sec=min(cue_a.start_sec, cue_b.start_sec),
        end_sec=max(cue_a.end_sec, cue_b.end_sec),
        text=f"{cue_a.text.strip()} {cue_b.text.strip()}".strip(),
    )


def shift_cue_timing(cue: EditableCue, delta_sec: float) -> EditableCue:
    """Dịch cả start/end của 1 cue theo delta_sec (âm = sớm hơn, dương = trễ hơn) - dùng
    khi TTS/auto-align lệch timing so với audio thật, user tự tai nghe rồi chỉnh tay."""
    new_start = cue.start_sec + delta_sec
    if new_start < 0:
        raise ValueError(f"Dịch {delta_sec}s sẽ làm start_sec âm ({new_start})")
    return EditableCue(order=cue.order, start_sec=new_start, end_sec=cue.end_sec + delta_sec, text=cue.text)


def renumber(cues: list[EditableCue]) -> list[EditableCue]:
    """Đánh lại order 0..N-1 theo thứ tự thời gian - gọi sau split/merge để tránh trùng
    hoặc nhảy số order."""
    ordered = sorted(cues, key=lambda c: c.start_sec)
    return [EditableCue(order=i, start_sec=c.start_sec, end_sec=c.end_sec, text=c.text) for i, c in enumerate(ordered)]
