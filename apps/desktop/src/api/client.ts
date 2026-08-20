const BASE_URL = "http://127.0.0.1:8731";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    // Bug tim duoc luc review: truoc day bo qua body loi cua FastAPI (dang
    // {"detail": "..."}) -> toan bo message loi tieng Viet huu ich viet o backend
    // (404/400 vd "Chapter chua co scene nao...") khong bao gio hien ra, chi thay
    // "API ... failed: 400". Doc them detail tu JSON body neu co.
    let detail = "";
    try {
      const body = await res.json();
      detail = body?.detail ? `: ${body.detail}` : "";
    } catch {
      // response khong phai JSON (vd server crash tra HTML) - bo qua, dung message mac dinh
    }
    throw new Error(`API ${path} failed (${res.status})${detail}`);
  }
  return res.json() as Promise<T>;
}

export interface Project {
  id: number;
  title: string;
  topic: string;
  target_duration_sec: number;
  narrator_voice: string;
  status: string;
}

export interface Chapter {
  id: number;
  project_id: number;
  order: number;
  title: string;
  duration_sec: number;
  render_path?: string | null;
}

export interface Scene {
  id: number;
  chapter_id: number;
  order: number;
  duration_sec: number;
  narration_text: string;
  visual_type: string;
  status: string;
  image_path?: string | null;
  render_path?: string | null;
  subtitle_path?: string | null;
}

export interface RenderJob {
  id: number;
  project_id: number;
  scope: string;
  target_id?: number | null;
  status: string;
  log: string;
}

export interface Source {
  id: number;
  project_id: number;
  title: string;
  url?: string | null;
  reliability_note?: string | null;
}

export interface Claim {
  id: number;
  project_id: number;
  text: string;
  source_ids_csv: string;
  confidence: number;
  controversial: boolean;
}

export interface QCResult {
  issue_count: number;
  issues: string[];
  manual_review_required: string[];
  passed: boolean;
}

export interface ExportResult {
  project_id: number;
  master_path: string;
  srt_path: string;
  description_path: string;
  sources_path: string;
  total_duration_sec: number;
  plugin_log?: string[];
}

export interface Character {
  id: number;
  project_id: number;
  name: string;
  era?: string | null;
  visual_style: string;
  face_shape?: string | null;
  face_eyes?: string | null;
  face_hair?: string | null;
  wardrobe_sets_json: string;
  color_palette_json: string;
  approved_seed?: number | null;
  reference_image_path?: string | null;
  notes?: string | null;
}

export interface CharacterAsset {
  id: number;
  character_id: number;
  asset_type: string;
  label: string;
  image_path: string;
  is_master: boolean;
  similarity_score?: number | null;
}

export interface ConsistencyResult {
  character_id: number;
  total_assets: number;
  scored_assets: number;
  average_similarity: number | null;
  needs_review_asset_ids: number[];
  threshold: number;
}

export interface Territory {
  entity: string;
  geojson_path: string;
  color: string;
}

export interface Route {
  coordinates: number[][];
  color: string;
  width: number;
}

export interface MapScene {
  id: number;
  scene_id: number;
  year?: number | null;
  camera_center_lon: number;
  camera_center_lat: number;
  camera_zoom: number;
  territories_json: string;
  routes_json: string;
}

export interface BudgetStatus {
  cap_usd: number;
  spent_usd: number;
  remaining_usd: number;
  over_budget: boolean;
}

export interface AiVideoGenerateResult {
  scene_id: number;
  success: boolean;
  provider_used?: string | null;
  render_path?: string;
  attempts: string[];
  budget: BudgetStatus;
}

// ---- Phase 5: Timeline / Audio Mixer / Subtitle Editor / Plugin System ----

export interface Track {
  id: number;
  chapter_id: number;
  track_type: "video" | "audio" | "subtitle";
  name: string;
  order: number;
  muted: boolean;
  solo: boolean;
  volume_db: number;
}

export interface Clip {
  id: number;
  track_id: number;
  scene_id?: number | null;
  source_path: string;
  start_sec: number;
  duration_sec: number;
  trim_in: number;
  trim_out?: number | null;
  order: number;
}

export interface Keyframe {
  id: number;
  clip_id: number;
  property: "opacity" | "volume" | "scale" | "x" | "y";
  time_sec: number;
  value: number;
  easing: string;
}

export interface SubtitleCueRow {
  id: number;
  scene_id: number;
  order: number;
  start_sec: number;
  end_sec: number;
  text: string;
}

export interface PluginInfo {
  name: string;
  version: string;
  enabled: boolean;
}

