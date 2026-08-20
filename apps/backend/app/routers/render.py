from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.config import settings
from app.db import get_session
from app.models import Chapter, Claim, PluginState, Project, RenderJob, Scene, Source
from app.services.image_service import (
    MLXImageProvider,
    PlaceholderImageProvider,
    build_scene_image_prompt,
    generate_image_with_fallback,
)
from app.services.model_lifecycle import ModelSlot, use_model
from app.services.plugin_system import discover_plugins, run_hook
from app.services.render_service import concat_clips, get_audio_duration_sec, render_scene
from app.services.subtitle import SubtitleCue, cues_to_srt, split_narration_into_cues
from app.services.tts_service import (
    LocalF5TTSVietnameseProvider,
    LocalPiperTTSProvider,
    LocalPreviewTTS,
    generate_narration_with_fallback,
)

router = APIRouter(prefix="/render", tags=["render"])


def _scene_work_dir(scene: Scene) -> Path:
    return settings.projects_dir / f"chapter_{scene.chapter_id}" / "scenes"


def _project_export_dir(project_id: int) -> Path:
    return settings.projects_dir / f"project_{project_id}" / "exports"


def _generate_scene_image(scene: Scene, project: Project | None, img_path: Path) -> str:
    """Sinh ảnh scene: thử model AI mã nguồn mở (MLX/FLUX.1) trước, fallback về placeholder
    Pillow nếu chưa cài model (mặc định đúng trong sandbox dev - xem image_service.py).
    Trả về tên provider thực sự đã dùng để ghi log/debug (mục 17: cần biết ảnh nào là AI
    thật, ảnh nào là placeholder, tránh nhầm lẫn khi xem lại project)."""
    prompt = build_scene_image_prompt(
        scene.narration_text or "(no narration)",
        style=project.style if project else None,
        location=scene.location,
        camera=scene.camera,
    )
    # mục 17: đánh dấu IMAGE_MODEL đang "resident" (dù mflux chạy qua subprocess CLI, không
    # có object Python thật cần giữ/giải phóng) - quan trọng là việc VÀO slot này sẽ tự
    # trigger unload SCRIPT_LLM thật (nếu router script.py vừa để LocalMLXLMWriter resident
    # ~18.4GB, xem model_lifecycle.py) trước khi sinh ảnh, tránh cộng dồn RAM.
    with use_model(ModelSlot.IMAGE_MODEL):
        result = generate_image_with_fallback(
            prompt, img_path, providers=[MLXImageProvider(), PlaceholderImageProvider()]
        )
    return result.provider_used or "placeholder"


def _generate_scene_narration(scene: Scene, project: Project | None, audio_path: Path) -> str:
    """Sinh giọng đọc scene: thử Piper+NGHI-TTS (giọng Việt thật, chỉ cần chọn tên giọng có
    sẵn - dễ setup nhất, chạy CPU) trước, rồi F5-TTS-Vietnamese (giọng thật nhưng cần cấu
    hình ref_audio/ref_text riêng - dùng khi cần 1 giọng cụ thể ngoài kho Piper), cuối cùng
    fallback về LocalPreviewTTS (`say`) nếu cả 2 đều chưa cấu hình/lỗi - KHÔNG để render thất
    bại chỉ vì thiếu setup TTS chất lượng cao, nhưng caller cần biết provider nào thực sự
    chạy (xem field `attempts`/provider_used trả về) để không nhầm audio preview với audio
    final thật."""
    voice = project.narrator_voice if project else "default"
    result = generate_narration_with_fallback(
        scene.narration_text or " ", voice, audio_path,
        providers=[LocalPiperTTSProvider(), LocalF5TTSVietnameseProvider(), LocalPreviewTTS()],
    )
    return result.provider_used or "unknown"


@router.post("/scene/{scene_id}/preview")
def render_scene_preview(scene_id: int, session: Session = Depends(get_session)):
    """Render nhanh không TTS/subtitle — chỉ ảnh + khung thời gian mặc định.
    Dùng để xem layout scene trước khi tốn thời gian tạo giọng đọc."""
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, "Scene không tồn tại")
    chapter = session.get(Chapter, scene.chapter_id)
    project = session.get(Project, chapter.project_id) if chapter else None

    work_dir = _scene_work_dir(scene)
    img_path = work_dir / f"scene_{scene.id:04d}.png"
    _generate_scene_image(scene, project, img_path)
    out_path = work_dir / f"scene_{scene.id:04d}.mp4"
    render_scene(img_path, None, scene.duration_sec, out_path)

    scene.image_path = str(img_path)
    scene.render_path = str(out_path)
    scene.status = "rendered"
    session.add(scene)
    session.commit()
    return {"scene_id": scene_id, "render_path": str(out_path)}


