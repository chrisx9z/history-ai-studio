# Cài model mã nguồn mở (sinh ảnh + giọng đọc + video AI) trên máy Mac thật

Tài liệu này dành cho việc cài đặt **trên máy Mac Apple Silicon thật của bạn** (đã xác nhận:
M4 Max, RAM 32-36GB tuỳ lúc kiểm tra, 14-core CPU), KHÔNG chạy được trong sandbox dev dùng để
viết code (Linux, không GPU, không có mạng tải model).

> ⚠️ **QUYẾT ĐỊNH CUỐI (sau khi test thật)**: đã thử LTX-2 19B, Wan2.2 T2V-14B (cả bản tự
> convert lẫn bản pre-converted né lỗi OOM), kể cả hạ độ phân giải xuống 480x272 - tốc độ tốt
> nhất đo được vẫn ~4-5 phút/giây video, không đủ nhanh để dùng cho video chất lượng cao. **AI
> Video đã bị bỏ khỏi quy trình chính** của app (xem README mục Phase 4) - phần **Mục 2 (sinh
> video) dưới đây giờ chỉ còn giá trị THAM KHẢO/tuỳ chọn nâng cao**, không còn là bước bắt
> buộc. Mục 1 (sinh ảnh, Z-Image Turbo) vẫn là bước cần làm bình thường - phần ảnh tĩnh nhanh
> và ổn định, không có vấn đề gì.

CẬP NHẬT SAU KHI ĐO THẬT (quan trọng, đọc trước khi đổi bất cứ default nào):

- **Ảnh**: đã thử Qwen Image (20B, quantize 4-bit) - tốc độ chỉ ~82 giây/step, 30 steps = 40+
  phút CHO 1 ẢNH, không thực tế. Default hiện tại: **Z-Image Turbo (6B, 9 steps, pre-quantized
  4-bit)** - nhanh hơn nhiều lần, chất lượng vẫn tốt.
- **Video**: đã thử qua nhiều mức, theo đúng phản hồi thực tế mỗi bước:
  1. LTX-2 (19B, "mạnh nhất") - đo THẬT: 55 phút/4 giây video, peak memory 36.35GB (VƯỢT CẢ
     RAM vật lý) - CHẠY ĐƯỢC nhưng bạn đánh giá "quá chậm và không phù hợp".
  2. Wan2.2 T2V-14B, quantize 4-bit + 10 steps - nhẹ hơn LTX-2 nhiều lần LÚC CHẠY, nhưng
     KHÔNG có bản MLX pre-converted sẵn, phải tự convert từ checkpoint PyTorch gốc. Bước
     convert T5 text-encoder (11GB .pth) liên tục bị `zsh: killed` (OOM) trên máy bạn.
  3. Tìm trên GitHub bản Wan2.2 pre-converted giống LTX-2: KHÔNG có bản nào hoạt động (2 fork
     tìm được đều tự ghi "Failed attempt"). Tìm được `sb1992/mlx-umt5` (T5 pre-converted riêng
     lẻ) và thử ghép vào - nhưng đây là 2 package độc lập chưa verify chạy chung (giữ làm
     phương án dự phòng ở mục 5).
  4. **Hiện tại (default): `SceneWorks/wan2.2-t2v-a14b-mlx`** - bạn tự tìm thấy repo này trên
     HuggingFace, bản MLX pre-converted ĐẦY ĐỦ (transformer + T5 + VAE, toàn `.safetensors`,
     không file `.pth` nào) - không cần torch, không cần ghép 2 package độc lập nữa. Đánh đổi:
     tải về nặng hơn (209GB, bf16 dense). **⚠️ CHƯA VERIFY TRÊN PHẦN CỨNG THẬT** nhưng rủi ro
     thấp hơn hẳn hướng ghép mlx-umt5 vì toàn bộ pipeline vẫn là code gốc mlx-video. Làm theo
     mục 2 dưới đây và BÁO LẠI kết quả (thành công hay lỗi gì) để mình biết hướng tiếp theo.

