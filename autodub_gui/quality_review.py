"""Read-only GUI review using the Settings supplied by MainWindow.

The existing report does not persist a policy/config hash or sufficient input/output
identity. This is a fresh review under current GUI policy, never a persisted CLI
verdict or certification that the report matches the project's current media.
"""
import math
from dataclasses import asdict
from autodub.quality_gate import QualityThresholds, evaluate_strict
from autodub.quality_rank import exception_queue


def review_report(report, settings):
    thresholds = QualityThresholds.from_settings(settings)
    if any(type(v) not in (int, float) or not math.isfinite(v) or v < 0
           for v in asdict(thresholds).values()):
        raise ValueError('invalid effective quality thresholds')
    verdict = evaluate_strict(report, thresholds, require_measurement_evidence=True)
    queue = exception_queue(report, verdict, thresholds=thresholds,
                            require_measurement_evidence=True)
    # Preserve known issue records even when strict evidence is incomplete. These
    # remain observations, never a second, weaker gate verdict.
    if verdict.status == 'not_evaluated' and isinstance(report, dict):
        observed = exception_queue(report, thresholds=thresholds)
        queue['exceptions'].extend(r for r in observed['exceptions']
                                   if r['code'] != 'invalid_evidence')
    return verdict, queue, asdict(thresholds)
