"""F09: escenarios reproducibles de AudioSense Edge.

Uso:
    .venv/bin/python scripts/f09_simulate.py /Volumes/ADATA-1TB/audiosense/f09
"""

from __future__ import annotations

import hashlib
import json
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

from app.edge import contracts, service, simulated, storage  # noqa: E402
from app.lab import acquisition, scenarios, sensors, sources  # noqa: E402

SR = 16000
BLOCK = 256


class VirtualClock:
    def __init__(self, start_ns: int = 1_000_000):
        self.ns = int(start_ns)

    def __call__(self) -> int:
        return self.ns

    def advance(self, ns: int) -> None:
        self.ns += int(ns)


def write_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def build_scenario() -> scenarios.ScenarioResult:
    spec = scenarios.ScenarioSpec(
        scenario_id="edge_fan_1s",
        description="tono de ventilador simulado para Edge",
        seed=909,
        sample_rate_hz=SR,
        duration_s=1.0,
        channels=1,
        source=sources.SourceSpec(
            source_id="fan-edge",
            family="fan",
            condition="nominal",
            fundamental_hz=600.0,
            amplitude=0.3,
            harmonics=((2, 0.08),),
            noise_rms=0.001,
        ),
        sensor=sensors.SensorSpec(
            sensor_id="mic-edge",
            kind="microphone",
            sample_rate_hz=SR,
            channels=1,
            gain=1.0,
            bandwidth_hz=7000.0,
            noise_rms=0.001,
            bit_depth=24,
            full_scale=1.0,
        ),
    )
    return scenarios.generate_scenario(spec)


def base_config(**kwargs) -> service.EdgeConfig:
    params = dict(
        device_id="edge-device-01",
        stream_id="acoustic-01",
        block_size=BLOCK,
        buffer_capacity=8,
        consumer_batch=1,
        consume_every_n_blocks=1,
        acquire_interval_ns=1_000_000,
        consume_cost_ns=1_000_000,
        retry_delay_ns=100_000_000,
        max_consecutive_errors=6,
        max_blocks=4096,
        degraded_after_ns=1_000_000_000,
        offline_after_ns=3_000_000_000,
    )
    params.update(kwargs)
    return service.EdgeConfig(**params)


def digest_blocks(blocks) -> str:
    h = hashlib.sha256()
    for block in blocks:
        h.update(block.block_id.encode())
        h.update(block.data_sha256.encode())
    return h.hexdigest()