Dù dùng model nào, **AI video local vẫn chậm hơn nhiều so với ảnh tĩnh** - chỉ nên dùng cho số
ít cảnh quan trọng nhất (đúng chiến lược gốc mục 11: 80-90% ảnh+2D, 5-15% AI video local, 2-5%
cloud), không dùng đại trà cho mọi cảnh trong 1 video dài.

**Dung lượng tham khảo** (để tính trước dung lượng ổ đĩa cần): Z-Image Turbo ~5.5GB, Qwen
Image ~54GB, kho giọng Piper/NGHI-TTS ~63.5MB MỖI giọng (mục 3a, khuyến nghị - nhẹ nhất trong
cả tài liệu này), F5-TTS-Vietnamese-ViVoice ~vài GB (checkpoint + vocab, mục 3b), LLM viết
kịch bản Qwen3-32B-4bit ~18.4GB (mục 3c, default - đổi HISTORY_AI_MLXLM_MODEL sang
Qwen3-14B-4bit ~8GB hoặc Qwen3-4B-4bit ~2.4GB nếu máy chậm/hết RAM), LTX-2-distilled
~101GB (KHÔNG dùng bản gốc `Lightricks/LTX-2` ~293GB - đó là bản PyTorch chưa convert, tải về sẽ
lỗi), **`SceneWorks/wan2.2-t2v-a14b-mlx` (default hiện tại, chỉ còn tham khảo)
~209GB** (bf16 dense, tự quantize xuống ~8GB sau bước `--quantize-only`, T5+VAE giữ nguyên
~15GB). Phương án dự phòng (mục 5): Wan2.2-T2V-A14B checkpoint gốc ~126GB (bỏ qua T5 11GB
trong đó còn ~115GB) + T5 pre-converted mlx-umt5 (int8) ~6.3GB.

Yêu cầu chung: macOS, chip Apple Silicon, Python >= 3.11, ít nhất ~60GB dung lượng trống.

---

## 0. Cài Python đúng cách (bỏ qua nếu đã xong)

macOS không có sẵn `python`/`pip`. Cách sạch nhất — dùng Homebrew:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

Chạy xong, làm đúng 3 dòng "Next steps" mà lệnh trên in ra (bắt buộc, nếu không `brew` sẽ báo
"command not found" ở bước sau):

```bash
echo >> ~/.zprofile
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/opt/homebrew/bin/brew shellenv)"
```

Rồi cài Python:

```bash
brew install python uv
python3 --version
```

**Lưu ý về môi trường ảo**: nếu dùng `uv venv` để tạo venv riêng, PHẢI thêm cờ `--seed` (mặc
định `uv venv` KHÔNG cài `pip` vào venv, sẽ báo lỗi "command not found: pip" dù venv đã
activate đúng):

```bash
uv venv --python 3.12 --seed ~/mlx-env
source ~/mlx-env/bin/activate
```

---

## 1. Sinh ảnh — mflux, model Z-Image Turbo (6B, pre-quantized 4-bit)

Repo: https://github.com/filipstrand/mflux

### Cài đặt

```bash
uv tool install --upgrade mflux
which mflux-generate-z-image-turbo
```

### Đăng nhập HuggingFace (nếu model bạn dùng là gated repo)

