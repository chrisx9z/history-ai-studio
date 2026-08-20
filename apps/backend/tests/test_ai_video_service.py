"""Chạy: pytest tests/test_ai_video_service.py"""
import pytest

from app.services.ai_video_service import CloudVideoProvider, LocalMLXVideoProvider, MockVideoProvider
from app.services.render_service import get_audio_duration_sec


def test_mock_provider_generates_real_video(tmp_path):
    provider = MockVideoProvider()
    out = tmp_path / "out.mp4"
    provider.generate("smoke", 1.5, out)
    assert out.exists()
    assert abs(get_audio_duration_sec(out) - 1.5) < 0.3


def test_mock_provider_should_fail_raises(tmp_path):
    provider = MockVideoProvider(should_fail=True)
    with pytest.raises(RuntimeError):
        provider.generate("x", 1.0, tmp_path / "x.mp4")


def test_local_mlx_provider_raises_clear_error_when_package_missing(tmp_path):
    """Regression: trước đây generate() luôn raise NotImplementedError bất kể môi trường.
    Giờ đã gọi CLI thật (mlx_video.models.wan_2.generate) - trong sandbox test này (Linux,
    không cài mlx-video) phải raise RuntimeError với thông báo cài đặt rõ ràng, không phải
    lỗi import mập mờ hay crash khác."""
    with pytest.raises(RuntimeError, match="mlx-video|mlx_video"):
        LocalMLXVideoProvider(model_dir="/tmp/fake-wan-model").generate("x", 1.0, tmp_path / "x.mp4")


def test_local_mlx_provider_raises_clear_error_when_model_dir_missing(tmp_path):
    """Nếu chưa set model_dir (constructor) lẫn HISTORY_AI_WAN_MODEL_DIR (env var), phải báo
    lỗi rõ ràng NGAY (trước khi gọi subprocess), không phải lỗi mập mờ từ script con. Test
    này tự patch find_spec thủ công (không dùng fixture monkeypatch) để giả lập môi trường
    ĐÃ cài mlx-video, nhằm đi tới đúng nhánh check model_dir."""
    import os

    import app.services.ai_video_service as svc

    original_find_spec = svc.importlib.util.find_spec
    original_env = os.environ.pop("HISTORY_AI_WAN_MODEL_DIR", None)
    try:
        svc.importlib.util.find_spec = lambda name: object()
        with pytest.raises(RuntimeError, match="model_dir|HISTORY_AI_WAN_MODEL_DIR"):
            LocalMLXVideoProvider().generate("x", 1.0, tmp_path / "x.mp4")
    finally:
        svc.importlib.util.find_spec = original_find_spec
        if original_env is not None:
            os.environ["HISTORY_AI_WAN_MODEL_DIR"] = original_env


def test_num_frames_for_duration_satisfies_4n_plus_1():
    from app.services.ai_video_service import _num_frames_for_duration

    for duration in [0.5, 1.0, 2.5, 5.0, 10.0]:
        n = _num_frames_for_duration(duration)
        assert (n - 1) % 4 == 0
        assert n >= 5


def test_cloud_provider_not_implemented(tmp_path):
    with pytest.raises(NotImplementedError):
        CloudVideoProvider().generate("x", 1.0, tmp_path / "x.mp4")
