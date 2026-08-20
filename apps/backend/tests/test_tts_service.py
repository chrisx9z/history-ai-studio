"""Chạy: pytest tests/test_tts_service.py

Trong sandbox dev (Linux, không cài piper-tts/f5-tts, không phải macOS) cả 3 provider local
(Piper, F5-TTS, `say`) LUÔN raise RuntimeError - đây là hành vi ĐÚNG cần test (không phải giả
lập/mock), để đảm bảo generate_narration_with_fallback() không bao giờ crash pipeline mà
luôn trả về lỗi rõ ràng qua field `attempts`.
"""
import os

import pytest

from app.services.tts_service import (
    CloudTTS,
    LocalF5TTSVietnameseProvider,
    LocalPiperTTSProvider,
    LocalPreviewTTS,
    generate_narration_with_fallback,
)


def test_piper_raises_clear_error_when_package_missing(tmp_path):
    """Regression: đảm bảo lỗi thiếu piper-tts là RuntimeError có thông báo cài đặt rõ ràng,
    không phải ModuleNotFoundError mập mờ."""
    provider = LocalPiperTTSProvider(data_dir=str(tmp_path))
    with pytest.raises(RuntimeError, match="[Pp]iper"):
        provider.synthesize("xin chào Việt Nam", "default", tmp_path / "out.wav")


def test_piper_raises_clear_error_when_data_dir_missing(tmp_path):
    """Nếu đã "cài" (giả lập find spec) nhưng chưa cấu hình data_dir, phải báo lỗi rõ ràng
    NGAY trước khi gọi subprocess. Tự patch importlib.util.find_spec thủ công (không dùng
    fixture monkeypatch) để giả lập môi trường ĐÃ cài."""
    import app.services.tts_service as svc

    original_find_spec = svc.importlib.util.find_spec
    original_env = os.environ.pop("HISTORY_AI_PIPER_DATA_DIR", None)
    try:
        svc.importlib.util.find_spec = lambda name: object()
        provider = LocalPiperTTSProvider(data_dir=None)
        with pytest.raises(RuntimeError, match="data_dir|HISTORY_AI_PIPER_DATA_DIR"):
            provider.synthesize("xin chào", "default", tmp_path / "out.wav")
    finally:
        svc.importlib.util.find_spec = original_find_spec
        if original_env is not None:
            os.environ["HISTORY_AI_PIPER_DATA_DIR"] = original_env


def test_piper_list_voices_reads_onnx_filenames(tmp_path):
    (tmp_path / "banmai.onnx").write_bytes(b"fake")
    (tmp_path / "deepman3909.onnx").write_bytes(b"fake")
    (tmp_path / "config.json").write_text("{}")
    voices = LocalPiperTTSProvider.list_voices(tmp_path)
    assert voices == ["banmai", "deepman3909"]


def test_piper_list_voices_empty_dir_returns_empty_list(tmp_path):
    assert LocalPiperTTSProvider.list_voices(tmp_path / "does-not-exist") == []


def test_local_preview_tts_raises_clear_error_off_macos(tmp_path):
    provider = LocalPreviewTTS()
    with pytest.raises(RuntimeError, match="say|macOS"):
        provider.synthesize("xin chào", "default", tmp_path / "x.wav")


def test_f5tts_raises_clear_error_when_package_missing(tmp_path):
    """Regression: đảm bảo lỗi thiếu f5-tts_infer-cli là RuntimeError có thông báo cài đặt
    rõ ràng, không phải FileNotFoundError mập mờ."""
    provider = LocalF5TTSVietnameseProvider(
        ref_audio=str(tmp_path / "ref.wav"), ref_text="test", ckpt_file="x", vocab_file="y"
    )
    with pytest.raises(RuntimeError, match="f5-tts|F5-TTS"):
        provider.synthesize("xin chào Việt Nam", "default", tmp_path / "out.wav")


def test_f5tts_raises_clear_error_when_ref_audio_missing(tmp_path):
    """Nếu đã "cài" (giả lập find trong PATH) nhưng chưa cấu hình ref_audio, phải báo lỗi
    rõ ràng NGAY trước khi gọi subprocess - không phải lỗi f5-tts_infer-cli mập mờ. Tự patch
    shutil.which thủ công (không dùng fixture monkeypatch) để giả lập môi trường ĐÃ cài."""
    import app.services.tts_service as svc

    original_which = svc.shutil.which
    for key in ("HISTORY_AI_F5TTS_REF_AUDIO", "HISTORY_AI_F5TTS_REF_TEXT"):
        os.environ.pop(key, None)
    try:
        svc.shutil.which = lambda cmd: "/usr/bin/fake" if cmd == "f5-tts_infer-cli" else original_which(cmd)
        provider = LocalF5TTSVietnameseProvider(ref_audio=None, ref_text=None)
        with pytest.raises(RuntimeError, match="ref_audio"):
            provider.synthesize("xin chào", "default", tmp_path / "out.wav")
    finally:
        svc.shutil.which = original_which


def test_generate_narration_with_fallback_all_providers_fail(tmp_path):
    out = tmp_path / "scene.wav"
    result = generate_narration_with_fallback(
        "xin chào", "default", out,
        providers=[LocalPiperTTSProvider(), LocalF5TTSVietnameseProvider(), LocalPreviewTTS()],
    )
    assert result.success is False
    assert result.provider_used is None
    assert not out.exists()
    assert any("piper_nghitts" in a and "lỗi" in a for a in result.attempts)
    assert any("f5_tts_vi" in a and "lỗi" in a for a in result.attempts)
    assert any("say_preview" in a and "lỗi" in a for a in result.attempts)


def test_generate_narration_with_fallback_succeeds_with_working_provider(tmp_path):
    class AlwaysWorks:
        name = "always_works"

        def synthesize(self, text, voice, out_path):
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(b"fake wav data")
            return out_path

    out = tmp_path / "scene.wav"
    result = generate_narration_with_fallback(
        "xin chào", "default", out,
        providers=[LocalPiperTTSProvider(), LocalF5TTSVietnameseProvider(), AlwaysWorks()],
    )
    assert result.success is True
    assert result.provider_used == "always_works"
    assert out.exists()
    assert any("piper_nghitts" in a and "lỗi" in a for a in result.attempts)
    assert any("f5_tts_vi" in a and "lỗi" in a for a in result.attempts)
    assert any("always_works: OK" in a for a in result.attempts)


def test_cloud_tts_not_implemented(tmp_path):
    with pytest.raises(NotImplementedError):
        CloudTTS().synthesize("x", "default", tmp_path / "x.wav")
