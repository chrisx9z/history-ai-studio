"""Chạy Wan2.2 T2V-14B (mlx-video) nhưng THAY bước load+encode T5 text-encoder
bằng bản pre-converted, pre-quantized sẵn từ package `mlx-umt5`
(https://github.com/sb1992/mlx-umt5, weights tại shraey/umt5-xxl-mlx).

TẠI SAO SCRIPT NÀY TỒN TẠI (đọc trước khi sửa/xoá):

mlx-video tự convert T5 encoder (UMT5-XXL) từ file .pth gốc 11GB bằng cách:
    state_dict = torch.load(path, ...)
    np_val = value.detach().float().numpy()   # ép fp32 cho MỌI tensor
=> tạo ra transient ~22GB fp32 trong RAM (xem mlx_video/models/wan_2/convert.py,
hàm load_torch_weights). Đây CHÍNH XÁC là bước bị `zsh: killed` (OOM) khi test
thật trên máy Mac M4 Max 32-36GB RAM, dù đã `sudo purge` + đóng hết app khác.

Giải pháp: bỏ hẳn bước convert T5 (không cần tải file .pth 11GB đó luôn - xem
docs/OPEN_SOURCE_MODELS_SETUP.md mục "tải checkpoint KHÔNG kèm T5"), rồi thay
`load_t5_encoder`/`encode_text` của mlx-video bằng bản của mlx-umt5 - vốn đã
pre-quantized int8 sẵn (~6.3GB, peak nạp ~7GB, KHÔNG có transient fp32 nào cả,
vì file precast đã đúng dtype đích - xem README mlx-umt5).

QUAN TRỌNG - CHƯA ĐƯỢC VERIFY TRÊN PHẦN CỨNG THẬT: mlx-video và mlx-umt5 là 2
package độc lập, viết lại UMT5-XXL từ đầu bằng MLX riêng biệt (không dùng
chung code). Về lý thuyết compatible vì cùng convert từ google/umt5-xxl, và cả
2 đều tự nhận đã parity-check với torch-fp32 gốc (cosine > 0.998). Nhưng CHƯA
ai (kể cả mình) thực sự chạy tổ hợp này để xác nhận: (1) tokenizer 2 bên có
khớp preprocessing 100% không (mlx-video dùng thêm bước `_clean_text` - ftfy +
html unescape - cho negative prompt tiếng Trung, mlx-umt5 cũng có `clean_prompt`
tương tự nhưng KHÔNG tự động áp dụng), (2) chất lượng video sinh ra có giảm
đáng kể không so với dùng đúng T5 gốc của mlx-video. Nếu chạy lỗi shape/dtype
hoặc video ra hình nhiễu bất thường, đó là dấu hiệu 2 bên không khớp - báo lại
để quay về hướng khác (cloud API hoặc giới hạn LTX-2 cho vài cảnh).

Cách dùng (giống hệt flag của `python -m mlx_video.models.wan_2.generate`,
xem --help), CHỈ THÊM 2 flag mới:
    --umt5-repo shraey/umt5-xxl-mlx   (mặc định, HF repo hoặc thư mục local)
    --umt5-variant int8               (mặc định "int8", hoặc "bf16")
"""
from __future__ import annotations

import argparse
import sys


def _patched_load_t5_encoder(umt5_repo: str, umt5_variant: str):
    """Thay cho mlx_video.models.wan_2.utils.load_t5_encoder - không đọc
    t5_encoder.safetensors nữa (file này có thể không hề tồn tại, vì ta bỏ
    qua bước convert T5 của mlx-video), mà nạp thẳng bản pre-converted của
    mlx-umt5."""
    from mlx_umt5 import from_pretrained

    print(f"[wan22_patched] Nạp T5 (mlx-umt5) từ {umt5_repo!r} variant={umt5_variant!r} "
          f"- KHÔNG convert lại, không có transient fp32.")
    return from_pretrained(umt5_repo, variant=umt5_variant)


def _patched_encode_text(encoder, tokenizer, prompt: str, text_len: int = 512):
    """Thay cho mlx_video.models.wan_2.utils.encode_text - dùng mlx_umt5.encode()
    thay vì forward pass thủ công qua T5Encoder của mlx-video. Trả về đúng dạng
    [seq_len, dim] fp32 mà generate_video() kỳ vọng (xem docstring encode_text
    gốc: "Return only non-padding tokens")."""
    import mlx.core as mx
    from mlx_umt5 import encode as umt5_encode

    embeds, masks = umt5_encode(encoder, [prompt])
    emb = embeds[0]
    mask = masks[0]
    if emb.ndim == 3:
        emb = emb[0]
    if hasattr(mask, "ndim") and mask.ndim == 2:
        mask = mask[0]
    seq_len = int(mx.array(mask).astype(mx.int32).sum().item())
    seq_len = min(seq_len, text_len)
    return mx.array(emb).astype(mx.float32)[:seq_len]


def main() -> None:
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--umt5-repo", type=str, default="shraey/umt5-xxl-mlx")
    pre.add_argument("--umt5-variant", type=str, default="int8", choices=["int8", "bf16"])
    known, remaining = pre.parse_known_args()

    try:
        import mlx_umt5  # noqa: F401
    except ImportError:
        print(
            "Chưa cài mlx-umt5. Cài bằng: "
            "`pip install git+https://github.com/sb1992/mlx-umt5.git`",
            file=sys.stderr,
        )
        raise SystemExit(1)

    try:
        import mlx_video.models.wan_2.generate as gen_mod
    except ImportError:
        print(
            "Chưa cài mlx-video. Cài bằng: "
            "`pip install git+https://github.com/Blaizzy/mlx-video.git`",
            file=sys.stderr,
        )
        raise SystemExit(1)

    # Monkeypatch đúng 2 hàm T5 trong module generate (đã được import theo tên
    # vào namespace của generate.py qua `from ...utils import load_t5_encoder,
    # encode_text`, nên patch tại đây là đủ, không cần sửa utils.py gốc).
    gen_mod.load_t5_encoder = lambda model_path, config: _patched_load_t5_encoder(
        known.umt5_repo, known.umt5_variant
    )
    gen_mod.encode_text = _patched_encode_text

    sys.argv = [sys.argv[0]] + remaining
    gen_mod.main()


if __name__ == "__main__":
    main()