```bash
uv tool install --upgrade huggingface_hub
hf auth login
```
(Cần tài khoản free tại https://huggingface.co/join, và token tạo tại
https://huggingface.co/settings/tokens, quyền Read.)

### Test sinh 1 ảnh thật

```bash
mflux-generate-z-image-turbo \
  --model filipstrand/Z-Image-Turbo-mflux-4bit \
  --prompt "Ancient Vietnamese warrior queen Trung Trac raising a flag, flat historical cartoon style, 40 AD, historically accurate clothing and weapons" \
  --width 1280 --height 720 \
  --steps 9 --seed 42 \
  --output test_zimage.png
```

`HistoryAIStudio` tự gọi đúng lệnh này qua `MLXImageProvider`
(`apps/backend/app/services/image_service.py`) khi chạy backend trên máy này.

---

## 2. Sinh video — Wan2.2 T2V-14B, model pre-converted từ SceneWorks (không cần torch)

Repo: https://github.com/Blaizzy/mlx-video (engine) +
https://huggingface.co/SceneWorks/wan2.2-t2v-a14b-mlx (model đã convert sẵn)

Bạn tự tìm thấy repo này trên HuggingFace - đây là bản MLX pre-converted ĐẦY ĐỦ cho Wan2.2
T2V-14B (transformer + T5 encoder + VAE, toàn bộ đã là `.safetensors`, KHÔNG có file `.pth`
nào), do SceneWorks convert sẵn và đăng công khai (Apache-2.0, kế thừa từ Wan-AI gốc). So với
hướng ghép `mlx-umt5` đã thử trước đó, hướng này AN TOÀN HƠN vì không cần torch ở bước nào và
không phải ghép 2 package độc lập - toàn bộ pipeline vẫn là code gốc của mlx-video. Đánh đổi:
tải về nặng hơn (**209GB**, bf16 dense, chưa quantize) so với ~115GB của hướng checkpoint gốc.

⚠️ Vẫn CHƯA được verify trên phần cứng thật (mình không có Mac để test) - hãy chạy thử 1 video
sau khi làm xong các bước dưới và báo lại kết quả.

### Bước 0: Cài package (không cần torch)

```bash
pip install git+https://github.com/Blaizzy/mlx-video.git
pip install "huggingface_hub[hf_xet]"
python3 -c "import mlx_video; print('OK')"
```

### Bước 1: Tải model đã convert sẵn (209GB, chỉ tải 1 lần)

```bash
hf download SceneWorks/wan2.2-t2v-a14b-mlx --local-dir ./wan2.2-t2v-a14b-mlx
```

### Bước 2: Quantize riêng 2 file transformer xuống 4-bit (T5 + VAE giữ nguyên, copy y nguyên)

Đây là bước duy nhất cần chạy cục bộ - hoàn toàn không đụng tới torch (`--quantize-only` chỉ
nạp lại các file `.safetensors` đã có sẵn rồi nén bằng chính MLX, không có bước load PyTorch
nào cả, nên không có rủi ro OOM như hướng tự convert từ checkpoint gốc trước đây):

```bash
python -m mlx_video.models.wan_2.convert \
    --checkpoint-dir ./wan2.2-t2v-a14b-mlx \
    --output-dir ./Wan2.2-T2V-A14B-MLX-Q4 \
    --quantize-only --bits 4 --group-size 64
```

### Bước 3: Set biến môi trường để app tự tìm thấy model

```bash
export HISTORY_AI_WAN_MODEL_DIR="$(pwd)/Wan2.2-T2V-A14B-MLX-Q4"
```

(Thêm dòng này vào `~/.zshrc` để không phải set lại mỗi lần mở terminal mới.)

### Test sinh 1 video thật

```bash
python -m mlx_video.models.wan_2.generate \
    --model-dir "$HISTORY_AI_WAN_MODEL_DIR" \
    --prompt "Vietnamese rebel army marching with flags, cinematic, historical, 40 AD" \
    --width 832 --height 480 \
    --num-frames 41 \
    --steps 10 \
    --seed 42 \
    --output-path test_wan.mp4
```

(`--steps 10` là mẹo tăng tốc chính thức từ README mlx-video cho model 14B với scheduler
`unipc` mặc định - "tăng tốc đáng kể, giảm chất lượng không nhiều".)

`HistoryAIStudio` tự gọi đúng lệnh này qua `LocalMLXVideoProvider`
(`apps/backend/app/services/ai_video_service.py`) khi set đúng biến môi trường
`HISTORY_AI_WAN_MODEL_DIR` ở Bước 3.

**Nếu lỗi hoặc quá chậm**: gửi lại nguyên văn output terminal. Nếu 209GB tải về không khả thi
(mạng chậm/ổ đĩa hạn chế), xem mục 5 bên dưới - phương án nhẹ hơn về tải nhưng phức tạp hơn về
cài đặt (ghép T5 pre-converted riêng từ package mlx-umt5).

**Lưu ý khi test qua API (không phải CLI trực tiếp)**: nếu dùng `uvicorn --reload`, ĐỪNG sửa
file code trong lúc 1 request sinh video đang chạy - `--reload` sẽ tự khởi động lại server và
huỷ ngang request đang xử lý (dù tiến trình model có thể vẫn chạy ngầm, không có cách nhận lại
kết quả qua HTTP nữa). Nên tắt `--reload` khi test sinh video thật, hoặc test trực tiếp qua CLI
như trên trước, sau đó mới test qua API.

---

### Thời gian THẬT đã đo trên máy M4 Max (LTX-2, để tham khảo - KHÔNG phải model default hiện tại)

Video 97 khung hình (~4 giây, 768x512, pipeline distilled, model prince-canuma/LTX-2-distilled,
19B): **55 phút 19 giây** (34.22 giây/khung hình), peak memory 36.35GB (vượt RAM vật lý, phải
dùng swap). Bạn đánh giá mức này "quá chậm và không phù hợp". CHƯA có số đo thật cho tổ hợp
Wan2.2 + T5 ghép ở mục 2 - cần tự test và báo lại.

---

## 3. Sinh giọng đọc — 2 lựa chọn giọng Việt thật

### 3a. Piper + kho giọng NGHI-TTS (KHUYẾN NGHỊ - dễ setup nhất, chạy CPU, không cần MLX)

Engine: https://github.com/OHF-Voice/piper1-gpl (GPL) + kho hơn 20 giọng Việt fine-tune sẵn
từ dự án https://github.com/nghimestudio/nghitts, weights tại
https://huggingface.co/doof-ferb/nghitts-copy/tree/main/piper-tts (mỗi giọng 1 file `.onnx`
~63.5MB + 1 file `config.json` dùng chung). Đây là model **preset-voice bình thường** (chọn
tên giọng có sẵn, giống hệt cách chọn voice của `say`) - KHÔNG cần chuẩn bị audio mẫu như
F5-TTS ở mục 3b, và chạy CPU thuần nên rất nhanh (không cần đợi model AI nặng nào cả).

