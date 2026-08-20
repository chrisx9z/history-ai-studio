import os
from pathlib import Path
from pydantic import BaseModel

class Settings(BaseModel):
    app_name: str = "AI Historical Video Studio"
    data_dir: Path = Path.home() / "HistoryAIStudio"
    db_path: Path = data_dir / "studio.db"
    projects_dir: Path = data_dir / "projects"
    max_ram_gb: int = 36
    # mục 11/17 (Phase 4): "production" = thứ tự provider thật (local_mlx -> cloud), CẢ HAI
    # đều raise NotImplementedError cho tới khi cắm model thật (xem services/ai_video_service.py)
    # - đây là mặc định TRUNG THỰC, không giả vờ chạy được. "mock" chỉ dùng để dev/test router
    # end-to-end mà không cần GPU/mạng thật - tự set qua biến môi trường, KHÔNG bao giờ nên
    # là default ngầm trong bản build thật vì sẽ tạo video giả (color bars) mà tưởng là thật.
    ai_video_mode: str = "production"  # production | mock

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.projects_dir.mkdir(parents=True, exist_ok=True)

settings = Settings(
    # Không dùng pydantic-settings (không cài được qua pip trong sandbox dev - xem README
    # phần giới hạn sandbox) nên đọc env var thủ công ở đây, chỉ cho field cần override lúc
    # test/dev (ai_video_mode) - các field khác giữ default cứng như code gốc.
    ai_video_mode=os.environ.get("HISTORY_AI_STUDIO_AI_VIDEO_MODE", "production")
)
