"""
generate_test_report.py
───────────────────────
Runs the full schema validation suite and writes structured reports to
./reports/.  Generates both a machine-readable JSON report and a human-
readable text summary.

Usage:
    python generate_test_report.py [--output-dir ./reports] [--verbose]

Output files (timestamped):
    reports/dragonfly_schema_report_<YYYYMMDD_HHMMSS>.json
    reports/dragonfly_schema_report_<YYYYMMDD_HHMMSS>.txt
"""

import argparse
import json
import os
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_ROOT / "services" / "feature-store"))

import redis  # noqa: E402
from validate_schema import SchemaValidator, connect, _load_env  # noqa: E402
from dragonfly_schema import Keys, PIPELINE_STEPS  # noqa: E402


# ─── helpers ─────────────────────────────────────────────────────────────────

def _env(k: str, default: str = "") -> str:
    return os.environ.get(k, default)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _ts() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


# ─── namespace breakdown helper ───────────────────────────────────────────────

def _namespace_breakdown(results: list[dict]) -> dict[str, dict]:
    breakdown: dict[str, dict] = {}
    for r in results:
        ns = r["ns"]
        if ns not in breakdown:
            breakdown[ns] = {"passed": 0, "failed": 0, "total": 0, "checks": []}
        breakdown[ns]["total"] += 1
        if r["status"] == "PASS":
            breakdown[ns]["passed"] += 1
        else:
            breakdown[ns]["failed"] += 1
        if r["status"] == "FAIL":
            breakdown[ns]["checks"].append({
                "key":    r["key"],
                "check":  r["check"],
                "detail": r["detail"],
            })
    for ns_data in breakdown.values():
        t = ns_data["total"]
        p = ns_data["passed"]
        ns_data["coverage"] = f"{100 * p / t:.1f}%" if t else "N/A"
    return breakdown


# ─── TTL compliance check ─────────────────────────────────────────────────────

def _check_ttl_compliance(r_client: redis.Redis,
                           tenants: list[str]) -> dict:
    """
    Scans all tenant keys and verifies that non-immortal keys have a TTL set.
    Returns a summary dict.
    """
    immortal_ok_patterns = (
        "global:tenant:", ":seg:metrics:", ":ml:metrics:", ":intel:thresholds",
        ":intel:metrics:", ":llm:metrics:", ":gw:metrics:", ":mon:alerts:active",
        ":mon:health:dead_services", ":fs:model:", ":fs:ttl_index",
    )

    violations: list[str] = []
    checked = 0

    for tenant in tenants:
        for key in r_client.scan_iter(f"{tenant}:*"):
            checked += 1
            immortal = any(p in key for p in immortal_ok_patterns)
            if not immortal:
                ttl = r_client.ttl(key)
                if ttl == -1:
                    violations.append(key)

    # also check global
    for key in r_client.scan_iter("global:*"):
        checked += 1
        if key not in ("global:tenants", "global:schema_version"):
            immortal = any(p in key for p in immortal_ok_patterns)
            if not immortal:
                ttl = r_client.ttl(key)
                if ttl == -1:
                    violations.append(key)

    return {
        "checked": checked,
        "violations": len(violations),
        "violation_keys": violations[:20],   # cap at 20 for report
        "status": "PASS" if not violations else "FAIL",
    }


# ─── per-service latency sample check ─────────────────────────────────────────

def _check_latency_samples(r_client: redis.Redis, tenants: list[str]) -> dict:
    results = {}
    for tenant in tenants:
        k = Keys(tenant)
        for step in PIPELINE_STEPS:
            key = k.trace.step_latency_samples(step)
            count = r_client.zcard(key)
            results[f"{tenant}/{step}"] = count
    return results


# ─── text report formatter ────────────────────────────────────────────────────