#### Bước 0: Cài package

```bash
pip install piper-tts
python3 -c "import piper; print('OK')"
```

#### Bước 1: Tải kho giọng NGHI-TTS

```bash
mkdir -p ~/nghitts-voices && cd ~/nghitts-voices
hf download doof-ferb/nghitts-copy --include "piper-tts/*" --local-dir .
mv piper-tts/* . && rmdir piper-tts
export HISTORY_AI_PIPER_DATA_DIR="$(pwd)"
echo 'export HISTORY_AI_PIPER_DATA_DIR="'$(pwd)'"' >> ~/.zshrc
ls *.onnx   # sẽ thấy banmai.onnx, deepman3909.onnx, mytam2794.onnx, ngocngan3701.onnx, v.v.
```

#### Bước 1b: BẮT BUỘC - nhân bản config.json cho từng giọng

Đây là lỗi ĐÃ GẶP THẬT lúc test, phải làm bước này nếu không sẽ lỗi
`FileNotFoundError: ... banmai.onnx.json`: kho NGHI-TTS chỉ có **1 file `config.json` dùng
chung** cho mọi giọng, nhưng Piper lại đòi **mỗi giọng 1 file cấu hình riêng** tên
`<tên-giọng>.onnx.json`. Chạy đúng 1 dòng sau để nhân bản:

