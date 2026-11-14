from pathlib import Path

import pytest

from audio_mix import AudioMixError, mix_audio, validate_audio_assets


def test_audio_assets_outside_root_are_rejected(tmp_path):
    outside = tmp_path / "outside.wav"; outside.write_bytes(b"x")
    assert validate_audio_assets({"music": {"path": str(outside)}}, str(tmp_path / "approved"))


def test_mix_requires_approved_music_or_sfx(tmp_path):
    video=tmp_path/'v.mp4'; voice=tmp_path/'voice.wav'; video.write_bytes(b'x'); voice.write_bytes(b'x')
    with pytest.raises(AudioMixError, match="music/SFX"):
        mix_audio(str(video),str(voice),str(tmp_path/'out.mp4'),asset_root=str(tmp_path),spec={})
