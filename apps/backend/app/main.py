from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.db import init_db
from app.routers import (
    projects,
    script,
    scenes,
    render,
    tts,
    research,
    characters,
    qc,
    map as map_router,
    aivideo,
    timeline,
    subtitles,
    scenegraph,
    plugins,
    voices,
    models,
)

app = FastAPI(title="AI Historical Video Studio - Backend", version="0.1.0")

# LƯU Ý (bug nghiêm trọng nhất tìm được lúc review - không phải 1 tính năng bị hỏng mà
# TOÀN BỘ app sẽ không gọi được API nào cả nếu thiếu đoạn này): frontend Tauri chạy ở
# origin khác backend (http://localhost:1420 lúc dev, tauri://localhost lúc production)
# so với backend (http://127.0.0.1:8731) -> mọi request là cross-origin. Không có
# CORSMiddleware, webview sẽ chặn TẤT CẢ response do chính sách CORS, mọi lệnh fetch() ở
# client.ts sẽ fail với lỗi mạng chung (không phải lỗi 4xx/5xx cụ thể). allow_origins="*"
# ở đây an toàn vì backend chỉ bind 127.0.0.1 (không expose ra mạng ngoài) - CORS chỉ chặn
# browser/webview, không chặn client khác (curl, script) nên không mở thêm rủi ro thực tế.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(projects.router)
app.include_router(script.router)
app.include_router(scenes.router)
app.include_router(render.router)
app.include_router(tts.router)
app.include_router(research.router)
app.include_router(characters.router)
app.include_router(qc.router)
app.include_router(map_router.router)
app.include_router(aivideo.router)
app.include_router(timeline.router)
app.include_router(subtitles.router)
app.include_router(scenegraph.router)
app.include_router(plugins.router)
app.include_router(voices.router)
app.include_router(models.router)


@app.on_event("startup")
def on_startup():
    init_db()


@app.get("/health")
def health():
    return {"status": "ok"}
