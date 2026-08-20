"""Audio Mixer - mục 14 (Phase 5). Trộn nhiều track audio (vd A1 Narration, A2 Music,
A3 SFX) thành 1 file audio cuối cho 1 chapter, áp dụng volume_db riêng từng track + độ trễ
theo vị trí Clip trên timeline (Clip.start_sec) bằng ffmpeg filter_complex thật (adelay +
volume + amix). Có thêm ducking (hạ nhạc nền khi có narration) bằng `sidechaincompress` -
kỹ thuật podcast/radio phổ biến, KHÔNG phải AI, hoạt động dựa trên biên độ tín hiệu thật.

GIỚI HẠN: đây là mixer cấp "đủ dùng" (volume tĩnh + ducking đơn giản 2 track) - chưa có
EQ, compressor riêng từng track, automation envelope theo thời gian (đó là việc của
Keyframe property="volume" ở Phase 5 sau này khi có compositor thật, xem models.py)."""
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


def _require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg không có trong PATH")


@dataclass
class MixerInput:
    path: Path
    start_sec: float = 0.0
    volume_db: float = 0.0


def mix_audio_tracks(inputs: list[MixerInput], out_path: Path, total_duration_sec: float | None = None) -> Path:
    """Trộn nhiều file audio thành 1, mỗi input có volume riêng (dB) và độ trễ (đưa vào
    đúng vị trí start_sec trên timeline chapter) — dùng `adelay` (đơn vị mili-giây, cần chỉ
    định riêng cho từng kênh trái/phải nên dùng `ms|ms`) + `volume` + `amix`.
    `normalize=0` bắt buộc — mặc định `amix` tự hạ volume theo 1/N số input để tránh clip,
    nhưng như vậy volume_db của caller sẽ bị amix ghi đè âm thầm, không đúng ý người dùng
    đã set. Tắt normalize để volume_db là quyền quyết định cuối cùng."""
    _require_ffmpeg()
    if not inputs:
        raise ValueError("inputs rỗng — không có track nào để mix")
    out_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = ["ffmpeg", "-y"]
    for inp in inputs:
        cmd += ["-i", str(inp.path)]

    filter_parts = []
    labels = []
    for i, inp in enumerate(inputs):
        if inp.start_sec < 0:
            raise ValueError(f"start_sec không được âm (input #{i}: {inp.start_sec})")
        delay_ms = int(round(inp.start_sec * 1000))
        label = f"a{i}"
        filter_parts.append(f"[{i}:a]adelay={delay_ms}|{delay_ms},volume={inp.volume_db}dB[{label}]")
        labels.append(f"[{label}]")

    mix_expr = "".join(labels) + f"amix=inputs={len(inputs)}:duration=longest:normalize=0[mixed]"
    filter_complex = ";".join(filter_parts) + ";" + mix_expr

    cmd += ["-filter_complex", filter_complex, "-map", "[mixed]"]
    if total_duration_sec is not None:
        cmd += ["-t", str(total_duration_sec)]
    cmd += [str(out_path)]

    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"mix_audio_tracks thất bại: {result.stderr.decode(errors='replace')[:400]}")
    return out_path


def duck_background_under_narration(
    narration_path: Path, music_path: Path, out_path: Path,
    threshold: float = 0.05, ratio: float = 8.0,
) -> Path:
    """Hạ volume nhạc nền tự động khi có narration (sidechaincompress: nhạc là input bị nén,
    narration là sidechain điều khiển mức nén) rồi trộn lại với narration giữ nguyên volume
    gốc. `duration=first` khi amix cuối để độ dài output bám theo narration (track chính,
    không phải nhạc nền có thể dài/ngắn hơn tuỳ ý)."""
    _require_ffmpeg()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-i", str(music_path), "-i", str(narration_path),
        "-filter_complex",
        f"[0:a][1:a]sidechaincompress=threshold={threshold}:ratio={ratio}:attack=5:release=300[ducked];"
        f"[ducked][1:a]amix=inputs=2:duration=first:normalize=0[out]",
        "-map", "[out]", str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        raise RuntimeError(f"duck_background_under_narration thất bại: {result.stderr.decode(errors='replace')[:400]}")
    return out_path