```bash
cd ~/nghitts-voices && for f in *.onnx; do cp config.json "${f}.json"; done && ls *.onnx.json | wc -l
```

(Kết quả in ra phải bằng số file `.onnx`, tức 25.)

#### Test sinh giọng thật

```bash
python3 -m piper -m banmai -f test_piper.wav --data-dir "$HISTORY_AI_PIPER_DATA_DIR" \
    --sentence-silence 0.2 -- 'Vào năm 40 sau Công nguyên, Trưng Trắc và Trưng Nhị phất cờ khởi nghĩa.'
```

Đổi `banmai` thành tên giọng khác (khớp tên file `.onnx`, không kèm đuôi) để nghe thử giọng
khác - vd `deepman3909` (nam), `ngocngan3701`, `mytam2794`, `tranthanh3870`...

`HistoryAIStudio` tự gọi đúng lệnh này qua `LocalPiperTTSProvider`
(`apps/backend/app/services/tts_service.py`) - trường `narrator_voice` của Project chính là
tên giọng. Chọn giọng ngay trong app ở **tab Dashboard** (dropdown "Giọng người kể chuyện",
đọc danh sách thật từ `GET /voices` và lưu qua `PATCH /projects/{id}`), không cần sửa DB tay.
Đây là provider được thử ĐẦU TIÊN trong `render_scene_full` (xem mục 4).

---

### 3b. F5-TTS-Vietnamese (voice cloning - dùng khi cần 1 giọng cụ thể ngoài kho Piper)

Repo: https://github.com/SWivid/F5-TTS (MIT) + checkpoint cộng đồng
https://huggingface.co/hynt/F5-TTS-Vietnamese-ViVoice

Khác cơ chế với Piper ở mục 3a: F5-TTS là model **voice cloning** (zero-shot) - không chọn
"tên giọng" có sẵn, mà nhân bản giọng từ 1 file audio mẫu do bạn cung cấp. Bước chuẩn bị quan
trọng nhất là **chọn/ghi đúng 1 đoạn audio mẫu** - đây sẽ là "giọng người kể chuyện" xuyên
suốt cả video. Chỉ cần làm mục này nếu kho giọng Piper ở 3a không có giọng bạn muốn.

#### Bước 0: Cài package

```bash
pip install git+https://github.com/SWivid/F5-TTS.git
which f5-tts_infer-cli
```

#### Bước 1: Chuẩn bị audio mẫu (ref_audio) + transcript (ref_text)

Ghi hoặc chọn 1 file audio ~5-12 giây, giọng rõ ràng, có khoảng lặng ngắn (~1 giây) ở cuối
câu (tránh cắt giữa từ - khuyến nghị chính thức từ F5-TTS). Gõ lại CHÍNH XÁC nội dung đã nói
trong file đó - transcript sai sẽ làm giọng sinh ra bị lệch/nhiễu.

```bash
export HISTORY_AI_F5TTS_REF_AUDIO="$(pwd)/narrator_ref.wav"
export HISTORY_AI_F5TTS_REF_TEXT="Đây là đoạn văn mẫu tôi vừa đọc để làm giọng người kể chuyện."
```

#### Bước 2: Tải checkpoint tiếng Việt

```bash
hf download hynt/F5-TTS-Vietnamese-ViVoice --local-dir ./F5-TTS-Vietnamese-ViVoice
export HISTORY_AI_F5TTS_CKPT="$(pwd)/F5-TTS-Vietnamese-ViVoice/model_last.pt"
export HISTORY_AI_F5TTS_VOCAB="$(pwd)/F5-TTS-Vietnamese-ViVoice/vocab.txt"
```

(Thêm cả 4 dòng `export` ở Bước 1+2 vào `~/.zshrc` để không phải set lại mỗi lần mở terminal
mới.)

