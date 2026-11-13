import json

from autodub.cli import build_parser


def test_analyze_timeline_options_are_exposed():
    args = build_parser().parse_args([
        "analyze", "--file", "x.mp4", "--output-dir", "out",
        "--timeline-output", "timeline.json", "--auto-sync-gate", "gate.json",
    ])
    assert args.timeline_output == "timeline.json"
    assert args.auto_sync_gate == "gate.json"