def _format_text_report(report: dict) -> str:
    lines = []
    sep = "─" * 68

    def h(title: str) -> None:
        lines.append("")
        lines.append(sep)
        lines.append(f"  {title}")
        lines.append(sep)

    lines.append("╔" + "═" * 66 + "╗")
    lines.append("║{:^66}║".format("DragonflyDB Schema Validation Report"))
    lines.append("║{:^66}║".format(report["generated_at"]))
    lines.append("╚" + "═" * 66 + "╝")

    h("SUMMARY")
    s = report["summary"]
    lines.append(f"  Total checks      : {s['total']}")
    lines.append(f"  Passed            : {s['passed']}")
    lines.append(f"  Failed            : {s['failed']}")
    lines.append(f"  Coverage          : {s['coverage']}")
    lines.append(f"  Duration          : {s['duration_ms']} ms")
    lines.append(f"  Tenants checked   : {', '.join(report['tenants'])}")

    h("NAMESPACE BREAKDOWN")
    bd = report["namespace_breakdown"]
    lines.append(f"  {'Namespace':14s} {'Passed':>8}  {'Failed':>8}  {'Coverage':>10}  Status")
    lines.append("  " + "─" * 54)
    for ns, data in sorted(bd.items()):
        status = "PASS" if data["failed"] == 0 else "FAIL"
        lines.append(f"  {ns:14s} {data['passed']:>8}  {data['failed']:>8}  "
                     f"{data['coverage']:>10}  {status}")

    h("TENANT ISOLATION")
    iso = report["tenant_isolation"]
    lines.append(f"  Status            : {iso['status']}")
    if iso["overlapping_keys"]:
        lines.append(f"  Overlapping keys  : {iso['overlapping_keys']}")

    h("TTL COMPLIANCE")
    ttl = report["ttl_compliance"]
    lines.append(f"  Status            : {ttl['status']}")
    lines.append(f"  Keys checked      : {ttl['checked']}")
    lines.append(f"  Violations        : {ttl['violations']}")
    if ttl["violation_keys"]:
        for vk in ttl["violation_keys"]:
            lines.append(f"    - {vk}")

    h("PIPELINE STEP LATENCY SAMPLES")
    for entry, count in report.get("latency_samples", {}).items():
        lines.append(f"  {entry:45s}: {count} samples")

    if any(data["failed"] > 0 for data in bd.values()):
        h("FAILURES")
        for ns, data in sorted(bd.items()):
            for chk in data.get("checks", []):
                lines.append(f"  [{ns}] {chk['check']:15s} {chk['key'][:40]}")
                if chk["detail"]:
                    lines.append(f"         {chk['detail']}")

    h("RESULT")
    overall = "ALL CHECKS PASSED ✓" if s["failed"] == 0 else f"FAILED — {s['failed']} checks failed ✗"
    lines.append(f"  {overall}")
    lines.append("")

    return "\n".join(lines)


# ─── main ─────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", default=None)
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    _load_env()

    output_dir = Path(args.output_dir or _env("REPORT_OUTPUT_DIR", "./reports"))
    output_dir.mkdir(parents=True, exist_ok=True)

    tenant_a = _env("TEST_TENANT_A", "tenantA")
    tenant_b = _env("TEST_TENANT_B", "tenantB")
    tenants  = [tenant_a, tenant_b]
    call_id  = "test-call-001"

    print("[report] Connecting to DragonflyDB …")
    r_client = connect()

    print("[report] Running full schema validation …")
    t_start = time.monotonic()

    v = SchemaValidator(r_client, verbose=args.verbose)

    v.validate_global(tenants)
    for tenant in tenants:
        k = Keys(tenant)
        v.validate_seg(k, call_id)
        v.validate_ml(k, call_id)
        v.validate_fs(k)
        v.validate_intel(k, call_id)
        v.validate_llm(k)
        v.validate_gw(k)
        v.validate_mon(k)
        v.validate_trace(k, call_id)

    iso_ok_a = set(r_client.scan_iter(f"{tenant_a}:*"))
    iso_ok_b = set(r_client.scan_iter(f"{tenant_b}:*"))
    overlap  = list(iso_ok_a & iso_ok_b)

    duration_ms = int((time.monotonic() - t_start) * 1000)
    summary = v.summary()

    report = {
        "generated_at":     _now_iso(),
        "tenants":          tenants,
        "summary": {
            "total":    summary["total"],
            "passed":   summary["passed"],
            "failed":   summary["failed"],
            "coverage": summary["coverage"],
            "duration_ms": duration_ms,
        },
        "namespace_breakdown": _namespace_breakdown(summary["results"]),
        "tenant_isolation": {
            "status":          "PASS" if not overlap else "FAIL",
            "tenants_checked": tenants,
            "overlapping_keys": overlap[:10],
        },
        "ttl_compliance":    _check_ttl_compliance(r_client, tenants),
        "latency_samples":   _check_latency_samples(r_client, tenants),
        "all_results":       summary["results"],
    }

    ts = _ts()
    json_path = output_dir / f"dragonfly_schema_report_{ts}.json"
    txt_path  = output_dir / f"dragonfly_schema_report_{ts}.txt"

    json_path.write_text(json.dumps(report, indent=2))
    txt_path.write_text(_format_text_report(report))

    print(f"[report] Written: {json_path}")
    print(f"[report] Written: {txt_path}")
    print()
    print("[report] ── SUMMARY " + "─" * 48)
    print(f"[report]   Total keys checked : {summary['total']}")
    print(f"[report]   Passed             : {summary['passed']}")
    print(f"[report]   Failed             : {summary['failed']}")
    print(f"[report]   Coverage           : {summary['coverage']}")
    print(f"[report]   Tenant isolation   : {report['tenant_isolation']['status']}")
    print(f"[report]   TTL compliance     : {report['ttl_compliance']['status']}")
    print(f"[report]   Duration           : {duration_ms} ms")
    print("[report] " + "─" * 57)

    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