#### Test sinh giọng thật

```bash
f5-tts_infer-cli \
    --model F5TTS_Base \
    --ref_audio "$HISTORY_AI_F5TTS_REF_AUDIO" \
    --ref_text "$HISTORY_AI_F5TTS_REF_TEXT" \
    --gen_text "Vào năm 40 sau Công nguyên, Trưng Trắc và Trưng Nhị phất cờ khởi nghĩa." \
    --vocab_file "$HISTORY_AI_F5TTS_VOCAB" \
    --ckpt_file "$HISTORY_AI_F5TTS_CKPT" \
    --vocoder_name vocos \
    --output_dir . \
    --output_file test_f5tts.wav
```

`HistoryAIStudio` tự gọi đúng lệnh này qua `LocalF5TTSVietnameseProvider`
(`apps/backend/app/services/tts_service.py`) khi render scene đầy đủ, chỉ thử SAU khi Piper
(mục 3a) không dùng được - tự động fallback về giọng `say` (chỉ để không bị trắng audio) nếu
cả 2 đều chưa cấu hình/lỗi, xem field `tts_provider_used` trong response API
`/render/scene/{id}/full` để biết giọng nào thực sự chạy.

---

## 3c. Viết kịch bản bằng LLM local — mlx-lm

Repo: https://github.com/ml-explore/mlx-lm

Trước bản này, "Generate Outline" chỉ chia đều thời lượng thành "Chapter 1/2/3..." và
"Draft narration" chỉ ghép nguyên văn các claim lại với nhau - không có văn phong, không phải
LLM thật viết. Bản này thêm `LocalMLXLMWriter` (`apps/backend/app/services/script_generator.py`)
- gọi 1 LLM chạy local qua mlx-lm để viết tên chương + lời dẫn thật, CHỈ dựa trên các claim đã
có nguồn (được dặn rõ trong prompt: không bịa thêm chi tiết ngoài claim).

mlx-lm đã có sẵn trong venv của bạn (là dependency của mlx-vlm/mlx-video đã cài ở mục 2) - có
thể không cần cài lại, cứ chạy thẳng bước Test bên dưới trước.

> ⚠️ **Model mặc định hiện tại: `mlx-community/Qwen3-32B-4bit` (~18.4GB tải về, ~18.4GB RAM
> lúc chạy)** - đã kiểm tra máy bạn KHÔNG có sẵn model này ở bất kỳ đâu (không phải trong HF
> cache, không phải trong thư mục LM Studio - model duy nhất từng thấy là `Qwen3-0.6B-GGUF`,
> quá nhỏ và sai định dạng, mlx-lm không đọc GGUF được). Đây là lựa chọn BẠN TỰ CHỌN sau khi
> đã cân nhắc đánh đổi: chiếm hơn nửa RAM 32GB, có rủi ro chậm/swap giống Wan2.2 T2V-14B và
> Qwen Image 20B trước đây NẾU chạy cùng lúc với tác vụ nặng khác (sinh ảnh/giọng đọc). Rủi
> ro thấp hơn 2 trường hợp kia vì script writer chỉ chạy khi bấm nút, không chạy nền liên
> tục. Nếu thấy chậm/máy nóng/báo lỗi hết RAM khi test, đổi ngay qua model nhẹ hơn ở Bước 1.

### Bước 0: Cài package (nếu `import mlx_lm` báo lỗi)

```bash
pip install mlx-lm
python3 -c "import mlx_lm; print('OK')"
```

### Bước 1: (không bắt buộc) đổi model nếu máy chậm/hết RAM

Mặc định `mlx-community/Qwen3-32B-4bit` (~18.4GB, tự tải lần đầu chạy). Nếu chậm hoặc máy
báo lỗi hết RAM, đổi sang bản nhẹ hơn:

