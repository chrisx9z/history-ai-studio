"""Keyframe Compositor - Phase 5. `Keyframe` (models.py) trước đây CHỈ lưu dữ liệu, không
có gì đọc và áp dụng nó lúc render — module này lấp khoảng trống đó bằng Pillow, cùng
chiến lược thay thế công nghệ đã dùng ở Map Engine (Phase 3: Pillow thay MapLibre
GL/Chromium — xem `map_engine.py`): không phải canvas/WebGL compositor đầy đủ như After
Effects (không multi-layer blending thật giữa nhiều Clip cùng lúc), nhưng là composite
THẬT ở mức pixel (opacity alpha-blend, scale, dịch x/y), chạy được và test được ngay, thay
vì Keyframe mãi mãi là dữ liệu chết.

LỊCH SỬ: bản đầu chỉ nhận ẢNH TĨNH làm nguồn (README liệt kê đây là giới hạn cần nâng cấp -
mục "Nâng Keyframe Compositor lên compositor video đầy đủ"). Bản này thêm hỗ trợ NGUỒN LÀ
VIDEO thật: `extract_video_frames()` trích từng frame từ video nguồn bằng ffmpeg (đã có sẵn
làm dependency bắt buộc của cả pipeline, xem render_service.py), rồi mỗi frame trích ra được
composite riêng qua `apply_frame_properties()` như cũ (mỗi frame video giờ là 1 "ảnh tĩnh"
tại đúng thời điểm đó) - kết quả là animation (opacity/scale/x/y) áp lên TỪNG FRAME của video
nguồn, không chỉ 1 ảnh tĩnh lặp lại. `mux_audio_from_source()` gắn lại audio track gốc sau
khi ghép frame thành video (bước trích+ghép frame làm mất audio, ffmpeg concat/framerate
không giữ audio qua bước đó). Vẫn KHÔNG PHẢI multi-layer blending thật giữa nhiều Clip đang
chạy song song trên nhiều Track cùng lúc (đó vẫn là việc của 1 compositor đầy đủ, ngoài phạm
vi sandbox dev này) - nhưng animation trên 1 Clip video giờ đã composite thật, không còn giả
định nguồn luôn là ảnh tĩnh."""
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

EASING_TYPES = {"linear", "ease_in", "ease_out", "ease_in_out"}

VIDEO_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v"}


def is_video_source(path: Path) -> bool:
    """Phân biệt nguồn ảnh tĩnh vs video theo đuôi file - đơn giản nhưng đủ dùng vì toàn bộ
    pipeline này tự sinh ra source_path (render_service/ai_video_service), không nhận file
    upload tuỳ ý từ người dùng với đuôi sai lệch."""
    return path.suffix.lower() in VIDEO_EXTENSIONS


@dataclass
class KeyframePoint:
    time_sec: float
    value: float
    easing: str = "linear"


def _ease(t: float, easing: str) -> float:
    """t trong [0,1] đã chuẩn hoá theo vị trí giữa 2 keyframe - trả về t sau khi áp dụng
    easing (điều khiển tốc độ chuyển động, không phải giá trị cuối)."""
    if easing == "ease_in":
        return t * t
    if easing == "ease_out":
        return 1 - (1 - t) * (1 - t)
    if easing == "ease_in_out":
        return t * t * (3 - 2 * t)  # smoothstep
    return t  # linear (mặc định, hoặc easing không nhận diện được)


def interpolate_value(keyframes: list[KeyframePoint], time_sec: float) -> float:
    """Nội suy giá trị 1 property tại `time_sec` dựa trên danh sách keyframe (không cần
    sắp sẵn - hàm tự sort). Trước keyframe đầu -> giữ giá trị keyframe đầu (không ngoại
    suy). Sau keyframe cuối -> giữ giá trị keyframe cuối. Giữa 2 keyframe -> nội suy theo
    easing của keyframe ĐẾN (quy ước phổ biến trong tool animation: easing gắn với điểm
    đích, không phải điểm xuất phát)."""
    if not keyframes:
        raise ValueError("Danh sách keyframe rỗng - không có gì để nội suy")
    kfs = sorted(keyframes, key=lambda k: k.time_sec)
    if time_sec <= kfs[0].time_sec:
        return kfs[0].value
    if time_sec >= kfs[-1].time_sec:
        return kfs[-1].value
    for a, b in zip(kfs, kfs[1:]):
        if a.time_sec <= time_sec <= b.time_sec:
            span = b.time_sec - a.time_sec
            if span <= 0:
                return b.value
            t = _ease((time_sec - a.time_sec) / span, b.easing)
            return a.value + (b.value - a.value) * t
    return kfs[-1].value  # khong bao gio toi day neu kfs da sort dung - phong ho