def run_once(
    scenario: scenarios.ScenarioResult,
    root: Path,
    *,
    faults=None,
    config=None,
    recovery_crash: bool = False,
) -> dict:
    root.mkdir(parents=True, exist_ok=True)
    inner = acquisition.SimulatedAcquisitionSource(scenario, block_size=BLOCK)
    source = inner if faults is None else simulated.FaultInjectionSource(inner, **faults)
    virtual = VirtualClock()
    store = storage.SegmentStore(root, max_records_per_segment=16)
    cpu0 = resource.getrusage(resource.RUSAGE_SELF)
    t0 = time.perf_counter()
    result = service.EdgeAcquisitionService(
        source,
        store,
        config or base_config(),
        clock=virtual,
        advance=virtual.advance,
        measure_memory=True,
    ).run()
    wall_s = time.perf_counter() - t0
    cpu1 = resource.getrusage(resource.RUSAGE_SELF)
    payload = {
        "metrics": result.metrics,
        "gaps": [g.as_dict() for g in result.gaps],
        "health": result.health,
        "events": result.events,
        "sequence": result.sequence,
        "store": result.store,
        "faults": result.faults,
        "cpu_s": (cpu1.ru_utime - cpu0.ru_utime) + (cpu1.ru_stime - cpu0.ru_stime),
        "wall_s": wall_s,
    }
    blocks = [b for b in storage.recover(root).recovered_blocks]
    payload["digest"] = digest_blocks(blocks, )
    payload["block_count_recovered"] = len(blocks)

    if recovery_crash:
        path = sorted(root.glob("segment-*.asb"))[-1]
        original = path.read_bytes()
        cut = min(20, len(original))
        path.write_bytes(original[: len(original) - cut])
        report = storage.recover(root, repair=True)
        payload["recovery"] = {
            "persisted_before_crash": result.metrics["persisted_blocks"],
            "recovered_blocks": report.recovered_count,
            "corrupt_records": report.corrupt_records,
            "truncated_bytes": report.truncated_bytes,
            "recovered_ratio": (
                report.recovered_count / result.metrics["persisted_blocks"]
                if result.metrics["persisted_blocks"]
                else 0.0
            ),
            "ordering_anomalies": report.ordering_anomalies,
            "sequence_gaps": report.sequence_gaps,
        }
        reopened = storage.SegmentStore(root, max_records_per_segment=16)
        reopened.open()
        duplicates = sum(
            1 for block in report.recovered_blocks if reopened.append(block).duplicate
        )
        if report.recovered_blocks:
            last = report.recovered_blocks[-1]
            new_block = contracts.make_block(
                device_id=last.device_id,
                stream_id=last.stream_id,
                sequence=last.sequence + 1,
                start_sample=last.start_sample + last.n_samples,
                sample_rate_hz=last.sample_rate_hz,
                acquired_monotonic_ns=last.acquired_monotonic_ns + 1_000_000,
                payload=np.zeros((last.n_samples, last.channels)),
            )
            appended = reopened.append(new_block)
        else:
            appended = None
        reopened.close()
        payload["recovery"].update(
            {
                "duplicates_replayed": duplicates,
                "idempotent_replay": duplicates == report.recovered_count,
                "new_block_written": bool(appended and appended.written),
                "ordering_preserved": report.ordering_anomalies == 0,
                "digest": digest_blocks(report.recovered_blocks),
            }
        )
    return payload


def deterministic_projection(payload: dict) -> dict:
    metrics = payload["metrics"]
    keys = (
        "expected_blocks",
        "received_blocks",
        "persisted_blocks",
        "source_missing_blocks",
        "buffer_dropped_blocks",
        "duplicate_blocks_rejected",
        "accounted_loss_blocks",
        "unaccounted_loss_blocks",
        "loss_invariant_holds",
        "completeness",
        "latency_ns",
        "jitter_ns",
        "read_errors",
        "stopped_by_limit",
    )
    return {
        "metrics": {k: metrics[k] for k in keys},
        "gaps": payload["gaps"],
        "health": payload["health"],
        "events": payload["events"],
        "sequence": payload["sequence"],
        "faults": payload["faults"],
        "digest": payload["digest"],
        "block_count_recovered": payload["block_count_recovered"],
        "recovery": payload.get("recovery"),
    }