@router.post("/scene/{scene_id}/full")
def render_scene_full(scene_id: int, session: Session = Depends(get_session)):
    """Pipeline đầy đủ cho 1 scene theo mục 15 (Bước 8 TTS -> Bước 9 Timing ->
    Bước 10 Animation -> subtitle): TTS (F5-TTS-Vietnamese nếu đã cấu hình, fallback `say`
    nếu chưa - xem _generate_scene_narration) -> đo duration audio thật -> ảnh (MLX/
    placeholder) -> SRT -> render + burn subtitle. Ghi log vào RenderJob để UI theo dõi
    tiến trình (mục 3.2 WebSocket sẽ đọc bảng này ở Phase 2)."""
    scene = session.get(Scene, scene_id)
    if scene is None:
        raise HTTPException(404, "Scene không tồn tại")
    chapter = session.get(Chapter, scene.chapter_id)
    project = session.get(Project, chapter.project_id)

    job = RenderJob(project_id=project.id, scope="scene", target_id=scene.id, status="running")
    session.add(job)
    session.commit()
    session.refresh(job)

    try:
        work_dir = _scene_work_dir(scene)
        work_dir.mkdir(parents=True, exist_ok=True)

        audio_path = work_dir / f"scene_{scene.id:04d}.wav"
        tts_provider_used = _generate_scene_narration(scene, project, audio_path)
        duration = get_audio_duration_sec(audio_path)

        img_path = work_dir / f"scene_{scene.id:04d}.png"
        _generate_scene_image(scene, project, img_path)

        srt_path = work_dir / f"scene_{scene.id:04d}.srt"
        cues = split_narration_into_cues(scene.narration_text or "", 0.0, duration)
        srt_path.write_text(cues_to_srt(cues))

        out_path = work_dir / f"scene_{scene.id:04d}.mp4"
        render_scene(img_path, audio_path, duration, out_path, srt_path=srt_path)

        scene.duration_sec = duration
        scene.voice_segment_path = str(audio_path)
        scene.image_path = str(img_path)
        scene.subtitle_path = str(srt_path)
        scene.render_path = str(out_path)
        scene.status = "rendered"
        session.add(scene)

        job.status = "done"
        job.log = f"OK duration={duration:.2f}s tts_provider={tts_provider_used}"
        session.add(job)
        session.commit()

        return {
            "scene_id": scene_id,
            "render_path": str(out_path),
            "duration_sec": duration,
            "tts_provider_used": tts_provider_used,
        }

    except Exception as exc:  # noqa: BLE001 - muốn bắt mọi lỗi để ghi vào RenderJob
        job.status = "failed"
        job.log = str(exc)
        session.add(job)
        session.commit()
        raise HTTPException(500, f"Render scene {scene_id} thất bại: {exc}") from exc


@router.get("/jobs", response_model=list[RenderJob])
def list_jobs(project_id: int, session: Session = Depends(get_session)):
    return session.exec(
        select(RenderJob).where(RenderJob.project_id == project_id).order_by(RenderJob.created_at.desc())
    ).all()


@router.post("/chapter/{chapter_id}/concat")
def concat_chapter(chapter_id: int, session: Session = Depends(get_session)):
    """Ghép các scene đã render trong 1 chapter thành chapter_XX.mp4 (mục 14)."""
    chapter = session.get(Chapter, chapter_id)
    if chapter is None:
        raise HTTPException(404, "Chapter không tồn tại")
    scenes = session.exec(
        select(Scene).where(Scene.chapter_id == chapter_id).order_by(Scene.order)
    ).all()
    if not scenes:
        # Bug tìm được lúc code review: nếu bỏ check này, scenes[0] ở dưới sẽ raise
        # IndexError không bắt được -> 500 khó hiểu khi user bấm Concat trước khi split scene.
        raise HTTPException(400, "Chapter chưa có scene nào. Split narration thành scene trước.")
    missing = [s.id for s in scenes if not s.render_path or not Path(s.render_path).exists()]
    if missing:
        raise HTTPException(400, f"Scene chưa render: {missing}. Render full từng scene trước.")

    out_path = _scene_work_dir(scenes[0]).parent / f"chapter_{chapter.order:02d}.mp4"
    concat_clips([Path(s.render_path) for s in scenes], out_path)
    chapter.render_path = str(out_path)
    chapter.duration_sec = sum(s.duration_sec for s in scenes)
    session.add(chapter)
    session.commit()
    return {"chapter_id": chapter_id, "render_path": str(out_path)}