/** Trạng thái 1 TTS engine, khớp response GET /voices (routers/voices.py). `voices` rỗng
 * KHÔNG đồng nghĩa engine không dùng được - F5-TTS là voice cloning nên không có danh sách
 * giọng cố định, phải xem `available` mới đúng. */
export interface VoiceEngineStatus {
  engine: string;
  available: boolean;
  reason?: string | null;
  voices: string[];
}

export interface VoicesResponse {
  engines: VoiceEngineStatus[];
  recommended_engine?: string | null;
  setup_doc: string;
}

// "script_llm" | "image_model" | "video_model" - xem model_lifecycle.ModelSlot ở backend.
// Chỉ script_llm hiện thực sự giữ RAM thật lâu dài (LocalMLXLMWriter cache model/tokenizer);
// image/video chỉ mang tính sổ sách (chạy qua subprocess CLI, không có object Python cần
// giải phóng) nhưng vẫn hiện ở đây để nhất quán với backend.
export interface ModelStatusResponse {
  resident: string[];
}

export interface UnloadModelsResponse {
  released: string[];
}

export const api = {
  listProjects: () => request<Project[]>("/projects"),
  createProject: (data: Partial<Project>) =>
    request<Project>("/projects", { method: "POST", body: JSON.stringify(data) }),
  updateProject: (projectId: number, data: Partial<Project>) =>
    request<Project>(`/projects/${projectId}`, { method: "PATCH", body: JSON.stringify(data) }),
  // Xoá cascade THẬT ở backend (Chapter/Scene/Track/Clip/Keyframe/Character/... - xem
  // routers/projects.py::delete_project) - chỉ xoá dữ liệu DB, không đụng file đã render.
  deleteProject: (projectId: number) =>
    request<{ project_id: number; deleted: boolean }>(`/projects/${projectId}`, { method: "DELETE" }),

  listVoices: () => request<VoicesResponse>("/voices"),

  getModelStatus: () => request<ModelStatusResponse>("/models/status"),
  unloadAllModels: () =>
    request<UnloadModelsResponse>("/models/unload-all", { method: "POST" }),

  // provider_used cho biết outline/narration do LLM thật viết (mlx_lm) hay rơi về stub cơ
  // học (chưa cài mlx-lm / model chưa tải / lỗi khác) - xem script_generator.py.
  generateOutline: (projectId: number) =>
    request<{ chapters: Chapter[]; provider_used: string | null; attempts: string[] }>(
      `/script/${projectId}/generate-outline`,
      { method: "POST" }
    ),
  listChapters: (projectId: number) => request<Chapter[]>(`/script/${projectId}/chapters`),
  draftNarration: (chapterId: number) =>
    request<{ chapter_id: number; narration: string; provider_used: string | null; attempts: string[] }>(
      `/script/chapter/${chapterId}/draft-narration`,
      { method: "POST" }
    ),

  splitChapter: (chapterId: number, narration: string) =>
    // narration gửi qua JSON body, KHÔNG qua query string - chapter dài (mục 6: video 20
    // phút có thể vài trăm từ/chapter) sẽ vượt giới hạn độ dài URL nếu dùng query param.
    request<Scene[]>(`/scenes/chapter/${chapterId}/split`, {
      method: "POST",
      body: JSON.stringify({ narration }),
    }),
  listScenes: (chapterId: number) => request<Scene[]>(`/scenes/chapter/${chapterId}`),

  renderScenePreview: (sceneId: number) =>
    request<{ scene_id: number; render_path: string }>(`/render/scene/${sceneId}/preview`, {
      method: "POST",
    }),
  renderSceneFull: (sceneId: number) =>
    request<{ scene_id: number; render_path: string; duration_sec: number }>(
      `/render/scene/${sceneId}/full`,
      { method: "POST" }
    ),
  listRenderJobs: (projectId: number) =>
    request<RenderJob[]>(`/render/jobs?project_id=${projectId}`),
  concatChapter: (chapterId: number) =>
    request<{ chapter_id: number; render_path: string }>(`/render/chapter/${chapterId}/concat`, {
      method: "POST",
    }),
  exportMaster: (projectId: number) =>
    request<ExportResult>(`/render/project/${projectId}/export`, { method: "POST" }),

  listSources: (projectId: number) => request<Source[]>(`/research/${projectId}/sources`),
  addSource: (projectId: number, data: Partial<Source>) =>
    request<Source>(`/research/${projectId}/sources`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  listClaims: (projectId: number) => request<Claim[]>(`/research/${projectId}/claims`),
  addClaim: (projectId: number, data: Partial<Claim>) =>
    request<Claim>(`/research/${projectId}/claims`, {
      method: "POST",
      body: JSON.stringify(data),
    }),

  runQC: (projectId: number) => request<QCResult>(`/qc/project/${projectId}`),

  listCharacters: (projectId: number) => request<Character[]>(`/characters/${projectId}`),
  addCharacter: (
    projectId: number,
    data: { name: string; era?: string; wardrobe_sets?: string[]; color_palette?: string[] }
  ) =>
    request<Character>(`/characters/${projectId}`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  compileCharacterPrompt: (projectId: number, characterId: number, sceneDescription: string, camera = "medium shot") =>
    request<{ prompt: string }>(`/characters/${projectId}/${characterId}/prompt`, {
      method: "POST",
      body: JSON.stringify({ scene_description: sceneDescription, camera }),
    }),
  listCharacterAssets: (projectId: number, characterId: number) =>
    request<CharacterAsset[]>(`/characters/${projectId}/${characterId}/assets`),
  addCharacterAsset: (
    projectId: number,
    characterId: number,
    data: { asset_type: string; label: string; image_path: string; is_master: boolean }
  ) =>
    request<CharacterAsset>(`/characters/${projectId}/${characterId}/assets`, {
      method: "POST",
      body: JSON.stringify(data),
    }),
  getCharacterConsistency: (projectId: number, characterId: number) =>
    request<ConsistencyResult>(`/characters/${projectId}/${characterId}/consistency`),

  createMapScene: (
    sceneId: number,
    data: {
      year?: number;
      camera_center_lon: number;
      camera_center_lat: number;
      camera_zoom: number;
      territories: Territory[];
      routes: Route[];
    }
  ) =>
    request<MapScene>(`/map/scene/${sceneId}`, { method: "POST", body: JSON.stringify(data) }),
  getMapScene: (sceneId: number) => request<MapScene>(`/map/scene/${sceneId}`),
  renderMapSceneStatic: (sceneId: number) =>
    request<{ scene_id: number; render_path: string }>(`/map/scene/${sceneId}/render`, {
      method: "POST",
    }),
  renderMapSceneAnimation: (sceneId: number, fps = 20) =>
    request<{ scene_id: number; render_path: string; n_frames: number }>(
      `/map/scene/${sceneId}/render-animation?fps=${fps}`,
      { method: "POST" }
    ),

  checkAiVideoEligible: (sceneId: number) =>
    request<{ scene_id: number; eligible: boolean }>(`/aivideo/scene/${sceneId}/eligible`),
  getAiVideoBudget: (projectId: number) =>
    request<BudgetStatus>(`/aivideo/project/${projectId}/budget`),
  setAiVideoBudget: (projectId: number, capUsd: number) =>
    request<BudgetStatus>(`/aivideo/project/${projectId}/budget?cap_usd=${capUsd}`, {
      method: "POST",
    }),
  generateAiVideo: (sceneId: number, forceMock = false) =>
    request<AiVideoGenerateResult>(
      `/aivideo/scene/${sceneId}/generate?force_mock=${forceMock}`,
      { method: "POST" }
    ),

  // ---- Phase 5: Timeline (Track/Clip/Keyframe) ----
  createTrack: (chapterId: number, data: { track_type: string; name: string; order?: number }) =>
    request<Track>(`/timeline/chapter/${chapterId}/track`, { method: "POST", body: JSON.stringify(data) }),
  listTracks: (chapterId: number) => request<Track[]>(`/timeline/chapter/${chapterId}/tracks`),
  updateTrack: (
    trackId: number,
    data: Partial<Pick<Track, "name" | "order" | "muted" | "solo" | "volume_db">>
  ) => request<Track>(`/timeline/track/${trackId}`, { method: "PATCH", body: JSON.stringify(data) }),
  deleteTrack: (trackId: number) => request<{ track_id: number; deleted: boolean }>(`/timeline/track/${trackId}`, { method: "DELETE" }),

  addClip: (
    trackId: number,
    data: { source_path: string; scene_id?: number; start_sec?: number; trim_in?: number; trim_out?: number; order?: number }
  ) => request<Clip>(`/timeline/track/${trackId}/clip`, { method: "POST", body: JSON.stringify(data) }),
  listClips: (trackId: number) => request<Clip[]>(`/timeline/track/${trackId}/clips`),
  updateClipTrim: (clipId: number, trimIn: number, trimOut?: number) =>
    request<Clip>(`/timeline/clip/${clipId}/trim`, {
      method: "PATCH",
      body: JSON.stringify({ trim_in: trimIn, trim_out: trimOut }),
    }),
  updateClipPosition: (clipId: number, startSec: number) =>
    request<Clip>(`/timeline/clip/${clipId}/position`, {
      method: "PATCH",
      body: JSON.stringify({ start_sec: startSec }),
    }),
  renderTrimmedClip: (clipId: number) =>
    request<{ clip_id: number; trimmed_path: string; duration_sec: number }>(
      `/timeline/clip/${clipId}/render-trimmed`,
      { method: "POST" }
    ),
  deleteClip: (clipId: number) => request<{ clip_id: number; deleted: boolean }>(`/timeline/clip/${clipId}`, { method: "DELETE" }),

  addKeyframe: (clipId: number, data: { property: string; time_sec: number; value: number; easing?: string }) =>
    request<Keyframe>(`/timeline/clip/${clipId}/keyframe`, { method: "POST", body: JSON.stringify(data) }),
  listKeyframes: (clipId: number) => request<Keyframe[]>(`/timeline/clip/${clipId}/keyframes`),
  deleteKeyframe: (keyframeId: number) =>
    request<{ keyframe_id: number; deleted: boolean }>(`/timeline/keyframe/${keyframeId}`, { method: "DELETE" }),
  renderKeyframePreview: (clipId: number, fps = 10) =>
    request<{ clip_id: number; preview_path: string; n_frames: number; properties_animated: string[] }>(
      `/timeline/clip/${clipId}/render-keyframe-preview?fps=${fps}`,
      { method: "POST" }
    ),

  mixChapterAudio: (chapterId: number) =>
    request<{ chapter_id: number; mixdown_path: string; tracks_mixed: number }>(
      `/timeline/chapter/${chapterId}/mix-audio`,
      { method: "POST" }
    ),
  duckMusicUnderNarration: (narrationTrackId: number, musicTrackId: number) =>
    request<{ narration_track_id: number; music_track_id: number; ducked_path: string }>(
      `/timeline/track/${narrationTrackId}/duck-under/${musicTrackId}`,
      { method: "POST" }
    ),

  // ---- Phase 5: Subtitle Editor ----
  seedSubtitleCues: (sceneId: number) =>
    request<SubtitleCueRow[]>(`/subtitles/scene/${sceneId}/seed`, { method: "POST" }),
  listSubtitleCues: (sceneId: number) => request<SubtitleCueRow[]>(`/subtitles/scene/${sceneId}`),
  exportSubtitleSrt: (sceneId: number) =>
    request<{ scene_id: number; srt: string }>(`/subtitles/scene/${sceneId}/export-srt`),
  updateSubtitleCue: (cueId: number, data: { start_sec?: number; end_sec?: number; text?: string }) =>
    request<SubtitleCueRow>(`/subtitles/cue/${cueId}`, { method: "PATCH", body: JSON.stringify(data) }),
  splitSubtitleCue: (cueId: number, splitAtChar: number) =>
    request<SubtitleCueRow[]>(`/subtitles/cue/${cueId}/split`, {
      method: "POST",
      body: JSON.stringify({ split_at_char: splitAtChar }),
    }),
  mergeSubtitleCues: (cueIdA: number, cueIdB: number) =>
    request<SubtitleCueRow[]>(`/subtitles/cue/${cueIdA}/merge/${cueIdB}`, { method: "POST" }),
  shiftSubtitleCue: (cueId: number, deltaSec: number) =>
    request<SubtitleCueRow>(`/subtitles/cue/${cueId}/shift`, {
      method: "POST",
      body: JSON.stringify({ delta_sec: deltaSec }),
    }),
  deleteSubtitleCue: (cueId: number) =>
    request<{ cue_id: number; deleted: boolean }>(`/subtitles/cue/${cueId}`, { method: "DELETE" }),

  // ---- Phase 5: Plugin System ----
  listPlugins: () => request<PluginInfo[]>("/plugins"),
  togglePlugin: (name: string, enabled: boolean) =>
    request<{ name: string; enabled: boolean }>(`/plugins/${name}/toggle`, {
      method: "POST",
      body: JSON.stringify({ enabled }),
    }),
  runPluginHook: (name: string, hookName: string, context: Record<string, unknown> = {}) =>
    request<{ plugin_name: string; hook_name: string; context: Record<string, unknown>; log: string[] }>(
      `/plugins/${name}/run/${hookName}`,
      { method: "POST", body: JSON.stringify({ context }) }
    ),

  // ---- Phase 5: Scene Graph ----
  getSceneGraph: (projectId: number) => request<Record<string, unknown>>(`/scenegraph/project/${projectId}`),
};