def apply_frame_properties(
    source_image_path: Path,
    out_path: Path,
    opacity: float = 1.0,
    scale: float = 1.0,
    x: float = 0.0,
    y: float = 0.0,
    canvas_size: tuple[int, int] = (1920, 1080),
    background_color: tuple[int, int, int] = (0, 0, 0),
) -> Path:
    """Composite THẬT 1 frame: scale + dịch (x,y) ảnh nguồn rồi dán lên canvas nền bằng
    `alpha_composite`, áp `opacity` bằng cách nhân trực tiếp lên kênh alpha.

    BUG TÌM ĐƯỢC LÚC DRY-RUN (đã sửa): canvas nền lúc đầu tạo TRONG SUỐT hoàn toàn
    (alpha=0) — `alpha_composite` với nền có alpha=0 giữ nguyên RGB gốc của ảnh nguồn bất
    kể opacity bao nhiêu (công thức alpha compositing: khi alpha nền=0, RGB kết quả =
    RGB nguồn, chỉ alpha kết quả mới phản ánh opacity). Sau đó `.convert("RGB")` chỉ ĐƠN
    GIẢN VỨT kênh alpha, không blend với gì cả — kết quả là ảnh RGB cuối luôn giữ màu gốc
    100%, opacity hoàn toàn không có tác dụng nhìn thấy được (frame đầu và frame cuối của
    fade-in giống hệt nhau). Verify bằng test đọc lại giá trị pixel, không chỉ kiểm tra
    file tồn tại. Đã sửa: canvas nền giờ ĐỤC hoàn toàn (alpha=255) với `background_color`
    cụ thể, để alpha_composite blend thật giữa ảnh nguồn và nền trước khi flatten RGB."""
    try:
        img = Image.open(source_image_path).convert("RGBA")
    except Exception as e:  # noqa: BLE001 - muon bat moi loi Pillow (file khong phai anh, corrupt,...)
        raise ValueError(f"'{source_image_path}' không phải ảnh hợp lệ: {e}") from e

    if scale != 1.0:
        new_size = (max(1, round(img.width * scale)), max(1, round(img.height * scale)))
        img = img.resize(new_size, Image.LANCZOS)

    if opacity < 1.0:
        clamped = max(0.0, min(1.0, opacity))
        alpha = img.split()[3].point(lambda p: int(p * clamped))
        img.putalpha(alpha)

    canvas = Image.new("RGBA", canvas_size, (*background_color, 255))
    paste_x = round(canvas_size[0] / 2 - img.width / 2 + x)
    paste_y = round(canvas_size[1] / 2 - img.height / 2 + y)
    canvas.alpha_composite(img, (paste_x, paste_y))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(out_path)
    return out_path


