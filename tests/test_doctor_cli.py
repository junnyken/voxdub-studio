import json


def test_doctor_json_reports_unavailable_ffmpeg(monkeypatch, capsys):
    from autodub.cli import main
    from autodub.media import render_quality

    monkeypatch.setattr(render_quality, "duong_dan_ffmpeg", lambda: "")
    assert main(["doctor", "--json"]) == 1
    payload = json.loads(capsys.readouterr().out)
    assert payload["status"] == "warn"
    assert payload["available"] is False
