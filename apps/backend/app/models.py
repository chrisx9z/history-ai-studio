"""Data model theo mục 19 (Mô hình dữ liệu) của bản kế hoạch.
Đây là bảng tối giản cho Phase 1 MVP: Project -> Chapter -> Scene, Source, Claim.
Character/Location/Asset đầy đủ sẽ bổ sung ở Phase 2.
"""
from datetime import datetime
from typing import Optional
from sqlmodel import SQLModel, Field


class Project(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    title: str
    topic: str
    language: str = "vi"
    target_duration_sec: int = 600
    style: str = "flat historical cartoon"
    narrator_voice: str = "default"
    aspect_ratio: str = "16:9"
    historical_accuracy_mode: str = "narrative"  # strict | narrative | dramatized
    status: str = "draft"
    # mục 17/21/26 (Phase 4): trần chi tiêu cloud AI video USD cho project này. Mặc định
    # thấp (5 USD) có chủ đích - AI video hybrid (mục 11) chỉ nên là 5-10% tổng thời lượng,
    # và cloud video API đắt (~0.3-0.5 USD/giây theo mục 26); không muốn 1 lần bấm nhầm
    # sinh hoá đơn lớn ngoài ý muốn. User tự tăng ở Dashboard khi cần.
    ai_video_budget_cap_usd: float = 5.0
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Source(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id")
    title: str
    url: Optional[str] = None
    reliability_note: Optional[str] = None


class Claim(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id")
    text: str
    source_ids_csv: str = ""  # "1,2,3"
    confidence: float = 0.8
    controversial: bool = False


class Chapter(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id")
    order: int
    title: str
    duration_sec: float = 0
    render_path: Optional[str] = None


class Character(SQLModel, table=True):
    """Character Bible - mục 7 (Phase 2). Cấp độ đồng bộ 2 (reference image conditioning)
    - phù hợp nhất cho giai đoạn này theo bản kế hoạch. LoRA riêng (cấp độ 3) chưa làm.

    wardrobe_sets_json / color_palette_json lưu dạng JSON string (list[str]) vì SQLite
    không có kiểu mảng gốc - encode/decode qua json.dumps/json.loads ở service layer,
    không encode trực tiếp trong model để tránh phụ thuộc chéo."""

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id")
    name: str
    era: Optional[str] = None
    visual_style: str = "flat historical cartoon"
    face_shape: Optional[str] = None
    face_eyes: Optional[str] = None
    face_hair: Optional[str] = None
    wardrobe_sets_json: str = "[]"
    color_palette_json: str = "[]"
    approved_seed: Optional[int] = None
    reference_image_path: Optional[str] = None
    notes: Optional[str] = None


class CharacterAsset(SQLModel, table=True):
    """Character Asset Pack - mục 7. Mỗi nhân vật có nhiều asset: master pose (dùng làm
    ảnh tham chiếu gốc để tính similarity), expression, pose, wardrobe khác."""

    id: Optional[int] = Field(default=None, primary_key=True)
    character_id: int = Field(foreign_key="character.id")
    asset_type: str  # master | expression | pose | wardrobe
    label: str  # vd "neutral", "angry", "standing", "pointing", "general_uniform_1796"
    image_path: str
    is_master: bool = False
    similarity_score: Optional[float] = None  # so voi anh master cua chinh nhan vat nay


class MapScene(SQLModel, table=True):
    """Map scene - mục 10 (Phase 3). Gắn 1-1 với 1 Scene (visual_type="map_scene").

    territories_json: list[{"entity": str, "geojson_path": str, "color": "#RRGGBB"}]
    routes_json: list[{"coordinates": [[lon,lat],...], "color": "#RRGGBB", "width": int}]
    geojson_path phải là đường dẫn file thật trên đĩa (do user chuẩn bị/tải, vd từ Natural
    Earth Data - xem mục 26 lưu ý license) - Phase 3 MVP không có UI upload, chỉ nhận path."""

    id: Optional[int] = Field(default=None, primary_key=True)
    scene_id: int = Field(foreign_key="scene.id")
    year: Optional[int] = None
    camera_center_lon: float = 0.0
    camera_center_lat: float = 0.0
    camera_zoom: float = 4.0
    territories_json: str = "[]"
    routes_json: str = "[]"


class Scene(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    chapter_id: int = Field(foreign_key="chapter.id")
    order: int
    duration_sec: float = 6.0
    narration_text: str = ""
    visual_type: str = "historical_image"  # character_animation | map_scene | historical_image | infographic | ai_video
    location: Optional[str] = None
    camera: Optional[str] = None
    emotion: Optional[str] = None
    character_ids_csv: str = ""  # "1,2" - tham chiếu Character.id, rỗng nếu scene không có nhân vật
    status: str = "pending"  # pending | generated | approved | rendered
    voice_segment_path: Optional[str] = None
    image_path: Optional[str] = None
    subtitle_path: Optional[str] = None
    render_path: Optional[str] = None


class AiVideoSpend(SQLModel, table=True):
    """Sổ chi tiêu AI video - mục 17/21 (Phase 4). Backend là stateless giữa các request
    (mỗi request FastAPI 1 Session mới), nên ProjectBudget (dataclass thuần trong
    budget_control.py) KHÔNG thể giữ state _spent_usd qua nhiều request nếu chỉ sống
    trong RAM process - sẽ mất hết khi restart server, và sai nếu chạy nhiều worker.
    Bảng này là nguồn sự thật (source of truth) bền vững; router tự dựng lại ProjectBudget
    bằng cách charge() lại từng dòng đã ghi mỗi khi cần biết trạng thái ngân sách hiện tại
    (xem routers/aivideo.py::_load_budget). Chỉ ghi dòng khi generate THÀNH CÔNG (khớp với
    charge() chỉ nên gọi sau khi chắc chắn tiền đã tốn thật - xem budget_control.py)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id")
    scene_id: int = Field(foreign_key="scene.id")
    provider_name: str
    cost_usd: float
    created_at: datetime = Field(default_factory=datetime.utcnow)


class Track(SQLModel, table=True):
    """Track trong multitrack timeline - mục 14 ("Timeline nhiều track: V5 Text ..
    A1 Narration, S1 Subtitle"), Phase 5. Gắn ở cấp CHAPTER (không phải project) vì mỗi
    chapter render độc lập (mục 14: dễ cache, dễ sửa lỗi từng phần) - 1 Track không nên
    span nhiều chapter khác nhau."""

    id: Optional[int] = Field(default=None, primary_key=True)
    chapter_id: int = Field(foreign_key="chapter.id")
    track_type: str  # video | audio | subtitle
    name: str  # vd "V1 Background", "V5 Text", "A1 Narration", "A2 Music", "S1 Subtitle"
    order: int = 0  # thứ tự hiển thị/z-index trong cùng track_type (video: dưới -> trên)
    muted: bool = False
    solo: bool = False
    volume_db: float = 0.0  # chỉ áp dụng track_type=audio, xem services/audio_mixer.py


class Clip(SQLModel, table=True):
    """1 đoạn nội dung trên 1 Track - mục 14. `source_path` là file ĐÃ render sẵn
    (ảnh/audio/video) - Clip không tự sinh content, chỉ tham chiếu + cắt/định vị thời gian
    (Manual Trimming, Phase 5). `scene_id` optional vì 1 số track (vd nhạc nền) không gắn
    với 1 Scene cụ thể nào."""

    id: Optional[int] = Field(default=None, primary_key=True)
    track_id: int = Field(foreign_key="track.id")
    scene_id: Optional[int] = Field(default=None, foreign_key="scene.id")
    source_path: str
    start_sec: float = 0.0  # vị trí trên timeline của track (KHÔNG phải vị trí trong file gốc)
    duration_sec: float = 0.0  # độ dài SAU khi trim (= trim_out - trim_in nếu trim_out có)
    trim_in: float = 0.0  # cắt bỏ đầu file gốc (giây)
    trim_out: Optional[float] = None  # cắt bỏ cuối file gốc (giây tính từ đầu file, None = hết file)
    order: int = 0


class Keyframe(SQLModel, table=True):
    """Keyframe animation cho 1 thuộc tính của Clip (vd opacity, volume, scale, x, y) -
    Phase 5. `time_sec` là thời gian TƯƠNG ĐỐI trong Clip (0 = đầu clip, không phải đầu
    timeline). LƯU Ý GIỚI HẠN: Phase 5 scaffold này chỉ lưu trữ + CRUD dữ liệu keyframe,
    CHƯA có engine nội suy/compositor render thật (cần canvas/WebGL hoặc after-effects-like
    compositor - ngoài phạm vi sandbox dev này, xem README phần giới hạn Phase 5)."""

    id: Optional[int] = Field(default=None, primary_key=True)
    clip_id: int = Field(foreign_key="clip.id")
    property: str  # opacity | volume | scale | x | y
    time_sec: float
    value: float
    easing: str = "linear"  # linear | ease_in | ease_out | ease_in_out


class SubtitleCueRow(SQLModel, table=True):
    """Cue phụ đề BỀN VỮNG + CHỈNH SỬA THỦ CÔNG được - Subtitle Editor, Phase 5. Khác với
    dataclass `SubtitleCue` tạm thời trong `services/subtitle.py` (chỉ dùng lúc auto-sinh
    từ narration, không có id, không persist) - bảng này là bản user CÓ THỂ SỬA TAY (đổi
    text, dịch timing, tách/gộp cue) trước khi burn subtitle vào video thật."""

    id: Optional[int] = Field(default=None, primary_key=True)
    scene_id: int = Field(foreign_key="scene.id")
    order: int
    start_sec: float
    end_sec: float
    text: str


class PluginState(SQLModel, table=True):
    """Trạng thái bật/tắt cho 1 plugin - Plugin System, Phase 5. Code plugin nằm ngoài DB
    (khám phá qua importlib từ thư mục `plugins/`, xem `services/plugin_system.py`); bảng
    này chỉ lưu `enabled` để người dùng bật/tắt ở UI mà không cần sửa code/xoá file."""

    id: Optional[int] = Field(default=None, primary_key=True)
    plugin_name: str = Field(unique=True)
    enabled: bool = True


class RenderJob(SQLModel, table=True):
    id: Optional[int] = Field(default=None, primary_key=True)
    project_id: int = Field(foreign_key="project.id")
    scope: str  # scene | chapter | master
    target_id: Optional[int] = None
    status: str = "queued"  # queued | running | done | failed
    log: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)