def extract_video_frames(
    source_video_path: Path,
    work_dir: Path,
    n_frames: int,
    fps: int,
    start_sec: float = 0.0,
) -> list[Path]:
    """Trích đúng `n_frames` frame PNG từ video nguồn bằng ffmpeg, bắt đầu từ `start_sec`
    (khớp `Clip.trim_in` - phần video đã bị cắt bỏ đầu không nên xuất hiện trong preview).

    Dùng `-vframes {n_frames}` thay vì chỉ dựa vào `-t {duration}`: làm tròn
    `duration_sec * fps` có thể lệch 1 frame so với số frame ffmpeg thực sự xuất ra khi chỉ
    giới hạn bằng thời lượng, gây lệch số lượng giữa frame nguồn và frame keyframe áp dụng
    (`render_keyframe_preview_frames` bên dưới ghép 1-1 theo index)."""
    if shutil.which("ffmpeg") is None:
        raise RuntimeError("ffmpeg không có trong PATH")
    if n_frames <= 0:
        raise ValueError(f"n_frames ({n_frames}) phải > 0")
    work_dir.mkdir(parents=True, exist_ok=True)
    pattern = work_dir / "src_frame_%04d.png"
    cmd = [
        "ffmpeg", "-y", "-ss", str(start_sec), "-i", str(source_video_path),
        "-vf", f"fps={fps}", "-vframes", str(n_frames), str(pattern),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Trích frame từ video nguồn thất bại: {result.stderr[-800:]}")
    frame_paths = sorted(work_dir.glob("src_frame_*.png"))
    if len(frame_paths) < n_frames:
        raise RuntimeError(
            f"Video nguồn '{source_video_path}' chỉ trích được {len(frame_paths)} frame, "
            f"cần {n_frames} - video có thể ngắn hơn clip_duration_sec đã khai báo, hoặc "
            f"start_sec ({start_sec}) vượt quá độ dài video."
        )
    return frame_paths[:n_frames]


def mux_audio_from_source(
    video_no_audio_path: Path, source_with_audio_path: Path, out_path: Path
) -> Path:
    """Gắn lại audio track từ video nguồn vào video vừa composite - bước trích frame +
    `frames_to_video()` (map_engine.py) chỉ xử lý hình, luôn làm mất audio gốc. Nếu nguồn
    không có audio stream (vd B-roll câm), copy nguyên video composite sang `out_path` thay
    vì raise - video-trong-video không tiếng vẫn là kết quả hợp lệ, không phải lỗi."""
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise RuntimeError("ffmpeg/ffprobe không có trong PATH")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    probe = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=index", "-of", "csv=p=0", str(source_with_audio_path),
        ],
        capture_output=True, text=True,
    )
    has_audio = bool(probe.stdout.strip())
    if not has_audio:
        shutil.copyfile(video_no_audio_path, out_path)
        return out_path
    cmd = [
        "ffmpeg", "-y", "-i", str(video_no_audio_path), "-i", str(source_with_audio_path),
        "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-c:a", "aac", "-shortest", str(out_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"Gắn lại audio vào video composite thất bại: {result.stderr[-800:]}")
    return out_path


def render_keyframe_preview_frames(
    source_image_path: Path,
    keyframes_by_property: dict[str, list[KeyframePoint]],
    clip_duration_sec: float,
    work_dir: Path,
    fps: int = 10,
    canvas_size: tuple[int, int] = (1920, 1080),
    source_start_sec: float = 0.0,
) -> list[Path]:
    """Sinh N frame preview cho cả 1 Clip - mỗi property (opacity/scale/x/y) nội suy ĐỘC
    LẬP theo keyframe riêng của nó (vd fade-in đồng thời zoom là 2 property khác nhau,
    không phụ thuộc nhau). Property không có keyframe nào giữ giá trị mặc định
    (opacity=1, scale=1, x=0, y=0 - "không animate").

    `source_image_path` giờ có thể là ẢNH TĨNH (hành vi gốc, dùng lặp lại 1 ảnh cho mọi
    frame) HOẶC VIDEO (`is_video_source()` nhận theo đuôi file - xem module docstring): khi
    là video, trích đúng N frame từ nó (`extract_video_frames()`, bắt đầu từ
    `source_start_sec` để khớp `Clip.trim_in`) rồi composite riêng từng frame theo đúng
    property tại thời điểm đó - animation áp lên NỘI DUNG THẬT của video, không phải lặp lại
    1 khung hình tĩnh."""
    if clip_duration_sec <= 0:
        raise ValueError(f"clip_duration_sec ({clip_duration_sec}) phải > 0")
    n_frames = max(1, round(clip_duration_sec * fps))
    work_dir.mkdir(parents=True, exist_ok=True)

    source_frames: list[Path] | None = None
    if is_video_source(source_image_path):
        source_frames = extract_video_frames(
            source_image_path, work_dir / "_source_frames", n_frames, fps, start_sec=source_start_sec
        )

    frame_paths = []
    for i in range(1, n_frames + 1):
        t = (i - 1) / fps
        props = {"opacity": 1.0, "scale": 1.0, "x": 0.0, "y": 0.0}
        for prop_name, kfs in keyframes_by_property.items():
            if prop_name in props and kfs:
                props[prop_name] = interpolate_value(kfs, t)
        frame_source = source_frames[i - 1] if source_frames is not None else source_image_path
        # QUAN TRỌNG: đặt tên "frame_%04d.png" (bắt đầu từ 1) - KHỚP với convention
        # map_engine.py::frames_to_video() (hardcode pattern "frame_%04d.png" khi ghép
        # ffmpeg, không đọc theo tên thật của frame_paths) - đặt tên khác sẽ làm
        # frames_to_video() tìm nhầm file không tồn tại.
        frame_path = work_dir / f"frame_{i:04d}.png"
        apply_frame_properties(frame_source, frame_path, canvas_size=canvas_size, **props)
        frame_paths.append(frame_path)
    return frame_paths
