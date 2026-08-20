# AI Historical Video Studio — Phase 1 + 2 + 3 + 4 + 5 Scaffold

Scaffold theo kiến trúc trong bản kế hoạch (đã revise, xem
`ke_hoach_phan_mem_video_lich_su_ai_m4_max_REVISED.md`). Đã có đủ 5 phase theo roadmap:
Phase 1 (MVP bán tự động), Phase 2 (Character Consistency, mục 7-8), Phase 3 (Map Engine,
mục 10), Phase 4 (AI Video Hybrid, mục 11 - xem giới hạn quan trọng bên dưới), Phase 5
(Full Editor: Multitrack Timeline, Manual Trimming, Audio Mixer, Subtitle Editor, Scene
Graph, Plugin System - xem giới hạn bên dưới). Đây là scaffold ĐẦY ĐỦ ROADMAP, chưa phải
sản phẩm hoàn thiện — xem từng mục giới hạn cụ thể.

## Phase 5 — Full Editor (mục 14, roadmap "PHASE 5 – FULL EDITOR")

**Giới hạn quan trọng cần biết trước**: bản kế hoạch chỉ liệt kê 1 dòng cho Phase 5
("Multitrack Timeline, Keyframes, Manual Trimming, Audio Mixer, Subtitle Editor, Scene
Graph, Plugin System") không có chi tiết kỹ thuật cụ thể — thiết kế dữ liệu/API dưới đây
là quyết định của tôi dựa trên mục 14 (Timeline nhiều track: "V5 Text .. A1 Narration, S1
Subtitle") và pattern đã dùng ở Phase 1-4, KHÔNG phải chép lại yêu cầu đã có sẵn.

**Cập nhật sau khi hoàn thành 5 phase**: 2 giới hạn nêu ở bản đầu tiên của mục này đã được
thu hẹp lại (không xoá bỏ hoàn toàn):
- Plugin hook GIỜ ĐÃ wire thật vào `routers/render.py::export_master` (trước đây chỉ chạy
  thủ công qua API để demo/test) — xem `services/keyframe_compositor.py` và mục "Plugin
  System" bên dưới.
- Keyframe GIỜ ĐÃ có 1 bộ render PREVIEW thật (`services/keyframe_compositor.py`, dùng
  Pillow composite pixel-level thật: opacity alpha-blend, scale, dịch x/y — cùng chiến
  lược thay thế công nghệ như Map Engine ở Phase 3 dùng Pillow thay MapLibre GL). Đây
  VẪN CHƯA phải compositor multi-layer đầy đủ kiểu After Effects (không blend nhiều Clip
  đang chạy song song trên nhiều Track cùng lúc) — nhưng ĐÃ nhận được cả nguồn VIDEO (không
  chỉ ảnh tĩnh nữa, xem cập nhật ở mục "Keyframe Compositor" bên dưới), và Keyframe không
  còn là dữ liệu chết.

Đã thêm:

- **Multitrack Timeline + Manual Trimming** (`models.py::Track/Clip/Keyframe`,
  `services/timeline_editor.py`, `routers/timeline.py`): Track gắn ở cấp Chapter (mỗi
  chapter render độc lập, giống pattern render_service). Clip tham chiếu file media đã
  render sẵn, định vị theo `start_sec` trên track, cắt qua `trim_in/trim_out`.
  `trim_media()` thử `-c copy` (nhanh) trước, fallback re-encode nếu ffmpeg từ chối (hay
  gặp với video H.264 khi `-ss` không rơi đúng keyframe boundary) — đã test cả 2 đường
  bằng ffmpeg thật (audio + video testsrc).
- **Audio Mixer** (`services/audio_mixer.py`): trộn nhiều track audio bằng
  `filter_complex` (adelay + volume + amix, `normalize=0` để volume_db của user là quyết
  định cuối, không bị amix tự ý hạ theo 1/N). Có **ducking thật** (hạ nhạc nền khi có
  narration) bằng filter `sidechaincompress` — kỹ thuật podcast/radio phổ biến, verify
  chạy được bằng ffmpeg thật trong sandbox.
- **Subtitle Editor** (`models.py::SubtitleCueRow`, `services/subtitle_editor.py`,
  `routers/subtitles.py`): cue phụ đề persist + sửa tay được (khác dataclass tạm trong
  `subtitle.py` gốc). Có `split_cue` (tách 1 cue tại vị trí ký tự, không cắt đôi từ,
  chia thời gian theo tỉ lệ ký tự — cùng nguyên tắc với `split_narration_into_cues`),
  `merge_cues`, `shift_cue_timing`, `validate_no_overlap` (chặn lưu nếu chỉnh sửa làm
  chồng lấn thời gian giữa các cue).
- **Scene Graph** (`services/scene_graph.py`, `routers/scenegraph.py`): 1 endpoint
  `GET /scenegraph/project/{id}` lắp ráp toàn bộ cây Project → Chapter → Scene / Track →
  Clip → Keyframe cho frontend Timeline vẽ trong 1 lần gọi (không N+1 request). Dùng
  `.in_()` để gộp query theo batch.
- **Keyframe Compositor** (`services/keyframe_compositor.py`): render preview THẬT cho
  Keyframe qua `POST /timeline/clip/{id}/render-keyframe-preview` — nội suy giá trị
  opacity/scale/x/y giữa các keyframe (linear/ease_in/ease_out/ease_in_out) rồi composite
  pixel-level thật bằng Pillow lên 1 canvas, ghép thành video preview bằng ffmpeg. **ĐÃ
  NÂNG CẤP: nhận cả nguồn VIDEO, không chỉ ảnh tĩnh nữa** — `extract_video_frames()` trích
  đúng N frame từ video nguồn bằng ffmpeg (bắt đầu từ `Clip.trim_in`, dùng `-vframes` thay
  vì chỉ `-t` để tránh lệch 1 frame do làm tròn), mỗi frame trích ra được composite riêng
  theo property tại đúng thời điểm đó — animation áp lên nội dung thật của video, không lặp
  lại 1 khung hình tĩnh. `mux_audio_from_source()` gắn lại audio track gốc sau khi ghép
  frame thành video (bước trích+ghép làm mất audio); nếu nguồn không có audio, copy nguyên
  video composite thay vì lỗi. Test bằng video tổng hợp THẬT qua ffmpeg lavfi
  (`testsrc`+`sine`, không mock) — verify frame đầu/cuối khác pixel nhau (chứng minh không
  lặp khung tĩnh), `start_sec` thật sự skip đúng chỗ, mux audio giữ/copy đúng theo có/không
  audio nguồn. Vẫn KHÔNG PHẢI multi-layer blending thật giữa nhiều Clip cùng lúc trên nhiều
  Track (đó vẫn ngoài phạm vi sandbox dev này). **Bug tìm được lúc dry-run (đã sửa)**:
  canvas nền lúc đầu tạo trong suốt hoàn toàn (alpha=0) khiến `alpha_composite` giữ nguyên
  màu gốc bất kể opacity, rồi `.convert("RGB")` chỉ vứt kênh alpha chứ không blend gì — kết
  quả opacity hoàn toàn không có tác dụng nhìn thấy được. Phát hiện bằng cách đọc lại giá
  trị pixel thật (không chỉ kiểm tra file tồn tại), đã sửa bằng cách cho canvas nền đục
  hoàn toàn trước khi composite. **Bug thứ 2 tìm được (đã sửa)**: thêm Clip từ 1 ảnh tĩnh
  mà không truyền `trim_out` làm `ffprobe` (vốn dùng để đo "duration" cho audio/video)
  raise `KeyError` thô vì ảnh tĩnh không có field "duration" — đã bắt riêng, trả lỗi rõ
  ràng hướng dẫn truyền `trim_out` tường minh cho nguồn ảnh tĩnh.
- **Plugin System** (`services/plugin_system.py`, `app/plugins/`, `routers/plugins.py`):
  discover plugin THẬT qua `importlib.util` từ thư mục `app/plugins/` (không cần
  `pip install`, chỉ cần thả file `.py`). `PluginBase` với hook `on_export`/
  `on_render_scene` — hook `on_export` đã WIRE THẬT vào `routers/render.py::export_master`
  (chạy tự động mỗi lần export, không còn chỉ demo thủ công). Lỗi 1 plugin KHÔNG làm sập
  app (bắt exception riêng từng plugin, log rõ, bỏ qua) và KHÔNG làm hỏng export đã thành
  công (export file đã ghi xong trước khi hook chạy). Có plugin ví dụ thật
  (`example_watermark_plugin.py`) ghi file
  `watermark.txt` thật cạnh master.mp4 sau export — chứng minh hook thật sự chạy, không
  phải stub rỗng. Trạng thái bật/tắt persist qua `PluginState`.
- Frontend: **Timeline** tab mở rộng với Multitrack Editor (lane theo track, clip định vị
  theo thời gian bằng CSS absolute positioning — không dùng thư viện timeline/drag-drop vì
  `npm install` bị chặn trong sandbox dev, xem giới hạn npm bên dưới) + Audio Mixer (volume
  slider/mute mỗi track, nút Mix Audio). Tab mới **Subtitle Editor** (sửa tay cue, tách/gộp,
  dịch timing, xem SRT). Tab mới **Plugins** (list/bật-tắt/test hook thủ công).
- Test: `tests/test_timeline_editor.py`, `tests/test_audio_mixer.py`,
  `tests/test_subtitle_editor.py`, `tests/test_scene_graph.py`, `tests/test_plugin_system.py`
  (services, thuần hoặc ffmpeg thật) + `tests/test_timeline.py`, `tests/test_subtitles.py`,
  `tests/test_plugins_router.py`, `tests/test_scenegraph_router.py` (router, qua ORM giả) —
  61 test mới, tất cả PASS. Sau khi wire plugin hook vào export thật + thêm Keyframe
  Compositor, thêm 16 test nữa (`test_export_plugin_wiring.py`,
  `test_keyframe_compositor.py`, + test bổ sung vào `test_timeline.py`/
  `test_timeline_editor.py` cho 2 bug tìm được — xem mục Keyframe Compositor ở trên) —
  tổng cộng **145/145 test PASS** trong toàn bộ repo (xem mục "Test suite" cuối README).

## Phase 4 — AI Video Hybrid (mục 11, 17, 21, 26)

**CẬP NHẬT THẬT SAU KHI TEST TRÊN MÁY MAC M4 MAX (32-36GB RAM) - đọc trước phần dưới**: đã
tự tải và chạy thật nhiều model AI video local (LTX-2 19B, Wan2.2 T2V-14B quantize 4-bit, kể
cả bản pre-converted né được lỗi OOM lúc convert) - kết quả đo thật đều rơi vào khoảng
15-23 phút CHO MỖI GIÂY video ở độ phân giải khá (832x480). Hạ độ phân giải xuống 480x272 có
cải thiện đáng kể (~4-5 phút/giây video) nhưng người dùng đánh giá vẫn không đủ nhanh để
dùng cho video chất lượng cao trong quy trình thực tế. **Quyết định cuối: bỏ AI Video ra
khỏi quy trình chính** - tab "AI Video" đã ẩn khỏi nav frontend (`apps/desktop/src/App.tsx`),
pipeline chính giờ dùng ảnh tĩnh (`MLXImageProvider`, model Z-Image Turbo - đã verify nhanh
và ổn định) + hiệu ứng 2D. Toàn bộ code Phase 4 dưới đây (backend + frontend) VẪN GIỮ
NGUYÊN, đã test đầy đủ, chỉ không còn nằm trong luồng chính - có thể bật lại dễ dàng (thêm
lại tab trong App.tsx) nếu sau này có model/phần cứng nhanh hơn. Chi tiết lịch sử debug đầy
đủ xem `docs/OPEN_SOURCE_MODELS_SETUP.md`.

**Giới hạn quan trọng cần biết trước khi đọc tiếp** (bối cảnh gốc lúc viết scaffold Phase 4,
trước khi có máy thật để test): đây là phase DUY NHẤT có input
(model AI video sinh động từ ảnh/prompt) không thể chạy thật trong bất kỳ sandbox dev nào
- cần GPU + MLX (Apple Silicon) hoặc API key cloud thật. Vì vậy cách tiếp cận ở đây khác
hẳn Phase 1-3: xây đủ 100% phần xung quanh model (interface, budget, retry/fallback,
router, persist DB, frontend) và test THẬT kỹ phần đó bằng `MockVideoProvider` (sinh video
color-bars thật bằng ffmpeg, không phải giả lập giấy) - còn bản thân việc gọi model AI
video thật thì CHƯA và KHÔNG THỂ test ở đây, đúng như đã báo trước khi bắt đầu phase này.

Đã thêm:

- `services/ai_video_service.py` — `VideoProvider` interface (`name`,
  `estimated_cost_usd_per_sec`, `generate()`). 3 provider: `LocalMLXVideoProvider` (raise
  `NotImplementedError` rõ ràng - cần Phase 0 feasibility spike trên máy Mac có MLX +
  model tải sẵn), `CloudVideoProvider` (raise `NotImplementedError` - cần API key + chọn
  provider cụ thể), `MockVideoProvider` (THẬT - sinh video testsrc bằng ffmpeg, có
  `should_fail` để test đường lỗi).
- `services/budget_control.py` — `ProjectBudget` (cap/spent/remaining/over_budget,
  `can_afford()` trước khi thử, `charge()` chỉ sau khi THÀNH CÔNG thật). Đây là phần Phase 4
  chạy được và test được 100% ngay cả không có GPU, nên viết kỹ nhất.
- `services/ai_video_orchestrator.py` — `is_eligible_for_ai_video()` (heuristic từ khóa,
  mục 11: chỉ 5-10% cảnh nên là AI video), `generate_with_fallback()` (thử provider theo
  thứ tự local→cloud, bỏ qua nếu vượt budget TRƯỚC khi thử, không retry
  `NotImplementedError`, fallback provider tiếp theo nếu lỗi khác).
- `AiVideoSpend` model + `Project.ai_video_budget_cap_usd` — **quyết định thiết kế quan
  trọng**: `ProjectBudget` là dataclass thuần trong RAM, nhưng FastAPI tạo `Session` mới
  mỗi request nên KHÔNG thể giữ state qua nhiều request nếu chỉ sống trong process (mất
  hết khi restart, sai nếu chạy nhiều worker). Đã thêm bảng `AiVideoSpend` làm nguồn sự
  thật bền vững; router tự dựng lại `ProjectBudget` bằng cách `charge()` lại từng dòng đã
  ghi mỗi khi cần biết trạng thái (`routers/aivideo.py::_load_budget`).
- `routers/aivideo.py` — `GET /aivideo/scene/{id}/eligible`, `GET`/`POST
  /aivideo/project/{id}/budget`, `POST /aivideo/scene/{id}/generate`. Bọc qua
  `model_lifecycle.use_model(ModelSlot.VIDEO_MODEL)` theo mục 17 (không load đồng thời
  LLM/image/video model trên máy 36GB). `generate` KHÔNG raise 500 khi provider chưa triển
  khai/hết budget — trả `success: false` kèm log từng bước, vì đây là kết quả nghiệp vụ
  hợp lệ, không phải lỗi hệ thống.
- `config.py::ai_video_mode` ("production" mặc định — cả 2 provider thật đều raise
  `NotImplementedError`, TRUNG THỰC không giả vờ chạy được; "mock" chỉ bật qua env var
  `HISTORY_AI_STUDIO_AI_VIDEO_MODE=mock` hoặc query param `force_mock=true` khi dev/test).
- Tab **AI Video** frontend: hiển thị ngân sách (thanh progress + cảnh báo vượt), gợi ý
  eligibility, checkbox "Mock provider" có cảnh báo rõ (tắt mặc định), nút Generate hiện
  log từng provider đã thử.
- Test: `tests/test_ai_video_service.py`, `tests/test_budget_control.py`,
  `tests/test_ai_video_orchestrator.py`, `tests/test_aivideo.py` (router, 9 test) — tổng
  27 test mới, chạy PASS thật qua `MockVideoProvider` (ffmpeg thật) + ORM giả, bao gồm cả
  luồng production mode (verify trả `success=false` sạch sẽ thay vì crash).

## Phase 3 — Map Engine (mục 10)

**Thay thế công nghệ quan trọng cần biết**: bản kế hoạch gốc đề xuất MapLibre GL +
Chromium headless rendering. Sandbox dev KHÔNG có Chromium, KHÔNG có mạng để cài
maplibre-gl qua npm, nên `map_engine.py` dùng Pillow (đã có sẵn) vẽ trực tiếp territory/
route bằng phép chiếu equirectangular đơn giản - không có basemap thật, không đẹp bằng
MapLibre GL, nhưng CHẠY ĐƯỢC và TEST ĐƯỢC thật ngay trong sandbox này (không phải stub
rỗng). Khi có Node+Chromium trên Mac, có thể nâng cấp renderer mà không đổi schema
`MapScene`.

Đã thêm:

- `MapScene` model: year, camera center/zoom, territories (GeoJSON path + màu), routes
  (tọa độ lon/lat + màu) - đúng schema mục 10.
- `map_engine.py`: parse GeoJSON (Polygon/MultiPolygon, **ĐÃ NÂNG CẤP: vẽ đúng cả hole**
  - ring trong, vd biên giới 1 đế chế bao quanh vùng đất thuộc chủ quyền khác - trước đây
  cố tình bỏ qua hole, MVP ghi rõ giới hạn này nhưng chưa xử lý), chiếu lon/lat → pixel, vẽ
  territory + route, sinh animation route "tiến dần" (army advance, mục 9) bằng chuỗi frame
  PNG rồi ghép ffmpeg. `_draw_polygon_with_holes()` vẽ lên 1 layer RGBA riêng rồi khoét hole
  bằng alpha=0 (không vẽ đè màu nền - giữ nguyên nội dung đã có sẵn dưới hole, đúng ngữ
  nghĩa GeoJSON) trước khi composite vào canvas chính - test bằng polygon vuông có hole
  vuông ở giữa, verify pixel thật tại tâm hole = màu nền, vùng donut = màu territory.
- Endpoint: `POST/GET /map/scene/{scene_id}`, `POST /map/scene/{scene_id}/render` (tĩnh),
  `POST /map/scene/{scene_id}/render-animation` (route tiến dần theo đúng duration của
  scene x fps).
- Tab **Map Studio** ở frontend: chọn scene, nhập territory (cần file .geojson thật trên
  đĩa - xem mục 26 về license Natural Earth Data), route 2 điểm, render tĩnh/animation.
- **2 bug thật tìm được lúc test**:
  1. `render_map_frame` dùng key `"geojson"` để tra cache, nhưng router (`TerritoryIn`)
     dùng `"geojson_path"` - hai module viết riêng, chỉ lộ ra khi nối lại chạy thật qua
     integration test (unit test map_engine.py một mình dùng sai key nhất quán ở cả 2 chỗ
     nên KHÔNG phát hiện được - bài học: unit test không thay được integration test).
     Đã thống nhất `"geojson_path"` mọi nơi.
  2. Thiếu file GeoJSON trên đĩa trước đây sẽ crash `FileNotFoundError` thô (500) - đã bắt
     và trả 400 với message liệt kê rõ file nào thiếu.
- Test: `tests/test_map_engine.py` (6 test, PASS) + integration test tạo GeoJSON thật
  trên đĩa → tạo map scene → render tĩnh (verify màu pixel đúng vị trí lãnh thổ) → render
  animation (verify duration đúng bằng ffprobe) → test case thiếu geojson trả 400 đúng.

## Phase 2 — Character Consistency (mục 7-8)

Đã thêm:

- **Character Bible** (`Character` model): era, visual_style, face_shape/eyes/hair,
  wardrobe_sets, color_palette, approved_seed - đúng schema mục 7, cấp độ đồng bộ 2
  (reference image conditioning). LoRA riêng (cấp độ 3) chưa làm.
- **Character Asset Pack** (`CharacterAsset` model): master/expression/pose/wardrobe,
  đánh dấu `is_master`.
- **Prompt Compiler** (`character_consistency.build_character_prompt`): ghép Character
  Bible + scene description + style + camera thành 1 prompt text theo pipeline mục 8.
- **Similarity Scoring** (`character_consistency.image_similarity`): so sánh mean absolute
  pixel difference (grayscale, downsample 64x64) giữa ảnh mới và ảnh master của nhân vật.
  KHÔNG dùng AI/embedding model (chưa có ở Phase 2 này) - chỉ đủ phát hiện lệch màu/bố cục
  rõ rệt, không tinh vi bằng face-recognition thật. Bug tìm được lúc dry-run: bản đầu dùng
  histogram cosine similarity, cho 2 màu GẦN GIỐNG NHAU ra điểm 0.0 (sai hoàn toàn) - đã
  sửa sang mean absolute pixel difference, verify lại bằng test thật với ảnh Pillow tạo ra.
- Endpoint: `POST/GET /characters/{project_id}`, `POST /characters/{project_id}/{character_id}/prompt`,
  `POST/GET /characters/{project_id}/{character_id}/assets`,
  `GET /characters/{project_id}/{character_id}/consistency`.
- Tab **Character Studio** trong frontend (mục 16 màn hình 4): thêm nhân vật, thêm asset,
  xem consistency score.
- Test: `tests/test_character_consistency.py` (6 test, chạy PASS trong sandbox bằng runner
  thủ công) + đã chạy full integration test qua ORM giả (tạo nhân vật → prompt → thêm
  master/pose asset bằng ảnh Pillow thật → tính consistency score → verify số liệu đúng).

## Bug NGHIÊM TRỌNG NHẤT tìm được (đọc `apps/backend/app/main.py`) — CORS

Backend trước đây KHÔNG cấu hình CORS. Frontend Tauri chạy ở origin khác backend
(`http://localhost:1420` lúc dev, `tauri://localhost` lúc production) so với backend
(`http://127.0.0.1:8731`) → mọi `fetch()` trong `client.ts` là cross-origin. Không có
`CORSMiddleware`, webview sẽ chặn TOÀN BỘ response — không phải 1 tính năng lỗi mà cả app
sẽ không gọi được API nào, ngay cả `/health`. Đã thêm `CORSMiddleware` với
`allow_origins=["*"]` (an toàn vì backend chỉ bind 127.0.0.1, không expose ra mạng ngoài).
Đây là bug mà nếu không tìm ra trước, bạn sẽ mất khá nhiều thời gian debug trên máy Mac
thật vì lỗi CORS trong devtools console không luôn rõ ràng ngay từ đầu.

## Cấu trúc

```
apps/
  backend/    Python 3.11+ / FastAPI / SQLModel / SQLite
  desktop/    Tauri 2 + React + TypeScript + Tailwind + Zustand + TanStack Query
```

## Chạy trên máy Mac M4 Max (không chạy được trong sandbox Linux này)

Backend:
```
cd apps/backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8731
```

Frontend (cần Rust + Xcode command line tools đã cài để build Tauri):
```
cd apps/desktop
npm install
npm run tauri dev
```

**Đã build thật trên máy Mac của người dùng (Apple Silicon, Rust 1.97 vừa cài qua
rustup) và bắt được 1 lỗi thật**: `tauri::generate_context!()` từ chối biên dịch vì cả
5 file PNG trong `icons/` (`32x32.png`, `128x128.png`, `128x128@2x.png`, `icon.png`,
`icon-source-1024.png`) được sinh ở chế độ RGB (không có kênh alpha) — Tauri bắt buộc
icon phải là RGBA. Đồng thời `icons/icon.icns` (macOS) hoàn toàn chưa tồn tại dù
`tauri.conf.json` có khai báo, và `icon.ico` (Windows) cũng là RGB. Đã sửa cả 3 vấn đề
trực tiếp trong repo bằng Pillow (`Image.convert("RGBA")` cho các PNG; `icon.ico` sinh
lại multi-resolution RGBA qua `Image.save(..., sizes=[...])`; `icon.icns` sinh mới từ
`icon-source-1024.png` qua `PIL.IcnsImagePlugin` — hoá ra Pillow tạo được `.icns` thật
trên Linux nếu import module này, không cần công cụ native Apple như README bản trước
từng nói sai). Không cần chạy `npx tauri icon` nữa — bộ icon trong repo đã đúng định
dạng, chỉ cần tải lại code và build lại.

## Cargo.toml / tauri.conf.json / main.rs — ĐÃ compile-verify một phần trên máy thật

Cập nhật: đã chạy `npm run tauri dev` thật trên Mac của người dùng (Rust 1.97 qua
rustup, không phải sandbox). Toàn bộ chuỗi crate Tauri 2 (tokio, tauri v2.11.5, tao,
muda, window-vibrancy, các binding objc2-* cho Apple) biên dịch thành công — chỉ dừng ở
lỗi icon RGBA nói trên, tức `Cargo.toml`/`main.rs`/cấu trúc `[[bin]]` là ĐÚNG và biên
dịch được. Sau khi sửa icon, bước tiếp theo cần xác nhận là app thật sự mở được cửa sổ
desktop (chưa xác nhận tại thời điểm cập nhật này).

Đã thêm `src-tauri/capabilities/default.json` (Tauri 2 yêu cầu khai báo permission rõ
ràng cho window, khác Tauri 1 - nếu thiếu file này, `invoke()` các lệnh Tauri native sẽ
bị chặn dù UI vẫn render bình thường vì Phase 1 chỉ dùng `fetch()` thường, không dùng
`invoke()`). Cũng chưa verify được file này đúng 100% vì lý do tương tự - không có cargo
để build thử.

Đã thêm `.gitignore` (node_modules, .venv, target/, *.db, .env) cho repo này.

## API chính (backend)

- `POST /projects`, `GET /projects` — tạo/list project.
- `POST /research/{project_id}/sources`, `GET /research/{project_id}/sources` — quản lý nguồn.
- `POST /research/{project_id}/claims`, `GET /research/{project_id}/claims`,
  `GET /research/{project_id}/coverage` — quản lý claim đã kiểm chứng (citation gate, mục 5 [SỬA]).
- `POST /characters/{project_id}`, `GET /characters/{project_id}` — Character tối giản (tên +
  1 ảnh tham chiếu), KHÔNG phải Character Bible đầy đủ (đó là Phase 2, mục 7).
- `POST /script/{project_id}/generate-outline`, `GET /script/{project_id}/chapters`.
- `POST /script/chapter/{chapter_id}/draft-narration` — ghép narration từ claims đã lưu.
- `POST /scenes/chapter/{chapter_id}/split?narration=...`, `GET /scenes/chapter/{chapter_id}`.
- `POST /render/scene/{scene_id}/preview` — render nhanh chỉ ảnh, không TTS.
- `POST /render/scene/{scene_id}/full` — pipeline đầy đủ: TTS (`say` trên macOS) → đo
  duration audio thật → ảnh placeholder → SRT → render + burn subtitle vào MP4. Ghi log
  vào bảng `RenderJob`.
- `GET /render/jobs?project_id=...` — theo dõi tiến trình render (frontend poll 4s).
- `POST /render/chapter/{chapter_id}/concat` — ghép các scene đã render thành 1 chapter.mp4.
- `POST /render/project/{project_id}/export` — ghép chapter thành master.mp4 + xuất
  master.srt (offset đúng theo thời gian tích lũy) + description.txt (chapter markers) +
  sources.txt.
- `GET /qc/project/{project_id}` — Quality Control tự động (mục 15 Bước 12): kiểm tra file
  render thiếu, duration <=0, subtitle sẽ mất chữ nếu render (dùng `would_truncate()` so
  với text gốc — xem ghi chú bug fix bên dưới), ảnh lặp lại quá nhiều, narration chưa có
  claim nguồn. Hai mục "sai tên nhân vật" và "vật thể hiện đại" KHÔNG được tự động hóa
  (không đáng tin cậy ở Phase 1) — trả về như danh sách cần người review.

## Frontend — 11 tab

Dashboard, Research, Script Editor, Character Studio (Phase 2), Map Studio (Phase 3), AI
Video (Phase 4), Storyboard, Timeline (+ Multitrack Editor + Audio Mixer, Phase 5),
Subtitle Editor (Phase 5), Plugins (Phase 5), Export — đều đã gọi API thật qua
`src/api/client.ts`. Export tab: concat chapter → chạy QC → export master.

## Đã verify trong sandbox (bao gồm chạy thật, không chỉ compile)

- Toàn bộ file Python backend: `python3 -m py_compile` — PASS, không lỗi cú pháp.
- **Đã chạy thật** phần logic không cần FastAPI (Pillow + ffmpeg/ffprobe có sẵn trong
  sandbox, không cần mạng): scene splitter → tạo ảnh placeholder → render ffmpeg (cả có
  và không có audio, có burn subtitle) → concat chapter → tạo SRT → QC → model lifecycle
  unload logic. Toàn bộ output là file mp4/srt thật, đã probe duration bằng ffprobe, chạy
  lặp lại nhiều lần để loại trừ kết quả ăn may.
- **Bug thứ 2 tìm được và đã sửa**: `-shortest` (dùng để cắt clip theo audio ngắn hơn ảnh
  loop vô hạn) cho duration SAI một cách nhất quán trên ffmpeg build trong sandbox này (đo
  audio 4.7s nhưng clip ra 6.8s, lặp lại y hệt qua nhiều lần chạy, không phải lỗi ngẫu
  nhiên) — dù đặt `-shortest` ở vị trí nào trong lệnh. Đã đổi qua chỉ định `-t {duration}`
  rõ ràng bằng duration audio đã đo (thay vì để ffmpeg tự suy ra stream ngắn nhất) — verify
  lại ổn định qua 3 lần chạy độc lập, ra đúng ~4.72s. Cần double-check lại hành vi `-shortest`
  này trên ffmpeg thật của macOS ở Phase 0 — có thể là quirk riêng của build ffmpeg Linux
  trong sandbox, nhưng cách dùng `-t` rõ ràng vẫn đáng tin cậy hơn trên mọi platform.
- **Bug tìm được khi chạy thật và đã sửa**: `wrap_subtitle()` cắt cứng narration về 2 dòng,
  làm mất chữ nếu 1 scene có narration dài hơn 2 dòng x 42 ký tự — và QC cũ tự kiểm bằng
  chính hàm đã cắt nên không bao giờ phát hiện được (kiểm tra vô nghĩa). Đã thêm
  `would_truncate()` (kiểm tra so với text gốc, dùng trong QC) và
  `split_narration_into_cues()` (chia narration dài thành nhiều cue kế tiếp, chia thời
  gian theo tỉ lệ ký tự, không mất chữ — dùng trong `render_scene_full` và `export_master`).
  Đã verify lại: không mất từ, cue không chồng lấn thời gian, QC bắt đúng trường hợp.
- KHÔNG thể chạy `pip install fastapi` / `npm install` / build Tauri thật trong sandbox này
  vì sandbox chặn PyPI/npm ở tầng proxy (lỗi `403 blocked-by-allowlist`, đã xác nhận không
  phải lỗi tạm thời) và không có toolchain macOS. Vì vậy các endpoint HTTP và toàn bộ
  frontend CHƯA được chạy thật — chỉ compile/review. Cần chạy trên máy Mac thật để kiểm tra
  phần này (Phase 0 trong bản kế hoạch revised).
- `LocalPreviewTTS` dùng lệnh `say` — chỉ chạy được trên macOS, sẽ raise lỗi rõ ràng nếu
  gọi trên máy khác. Chưa test được thật trên macOS vì sandbox là Linux.

## Test suite (`apps/backend/tests/`)

Đã viết bộ test pytest thật cho các module lõi, encode lại các bug tìm được lúc dry-run
thành regression test để không bao giờ quay lại: `test_subtitle.py`,
`test_scene_splitter.py`, `test_qc_service.py`, `test_model_lifecycle.py`,
`test_character_consistency.py`, `test_map_engine.py`, `test_render_service.py` (cần
ffmpeg), `test_budget_control.py`, `test_ai_video_service.py` (cần ffmpeg),
`test_ai_video_orchestrator.py`, `test_aivideo.py` (router Phase 4, cần ffmpeg + ORM),
`test_health.py` (cần FastAPI/sqlmodel thật), `test_timeline_editor.py`,
`test_audio_mixer.py` (cần ffmpeg + filter sidechaincompress/adelay/amix),
`test_subtitle_editor.py`, `test_scene_graph.py`, `test_plugin_system.py` (import thật qua
importlib), `test_timeline.py`, `test_subtitles.py`, `test_plugins_router.py`,
`test_scenegraph_router.py` (router Phase 5, cần ffmpeg + ORM), `test_export_plugin_wiring.py`
(wire hook thật vào export_master), `test_keyframe_compositor.py` (Pillow, có 2 test
regression cho 2 bug tìm được — xem mục Keyframe Compositor).

Trong sandbox này (không cài được pytest/fastapi/sqlmodel thật qua mạng — bị chặn ở tầng
proxy), đã tự dựng stub `fastapi`/`sqlmodel`/`pydantic` tối giản (chỉ mô phỏng đúng pattern
dùng trong codebase, KHÔNG phải ORM/framework tổng quát, đã mở rộng thêm `Session.delete()`,
`Query()`, `model_dump(exclude_none=...)` khi viết test Phase 5 phát hiện thiếu) + stub
`pytest.raises()`, rồi chạy **145/145 test PASS** qua một runner thủ công mô phỏng fixture
của pytest. 1 bug tự phát hiện trong lúc viết test Phase 5 (không phải bug sản phẩm): test
`test_shift_cue_moves_timing` ban đầu so sánh với 1 tham chiếu object đã bị mutate cùng lúc
(ORM dùng identity map — cùng id trả về cùng Python object, giống hành vi SQLAlchemy thật)
— đã sửa bằng cách chụp giá trị trước khi gọi thay vì giữ tham chiếu object. Trên máy Mac
thật, sau khi `pip install -r requirements.txt`, chạy `pytest` sẽ chạy đúng bộ test này qua
framework thật, không cần stub.

## Code review pass — 3 bug thêm tìm được KHÔNG cần chạy (đọc code + dựng ORM giả để test)

Ngoài 2 bug tìm được lúc dry-run (subtitle truncation, `-shortest`), đọc lại kỹ từng
router phát hiện 3 vấn đề nghiêm trọng hơn vì chúng chặn đứng cả tính năng ngay lần dùng
đầu tiên, không phải lỗi cạnh biên:

1. **`POST /scenes/chapter/{id}/split` nhận `narration` qua query string** (tham số
   `str` thường trong FastAPI mặc định là query param, không phải body). Chapter dài
   (mục 6: có thể vài trăm từ) sẽ vượt giới hạn độ dài URL. Đã đổi sang JSON body.
2. **`add_source`/`add_claim`/`add_character` nhận nguyên SQLModel table class làm
   request body** — các model này có field `project_id` bắt buộc (không default), nên
   FastAPI yêu cầu client gửi `project_id` trong JSON dù router sau đó ghi đè nó bằng
   giá trị lấy từ URL path. Vì `Research.tsx` không gửi field này, **mọi request add
   source/claim/character đều sẽ bị FastAPI trả lỗi 422 ngay từ request đầu tiên** — tab
   Research và Character sẽ không dùng được chút nào. Đã tách schema input riêng
   (`SourceCreate`, `ClaimCreate`, `CharacterCreate`) không chứa `project_id`.
3. **`concat_chapter`/`export_master` crash bằng IndexError/CalledProcessError (500 khó
   hiểu) nếu chapter chưa có scene / project chưa có chapter** — ví dụ user bấm "Concat"
   ở tab Export cho 1 chapter rỗng trước khi split scene. Đã thêm check rõ ràng, trả 400
   với message hướng dẫn thay vì crash.
4. Một số endpoint (`get_project`, `generate_outline`, `draft_narration`) trả None thẳng
   vào `response_model` hoặc gọi attribute trên None khi id không tồn tại, gây lỗi 500
   khó hiểu thay vì 404 rõ ràng. Đã thêm check.

**Để verify các fix này mà không cần cài FastAPI/sqlmodel thật**, đã tự dựng một lớp ORM
giả tối giản (chỉ mô phỏng đúng các pattern query dùng trong codebase này — không phải
ORM tổng quát, không nên tin tưởng cho mục đích khác) và gọi trực tiếp 14 bước của luồng
thật (tạo project → research → outline → split scene → render preview → concat → QC →
export), bao gồm cả 2 trường hợp lỗi (concat chapter rỗng, export khi chưa concat đủ) —

## Code review pass 2 — 3 bug frontend tìm được

1. **Danh sách project ở Dashboard không click được** — sau khi tạo 1 project, không có
   cách nào chọn lại project cũ (chỉ dùng được project vừa tạo, phải tạo mới nếu muốn đổi
   project). Đã thêm onClick chọn project + highlight project đang chọn.
2. **`request()` trong `client.ts` bỏ qua nội dung lỗi thật từ backend** — FastAPI trả lỗi
   dạng JSON `{"detail": "..."}`, nhưng code cũ chỉ hiện `"API ... failed: 400"`, vứt hết
   message tiếng Việt hữu ích đã viết ở backend (vd "Chapter chưa có scene nào..."). Đã sửa
   để đọc `detail` từ response body và hiện ra.
3. **Nhiều mutation (concat chapter, render preview, render full, generate outline/split)
   không hiển thị lỗi và không invalidate query liên quan khi thành công** — ví dụ bấm
   "Concat" ở tab Export không báo lỗi khi chapter rỗng, và dấu ✓ cạnh chapter không bao
   giờ xuất hiện dù concat thành công vì query cache không được invalidate. Đã thêm
   `invalidateQueries` + hiển thị lỗi nhất quán ở Export/Storyboard/Timeline/ScriptEditor.

Những bug này chỉ tìm được bằng cách đọc lại từng file .tsx như review code thật, không
cần chạy (không thể chạy frontend trong sandbox này).
tất cả đúng như kỳ vọng: raise HTTPException với status code đúng, không crash.

## Trạng thái so với roadmap (mục 21/22 trong bản kế hoạch revised)

Cả 5 phase trong roadmap đã có scaffold + test: Phase 1 (Project Manager, Research, Script
Generator, Scene Splitter, Storyboard Generator, TTS + Subtitle, FFmpeg Auto Render, QC cơ
bản, Export), Phase 2 (Character Bible, Prompt Compiler, Similarity Scoring), Phase 3 (Map
Engine: GeoJSON, territory/route rendering, animation), Phase 4 (AI Video provider
interface, Budget Control, Retry/Fallback orchestration, router + model lifecycle wiring,
frontend panel — xem giới hạn ở mục Phase 4), Phase 5 (Multitrack Timeline, Manual
Trimming, Audio Mixer + ducking, Subtitle Editor, Scene Graph, Plugin System — xem giới
hạn ở mục Phase 5).

**"Scaffold đầy đủ roadmap" không có nghĩa là "sẵn sàng dùng thật"** — 2 giới hạn nền tảng
xuyên suốt vẫn còn nguyên: (1) Phase 0 feasibility spike trên máy Mac thật CHƯA chạy (bắt
buộc trước khi AI Video hybrid dùng được với model thật, xem mục 1 dưới), (2) toàn bộ
Rust/Tauri CHƯA compile-verify được (sandbox không có cargo, xem mục ⚠️ ở trên). Ngoài ra
Keyframe Compositor vẫn KHÔNG PHẢI multi-layer blending thật giữa nhiều Clip cùng lúc trên
nhiều Track (như After Effects thật) — dù nguồn video-trong-video đã composite được (xem
mục Keyframe Compositor).

## Việc cần làm tiếp

1. **Bắt buộc trước khi dùng AI Video thật**: chạy Phase 0 feasibility spike trên máy Mac
   M4 Max thật (cài MLX + tải model video, vd Wan2.2 TI2V-5B q8 ~17GB theo bản kế hoạch
   revised) rồi cắm vào `LocalMLXVideoProvider.generate()` (hiện raise
   `NotImplementedError` có chủ đích). Tương tự cắm API key thật vào `CloudVideoProvider`
   nếu muốn dùng cloud hero shot.
2. Trên máy Mac thật: `npm install` + `npm run tauri dev`, xác nhận cửa sổ Tauri mở. Thử
   full flow: tạo project → add source/claim (tab Research) → generate outline → draft
   narration → split scene (tab Script Editor) → Render Full từng scene (tab Timeline) →
   concat chapter + chạy QC + export master (tab Export).
3. ~~Thay `LocalPreviewTTS`/`CloudTTS` bằng engine chất lượng cao hơn cho bản final~~ — ĐÃ
   LÀM VÀ ĐÃ VERIFY TRÊN MÁY THẬT. `services/tts_service.py` giờ có 2 engine giọng Việt
   thật, thử theo thứ tự trong `render_scene_full`:
   - `LocalPiperTTSProvider` (ưu tiên 1) — Piper TTS chạy CPU thuần + kho hơn 20 giọng Việt
     fine-tune sẵn từ dự án NGHI-TTS (`doof-ferb/nghitts-copy`). Preset-voice bình thường,
     chỉ cần chọn tên giọng, không cần audio mẫu. **ĐÃ CHẠY THẬT THÀNH CÔNG trên máy M4
     Max** (nhanh, nhẹ, ~63.5MB/giọng). Lưu ý setup: kho NGHI-TTS chỉ có 1 `config.json`
     dùng chung nhưng Piper đòi mỗi giọng 1 file `<tên>.onnx.json` riêng — phải nhân bản
     (`for f in *.onnx; do cp config.json "${f}.json"; done`), xem docs mục 3a.
   - `LocalF5TTSVietnameseProvider` (ưu tiên 2) — voice cloning bằng F5-TTS + checkpoint
     `hynt/F5-TTS-Vietnamese-ViVoice`, dùng khi cần giọng cụ thể ngoài kho Piper. CHƯA
     verify trên phần cứng thật.
   - `LocalPreviewTTS` (`say`) chỉ còn là lưới an toàn cuối cùng để không bị trắng audio.
   Kèm theo: `GET /voices` (liệt kê giọng + trạng thái từng engine, không raise lỗi khi chưa
   cài gì) và `PATCH /projects/{id}` (đổi `narrator_voice` — trước đây trường này mắc kẹt ở
   `"default"` vĩnh viễn vì không có endpoint nào sửa được), cùng dropdown chọn giọng ở tab
   Dashboard.
4. ~~Model Manager UI thật gọi `model_lifecycle.py` khi cắm LLM/image model local~~ — ĐÃ
   LÀM. `model_lifecycle.py` giờ có `unload_all()`/`status()` thật (trước chỉ là khung ghi
   log, `use_model()` không nhận loader/unloader nên không giải phóng được object Python
   thật nào). Quan trọng nhất: `LocalMLXLMWriter` (script writer, mặc định
   `Qwen3-32B-4bit` ~18.4GB) giờ tự đăng ký `unload()` thật qua `use_model(SCRIPT_LLM,
   loader=..., unloader=...)` trong `routers/script.py` — khi `routers/render.py` gọi
   `use_model(IMAGE_MODEL)` để sinh ảnh scene, RAM của LLM sẽ tự được giải phóng trước,
   tránh cộng dồn RAM giữa 2 tác vụ. Router mới `routers/models.py`
   (`GET /models/status`, `POST /models/unload-all`) + panel **Model Manager** ở tab
   Dashboard cho người dùng xem model nào đang giữ RAM và chủ động giải phóng bất kỳ lúc
   nào. (Video/image model vẫn dùng subprocess CLI — không có object Python thật để giải
   phóng, `use_model()` với chúng chỉ mang tính sổ sách để trigger đúng eviction.)
5. ~~Nâng Keyframe Compositor lên compositor video đầy đủ~~ — MỘT PHẦN ĐÃ LÀM.
   `services/keyframe_compositor.py` giờ composite thật (opacity/scale/x/y) trên CẢ ảnh
   tĩnh lẫn VIDEO nguồn: `extract_video_frames()` trích từng frame bằng ffmpeg (bắt đầu từ
   `Clip.trim_in`), composite riêng từng frame theo property tại đúng thời điểm, rồi
   `mux_audio_from_source()` gắn lại audio gốc. Test bằng video tổng hợp thật (ffmpeg
   lavfi testsrc+sine), verify nội dung frame thật sự đổi theo thời gian (không lặp khung
   tĩnh). Còn thiếu để thành compositor đầy đủ kiểu After Effects: multi-layer blending
   thật giữa NHIỀU Clip đang chạy song song trên nhiều Track cùng lúc (hiện mỗi Clip vẫn
   composite độc lập, chưa có bước hợp nhất toàn bộ Track thành 1 canvas chung theo thời
   gian) — cần canvas/WebGL hoặc pipeline tương tự, vẫn ngoài phạm vi sandbox dev này.
6. ~~Multitrack Editor frontend hiện dùng CSS absolute positioning thủ công... nên thay
   bằng thư viện chuyên dụng~~ — MỘT PHẦN ĐÃ LÀM, theo hướng khác với đề xuất gốc. Đã thử
   `npm view react-timeline-editor` thật trong sandbox dev để kiểm tra lại: **npm registry
   trả về `403 Forbidden`** (không phải giả định, đã verify bằng lệnh thật) — không cài
   được package nào mới, kể cả để đọc thử API. Thay vào đó, viết kéo-thả bằng chuột THẬT
   không cần thư viện ngoài: `ClipBlock` (`pages/Timeline.tsx`) giờ bắt `onMouseDown` trên
   thân clip, theo dõi `mousemove`/`mouseup` ở `window` để tính offset theo pixel, hiện vị
   trí (giây) live cạnh clip lúc đang kéo, rồi chỉ gọi API 1 lần lúc thả chuột qua
   `PATCH /timeline/clip/{id}/position` (endpoint mới, chỉ đổi `start_sec`, không đụng
   trim/keyframe — trước đây route duy nhất sửa Clip sau khi tạo là `/trim`, không có cách
   nào di chuyển 1 clip mà không xoá + thêm lại và mất hết keyframe đã gắn). Vẫn CHƯA có
   zoom timeline, snap-to-grid, hay kéo để resize/trim trực tiếp trên clip (chỉ kéo đổi vị
   trí) — những cải tiến UX đó vẫn hợp lý để làm bằng thư viện chuyên dụng khi npm registry
   truy cập được (vd chạy trên máy Mac thật ngoài sandbox này).
7. ~~Thay outline/narration máy móc (`draft_outline` chia đều "Chapter 1/2/3", ghép nguyên
   văn claim) bằng LLM thật~~ — ĐÃ LÀM, CHƯA verify trên phần cứng thật (giống mọi provider
   MLX khác — sandbox dev không có Apple Silicon). `services/script_generator.py` giờ có
   `LocalMLXLMWriter` — gọi LLM local qua **mlx-lm** (mặc định `mlx-community/Qwen3-32B-4bit`,
   ~18.4GB — người dùng tự chọn mức này sau khi được cảnh báo chiếm hơn nửa RAM 32GB của
   máy, xem docs mục 3c để đổi nhẹ hơn nếu chậm; đã xác nhận mlx-lm có sẵn trong venv vì là
   dependency của mlx-vlm/mlx-video) để viết tên chương + lời dẫn, CHỈ dựa trên claim đã
   có nguồn (prompt dặn rõ không bịa thêm). Rơi về `StubScriptWriter` (hành vi cơ học Phase 1
   gốc) nếu mlx-lm chưa cài / model chưa tải / LLM trả JSON sai định dạng — field
   `provider_used` trong response API `/script/{id}/generate-outline` và
   `/script/chapter/{id}/draft-narration`, cùng dòng chữ "nguồn: mlx_lm" hoặc "nguồn: stub"
   ở tab Script Editor, cho biết provider nào thực sự chạy. Xem
   `docs/OPEN_SOURCE_MODELS_SETUP.md` mục 3c để cài đặt/test trên máy Mac thật.
8. **Khoảng trống tìm được lúc rà soát backend chủ động (không phải user report) - đã sửa
   cả 2**:
   - `DELETE /projects/{id}` — trước đây KHÔNG có cách nào xoá 1 project đã tạo (kể cả tạo
     thử/nhập nhầm tên), dù mọi bảng con khác (Track/Clip/Keyframe...) đều đã có DELETE.
     Cascade thật qua `routers/projects.py::delete_project` xuống toàn bộ 12 bảng con
     (Chapter→Scene→Track/Clip/Keyframe/SubtitleCueRow/MapScene, Character→CharacterAsset,
     Source, Claim, AiVideoSpend, RenderJob) — chỉ xoá DB row, KHÔNG đụng file đã render
     trên đĩa (khớp hành vi mọi DELETE khác trong codebase). Nút "Xoá" ở Dashboard (hiện
     khi hover, có `window.confirm` trước khi gọi).
   - `map_engine.py` vẽ hole của polygon (chi tiết ở mục Phase 3 phía trên) — trước đây cố
     tình bỏ qua ring trong, giờ vẽ đúng bằng kỹ thuật overlay RGBA + alpha mask.
9. **Phản hồi thật từ người dùng sau khi xem demo video Thành Cát Tư Hãn (render bằng
   `generate_placeholder_image()`): "chỉ có text ko có hình ảnh âm thanh"**. Xác nhận đúng
   2 vế:
   - **Âm thanh**: sandbox dev này không thể tạo audio thật - không có lệnh `say`
     (macOS-only), và `pip install piper-tts` bị chặn mạng (403, đã thử thật, giống lỗi npm
     registry ở mục 6). Không có cách khắc phục trong sandbox - chỉ chạy được trên máy Mac
     thật (xem mục "Chạy trên máy Mac M4 Max" phía dưới, tab Dashboard chọn giọng Piper).
     Thêm `scripts/render_genghis_demo.py` — chạy đúng bộ service thật (storyboard +
     tts_service.LocalPreviewTTS + render_service + subtitle, KHÔNG code riêng cho demo) TRÊN
     MÁY MAC để render lại demo Thành Cát Tư Hãn CÓ audio thật qua lệnh `say` (có sẵn trên
     mọi máy macOS, không cần cài gì) — tự tìm giọng tiếng Việt "Linh" nếu máy có, rơi về
     giọng mặc định (đọc sai dấu nhưng vẫn có tiếng) nếu chưa cài giọng Việt. Đã smoke-test
     trong sandbox: chạy đúng tới đúng điểm dừng do platform-check của `say` (as expected),
     không lỗi gì khác trước đó — nghĩa là toàn bộ phần image/subtitle/duration logic đã
     chạy đúng, phần còn lại (gọi `say` thật) chỉ chạy được trên macOS nên chưa verify được
     ở đây.
   - **Hình ảnh**: ĐÃ SỬA MỘT PHẦN. Thêm `generate_illustrated_scene()` vào
     `services/storyboard.py` - tầng placeholder mới vẽ CẢNH minh hoạ silhouette phẳng thật
     bằng PIL (bầu trời gradient, núi, yurt, kỵ binh cầm cung/kiếm, lửa trại, bản đồ chinh
     phạt có mũi tên cong...) ghép theo `scene_key` đã đăng ký trong `_SCENE_BUILDERS`, thay
     vì chỉ có chữ trên nền phẳng như `generate_placeholder_image()` cũ (vẫn giữ nguyên,
     dùng làm fallback cuối trong `image_service.py`). **Đây KHÔNG phải ảnh AI thật** - ảnh
     photorealistic thật cần ImageProvider thật (mflux/Z-Image Turbo) chạy trên Apple
     Silicon + MLX, không chạy được trong sandbox Linux này. Test ở
     `tests/test_storyboard.py` (11/11 pass) verify mọi `scene_key` render không crash và
     ảnh thật sự có silhouette (so màu với gradient nền thuần, không chỉ đếm số cố định).
