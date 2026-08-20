"""Manual Trimming - mục 14 (Phase 5). Cắt 1 đoạn [trim_in, trim_out) từ file media gốc
(ảnh/audio/video đã render sẵn ở Clip.source_path) ra 1 file mới, KHÔNG sửa file gốc (1
source có thể được nhiều Clip trên nhiều track tham chiếu cùng lúc - mutate tại chỗ sẽ làm
hỏng clip khác).

Chiến lược: thử `-c copy` (nhanh, không re-encode) trước; nếu ffmpeg thất bại (thường do
`-ss` không rơi đúng keyframe boundary khi copy stream video H.264) thì fallback re-encode
chính xác hơn nhưng chậm hơn - đã test cả 2 đường bằng ffmpeg thật trong sandbox."""
import shutil
import subprocess
from pathlib import Path

from app.services.render_service import get_audio_duration_sec

# Dùng lại hàm đo duration - dù tên "get_audio_duration_sec" nhưng ffprobe format=duration
# hoạt động đúng với MỌI loại media (audio/video/ảnh động), không riêng audio.
get_media_duration_sec = get_audio_duration_sec


def _require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg không có trong PATH")


def effective_clip_duration(source_path: Path, trim_in: float, trim_out: float | None) -> float:
    """Độ dài Clip sau khi trim - dùng để đồng bộ Clip.duration_sec sau mỗi lần trim
    (không tự tin vào giá trị cũ trong DB, luôn tính lại từ file thật + trim mới).

    BUG TÌM ĐƯỢC LÚC DRY-RUN (đã sửa): khi `trim_out=None` và `source_path` là ẢNH TĨNH
    (vd dùng cho Keyframe preview - xem keyframe_compositor.py), `get_media_duration_sec`
    gọi ffprobe nhưng ảnh tĩnh KHÔNG có field "duration" trong output JSON (chỉ audio/video
    mới có) -> `KeyError: 'duration'` thô, không bắt được, rò ra thành lỗi 500 khó hiểu ở
    router thay vì 400 rõ ràng. Ảnh tĩnh là nguồn HỢP LỆ cho Clip (mọi scene trong app này
    vốn render từ 1 ảnh tĩnh + audio qua `-loop 1`, xem render_service.py), nên không thể
    coi đây là input sai — phải bắt riêng và hướng dẫn rõ: ảnh tĩnh BẮT BUỘC truyền
    `trim_out` tường minh (dùng làm số giây hiển thị, không có "độ dài gốc" để suy ra)."""
    if trim_out is not None:
        dur = trim_out - trim_in
        if dur <= 0:
            raise ValueError(f"trim_out ({trim_out}) phải > trim_in ({trim_in})")
        return dur
    try:
        full = get_media_duration_sec(source_path)
    except KeyError as e:
        raise ValueError(
            f"'{source_path}' có vẻ là ảnh tĩnh (không có duration gốc trong ffprobe) - "
            "phải truyền trim_out tường minh (số giây muốn hiển thị) khi thêm Clip từ ảnh tĩnh."
        ) from e
    dur = full - trim_in
    if dur <= 0:
        raise ValueError(f"trim_in ({trim_in}) phải < độ dài file gốc ({full:.2f}s)")
    return dur


def trim_media(source_path: Path, trim_in: float, trim_out: float | None, out_path: Path) -> Path:
    """Cắt source_path theo [trim_in, trim_out) và ghi ra out_path. trim_out=None nghĩa là
    cắt tới hết file (chỉ bỏ phần đầu)."""
    _require_ffmpeg()
    if trim_in < 0:
        raise ValueError("trim_in không được âm")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    duration = trim_out - trim_in if trim_out is not None else None
    if duration is not None and duration <= 0:
        raise ValueError(f"trim_out ({trim_out}) phải > trim_in ({trim_in})")

    def _build_cmd(reencode: bool) -> list[str]:
        cmd = ["ffmpeg", "-y"]
        if trim_in > 0:
            cmd += ["-ss", str(trim_in)]
        cmd += ["-i", str(source_path)]
        if duration is not None:
            cmd += ["-t", str(duration)]
        cmd += (["-c", "copy"] if not reencode else []) + [str(out_path)]
        return cmd

    result = subprocess.run(_build_cmd(reencode=False), capture_output=True)
    if result.returncode != 0 or not out_path.exists():
        # -c copy that bai (thuong do -ss khong roi dung keyframe boundary voi video
        # H.264) - fallback re-encode chinh xac hon, cham hon nhung luon chay duoc.
        result2 = subprocess.run(_build_cmd(reencode=True), capture_output=True)
        if result2.returncode != 0:
            raise RuntimeError(
                f"trim_media thất bại cả 2 cách (copy + re-encode): {result2.stderr.decode(errors='replace')[:300]}"
            )
    return out_path
