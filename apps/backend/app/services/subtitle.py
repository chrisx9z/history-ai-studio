"""Subtitle module - mục 13. Quy tắc: tối đa 2 dòng, 32-42 ký tự/dòng.

LƯU Ý (phát hiện khi dry-run Phase 1): wrap_subtitle() cắt cứng về 2 dòng - nếu dùng nó
để tạo MỘT cue duy nhất cho cả narration dài của 1 scene, phần chữ vượt quá 2 dòng sẽ
bị MẤT âm thầm trong file SRT dù audio vẫn đọc đủ. split_narration_into_cues() là hàm
đúng để dùng khi burn subtitle cho cả scene: nó chia narration thành nhiều cue kế tiếp,
mỗi cue vừa đúng 2 dòng, và chia thời gian [start, end] theo tỷ lệ số ký tự - không cue
nào bị cắt mất chữ.
"""
from dataclasses import dataclass


@dataclass
class SubtitleCue:
    start: float
    end: float
    text: str


def wrap_subtitle(text: str, max_chars: int = 40) -> str:
    """Bọc text vào tối đa 2 dòng. CẢNH BÁO: nếu text dài hơn sức chứa của 2 dòng, phần
    dư sẽ bị cắt bỏ (không raise, không warn) - chỉ dùng khi đã biết chắc text đủ ngắn,
    hoặc dùng qua split_narration_into_cues() để không mất chữ."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if len(cur) + len(w) + 1 > max_chars:
            lines.append(cur.strip())
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return "\n".join(lines[:2])


def would_truncate(text: str, max_chars: int = 40, max_lines: int = 2) -> bool:
    """True nếu wrap_subtitle(text) sẽ làm mất chữ - dùng trong QC để phát hiện case mà
    trước đây bị lọt (mục 15 Bước 12 'subtitle vượt khung')."""
    words = text.split()
    lines: list[str] = []
    cur = ""
    for w in words:
        if len(cur) + len(w) + 1 > max_chars:
            lines.append(cur.strip())
            cur = w
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    return len(lines) > max_lines


def split_narration_into_cues(
    text: str, start: float, end: float, max_chars: int = 40, max_lines: int = 2
) -> list[SubtitleCue]:
    """Chia narration dài thành nhiều SubtitleCue liên tiếp, mỗi cue vừa đúng
    max_lines dòng x max_chars ký tự, KHÔNG mất chữ. Thời gian mỗi cue tỉ lệ theo số
    ký tự trên tổng số ký tự của narration, trải trong khoảng [start, end]."""
    words = text.split()
    if not words:
        return [SubtitleCue(start=start, end=end, text="")]

    chunks: list[str] = []
    lines: list[str] = []
    cur = ""
    for w in words:
        if len(cur) + len(w) + 1 > max_chars:
            lines.append(cur.strip())
            cur = w
            if len(lines) == max_lines:
                chunks.append("\n".join(lines))
                lines = []
        else:
            cur = f"{cur} {w}".strip()
    if cur:
        lines.append(cur)
    if lines:
        chunks.append("\n".join(lines))

    total_chars = sum(len(c.replace("\n", " ")) for c in chunks) or 1
    duration = max(end - start, 0.01)
    cues: list[SubtitleCue] = []
    cursor = start
    for chunk in chunks:
        share = len(chunk.replace("\n", " ")) / total_chars
        chunk_dur = duration * share
        cues.append(SubtitleCue(start=cursor, end=min(cursor + chunk_dur, end), text=chunk))
        cursor += chunk_dur
    if cues:
        cues[-1].end = end
    return cues


def cues_to_srt(cues: list[SubtitleCue]) -> str:
    def fmt(t: float) -> str:
        h, rem = divmod(t, 3600)
        m, s = divmod(rem, 60)
        ms = int((s - int(s)) * 1000)
        return f"{int(h):02}:{int(m):02}:{int(s):02},{ms:03}"

    out = []
    for i, c in enumerate(cues, start=1):
        # c.text đã được wrap sẵn (từ split_narration_into_cues) hoặc là text ngắn -
        # vẫn chạy qua wrap_subtitle để đảm bảo không vượt quy tắc hiển thị.
        out.append(f"{i}\n{fmt(c.start)} --> {fmt(c.end)}\n{wrap_subtitle(c.text)}\n")
    return "\n".join(out)


def parse_srt(srt_content: str) -> list[SubtitleCue]:
    """Đọc ngược 1 file .srt đã ghi ra đĩa thành list SubtitleCue - dùng trong
    render_service.py để burn subtitle bằng drawtext (không cần libass, xem docstring
    render_scene()) mà KHÔNG cần đổi API render_scene(srt_path=...) hiện có (nhiều nơi
    trong codebase gọi với 1 file .srt đã ghi sẵn, có thể đã qua Subtitle Editor chỉnh tay
    - srt_path vẫn là nguồn sự thật, không phải cues truyền trực tiếp)."""

    def _parse_ts(ts: str) -> float:
        h, m, rest = ts.split(":")
        s, ms = rest.split(",")
        return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000

    cues: list[SubtitleCue] = []
    blocks = srt_content.strip().split("\n\n")
    for block in blocks:
        lines = block.strip().splitlines()
        if len(lines) < 2:
            continue
        # lines[0] là số thứ tự cue (bỏ qua), lines[1] là timestamp, phần còn lại là text
        timestamp_line = lines[1]
        if "-->" not in timestamp_line:
            continue
        start_str, end_str = [p.strip() for p in timestamp_line.split("-->")]
        text = "\n".join(lines[2:])
        cues.append(SubtitleCue(start=_parse_ts(start_str), end=_parse_ts(end_str), text=text))
    return cues


def srt_covers_all_words(narration_text: str, srt_content: str) -> bool:
    """Kiểm tra 1 file SRT ĐÃ RENDER THẬT có chứa đủ mọi từ của narration gốc hay không -
    dùng để QC phát hiện trường hợp THẬT SỰ mất chữ trên file đã tồn tại, khác với
    `would_truncate()` (chỉ đoán TRƯỚC khi render dựa trên độ dài text, không biết pipeline
    thật sự đã dùng `split_narration_into_cues()` hay chưa - xem bug tìm được lúc QC báo
    "sai" cho mọi scene narration dài dù file SRT đã tách cue đúng, trong qc_service.py).

    Đếm theo Counter (không chỉ set) để không bỏ sót trường hợp 1 từ xuất hiện NHIỀU LẦN
    trong narration nhưng chỉ còn ÍT lần hơn trong SRT (set sẽ không phát hiện được kiểu
    mất chữ này)."""
    from collections import Counter

    narration_words = Counter(narration_text.split())
    # Bỏ dòng số thứ tự cue (số nguyên) và dòng timestamp (chứa "-->"), chỉ giữ dòng text.
    text_lines = [
        line for line in srt_content.splitlines()
        if line.strip() and not line.strip().isdigit() and "-->" not in line
    ]
    srt_words = Counter(" ".join(text_lines).split())
    return all(srt_words[word] >= count for word, count in narration_words.items())
