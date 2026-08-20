"""Script demo: render video "Thành Cát Tư Hãn" CÓ ÂM THANH THẬT + ẢNH AI THẬT.

Vì sao có file này: video demo dựng trong sandbox dev (Linux) không có tiếng và không có
ảnh AI thật - sandbox đó không có lệnh `say` (chỉ có trên macOS), mạng bị chặn nên không
cài được Piper/F5-TTS, và không có Apple Silicon/MLX nên không chạy được mflux. Script này
chạy TRÊN MÁY MAC THẬT của bạn, dùng đúng các service thật trong app
(image_service.MLXImageProvider, tts_service.LocalPreviewTTS, render_service, subtitle) -
không phải code viết riêng cho demo - nên kết quả sẽ khớp với những gì app render ra khi
bạn dùng qua UI.

Cách chạy (từ thư mục apps/backend, đã activate venv có Pillow/ffmpeg-python):
    python3 scripts/render_genghis_demo.py

Yêu cầu trên máy:
    - ffmpeg (binary hệ thống, không phải package Python) - cài bằng `brew install ffmpeg`
      nếu chưa có, kiểm tra bằng `which ffmpeg`.
    - lệnh `say` (có sẵn trên mọi máy macOS, không cần cài gì).
    - mflux (`uv tool install --upgrade mflux`, xem docs/OPEN_SOURCE_MODELS_SETUP.md mục 1)
      để có ảnh AI thật - NẾU CHƯA CÀI, script vẫn chạy được, tự rơi về ảnh minh hoạ
      silhouette (storyboard.generate_illustrated_scene) làm lưới an toàn, không crash.

Output: apps/backend/scripts/output/genghis_khan_demo_audio.mp4
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services import render_service, storyboard  # noqa: E402
from app.services.image_service import (  # noqa: E402
    ImageProvider,
    MLXImageProvider,
    generate_image_with_fallback,
)
from app.services.subtitle import cues_to_srt, split_narration_into_cues  # noqa: E402
from app.services.tts_service import LocalPreviewTTS  # noqa: E402

OUT_DIR = Path(__file__).resolve().parent / "output"
IMAGES = OUT_DIR / "images"
AUDIO = OUT_DIR / "audio"
CLIPS = OUT_DIR / "clips"

IMAGE_STYLE = "flat historical illustration style, muted earthy color palette, cinematic wide shot"

# Kịch bản 6 scene về Thành Cát Tư Hãn - nội dung lịch sử có thật, khớp bản đã gửi qua
# chat (scene_key khớp với _SCENE_BUILDERS trong storyboard.py, image_prompt dùng cho
# MLXImageProvider - tiếng Anh vì model ảnh hiểu prompt tiếng Anh tốt hơn hẳn).
SCENES = [
    (
        "childhood",
        "Thời thơ ấu gian khó",
        "Khoảng năm 1162, một cậu bé tên Temujin ra đời trên thảo nguyên Mông Cổ, "
        "con trai của thủ lĩnh bộ lạc Yesugei. Năm lên chín tuổi, cha bị bộ lạc Tatar "
        "đầu độc chết, gia tộc bị đồng minh cũ ruồng bỏ, mẹ con Temujin phải sống lay "
        "lắt giữa thảo nguyên hoang vu, có lúc phải đào rễ cây để ăn.",
        "A lonely young Mongolian boy standing on a vast empty steppe at dusk, near a "
        "small ger yurt tent and a dying campfire, 12th century Mongolia, historically "
        "accurate nomadic clothing",
    ),
    (
        "alliance",
        "Gây dựng thế lực",
        "Trải qua nhiều năm bị bắt làm tù binh và trốn thoát, Temujin dần xây dựng "
        "liên minh, kết nghĩa anh em với Jamukha, rồi lần lượt đánh bại các bộ lạc "
        "kình địch như Tatar, Naiman, Kerait để dần thống nhất các bộ lạc trên thảo "
        "nguyên Mông Cổ.",
        "Two young Mongol warriors on horseback riding together across the open steppe "
        "under a starry night sky, forming an alliance, 12th century Mongolia, leather "
        "armor and fur clothing",
    ),
    (
        "coronation",
        "Lên ngôi Thành Cát Tư Hãn",
        "Năm 1206, tại đại hội Kurultai bên sông Onon, các thủ lĩnh Mông Cổ suy tôn "
        "Temujin làm đại hãn, lấy hiệu Thành Cát Tư Hãn. Ông tổ chức quân đội theo hệ "
        "thập phân, ban hành bộ luật Yassa và trọng dụng người tài bất kể xuất thân "
        "hay bộ lạc.",
        "Mongol chieftains gathered before a great battle standard on the open steppe "
        "near a river, kurultai assembly, year 1206, historically accurate Mongol robes "
        "and banners",
    ),
    (
        "conquest",
        "Những cuộc chinh phạt thần tốc",
        "Từ đây, đế chế Mông Cổ mở những cuộc chinh phạt thần tốc: đánh bại Tây Hạ, "
        "khuất phục nhà Kim ở phương bắc Trung Hoa, rồi tràn sang tiêu diệt đế quốc "
        "Khwarezm hùng mạnh ở Trung Á chỉ trong vài năm.",
        "Mongol horse archers charging across a battlefield with bows drawn, dust and "
        "motion, 13th century conquest, historically accurate armor and horses",
    ),
    (
        "empire",
        "Đế chế trải rộng Á-Âu",
        "Dưới sự chỉ huy của Thành Cát Tư Hãn và các tướng lĩnh như Jebe và Subutai, "
        "kỵ binh Mông Cổ tiến xa tới tận Ba Tư, vùng Kavkaz và thảo nguyên Nga, dựng "
        "nên đế chế liền một dải rộng lớn nhất trong lịch sử nhân loại.",
        "An old-style illustrated map of Asia and Europe with a bold arrow sweeping from "
        "Mongolia westward across Persia toward Europe, parchment texture, historical "
        "cartography style",
    ),
    (
        "legacy",
        "Qua đời và di sản",
        "Thành Cát Tư Hãn qua đời năm 1227 trong một chiến dịch đánh Tây Hạ. Đế chế "
        "ông để lại được con cháu tiếp tục mở rộng, để lại di sản vừa là nỗi khiếp sợ "
        "vừa là cầu nối giao thương Đông - Tây qua Con đường Tơ Lụa.",
        "A lone Mongol warrior on horseback riding into the sunset beside a dying "
        "campfire on the open steppe, elegiac mood, year 1227",
    ),
]


class _SilhouetteFallbackProvider(ImageProvider):
    """Lưới an toàn khi MLXImageProvider chưa sẵn sàng (chưa cài mflux/model chưa tải) -
    dùng ảnh minh hoạ silhouette (storyboard.py) thay vì chỉ có chữ trên nền phẳng
    (generate_placeholder_image), tốt hơn hẳn so với PlaceholderImageProvider mặc định."""

    name = "illustrated_silhouette"

    def __init__(self, scene_key: str, title: str):
        self.scene_key = scene_key
        self.title = title

    def generate(self, prompt: str, out_path: Path, size: tuple[int, int] = (1920, 1080)) -> Path:
        return storyboard.generate_illustrated_scene(self.scene_key, self.title, out_path, size=size)


def _pick_vietnamese_voice() -> str:
    """Tìm giọng tiếng Việt có sẵn trong `say -v ?` (macOS có sẵn giọng "Linh" từ vài bản
    gần đây, không cần tải thêm). Nếu không có, rơi về "default" (đọc bằng giọng hệ thống,
    sẽ phát âm sai dấu tiếng Việt nhưng vẫn có audio, còn hơn không có gì)."""
    voices = LocalPreviewTTS.list_voices()
    for v in voices:
        if v.lower() in ("linh",):
            return v
    for v in voices:
        # 1 số bản macOS liệt kê kèm mã vùng, vd "Linh (Vietnamese (Vietnam))"
        if "vietnam" in v.lower() or "viet" in v.lower():
            return v
    print(
        "[CẢNH BÁO] Không tìm thấy giọng tiếng Việt trong `say -v ?`. Dùng giọng mặc định "
        "của hệ thống - audio sẽ phát âm SAI dấu tiếng Việt (đọc như đọc tiếng Anh), nhưng "
        "vẫn có audio thật thay vì im lặng. Cài giọng Việt: System Settings -> Accessibility "
        "-> Spoken Content -> System Voice -> quản lý giọng, tìm 'Vietnamese'."
    )
    return "default"


def main() -> None:
    for d in (IMAGES, AUDIO, CLIPS):
        d.mkdir(parents=True, exist_ok=True)

    tts = LocalPreviewTTS()
    voice = _pick_vietnamese_voice()
    print(f"Dùng giọng: {voice}")

    clip_paths = []
    cursor = 0.0
    all_cues = []

    for i, (key, title, text, image_prompt) in enumerate(SCENES):
        print(f"--- scene {i} '{title}' ---")

        img_path = IMAGES / f"scene_{i}.png"
        full_prompt = f"{image_prompt}, {IMAGE_STYLE}"
        img_result = generate_image_with_fallback(
            prompt=full_prompt,
            out_path=img_path,
            providers=[MLXImageProvider(), _SilhouetteFallbackProvider(key, title)],
        )
        print(f"  ảnh: provider={img_result.provider_used} ({'; '.join(img_result.attempts)})")

        audio_path = AUDIO / f"scene_{i}.wav"
        tts.synthesize(text, voice, audio_path)
        duration = render_service.get_audio_duration_sec(audio_path)
        print(f"  audio thật: {duration:.1f}s")

        cues = split_narration_into_cues(text, start=0.0, end=duration)
        srt_path = CLIPS / f"scene_{i}.srt"
        srt_path.write_text(cues_to_srt(cues))

        clip_path = CLIPS / f"scene_{i}.mp4"
        render_service.render_scene(
            image_path=img_path,
            audio_path=audio_path,
            duration_sec=duration,
            out_path=clip_path,
            srt_path=srt_path,
        )
        clip_paths.append(clip_path)

        for c in cues:
            all_cues.append((cursor + c.start, cursor + c.end, c.text))
        cursor += duration

    final_path = OUT_DIR / "genghis_khan_demo_audio.mp4"
    render_service.concat_clips(clip_paths, final_path)
    print(f"\nXONG. Tổng thời lượng ~{cursor:.1f}s")
    print(f"Video: {final_path}")


if __name__ == "__main__":
    main()