@router.post("/project/{project_id}/export")
def export_master(project_id: int, session: Session = Depends(get_session)):
    """Ghép các chapter đã concat thành master video + xuất SRT tổng hợp (offset theo
    thời gian tích lũy), danh sách chapter, danh sách nguồn (mục 15 Bước 13)."""
    project = session.get(Project, project_id)
    if project is None:
        raise HTTPException(404, "Project không tồn tại")
    chapters = session.exec(
        select(Chapter).where(Chapter.project_id == project_id).order_by(Chapter.order)
    ).all()
    if not chapters:
        # Tuong tu bug o concat_chapter: khong co check nay, concat_clips([]) se goi ffmpeg
        # voi list rong -> CalledProcessError khong bat duoc -> 500 kho hieu.
        raise HTTPException(400, "Project chưa có chapter nào. Generate outline trước.")
    missing = [c.id for c in chapters if not c.render_path or not Path(c.render_path).exists()]
    if missing:
        raise HTTPException(400, f"Chapter chưa concat: {missing}. Concat từng chapter trước.")

    export_dir = _project_export_dir(project_id)
    export_dir.mkdir(parents=True, exist_ok=True)

    master_path = export_dir / "master.mp4"
    concat_clips([Path(c.render_path) for c in chapters], master_path)

    cues: list[SubtitleCue] = []
    offset = 0.0
    chapter_marks = []
    for chapter in chapters:
        chapter_marks.append({"title": chapter.title, "start_sec": round(offset, 2)})
        scenes = session.exec(
            select(Scene).where(Scene.chapter_id == chapter.id).order_by(Scene.order)
        ).all()
        for scene in scenes:
            if scene.narration_text:
                cues += split_narration_into_cues(
                    scene.narration_text, offset, offset + scene.duration_sec
                )
            offset += scene.duration_sec

    srt_path = export_dir / "master.srt"
    srt_path.write_text(cues_to_srt(cues))

    sources = session.exec(select(Source).where(Source.project_id == project_id)).all()
    sources_path = export_dir / "sources.txt"
    sources_path.write_text(
        "\n".join(f"- {s.title}" + (f" ({s.url})" if s.url else "") for s in sources) or "(chưa có nguồn nào được lưu)"
    )

    description_path = export_dir / "description.txt"
    chapters_text = "\n".join(
        f"{int(m['start_sec'] // 60):02d}:{int(m['start_sec'] % 60):02d} - {m['title']}" for m in chapter_marks
    )
    description_path.write_text(f"{project.title}\n\nChapters:\n{chapters_text}\n")

    context = {
        "project_id": project_id,
        "master_path": str(master_path),
        "srt_path": str(srt_path),
        "description_path": str(description_path),
        "sources_path": str(sources_path),
        "total_duration_sec": round(offset, 2),
    }

    # Plugin System (mục "Plugin System", Phase 5): chạy hook on_export THẬT ở đây (trước
    # đây chỉ chạy được thủ công qua POST /plugins/{name}/run/{hook} để demo/test - giờ đã
    # wire vào pipeline export thật). Plugin lỗi KHÔNG được làm hỏng export đã thành công -
    # export_master() đã ghi xong file thật ở trên, hook chỉ là bước sau, nên bọc riêng,
    # không để lỗi plugin biến 1 export thành công thành response lỗi 500.
    plugins = discover_plugins()
    enabled_states = {s.plugin_name: s.enabled for s in session.exec(select(PluginState)).all()}
    # Plugin mới discover nhưng chưa từng có PluginState (chưa ai mở tab Plugins) mặc định
    # coi là enabled=True - không nên âm thầm bỏ qua 1 plugin chỉ vì chưa ai bấm gì ở UI.
    enabled_names = {name for name in plugins if enabled_states.get(name, True)}
    context, plugin_log = run_hook("on_export", context, plugins, enabled_names)

    return {**context, "plugin_log": plugin_log}