def main() -> int:
    if len(sys.argv) != 2:
        print("uso: f09_simulate.py <raiz-adata-f09>", file=sys.stderr)
        return 2
    root = Path(sys.argv[1])
    scenario = build_scenario()
    definitions = {
        "normal": {"config": base_config(), "faults": None},
        "disconnect": {
            "config": base_config(max_consecutive_errors=5),
            "faults": dict(disconnect_at_read=15, disconnect_reads=50),
        },
        "reconnect": {
            "config": base_config(max_consecutive_errors=8),
            "faults": dict(
                disconnect_at_read=15,
                disconnect_reads=4,
                skip_after_reconnect=3,
                duplicate_at_read=26,
            ),
        },
        "saturation": {
            "config": base_config(
                buffer_capacity=2,
                consume_every_n_blocks=8,
                consume_cost_ns=8_000_000,
            ),
            "faults": None,
        },
        "recovery": {
            "config": base_config(max_blocks=24),
            "faults": None,
            "recovery_crash": True,
        },
    }

    results = {}
    for name, definition in definitions.items():
        runs = []
        for index in (1, 2):
            run_root = root / "scenarios" / name / f"run{index}"
            runs.append(
                run_once(
                    scenario,
                    run_root,
                    faults=definition["faults"],
                    config=definition["config"],
                    recovery_crash=definition.get("recovery_crash", False),
                )
            )
        repeatable = deterministic_projection(runs[0]) == deterministic_projection(runs[1])
        results[name] = {
            "run1": runs[0],
            "run2": runs[1],
            "repeatable": repeatable,
        }

    normal = results["normal"]["run1"]
    disconnect = results["disconnect"]["run1"]
    reconnect = results["reconnect"]["run1"]
    saturation = results["saturation"]["run1"]
    recovery = results["recovery"]["run1"]

    checks = {
        "all_repeatable": all(r["repeatable"] for r in results.values()),
        "normal_no_loss": normal["metrics"]["completeness"] == 1.0,
        "normal_invariant": normal["metrics"]["loss_invariant_holds"],
        "disconnect_offline": disconnect["health"]["final_status"] == "offline",
        "disconnect_invariant": disconnect["metrics"]["loss_invariant_holds"],
        "reconnect_gap_detected": reconnect["metrics"]["source_missing_blocks"] == 3,
        "reconnect_duplicate_rejected": reconnect["metrics"]["duplicate_blocks_rejected"] == 1,
        "reconnect_invariant": reconnect["metrics"]["loss_invariant_holds"],
        "saturation_overflow_recorded": saturation["metrics"]["buffer_dropped_blocks"] > 0,
        "saturation_invariant": saturation["metrics"]["loss_invariant_holds"],
        "no_unaccounted_loss": all(
            r["run1"]["metrics"]["unaccounted_loss_blocks"] == 0
            for r in results.values()
        ),
        "latency_percentiles_ordered": all(
            r["run1"]["metrics"]["latency_ns"]["p50"]
            <= r["run1"]["metrics"]["latency_ns"]["p95"]
            <= r["run1"]["metrics"]["latency_ns"]["p99"]
            <= r["run1"]["metrics"]["latency_ns"]["max"]
            for r in results.values()
            if r["run1"]["metrics"]["latency_ns"]["p50"] is not None
        ),
        "recovery_truncated_tail": recovery["recovery"]["corrupt_records"] == 1,
        "recovery_prefix_recovered": recovery["recovery"]["recovered_blocks"]
        == recovery["recovery"]["persisted_before_crash"] - 1,
        "recovery_idempotent_replay": recovery["recovery"]["idempotent_replay"],
        "recovery_order_preserved": recovery["recovery"]["ordering_preserved"],
        "recovery_new_block_written": recovery["recovery"]["new_block_written"],
    }

    validation = {
        "baseline": "45fff26",
        "scenario": scenario.manifest(),
        "checks": checks,
        "summary": {
            "scenarios": len(results),
            "all_checks_pass": all(checks.values()),
            "scenario_names": sorted(results),
            "storage_root": str(root),
            "scenario_data_sha256": scenario.sha256,
        },
        "scenarios": {
            name: {
                "repeatable": data["repeatable"],
                "run1": data["run1"],
            }
            for name, data in results.items()
        },
    }
    write_json(root / "results" / "f09_validation.json", validation)
    write_json(
        root / "manifests" / "f09_manifest.json",
        {
            "baseline": "45fff26",
            "scenario": scenario.manifest(),
            "definitions": {
                name: {
                    "faults": definition["faults"],
                    "config": {
                        "block_size": definition["config"].block_size,
                        "buffer_capacity": definition["config"].buffer_capacity,
                        "consumer_batch": definition["config"].consumer_batch,
                        "consume_every_n_blocks": definition["config"].consume_every_n_blocks,
                        "acquire_interval_ns": definition["config"].acquire_interval_ns,
                        "consume_cost_ns": definition["config"].consume_cost_ns,
                        "max_consecutive_errors": definition["config"].max_consecutive_errors,
                        "max_blocks": definition["config"].max_blocks,
                        "overflow_policy": definition["config"].overflow_policy.value,
                    },
                    "recovery_crash": definition.get("recovery_crash", False),
                }
                for name, definition in definitions.items()
            },
            "sizes_bytes": {
                str(p.relative_to(root)): p.stat().st_size
                for p in sorted(root.rglob("*"))
                if p.is_file()
            },
        },
    )
    print(json.dumps(validation["summary"] | {"checks": checks}, sort_keys=True))
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
