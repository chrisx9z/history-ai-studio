"""Render Service - mục 14. Render theo scene -> chapter -> master bằng FFmpeg.
Phase 1: ghép 1 ảnh tĩnh + audio (nếu có) thành 1 clip scene qua ffmpeg CLI, có thể burn
subtitle SRT trực tiếp vào clip (mục 13).
"""
import json
import shutil
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from app.services.storyboard import _load_font
from app.services.subtitle import SubtitleCue, parse_srt


def _require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg không có trong PATH")


def get_audio_duration_sec(audio_path: Path) -> float:
    """Đo thời lượng audio thật bằng ffprobe — dùng để căn duration scene theo mục 15
    Bước 9 (Timing), thay vì chỉ dùng ước lượng số từ."""
    if shutil.which("ffprobe") is None:
        raise RuntimeError("ffprobe không có trong PATH")
    cmd = [
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "json", str(audio_path),
    ]
    result = subprocess.run(cmd, check=True, capture_output=True, text=True)
    return float(json.loads(result.stdout)["format"]["duration"])


def _build_subtitle_overlay_pngs(
    srt_path: Path, tmp_dir: Path, size: tuple[int, int] = (1920, 1080)
) -> list[tuple[SubtitleCue, Path]]:
    """Vẽ mỗi cue phụ đề thành 1 ảnh PNG trong suốt (chữ trắng viền đen) bằng Pillow, để
    ghép vào video qua filter `overlay` - filter LÕI của ffmpeg (vf_overlay.c), không phụ
    thuộc thư viện ngoài nào, khác hẳn `subtitles` (cần libass) hay `drawtext` (cần
    freetype/fontconfig).

    2 BUG THẬT liên tiếp tìm được lúc chạy demo trên máy Mac của người dùng (ffmpeg 8.1.2,
    Homebrew, `--enable-libmp3lame --enable-libdav1d --enable-libvmaf --enable-libvpx
    --enable-libx265 ...` - không có `--enable-libass` lẫn font rendering):
    1. `subtitles=...` -> `ffmpeg -h filter=subtitles` trả về "Unknown filter 'subtitles'"
       (thiếu libass).
    2. Đổi qua `drawtext=...` -> vẫn lỗi: `No such filter: 'drawtext'` (thiếu freetype).
    Cả 2 lần đều là do bản ffmpeg build tối giản, KHÔNG phải lỗi cú pháp/escape. Vì không
    thể biết trước máy người dùng có build ffmpeg đầy đủ hay không, cách chắc chắn nhất là
    tự làm phần vẽ chữ bằng Pillow (đã có sẵn, đã dùng cho storyboard.py, đảm bảo hiển thị
    đúng dấu tiếng Việt - xem `_load_font()`) rồi chỉ nhờ ffmpeg ghép ảnh (`overlay`),
    không nhờ ffmpeg vẽ chữ nữa."""
    cues = parse_srt(srt_path.read_text())
    font = _load_font(52)

    overlays: list[tuple[SubtitleCue, Path]] = []
    for i, cue in enumerate(cues):
        if not cue.text.strip():
            continue
        img = Image.new("RGBA", size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        lines = cue.text.split("\n")
        line_height = 66
        y = size[1] - 180 - (len(lines) - 1) * line_height
        for line in lines:
            w = draw.textlength(line, font=font)
            x = (size[0] - w) / 2
            draw.text((x, y), line, font=font, fill=(255, 255, 255, 255), stroke_width=3, stroke_fill=(0, 0, 0, 235))
            y += line_height

        png_path = tmp_dir / f"{srt_path.stem}_cue{i}.png"
        img.save(png_path)
        overlays.append((cue, png_path))
    return overlays


def render_scene(
    image_path: Path,
    audio_path: Path | None,
    duration_sec: float,
    out_path: Path,
    srt_path: Path | None = None,
) -> Path:
    """LƯU Ý (bug tìm được lúc dry-run Phase 1, đã đo lại nhiều lần để xác nhận): trên
    ffmpeg build trong sandbox này, `-shortest` kết hợp với `-loop 1` cho ảnh + 1 track
    audio cho ra duration SAI một cách NHẤT QUÁN (đo lặp lại 3 lần đều ra 6.8s cho audio
    dài 4.7s, không phải lỗi ngẫu nhiên) — bất kể đặt `-shortest` ở vị trí nào trong lệnh.
    Cách khắc phục đáng tin cậy hơn: luôn chỉ định `-t {duration_sec}` rõ ràng ở output
    (dùng duration audio đã đo bằng ffprobe khi có audio), không dựa vào ffmpeg tự phát
    hiện stream ngắn nhất. Đã verify lại: `-t` cho duration ổn định qua nhiều lần chạy.
    Đã verify trên ffmpeg/VideoToolbox thật của macOS (mục burn subtitle bằng overlay PNG -
    xem docstring _build_subtitle_overlay_pngs)."""
    _require_ffmpeg()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    has_audio = bool(audio_path and audio_path.exists())

    cmd = ["ffmpeg", "-y", "-loop", "1", "-i", str(image_path)]
    input_index = 1
    audio_index = None
    if has_audio:
        cmd += ["-i", str(audio_path)]
        audio_index = input_index
        input_index += 1

    overlays: list[tuple[SubtitleCue, Path]] = []
    if srt_path and srt_path.exists():
        overlays = _build_subtitle_overlay_pngs(srt_path, out_path.parent)

    overlay_indices: list[int] = []
    for _cue, png_path in overlays:
        cmd += ["-loop", "1", "-i", str(png_path)]
        overlay_indices.append(input_index)
        input_index += 1

    filter_parts = ["[0:v]scale=1920:1080[v0]"]
    cur_label = "v0"
    for i, ((cue, _png_path), idx) in enumerate(zip(overlays, overlay_indices)):
        next_label = f"v{i + 1}"
        # dấu ',' bên trong between(...) phải escape bằng '\,' vì ',' ở cấp filtergraph là
        # ký tự nối filter với nhau, không phải ký tự bên trong 1 option.
        filter_parts.append(
            f"[{cur_label}][{idx}:v]overlay=x=0:y=0:eof_action=pass:"
            f"enable='between(t\\,{cue.start:.3f}\\,{cue.end:.3f})'[{next_label}]"
        )
        cur_label = next_label

    cmd += ["-filter_complex", ";".join(filter_parts), "-map", f"[{cur_label}]"]
    if audio_index is not None:
        cmd += ["-map", f"{audio_index}:a"]

    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", str(duration_sec), str(out_path)]

    subprocess.run(cmd, check=True, capture_output=True)
    return out_path


def concat_clips(clip_paths: list[Path], out_path: Path) -> Path:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg không có trong PATH")
    list_file = out_path.with_suffix(".txt")
    list_file.write_text("\n".join(f"file '{p}'" for p in clip_paths))
    cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(list_file), "-c", "copy", str(out_path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return out_path