```bash
export HISTORY_AI_MLXLM_MODEL="mlx-community/Qwen3-14B-4bit"   # ~8GB, cân bằng tốt cho máy 32GB
echo 'export HISTORY_AI_MLXLM_MODEL="mlx-community/Qwen3-14B-4bit"' >> ~/.zshrc
```

(Nhẹ hơn nữa nếu vẫn chậm: `mlx-community/Qwen3-4B-4bit`, ~2.4GB.)

### Test viết outline thật (qua Python, không có CLI riêng)

```bash
python3 -c "
from mlx_lm import load, generate
model, tokenizer = load('mlx-community/Qwen3-32B-4bit')
messages = [{'role': 'user', 'content': 'Viết 1 câu chào bằng tiếng Việt.'}]
prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
print(generate(model, tokenizer, prompt=prompt, max_tokens=50, verbose=False))
"
```

Nếu dòng trên in ra 1 câu tiếng Việt hợp lý (không lỗi), `HistoryAIStudio` sẽ tự dùng được
`LocalMLXLMWriter` qua 2 nút **Generate Outline** / **Draft narration từ claims** ở tab
**Script Editor**. Model chỉ tải/nạp 1 lần cho cả phiên chạy backend (không tải lại mỗi lần
bấm nút) - lần bấm đầu tiên sẽ chậm hơn các lần sau vì phải load model vào RAM.

⚠️ CHƯA verify chạy thực tế ở đây (giống mọi provider MLX khác trong tài liệu này - sandbox
dev không có Apple Silicon) - hãy thử trên máy Mac thật và báo lại kết quả. Nếu lỗi hoặc trả
JSON sai định dạng, app sẽ TỰ ĐỘNG rơi về outline/narration cơ học cũ (field `provider_used`
trong response API, hoặc dòng chữ "nguồn: stub" cạnh nút ở Script Editor, sẽ cho biết điều
này) - không bao giờ làm vỡ luồng viết kịch bản.

**Giảm rủi ro RAM của model 18.4GB**: model chỉ nạp vào RAM lúc bấm nút lần đầu (không nạp
sẵn lúc mở app), và tự động được giải phóng ngay khi bạn chuyển sang sinh ảnh scene (tab
Timeline/Render gọi `use_model(IMAGE_MODEL)`, tự trigger giải phóng LLM trước khi sinh ảnh -
xem `model_lifecycle.py`). Muốn kiểm tra/giải phóng thủ công bất kỳ lúc nào: mở tab
**Dashboard**, panel **Model Manager** ở cuối trang hiện model nào đang giữ RAM + nút "Giải
phóng RAM".

---

## 4. Chạy thử pipeline thật trong app

Sau khi cài xong các mục trên, chạy backend bình thường (`uvicorn app.main:app`, KHÔNG dùng
`--reload` khi test sinh video như lưu ý ở mục 2) rồi gọi API render scene như thường —
`MLXImageProvider`/`LocalPiperTTSProvider`/`LocalF5TTSVietnameseProvider`/`LocalMLXVideoProvider`/
`LocalMLXLMWriter` sẽ tự được ưu tiên dùng trước, tự động fallback về placeholder/giọng
preview/khung outline cơ học nếu có lỗi (xem field `attempts`/`tts_provider_used`/`provider_used`
trong response API để biết provider nào thực sự chạy).

---

## 5. Các lựa chọn khác (nếu muốn đổi mức chất lượng/tốc độ)

**Ảnh - Qwen Image (20B, mạnh nhất mflux hỗ trợ)**: đã đo THẬT là ~40 phút/ảnh trên RAM
32-36GB - chỉ nên thử nếu chấp nhận tốc độ này, hoặc máy có 64GB+ RAM:
```python
from app.services.image_service import DEFAULT_NEGATIVE_PROMPT
MLXImageProvider(
    command="mflux-generate-qwen", model=None, steps=30, quantize=8,
    negative_prompt=DEFAULT_NEGATIVE_PROMPT,
)
```

