"""CLI headless cho pipeline dub — mini-spec V22 (docs/PLAN.md, Phase F).

Lớp vỏ MỎNG gọi thẳng vào :class:`autodub.pipeline.DubPipeline` và
:func:`autodub.batch.run_batch` đã có sẵn (không viết lại logic pipeline
ở đây) — mục đích DUY NHẤT là mở 1 đường vào không cần Qt/GUI, để các
mini-spec sau (V23 cổng chất lượng, V24 retry/watchdog, V25 watch-folder)
tự động hoá được từ terminal/cron/script.

Import module này KHÔNG được kéo theo ``PySide6``/``autodub_gui`` — xem
test cách ly trong ``tests/test_cli.py``.

Ví dụ::

    voxdub dub https://youtu.be/xxxx --voice "Minh Trang" --target vi
    voxdub batch --file danh_sach.txt --state-path batch_state.json

Mã thoát: 0 = thành công; 1 = lỗi pipeline (hoặc có video batch thất bại);
2 = lỗi tham số dòng lệnh (bao gồm tên giọng không có trong danh mục);
3 = ``--quality-gate`` bật và video "fail" ngưỡng chất lượng (chỉ với
``dub`` — ``batch`` ghi verdict vào ``batch_state.json`` thay vì đổi exit
code, xem mini-spec V23 trong docs/PLAN.md). Strict opt-in returns 3 for
fail/not_evaluated in dub or batch (including no successful batch entries);
pipeline failures retain exit 1 priority. Render completion is unchanged.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import subprocess

from autodub.batch import DEFAULT_MAX_RETRIES
from autodub.config import Settings
from autodub.ffmpeg_deps import vao_duong_ffmpeg
from autodub.pipeline import DubPipeline, DubRequest
from autodub.progress import ProgressEvent
from autodub.quality_gate import (
    QualityThresholds, evaluate as evaluate_quality, evaluate_strict,
)


class CliArgError(ValueError):
    """Tham số dòng lệnh không hợp lệ — CLI thoát mã 2, không phải lỗi pipeline."""


def _validate_target(target_key: str):
    """Resolve ``--target`` sớm — get_target() raise ValueError rõ ràng nếu
    khoá sai, thay vì để nó rơi xuống tận lúc pipeline chạy (exit 1 lẫn với
    lỗi pipeline thật, khó phân biệt với lỗi gõ sai tham số)."""
    from autodub.languages import get_target
    return get_target(target_key)


def _validate_voice(voice: str | None, target, settings: Settings) -> None:
    """Chặn tên giọng sai NGAY tại CLI thay vì để pipeline âm thầm đổi giọng.

    ``autodub.speech.tts.voices.resolve()`` cố ý rơi ngầm về giọng khác khi
    tên không khớp danh mục — đúng cho GUI (người dùng thấy ngay, sửa lại
    bằng picker), nhưng là bẫy thật cho CLI/cron: gõ sai tên trong 1 script
    chạy định kỳ có thể âm thầm tạo hàng loạt video sai giọng nhiều tuần
    không ai biết. CLI validate tường minh, KHÔNG gọi ``resolve()``.
    """
    if not voice:
        return
    from autodub.speech.tts import voices

    names = {v.name for v in voices.catalog(settings, target)}
    if voice not in names:
        raise CliArgError(
            f"Giọng {voice!r} không có trong danh mục của ngôn ngữ đích "
            f"{target.key!r}. Các giọng khả dụng: {', '.join(sorted(names)) or '(rỗng)'}")


def _add_dub_request_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--voice", default=None, help="Tên giọng đọc (khớp danh mục)")
    parser.add_argument("--target", default="vi", help="Ngôn ngữ đích (mặc định: vi)")
    parser.add_argument("--source-lang", default="zh-CN",
                        help="Ngôn ngữ nguồn video (mặc định: zh-CN)")
    parser.add_argument("--bg-mode", default="demucs",
                        choices=["demucs", "duck", "none"],
                        help="Cách xử lý nhạc nền (mặc định: demucs)")
    parser.add_argument("--bg-duck-db", type=float, default=-12.0)
    parser.add_argument("--skip-video", action="store_true",
                        help="Chỉ xuất audio, bỏ qua ghép video")
    parser.add_argument("--subtitle-mode", default="none",
                        choices=["none", "soft", "burn"])
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--resume-dir", default=None,
                        help="Chạy tiếp 1 work_dir dở dang có sẵn")
    parser.add_argument("--character-profile", default="",
                        help="HỒ SƠ NHÂN VẬT của series (mini-spec V57): nhân "
                             "vật đã gặp ở tập trước sẽ nhận lại ĐÚNG giọng "
                             "cũ, kèm xưng hô/thuật ngữ của series. Chỉ có "
                             "tác dụng khi bật tách người nói (--multi-speaker). "
                             "Hồ sơ lưu ở <output>/character_profiles/<tên>.json, "
                             "sửa tay được")
    parser.add_argument("--speakers", type=int, default=0,
                        help="SỐ NGƯỜI NÓI trong video (mini-spec V65b) — bỏ "
                             "trống/0 thì tự đoán như trước. Khai đúng con số "
                             "giúp không gộp nhầm 2 người giọng giống nhau "
                             "thành 1, ca mà tự đoán hay sai nhất. Chỉ có tác "
                             "dụng khi bật tách người nói (--multi-speaker)")
    parser.add_argument("--preview-seconds", type=int, default=0,
                        help="NGHE THỬ: chỉ lồng tiếng N giây đầu để duyệt "
                             "giọng/xưng hô trước khi chạy cả video "
                             "(mini-spec V56). Kết quả nằm trong thư mục có "
                             "hậu tố -previewNs, KHÔNG phải bản cuối. Vẫn tốn "
                             "Vox theo số câu trong đoạn đó. 0 = chạy bình thường")
    parser.add_argument("--json", action="store_true",
                        help="In tiến trình dạng NDJSON (1 dòng JSON/sự kiện) ra stderr")
    parser.add_argument("--quality-gate", action="store_true",
                        help="Đọc quality_report.json sau khi chạy xong, áp "
                             "ngưỡng pass/warn/fail (mini-spec V23)")
    parser.add_argument("--strict-quality-gate", action="store_true",
                        help="Kiểm tra với bằng chứng đo timing bắt buộc; thiếu bằng chứng "
                             "hoặc vượt ngưỡng trả mã 3. Không chứng nhận toàn bộ video")
    parser.add_argument("--multi-speaker", action="store_true",
                        help="Tự tách giọng theo người nói, gán mỗi người 1 "
                             "giọng riêng (mini-spec V26 — cần cài trước qua "
                             "scripts/setup_diarization.py; gán tự động "
                             "round-robin, không có UI để chọn tay)")
    parser.add_argument("--lipsync", action="store_true",
                        help="Đồng bộ khẩu hình AI theo giọng đã lồng tiếng "
                             "(mini-spec V32b — GPU NVIDIA BẮT BUỘC, cần cài "
                             "trước qua scripts/setup_lipsync.py; phạm vi "
                             "hiện tại CHỈ 1 khuôn mặt/video ngắn, tự động "
                             "bỏ qua bước này nếu chưa cài/không đạt điều "
                             "kiện, không làm hỏng cả lượt dub)")


def _progress_fn(as_json: bool):
    def _emit(event: ProgressEvent) -> None:
        if as_json:
            print(json.dumps({
                "step": event.step, "status": event.status, "detail": event.detail,
                "current": event.current, "total": event.total,
            }, ensure_ascii=False), file=sys.stderr, flush=True)
        else:
            suffix = f" ({event.current}/{event.total})" if event.total else ""
            detail = f" — {event.detail}" if event.detail else ""
            print(f"[{event.step}] {event.status}{suffix}{detail}",
                 file=sys.stderr, flush=True)
    return _emit


def _load_quality_report(work_dir: str) -> dict:
    from autodub.workdir import data_path

    path = data_path(work_dir, "quality_report.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return {}


def _strict_quality_review(report, verdict, thresholds, *, work_dir=None,
                           fallback_identity=None) -> dict:
    """Attach opaque project identity to the gate-only, manual review metadata."""
    import hashlib
    from autodub.quality_rank import exception_queue

    identity = (["work_dir", os.path.normcase(os.path.abspath(work_dir))]
                if work_dir else ["batch_entry", fallback_identity])
    namespace = hashlib.sha256(json.dumps(identity, ensure_ascii=True).encode()).hexdigest()
    review = exception_queue(report, verdict, thresholds=thresholds,
                             require_measurement_evidence=True)
    for record in review["exceptions"]:
        record["id"] = namespace + ":" + record["id"]
    return review


def _cmd_dub(args: argparse.Namespace) -> int:
    settings = Settings.load()
    if args.multi_speaker:
        settings.diarization_enabled = True
    if getattr(args, "speakers", 0) and args.speakers > 0:
        settings.speaker_count = int(args.speakers)
    try:
        target = _validate_target(args.target)
        # Nguồn trùng đích thì không có gì để dịch — chặn TRƯỚC khi tải video
        # về, vì tải xong mới báo là đã tốn băng thông và thời gian của người
        # dùng (mini-spec C22).
        from autodub.languages import cung_ngon_ngu

        if cung_ngon_ngu(args.source_lang or "", args.target):
            # Không chặn: đây là ca ĐỔI GIỌNG, đường ống bỏ khâu dịch và
            # không giữ chỗ tiền dịch (mini-spec C23). Chỉ nói ra để người
            # chạy biết mình đang ở luồng nào.
            print(f"Nguồn và đích đều là {args.target} — bỏ qua khâu dịch, "
                  "chỉ đổi giọng. Không tính Vox cho phần dịch.",
                  file=sys.stderr)
        _validate_voice(args.voice, target, settings)
    except (CliArgError, ValueError) as e:
        print(f"Lỗi tham số: {e}", file=sys.stderr)
        return 2

    if not args.url and not args.file:
        print("Lỗi tham số: cần --file hoặc URL", file=sys.stderr)
        return 2

    pipeline = DubPipeline(settings, progress=_progress_fn(args.json))
    req = DubRequest(
        url=args.url,
        file_path=args.file,
        source_lang=args.source_lang,
        voice=args.voice,
        bg_mode=args.bg_mode,
        bg_duck_db=args.bg_duck_db,
        skip_video=args.skip_video,
        output_dir=args.output_dir,
        resume_dir=args.resume_dir,
        subtitle_mode=args.subtitle_mode,
        target=args.target,
        lipsync=args.lipsync,
        preview_seconds=args.preview_seconds,
        character_profile=args.character_profile,
    )
    try:
        result = pipeline.run(req)
    except Exception as e:  # noqa: BLE001 — lỗi pipeline thật, báo rõ rồi thoát 1
        print(f"Lỗi pipeline: {e}", file=sys.stderr)
        return 1

    output = {"status": result.status, "work_dir": result.work_dir,
             "report": result.report}
    if result.status != "completed":
        print(json.dumps(output, ensure_ascii=False))
        return 1

    strict = getattr(args, "strict_quality_gate", False)
    if args.quality_gate or strict:
        thresholds = QualityThresholds.from_settings(settings)
        quality_report = _load_quality_report(result.work_dir)
        verdict = (evaluate_strict(quality_report, thresholds,
                                   require_measurement_evidence=True)
                   if strict else evaluate_quality(quality_report, thresholds))
        output["quality"] = verdict.to_dict()
        if strict:
            output["quality_review"] = _strict_quality_review(
                quality_report, verdict, thresholds, work_dir=result.work_dir)
        print(json.dumps(output, ensure_ascii=False))
        return 3 if not verdict.passed else 0

    print(json.dumps(output, ensure_ascii=False))
    return 0


def _cmd_script_analyze(args: argparse.Namespace) -> int:
    """Xuất script_analysis.json từ breakdown + transcript tùy chọn."""
    from autodub.script_analysis import analyze_script
    from autodub.segment_shot_mapping import build_mapping

    try:
        with open(args.breakdown, encoding="utf-8") as handle:
            breakdown = json.load(handle)
        segments = []
        if args.transcript:
            with open(args.transcript, encoding="utf-8") as handle:
                segments = json.load(handle)
        analysis = analyze_script(segments, breakdown.get("shots") or [],
                                 source_path=args.source or args.breakdown)
        output = {"script_analysis": analysis}
        if segments:
            output["segment_shot_mapping"] = build_mapping(segments, breakdown)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(output, handle, ensure_ascii=False, indent=2)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "completed", "output": args.output,
                      "transcript_available": bool(segments)}, ensure_ascii=False))
    return 0


def _cmd_script_formula(args: argparse.Namespace) -> int:
    """Phân loại công thức kịch bản từ script_analysis.json."""
    from autodub.script_formula import classify_report

    try:
        with open(args.input, encoding="utf-8") as handle:
            report = json.load(handle)
        formula = classify_report(report)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(formula, handle, ensure_ascii=False, indent=2)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "completed", "output": args.output,
                      "formula": formula["formula"],
                      "confidence": formula["confidence"]}, ensure_ascii=False))
    return 0


def _cmd_script_flow_draft(args: argparse.Namespace) -> int:
    from autodub.guided_script_flow_cli import working_flow_draft

    try:
        result = working_flow_draft(**{key: getattr(args, key) for key in
            ('operation', 'session', 'attachment', 'source', 'brief', 'preview',
             'output', 'intent', 'draft', 'line_id', 'text', 'fill_content',
             'voice', 'style', 'root', 'timeout_s', 'grounding', 'evidence_confirmation')})
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(json.dumps({'status': 'failed', 'error': str(exc)}, ensure_ascii=False))
        return 2 if args.operation == 'measure-fit' else 1
    if args.operation == 'handoff-review':
        print(json.dumps(result, ensure_ascii=False))
        return 0 if result['status'] == 'ready_for_user_review' else 1
    if args.operation == 'measure-fit':
        print(json.dumps(result, ensure_ascii=False))
        return {'measured_fit': 0, 'measured_overrun': 3, 'not_evaluated': 1}[result['status']]
    print(json.dumps({'status': 'editable_draft', 'output': args.output,
                      'draft_hash': result['draft_hash'], 'export_ready': False,
                      'active_approval': False, 'validation_errors': result['validation_errors'],
                      'line_ids': [line['line_id'] for line in result['lines']]}, ensure_ascii=False))
    return 0


def _cmd_script_flow_preview(args: argparse.Namespace) -> int:
    from autodub.guided_script_flow_cli import import_flow_preview

    try:
        preview = import_flow_preview(**{key: getattr(args, key) for key in
            ('session', 'artifact', 'source', 'brief', 'output', 'intent', 'attester', 'note', 'fill_content')})
    except (OSError, ValueError, TypeError, KeyError, RecursionError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "completed", "output": args.output,
                      "readiness": preview['readiness'], "export_ready": False,
                      "session_confirmations_reset": True}, ensure_ascii=False))
    return 0


def _cmd_script_generate(args: argparse.Namespace) -> int:
    """Sinh ba biến thể kịch bản từ product brief + formula đã duyệt."""
    from autodub.script_generator import generate_scripts

    try:
        with open(args.brief, encoding="utf-8") as handle:
            brief = json.load(handle)
        with open(args.formula, encoding="utf-8") as handle:
            formula = json.load(handle)
        result = generate_scripts(brief, formula)
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "completed", "output": args.output,
                      "variants": len(result["variants"]),
                      "requires_human_review": True}, ensure_ascii=False))
    return 0


def _cmd_storyboard_build(args: argparse.Namespace) -> int:
    """Rút gọn script và tạo storyboard reviewable."""
    from autodub.product_brief import normalize_product_brief
    from autodub.script_storyboard import build_storyboard, compress_script

    try:
        with open(args.brief, encoding="utf-8") as handle:
            brief = normalize_product_brief(json.load(handle))
        with open(args.scripts, encoding="utf-8") as handle:
            scripts = json.load(handle)
        variants = scripts.get("variants") or []
        selected = next((v for v in variants if v.get("variant") == args.variant), None)
        if selected is None:
            raise ValueError(f"Không có variant: {args.variant}")
        short = compress_script(brief, selected, args.max_duration)
        result = {"short_script": short, "storyboard": build_storyboard(short)}
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps({"status": "completed", "output": args.output,
                      "duration_s": result["short_script"]["duration_s"],
                      "scenes": len(result["storyboard"]["scenes"])}, ensure_ascii=False))
    return 0


def _cmd_marketing_release_check(args: argparse.Namespace) -> int:
    """Kiểm tra technical + human approval gate cho preview marketing."""
    from autodub.marketing_release_gate import release_check

    result = release_check(
        video_path=args.video,
        quality_path=args.quality,
        metadata_path=args.metadata,
        approved_by=args.approved_by or "",
        review_note=args.review_note or "",
    )
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            json.dump(result, handle, ensure_ascii=False, indent=2)
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result["ready_for_release"] else 2


def _cmd_storyboard_render(args: argparse.Namespace) -> int:
    """Render storyboard JSON thành video bằng asset local đã duyệt."""
    from storyboard_renderer import StoryboardRenderError, render_storyboard

    try:
        result = render_storyboard(args.storyboard, args.output,
                                   asset_root=args.asset_root,
                                   voice_path=args.voice,
                                   width=args.width, height=args.height)
    except (OSError, ValueError, StoryboardRenderError, subprocess.CalledProcessError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _cmd_audio_mix(args: argparse.Namespace) -> int:
    from audio_mix import AudioMixError, mix_audio
    try:
        with open(args.spec, encoding="utf-8") as handle:
            spec = json.load(handle)
        result = mix_audio(args.video, args.voice, args.output,
                           asset_root=args.asset_root, spec=spec)
    except (OSError, ValueError, json.JSONDecodeError, AudioMixError,
            subprocess.CalledProcessError) as exc:
        print(json.dumps({"status": "blocked", "error": str(exc)}, ensure_ascii=False))
        return 2
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _cmd_ab_validate(args: argparse.Namespace) -> int:
    from ab_measurement import summarize_manifest
    try:
        result=summarize_manifest(args.manifest)
        if args.output:
            with open(args.output,"w",encoding="utf-8") as handle:
                json.dump(result,handle,ensure_ascii=False,indent=2)
    except (OSError,ValueError,json.JSONDecodeError) as exc:
        print(json.dumps({"status":"blocked","error":str(exc)},ensure_ascii=False)); return 2
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result["status"]=="ready_for_review" else 2


def _cmd_partner_inventory(args: argparse.Namespace) -> int:
    """Kiểm kê metadata/hash video đối tác, không upload và không gán nhãn."""
    from autodub.partner_video_inventory import write_inventory

    try:
        write_inventory(args.directory, args.output)
    except (OSError, ValueError, RuntimeError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)},
                         ensure_ascii=False))
        return 1
    print(json.dumps({"status": "completed", "inventory": args.output},
                     ensure_ascii=False))
    return 0


def _cmd_shot_benchmark(args: argparse.Namespace) -> int:
    """Chạy rea-video trên manifest đã được người dùng gán nhãn."""
    from autodub.rea_video_adapter import ReaVideoUnavailable, analyze, load_breakdown
    from autodub.shot_benchmark import load_manifest, score, write_report

    try:
        labels = load_manifest(args.manifest)
        predictions = {}
        for label in labels:
            out_dir = os.path.join(args.output_dir,
                                   os.path.splitext(os.path.basename(label.path))[0])
            result = analyze(label.path, out_dir, cli=args.rea_video_bin,
                             language=args.language, no_vlm=not args.vlm,
                             timeout_s=args.timeout)
            if not result.ok:
                raise ReaVideoUnavailable(
                    f"rea-video thất bại với {label.path}: {result.stderr[-500:]}")
            predictions[label.path] = load_breakdown(result)
        metrics = score(labels, predictions, tolerance_s=args.tolerance)
        report = write_report(args.report, metrics, min_videos=args.min_videos,
                              min_precision=args.min_precision,
                              min_recall=args.min_recall)
        print(json.dumps(report, ensure_ascii=False))
        return 0 if report["status"] == "passed" else 2
    except (OSError, ValueError, ReaVideoUnavailable) as exc:
        print(json.dumps({"status": "blocked", "auto_sync_enabled": False,
                          "error": str(exc)}, ensure_ascii=False))
        return 2


def _cmd_doctor(args: argparse.Namespace) -> int:
    """Kiểm tra capability FFmpeg trước khi chạy pipeline."""
    from autodub.media.render_quality import inspect_ffmpeg

    caps = inspect_ffmpeg()
    payload = caps.to_dict()
    payload["status"] = "ok" if caps.available and not caps.missing_filters else "warn"
    if args.json:
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(f"FFmpeg: {payload['status']}")
        print(f"Executable: {caps.executable or '(không có)'}")
        print(f"Version: {caps.version or '(không đọc được)'}")
        if caps.missing_filters:
            print("Thiếu filter: " + ", ".join(caps.missing_filters))
        if caps.error:
            print("Chi tiết: " + caps.error)
    return 0 if payload["status"] == "ok" else 1


def _cmd_analyze(args: argparse.Namespace) -> int:
    """Phân tích shot tuỳ chọn bằng rea-video trong venv riêng."""
    from autodub.rea_video_adapter import ReaVideoUnavailable, analyze, load_breakdown
    from autodub.shot_timeline import build_auto_sync_timeline, build_preview_timeline

    try:
        result = analyze(args.file, args.output_dir, cli=args.rea_video_bin,
                         language=args.language, no_vlm=not args.vlm,
                         timeout_s=args.timeout)
        if result.ok and args.timeline_output:
            breakdown = load_breakdown(result)
            if args.auto_sync_gate:
                timeline = build_auto_sync_timeline(breakdown, args.auto_sync_gate)
            else:
                timeline = build_preview_timeline(breakdown)
            with open(args.timeline_output, "w", encoding="utf-8") as handle:
                json.dump(timeline, handle, ensure_ascii=False, indent=2)
    except (OSError, ReaVideoUnavailable, ValueError, PermissionError) as exc:
        print(json.dumps({"status": "failed", "error": str(exc)},
                         ensure_ascii=False))
        return 1
    output = result.to_dict()
    output["status"] = "completed" if result.ok else "failed"
    if result.ok and args.timeline_output:
        output["timeline_output"] = args.timeline_output
        output["auto_sync"] = bool(args.auto_sync_gate)
    print(json.dumps(output, ensure_ascii=False))
    return 0 if result.ok else 1


def _apply_quality_gate_to_batch_state(state_path: str, output_dir: str | None,
                                       target, settings: Settings, strict: bool = False) -> bool:
    """Return acceptance; no successful entries means False.

    Ghi THÊM field ``quality`` vào mỗi video ``success`` trong
    ``batch_state.json`` — KHÔNG đổi field ``status`` hiện có (V23
    Constraint: logic resume của ``run_batch()`` phải tiếp tục đọc đúng
    ``status`` như trước, kể cả khi cờ này không được dùng ở lần chạy kế).
    """
    from autodub.utils import save_json_atomic

    try:
        with open(state_path, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False

    output_base = output_dir or DubPipeline(settings).default_output_dir(target)
    thresholds = QualityThresholds.from_settings(settings)
    changed = False
    accepted = True
    for index, entry in enumerate(state.get("videos", [])):
        if entry.get("status") != "success":
            continue
        if not strict and not entry.get("output_folder"):
            continue
        work_dir = (os.path.join(output_base, entry["output_folder"])
                    if entry.get("output_folder") else None)
        report = _load_quality_report(work_dir) if work_dir else {}
        verdict = (evaluate_strict(report, thresholds, require_measurement_evidence=True)
                   if strict else evaluate_quality(report, thresholds))
        accepted = accepted and verdict.passed
        entry["quality"] = verdict.to_dict()
        if strict:
            entry["quality_review"] = _strict_quality_review(
                report, verdict, thresholds, work_dir=work_dir,
                fallback_identity=[os.path.normcase(os.path.abspath(state_path)),
                                   index, entry.get("video_url")])
        changed = True

    if changed:
        save_json_atomic(state, state_path)
    return changed and accepted


def _cmd_cloud_batch(args: argparse.Namespace) -> int:
    """Đẩy batch lên máy chủ thay vì chạy trên máy này (mini-spec V51).

    Tách hẳn `_cmd_batch`: khác đường xác thực (API key, không phải token
    thiết bị), khác đơn vị tính tiền (phút video, không phải Vox theo
    segment), và KHÔNG chạy pipeline nào trên máy này cả.
    """
    from pathlib import Path

    from autodub.cloud_batch import format_report, run_cloud_batch
    from autodub.cloud_dub import CloudDubError, is_configured

    if not is_configured():
        print(
            "Chưa dùng được lồng tiếng trên máy chủ: cần CẢ VOXDUB_API_URL "
            "lẫn VOXDUB_API_KEY.\n"
            "Đây là chế độ khác hẳn 'voxdub batch' (chạy trên máy bạn) — "
            "không tự chuyển sang chế độ đó để bạn khỏi bất ngờ về nơi "
            "video được xử lý.",
            file=sys.stderr,
        )
        return 2

    if not args.input and not args.file:
        print("Cần --input (file/thư mục/liên kết) hoặc --file (danh sách).",
              file=sys.stderr)
        return 2

    if args.file:
        from autodub.batch import parse_lines
        from autodub.cloud_batch import ItemResult, is_url

        with open(args.file, encoding="utf-8") as fh:
            parsed = parse_lines(fh.read())
        if not parsed:
            print(f"Danh sách rỗng: {args.file}", file=sys.stderr)
            return 2
        source = [
            ItemResult(source=(it.url or it.file_path or ""),
                       voice=(it.voice or ""))
            for it in parsed if (it.url or it.file_path)
        ]
    else:
        from autodub.cloud_batch import is_url

        if is_url(args.input):
            source = [args.input]
        else:
            source = Path(args.input)
            if not source.exists():
                print(f"Không thấy: {source}", file=sys.stderr)
                return 2

    try:
        report = run_cloud_batch(
            source,
            Path(args.output_dir),
            source_lang=args.source_lang,
            target_lang=args.target,
            voice=args.voice or "",
            bg_mode=args.bg_mode,
            poll_interval=args.poll_interval,
            retry_done=args.retry_done,
            queue_ahead=args.queue_ahead,
            on_progress=lambda m: print(m, flush=True),
        )
    except CloudDubError as err:
        print(f"Lỗi máy chủ: {err}", file=sys.stderr)
        return 1

    print(format_report(report))
    # Còn mục hỏng, hoặc dừng sớm vì hết quota → mã thoát khác 0 để script
    # gọi nó biết mà dừng dây chuyền, đừng coi như đã xong.
    return 1 if (report.failed or report.stopped_early) else 0


def _cmd_batch(args: argparse.Namespace) -> int:
    from autodub.batch import STATE_FILENAME, run_batch

    settings = Settings.load()
    if args.multi_speaker:
        settings.diarization_enabled = True
    try:
        target = _validate_target(args.target)
        _validate_voice(args.voice, target, settings)
    except (CliArgError, ValueError) as e:
        print(f"Lỗi tham số: {e}", file=sys.stderr)
        return 2

    if args.file:
        with open(args.file, encoding="utf-8") as f:
            lines = f.read()
    else:
        lines = sys.stdin.read()

    req_template = DubRequest(
        source_lang=args.source_lang,
        voice=args.voice,
        bg_mode=args.bg_mode,
        bg_duck_db=args.bg_duck_db,
        skip_video=args.skip_video,
        output_dir=args.output_dir,
        subtitle_mode=args.subtitle_mode,
        target=args.target,
        lipsync=args.lipsync,
    )

    def observer(index, total, item, status, detail):
        if args.json:
            print(json.dumps({
                "step": "batch", "status": status, "detail": detail,
                "current": index + 1, "total": total, "url": item.label,
            }, ensure_ascii=False), file=sys.stderr, flush=True)
        else:
            print(f"[{index + 1}/{total}] {item.label}: {status} {detail}",
                 file=sys.stderr, flush=True)

    # Resolve tường minh (thay vì để run_batch() tự tính ngầm) — cần biết
    # CHÍNH XÁC nơi state file nằm để đọc lại sau khi áp cổng chất lượng.
    resolved_state_path = args.state_path or os.path.join(
        args.output_dir or settings.output_dir, STATE_FILENAME)

    summary = run_batch(
        lines, settings, req_template, observer=observer,
        state_path=resolved_state_path, retry_done=args.retry_done,
        retry_transient=args.retry_transient,
        max_retries=(args.max_retries if args.max_retries is not None
                    else DEFAULT_MAX_RETRIES))

    strict = getattr(args, "strict_quality_gate", False)
    quality_accepted = False
    # Empty input leaves old state on disk; do not evaluate that stale selection.
    if strict and summary.total > 0:
        quality_accepted = _apply_quality_gate_to_batch_state(
            resolved_state_path, args.output_dir, target, settings, strict=True)
    elif args.quality_gate and not strict:
        _apply_quality_gate_to_batch_state(
            resolved_state_path, args.output_dir, target, settings)
    if strict and not quality_accepted:
        print("Strict quality gate chưa đạt: kiểm tra quality trong state; cần ít nhất "
              "một mục success có quality_report.json với bằng chứng đo đầy đủ. "
              "Chạy lại các mục thiếu bằng chứng.", file=sys.stderr)

    print(json.dumps({"total": summary.total, "success": summary.success,
                      "failed": summary.failed, "skipped": summary.skipped}))
    if summary.failed:
        return 1
    return 3 if strict and not quality_accepted else 0


def _cmd_transcribe(args: argparse.Namespace) -> int:
    """Chép lời một liên kết/file — mini-spec V71."""
    import threading

    from autodub.transcribe_tool import expand_sources, transcribe_many

    settings = Settings.load()
    formats = tuple(f.strip().lower() for f in str(args.format).split(",") if f.strip())
    if not formats:
        print("Lỗi: --format rỗng.", file=sys.stderr)
        return 1

    nguon = expand_sources(args.input)
    if not nguon:
        print("Lỗi: không tìm thấy mục nào để chép lời.", file=sys.stderr)
        return 1

    # Ctrl+C KHÔNG được giết ngang tiến trình: mục đang chạy cần dừng gọn
    # (giết tiến trình con Whisper) và các mục đã xong phải giữ nguyên kết quả.
    cancel = threading.Event()
    import signal

    def _on_sigint(_sig, _frm):
        if cancel.is_set():      # bấm lần hai = thoát ngay, đừng bắt chờ
            raise KeyboardInterrupt
        cancel.set()
        print("\nĐang dừng… (Ctrl+C lần nữa để thoát ngay)", file=sys.stderr, flush=True)

    try:
        signal.signal(signal.SIGINT, _on_sigint)
    except (ValueError, OSError):
        pass                     # không phải luồng chính — bỏ qua, vẫn chạy được

    if len(nguon) > 1:
        print(f"Chép lời {len(nguon)} mục:")

    def _bao(i, tong, muc):
        nhan = {"xong": "xong", "hong": "HỎNG", "huy": "đã huỷ"}.get(muc.status, muc.status)
        so_cau = len(muc.result.segments) if muc.result else 0
        them = f" ({so_cau} câu)" if muc.status == "xong" else (
            f" — {muc.error}" if muc.error else "")
        print(f"  [{i + 1}/{tong}] {nhan}: {muc.source}{them}", flush=True)

    ket_qua = transcribe_many(
        nguon, args.output_dir, settings, language=args.language,
        formats=formats, with_timestamps=args.timestamps,
        on_item=_bao if len(nguon) > 1 else None, cancel_event=cancel)

    xong = [m for m in ket_qua if m.status == "xong"]
    hong = [m for m in ket_qua if m.status == "hong"]
    huy = [m for m in ket_qua if m.status == "huy"]

    if len(nguon) == 1 and xong:
        print(f"Xong {len(xong[0].result.segments)} câu:")
        for fmt, path in xong[0].result.outputs.items():
            print(f"  {fmt}: {path}")
    elif len(nguon) > 1:
        print(f"Xong: {len(xong)} | Hỏng: {len(hong)} | Đã huỷ: {len(huy)}")

    if not xong:
        for m in hong:
            print(f"Lỗi: {m.error}", file=sys.stderr)
        # Huỷ KHÔNG phải lỗi — người dùng chủ động dừng thì đừng báo thất bại.
        return 0 if huy else 1
    return 0


def _cmd_watch(args: argparse.Namespace) -> int:
    import signal
    import threading

    from autodub.failures_log import failures_path
    from autodub.watch_folder import STATE_FILENAME, watch_forever

    settings = Settings.load()
    try:
        target = _validate_target(args.target)
        _validate_voice(args.voice, target, settings)
    except (CliArgError, ValueError) as e:
        print(f"Lỗi tham số: {e}", file=sys.stderr)
        return 2

    if not os.path.isdir(args.input_dir):
        print(f"Lỗi tham số: thư mục theo dõi không tồn tại: {args.input_dir}",
             file=sys.stderr)
        return 2

    # mini-spec V25: state bền nằm ở OUTPUT dir (không phải input_dir) —
    # discover_ready_files() vẫn tự loại các tên file bookkeeping đã biết
    # (STATE_FILENAME/failures.jsonl/batch_state.json) như 1 lớp an toàn
    # thứ 2, phòng khi input_dir/output_dir bị trỏ trùng nhau.
    output_dir = args.output_dir or DubPipeline(settings).default_output_dir(target)
    os.makedirs(output_dir, exist_ok=True)
    state_path = os.path.join(output_dir, STATE_FILENAME)

    req_template = DubRequest(
        source_lang=args.source_lang, voice=args.voice, bg_mode=args.bg_mode,
        bg_duck_db=args.bg_duck_db, skip_video=args.skip_video,
        subtitle_mode=args.subtitle_mode, output_dir=output_dir, target=args.target,
    )
    pipeline = DubPipeline(settings, progress=_progress_fn(args.json))

    stop_event = threading.Event()

    def _handle_sigint(signum, frame):
        # Handler tuỳ biến CHỈ đặt cờ, không raise KeyboardInterrupt — vì
        # vậy 1 lượt pipeline.run() đang dở KHÔNG bị cắt ngang, nó chạy tiếp
        # tới khi xong hẳn rồi watch_forever() mới dừng ở lượt kiểm cờ kế
        # tiếp (an toàn, không mất tiến trình dở dang, nhưng không tức thời
        # — có thể phải chờ đúng bằng thời gian dub xong video hiện tại).
        # Bấm Ctrl+C LẦN 2 (trong lúc đang chờ) thoát ngay lập tức — không
        # cần đợi hết video hiện tại nếu người dùng thật sự muốn dừng gấp.
        if stop_event.is_set():
            print("\nThoát ngay (bấm lần 2) — video đang dở có thể chưa "
                 "hoàn tất, lần chạy watch kế tiếp sẽ tự nhận ra và xử lý "
                 "tiếp.", file=sys.stderr)
            os._exit(130)  # 128+SIGINT, quy ước exit code chuẩn cho Ctrl+C
        print("\nĐang dừng theo dõi (chờ xong video đang dub — bấm Ctrl+C "
             "lần nữa để thoát ngay)...", file=sys.stderr)
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_sigint)
    print(f"Đang theo dõi {args.input_dir} — Ctrl+C để dừng.", file=sys.stderr)
    watch_forever(
        args.input_dir, pipeline, req_template, state_path,
        poll_interval_s=args.poll_interval, stable_seconds=args.stable_seconds,
        failures_log_path=failures_path(state_path), stop_event=stop_event,
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="voxdub",
                                     description="VoxDub Studio — lồng tiếng tự động, chạy không giao diện")
    sub = parser.add_subparsers(dest="command", required=True)

    dub = sub.add_parser("dub", help="Lồng tiếng 1 video (URL hoặc file)")
    dub.add_argument("url", nargs="?", default=None, help="URL video")
    dub.add_argument("--file", default=None, help="File video local (thay cho URL)")
    _add_dub_request_args(dub)
    dub.set_defaults(func=_cmd_dub)

    batch = sub.add_parser("batch", help="Lồng tiếng hàng loạt từ danh sách dòng")
    batch.add_argument("--file", default=None,
                       help="File danh sách URL (mỗi dòng 1 video); mặc định đọc từ stdin")
    batch.add_argument("--state-path", default=None)
    batch.add_argument("--retry-done", action="store_true",
                       help="Chạy lại cả video đã đánh dấu success")
    batch.add_argument("--retry-transient", action="store_true",
                       help="Tự thử lại NGAY video lỗi tạm thời (mất mạng, "
                            "subprocess treo...) trong cùng lượt batch này "
                            "(mini-spec V24, mặc định TẮT)")
    batch.add_argument("--max-retries", type=int, default=None,
                       help="Số lần thử lại tối đa mỗi video (mặc định: "
                            f"{DEFAULT_MAX_RETRIES}, chỉ có nghĩa cùng "
                            "--retry-transient)")
    _add_dub_request_args(batch)
    batch.set_defaults(func=_cmd_batch)

    cloud = sub.add_parser(
        "cloud-batch",
        help="Đẩy hàng loạt video lên MÁY CHỦ lồng tiếng (mini-spec V51) — "
             "không chạy gì trên máy này, cần VOXDUB_API_KEY")
    cloud.add_argument("--input", default=None,
                       help="1 file video, thư mục chứa video, hoặc 1 liên kết")
    cloud.add_argument("--file", default=None,
                       help="File danh sách (mỗi dòng 1 liên kết hoặc đường "
                            "dẫn, hỗ trợ cú pháp «link | Tên giọng» như "
                            "lệnh batch)")
    cloud.add_argument("--output-dir", required=True, help="Thư mục nhận kết quả")
    cloud.add_argument("--source-lang", default="en-US",
                       help="Ngôn ngữ nguồn: nhận khoá ngắn (vi) HOẶC BCP-47 (vi-VN)")
    cloud.add_argument("--target", default="vi",
                       help="Ngôn ngữ đích: CHỈ nhận khoá ngắn, vd vi")
    cloud.add_argument("--voice", default=None, help="Tên giọng đọc (tuỳ chọn)")
    cloud.add_argument("--bg-mode", default="none", choices=["none", "demucs"],
                       help="Giữ nhạc nền gốc bằng Demucs hay bỏ (mặc định: none)")
    cloud.add_argument("--poll-interval", type=float, default=5.0,
                       help="Giây giữa mỗi lượt hỏi trạng thái job (mặc định: 5)")
    cloud.add_argument("--retry-done", action="store_true",
                       help="Chạy lại cả video đã đánh dấu xong trong lượt trước")
    cloud.add_argument("--queue-ahead", type=int, default=2,
                       help="Số job giữ sẵn trong hàng đợi máy chủ (mini-spec "
                            "V52, mặc định 2) — nộp trước để worker không nằm "
                            "không giữa 2 video. Đặt 1 = chạy tuần tự như cũ. "
                            "Đừng đặt cao: mỗi job chờ đã giữ chỗ quota")
    cloud.set_defaults(func=_cmd_cloud_batch)

    # ---- mini-spec V71: chỉ chép lời, KHÔNG dịch/lồng tiếng ----
    tr = sub.add_parser(
        "transcribe",
        help="Chuyển giọng nói thành văn bản (liên kết, file video, hoặc mp3) "
             "— chỉ chép lời, không dịch, không lồng tiếng")
    tr.add_argument("--input", required=True, action="append",
                    help="Liên kết, file video, file âm thanh, hoặc THƯ MỤC. "
                         "Lặp lại nhiều lần để chép lời hàng loạt: "
                         "--input a.mp4 --input b.mp3")
    tr.add_argument("--output-dir", required=True, help="Thư mục nhận kết quả")
    tr.add_argument("--language", default="",
                    help="Ngôn ngữ NGUỒN (vd en, vi, zh). Để trống = dùng "
                         "DEFAULT_SOURCE_LANG trong .env")
    tr.add_argument("--format", default="txt,srt",
                    help="Định dạng xuất, ngăn bằng dấu phẩy: "
                         "txt, srt, vtt, json (mặc định: txt,srt)")
    tr.add_argument("--timestamps", action="store_true",
                    help="Chèn mốc thời gian vào bản .txt")
    tr.set_defaults(func=_cmd_transcribe)

    analyze = sub.add_parser(
        "analyze", help="Phân tích shot/storyboard tuỳ chọn bằng rea-video "
        "(cài riêng trong .venv-rea; không chạy VLM mặc định)")
    analyze.add_argument("--file", required=True, help="Video local cần phân tích")
    analyze.add_argument("--output-dir", required=True,
                         help="Thư mục nhận breakdown.json và report")
    analyze.add_argument("--language", default="vi", choices=["vi", "zh", "en"],
                         help="Ngôn ngữ báo cáo: vi/zh/en (vi được map sang zh upstream)")
    analyze.add_argument("--rea-video-bin", default=None,
                         help="Đường dẫn CLI rea-video; mặc định dùng REA_VIDEO_BIN/PATH")
    analyze.add_argument("--vlm", action="store_true",
                         help="Cho phép rea-video gọi VLM bên ngoài; mặc định tắt")
    analyze.add_argument("--timeout", type=int, default=3600,
                         help="Timeout giây (mặc định: 3600)")
    analyze.add_argument("--timeline-output", default=None,
                         help="Ghi timeline shot review-only hoặc auto-sync")
    analyze.add_argument("--auto-sync-gate", default=None,
                         help="Benchmark gate JSON đã passed; bắt buộc để bật auto-sync")
    analyze.set_defaults(func=_cmd_analyze)

    doctor = sub.add_parser(
        "doctor", help="Kiểm tra FFmpeg/capability trước khi chạy pipeline")
    doctor.add_argument("--json", action="store_true",
                        help="In kết quả JSON cho CI/script")
    doctor.set_defaults(func=_cmd_doctor)

    shot_benchmark = sub.add_parser(
        "shot-benchmark", help="Đo rea-video trên manifest nhãn người dùng")
    shot_benchmark.add_argument("--manifest", required=True,
                                help="JSON có videos/path/duration_s/boundaries_s")
    shot_benchmark.add_argument("--output-dir", required=True)
    shot_benchmark.add_argument("--report", required=True,
                                help="Nơi ghi benchmark gate JSON")
    shot_benchmark.add_argument("--rea-video-bin", default=None)
    shot_benchmark.add_argument("--language", default="vi",
                                choices=["vi", "zh", "en"])
    shot_benchmark.add_argument("--vlm", action="store_true")
    shot_benchmark.add_argument("--timeout", type=int, default=3600)
    shot_benchmark.add_argument("--tolerance", type=float, default=0.5,
                                help="Sai số boundary cho phép, giây")
    shot_benchmark.add_argument("--min-videos", type=int, default=3)
    shot_benchmark.add_argument("--min-precision", type=float, default=0.90)
    shot_benchmark.add_argument("--min-recall", type=float, default=0.90)
    shot_benchmark.set_defaults(func=_cmd_shot_benchmark)

    partner_inventory = sub.add_parser(
        "partner-inventory", help="Kiểm kê hash/metadata video đối tác tại máy")
    partner_inventory.add_argument("--directory", required=True,
                                   help="Thư mục inbox video đối tác")
    partner_inventory.add_argument("--output", required=True,
                                   help="Tệp inventory JSON; không đặt trong inbox")
    partner_inventory.set_defaults(func=_cmd_partner_inventory)

    script_analyze = sub.add_parser(
        "script-analyze", help="Phân tích cấu trúc kịch bản từ shot/transcript")
    script_analyze.add_argument("--breakdown", required=True)
    script_analyze.add_argument("--transcript", default=None,
                                help="transcript_original.json hoặc transcript tương thích")
    script_analyze.add_argument("--source", default=None)
    script_analyze.add_argument("--output", required=True,
                                help="script_analysis.json")
    script_analyze.set_defaults(func=_cmd_script_analyze)

    script_formula = sub.add_parser(
        "script-formula", help="Phân loại công thức kịch bản từ script_analysis.json")
    script_formula.add_argument("--input", required=True)
    script_formula.add_argument("--output", required=True)
    script_formula.set_defaults(func=_cmd_script_formula)

    flow_draft = sub.add_parser('script-flow-draft', help='Local editable draft; no approval/export')
    flow_draft.add_argument('operation', choices=['create', 'edit', 'validate', 'measure-fit', 'handoff-review'])
    for flag in ('session', 'attachment', 'source', 'brief', 'preview', 'output'):
        flow_draft.add_argument('--' + flag, required=True)
    flow_draft.add_argument('--intent', required=True, choices=['brand_rewrite'])
    flow_draft.add_argument('--grounding', help='handoff-review: explicit line-index refs/claims JSON')
    flow_draft.add_argument('--evidence-confirmation', help='handoff-review: fresh human selections, reviewer, note, expected_session_hash JSON; never script approval')
    flow_draft.add_argument('--draft')
    flow_draft.add_argument('--line-id')
    flow_draft.add_argument('--text')
    flow_draft.add_argument('--voice', help='measure-fit: explicit installed local voice')
    flow_draft.add_argument('--style', choices=['tu_nhien', 'tin_tuc', 'doc_truyen'])
    flow_draft.add_argument('--root', help='measure-fit: local application installation root')
    flow_draft.add_argument('--timeout-s', type=float, help='measure-fit: required wall timeout, 0 < seconds <= 90')
    flow_draft.add_argument('--fill-content', action='store_true')
    flow_draft.epilog = ('measure-fit writes measurement only; exits: 0 fit, 3 overrun, '
                         '1 unavailable/runtime error, 2 invalid input. No retries or approval. '
                         'Legacy operations retain exit codes. Text <=300 chars; budget <=60s.')
    flow_draft.set_defaults(func=_cmd_script_flow_draft)

    flow_preview = sub.add_parser(
        "script-flow-preview", help="Import H2 local → structural preview; không approval/export",
        description="Local only. Media tối đa 64 MiB, JSON 5 MiB. Xóa active confirmations khi nạp session.")
    for flag in ('session', 'artifact', 'source', 'brief', 'output', 'attester', 'note'):
        flow_preview.add_argument('--' + flag, required=True)
    flow_preview.add_argument('--intent', required=True, choices=['brand_rewrite'])
    flow_preview.add_argument('--fill-content', action='store_true')
    flow_preview.set_defaults(func=_cmd_script_flow_preview)

    script_generate = sub.add_parser(
        "script-generate", help="Sinh 3 script từ Product Brief + formula")
    script_generate.add_argument("--brief", required=True,
                                 help="product-brief.json")
    script_generate.add_argument("--formula", required=True,
                                 help="script_formula.json")
    script_generate.add_argument("--output", required=True,
                                 help="product-scripts.json")
    script_generate.set_defaults(func=_cmd_script_generate)

    storyboard_build = sub.add_parser(
        "storyboard-build", help="Rút gọn script và tạo storyboard reviewable")
    storyboard_build.add_argument("--brief", required=True)
    storyboard_build.add_argument("--scripts", required=True,
                                  help="product-scripts.json")
    storyboard_build.add_argument("--variant", default="balanced",
                                  choices=["safe", "balanced", "strong_hook"])
    storyboard_build.add_argument("--max-duration", type=float, default=30.0)
    storyboard_build.add_argument("--output", required=True)
    storyboard_build.set_defaults(func=_cmd_storyboard_build)

    storyboard_render = sub.add_parser(
        "storyboard-render", help="Render storyboard JSON bằng asset local đã duyệt")
    storyboard_render.add_argument("--storyboard", required=True)
    storyboard_render.add_argument("--asset-root", required=True)
    storyboard_render.add_argument("--voice", default=None)
    storyboard_render.add_argument("--output", required=True)
    storyboard_render.add_argument("--width", type=int, default=1080)
    storyboard_render.add_argument("--height", type=int, default=1080)
    storyboard_render.set_defaults(func=_cmd_storyboard_render)

    audio_mix = sub.add_parser(
        "audio-mix", help="Mix nhạc/SFX local đã duyệt với voiceover")
    audio_mix.add_argument("--video", required=True)
    audio_mix.add_argument("--voice", required=True)
    audio_mix.add_argument("--spec", required=True)
    audio_mix.add_argument("--asset-root", required=True)
    audio_mix.add_argument("--output", required=True)
    audio_mix.set_defaults(func=_cmd_audio_mix)

    release_check = sub.add_parser(
        "marketing-release-check", help="Kiểm tra gate kỹ thuật và duyệt marketing")
    release_check.add_argument("--video", required=True)
    release_check.add_argument("--quality", required=True)
    release_check.add_argument("--metadata", required=True)
    release_check.add_argument("--approved-by", default="")
    release_check.add_argument("--review-note", default="")
    release_check.add_argument("--output", default=None)
    release_check.set_defaults(func=_cmd_marketing_release_check)

    ab_validate = sub.add_parser("ab-validate", help="Kiểm tra số liệu A/B thật từ platform")
    ab_validate.add_argument("--manifest", required=True)
    ab_validate.add_argument("--output", default=None)
    ab_validate.set_defaults(func=_cmd_ab_validate)

    watch = sub.add_parser(
        "watch", help="Theo dõi 1 thư mục, tự dub video mới xuất hiện "
                      "(mini-spec V25, chạy dài hạn tới khi Ctrl+C)")
    watch.add_argument("--input-dir", required=True, help="Thư mục theo dõi video mới")
    watch.add_argument("--output-dir", default=None,
                       help="Thư mục kết quả (mặc định theo target, xem 'dub')")
    watch.add_argument("--poll-interval", type=float, default=10.0,
                       help="Giây giữa mỗi lượt quét thư mục (mặc định: 10)")
    watch.add_argument("--stable-seconds", type=float, default=5.0,
                       help="File phải giữ nguyên kích thước bấy nhiêu giây "
                            "liên tục mới coi là ghi xong (mặc định: 5)")
    watch.add_argument("--voice", default=None, help="Tên giọng đọc (khớp danh mục)")
    watch.add_argument("--target", default="vi", help="Ngôn ngữ đích (mặc định: vi)")
    watch.add_argument("--source-lang", default="zh-CN",
                       help="Ngôn ngữ nguồn video (mặc định: zh-CN)")
    watch.add_argument("--bg-mode", default="demucs",
                       choices=["demucs", "duck", "none"])
    watch.add_argument("--bg-duck-db", type=float, default=-12.0)
    watch.add_argument("--skip-video", action="store_true")
    watch.add_argument("--subtitle-mode", default="none",
                       choices=["none", "soft", "burn"])
    watch.add_argument("--json", action="store_true",
                       help="In tiến trình dạng NDJSON ra stderr")
    watch.set_defaults(func=_cmd_watch)

    return parser


def main(argv: list[str] | None = None) -> int:
    # TRƯỚC khi phân tích đối số: FFmpeg nằm trong `bin` cạnh ứng dụng thì
    # phải vào PATH ngay, nếu không mọi `["ffmpeg", …]` trong `autodub/` chết
    # với [WinError 2]. GUI làm việc này lúc khởi động; CLI thì không ai làm
    # cho tới B7 (xem `tests/test_b7_ffmpeg_ngoai_gui.py`).
    vao_duong_ffmpeg()
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