**Video - nhẹ hơn nữa (nếu 14B vẫn chậm) - Wan2.2 TI2V-5B:**
```python
LocalMLXVideoProvider(model_dir="/path/to/Wan2.2-TI2V-5B-MLX", width=832, height=480)
```
(cần convert riêng theo checkpoint `Wan-AI/Wan2.2-TI2V-5B`, cùng mẹo bỏ qua T5 gốc + ghép
mlx-umt5 ở mục 2 - TI2V-5B dùng chung 1 file T5 UMT5-XXL với mọi bản Wan khác.)

**Video - tải nhẹ hơn (nếu 209GB của mục 2 không khả thi) - ghép T5 pre-converted từ mlx-umt5**:
thay vì tải nguyên bản SceneWorks, tự tải checkpoint gốc (bỏ qua file T5 11GB) rồi ghép T5 từ
package riêng `sb1992/mlx-umt5` - nhẹ hơn nhiều (~115GB tải + ~14GB giữ lại so với 209GB), NHƯNG
rủi ro cao hơn (2 package độc lập, chưa verify tương thích 100%, cần cài thêm `torch` cho bước
convert VAE nhỏ):
```bash
pip install git+https://github.com/sb1992/mlx-umt5.git
hf download Wan-AI/Wan2.2-T2V-A14B --exclude "models_t5_umt5-xxl-enc-bf16.pth" --local-dir ./Wan2.2-T2V-A14B
python -m mlx_video.models.wan_2.convert --checkpoint-dir ./Wan2.2-T2V-A14B --output-dir ./Wan2.2-T2V-A14B-MLX-Q4 --quantize --bits 4 --group-size 64
hf download shraey/umt5-xxl-mlx --include "int8/*" tokenizer.json tokenizer_config.json special_tokens_map.json spiece.model --local-dir ./umt5-xxl-mlx-weights
cd apps/backend
python scripts/wan22_patched_generate.py --model-dir ./Wan2.2-T2V-A14B-MLX-Q4 --prompt "..." --width 832 --height 480 --num-frames 41 --steps 10 --umt5-repo ./umt5-xxl-mlx-weights --output-path test_wan.mp4
```
(Script `apps/backend/scripts/wan22_patched_generate.py` đã có sẵn trong repo, xem docstring
đầy đủ trong file đó về cách nó hoạt động và các rủi ro chưa verify.)

**Video - quay lại LTX-2 (nếu cả 2 hướng Wan2.2 ở trên đều lỗi hoặc chất lượng kém)**: LTX-2
là lựa chọn DUY NHẤT đã verify chạy trọn vẹn (chỉ chậm, ~14 phút/giây video), không cần code
mới - gọi thẳng `mlx_video.models.ltx_2.generate` qua subprocess (xem lịch sử code trong git,
hoặc hỏi lại để mình khôi phục class LTX-2 provider cũ - đã có sẵn, chỉ cần đổi lại):
```bash
python -m mlx_video.models.ltx_2.generate \
    --prompt "..." --pipeline distilled \
    --model-repo prince-canuma/LTX-2-distilled \
    --width 768 --height 512 --num-frames 97 --fps 24 \
    --output-path test_ltx2.mp4
```

**Video - mạnh hơn (nếu 14B chạy nhanh, muốn thử LTX-2 lại):**
```python
# Cần viết lại provider để gọi mlx_video.models.ltx_2.generate - xem lịch sử code trong git
# hoặc hỏi lại để mình khôi phục provider LTX-2 (đã có sẵn, chỉ cần đổi lại).
```

---

## 6. Nếu gặp lỗi

Gửi lại nguyên văn:
- Lệnh bạn đã chạy
- Toàn bộ output/error trong terminal
- `python3 --version` và `uname -m` (để biết có đúng Apple Silicon arm64 không)

để debug tiếp cùng nhau.
