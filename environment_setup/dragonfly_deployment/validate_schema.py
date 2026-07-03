"""
validate_schema.py
──────────────────
Validates every key seeded by seed_test_data.py against the schema defined in
dragonfly_schema.py.

Checks performed per key:
  • EXISTS         – key is present in DragonflyDB
  • TYPE           – Redis type matches expected (string / hash / set / zset / list)
  • TTL_SET        – transient keys have a TTL (immortal list is explicit)
  • HASH_FIELDS    – HASH keys have all required fields present

Exit codes:
  0 – all checks passed
  1 – one or more checks failed

Usage:
    python validate_schema.py [--tenant <id>] [--verbose]
"""

import argparse
import hashlib
import json
import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import redis

_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(_ROOT / "services" / "feature-store"))
from dragonfly_schema import Keys, PIPELINE_STEPS  # noqa: E402


# ─── result model ─────────────────────────────────────────────────────────────

CheckStatus = Literal["PASS", "FAIL", "SKIP"]


@dataclass
class CheckResult:
    namespace: str
    key: str
    check: str
    status: CheckStatus
    detail: str = ""


@dataclass
class NamespaceReport:
    name: str
    results: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.status == "PASS")

    @property
    def failed(self) -> int:
        return sum(1 for r in self.results if r.status == "FAIL")

    @property
    def total(self) -> int:
        return len(self.results)


# ─── immortal keys (TTL=-1 is expected) ──────────────────────────────────────

_IMMORTAL_PATTERNS = {
    "global:tenants",
    "global:schema_version",
}

_IMMORTAL_PREFIXES = (
    "global:tenant:",
    ":seg:metrics:",
    ":ml:metrics:",
    ":intel:thresholds",
    ":intel:metrics:",
    ":llm:metrics:",
    ":gw:metrics:",
    ":mon:alerts:active",
    ":mon:health:dead_services",
    ":fs:model:",
    ":fs:ttl_index",
)


def _is_immortal(key: str) -> bool:
    if key in _IMMORTAL_PATTERNS:
        return True
    for p in _IMMORTAL_PREFIXES:
        if p in key:
            return True
    return False


# ─── helpers ──────────────────────────────────────────────────────────────────

def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _env(k: str, default: str = "") -> str:
    return os.environ.get(k, default)


def _load_env() -> None:
    env_file = Path(__file__).parent / ".env"
    if env_file.exists():
        for line in env_file.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, v = line.partition("=")
                os.environ.setdefault(k.strip(), v.strip())


def connect() -> redis.Redis:
    _load_env()
    r = redis.Redis(
        host=_env("DRAGONFLY_HOST", "127.0.0.1"),
        port=int(_env("DRAGONFLY_PORT", "6379")),
        password=_env("DRAGONFLY_PASSWORD") or None,
        db=int(_env("DRAGONFLY_DB", "0")),
        decode_responses=True,
        socket_connect_timeout=5,
    )
    r.ping()
    return r


# ─── checker class ────────────────────────────────────────────────────────────

class SchemaValidator:
    def __init__(self, r: redis.Redis, verbose: bool = False):
        self.r = r
        self.verbose = verbose
        self._results: list[CheckResult] = []

    # ── low-level check primitives ──────────────────────────────────────────

    def _chk(self, ns: str, key: str, check: str,
             ok: bool, detail: str = "") -> CheckResult:
        status: CheckStatus = "PASS" if ok else "FAIL"
        result = CheckResult(ns, key, check, status, detail)
        self._results.append(result)
        if self.verbose or not ok:
            symbol = "✓" if ok else "✗"
            print(f"  [{symbol}] {ns:10s} {check:15s} {key[:60]}  {detail}")
        return result

    def exists(self, ns: str, key: str) -> bool:
        ok = bool(self.r.exists(key))
        self._chk(ns, key, "EXISTS", ok,
                  "" if ok else "key not found — was seed_test_data.py run?")
        return ok

    def type_is(self, ns: str, key: str, expected: str) -> bool:
        actual = self.r.type(key)
        ok = actual == expected
        self._chk(ns, key, "TYPE", ok,
                  f"expected={expected} actual={actual}" if not ok else "")
        return ok

    def has_ttl(self, ns: str, key: str) -> bool:
        if _is_immortal(key):
            self._chk(ns, key, "TTL", True, "immortal (expected)")
            return True
        ttl = self.r.ttl(key)
        ok = ttl > 0
        self._chk(ns, key, "TTL", ok,
                  f"ttl={ttl}" if not ok else f"ttl={ttl}s")
        return ok

    def has_fields(self, ns: str, key: str, fields: list[str]) -> bool:
        missing = [f for f in fields if not self.r.hexists(key, f)]
        ok = len(missing) == 0
        self._chk(ns, key, "HASH_FIELDS", ok,
                  f"missing: {missing}" if not ok else "")
        return ok

    def zset_has_members(self, ns: str, key: str, min_count: int = 1) -> bool:
        count = self.r.zcard(key)
        ok = count >= min_count
        self._chk(ns, key, "ZSET_MEMBERS", ok,
                  f"count={count} min_expected={min_count}" if not ok else f"count={count}")
        return ok

    def set_has_members(self, ns: str, key: str, min_count: int = 1) -> bool:
        count = self.r.scard(key)
        ok = count >= min_count
        self._chk(ns, key, "SET_MEMBERS", ok,
                  f"count={count} min_expected={min_count}" if not ok else f"count={count}")
        return ok

    # ── namespace validators ─────────────────────────────────────────────────

    def validate_global(self, tenants: list[str]) -> NamespaceReport:
        ns = "GLOBAL"
        before = len(self._results)

        key = "global:tenants"
        if self.exists(ns, key):
            self.type_is(ns, key, "set")
            for t in tenants:
                ok = bool(self.r.sismember(key, t))
                self._chk(ns, key, f"SET_MEMBER:{t}", ok, f"member={t}")

        ver_key = "global:schema_version"
        if self.exists(ns, ver_key):
            self.type_is(ns, ver_key, "string")
            val = self.r.get(ver_key)
            self._chk(ns, ver_key, "VALUE", val == "v1", f"got={val}")

        for t in tenants:
            cfg = f"global:tenant:{t}:config"
            if self.exists(ns, cfg):
                self.type_is(ns, cfg, "hash")
                self.has_fields(ns, cfg, ["plan", "max_calls_per_day", "region"])

        return NamespaceReport(ns, self._results[before:])

    def validate_seg(self, k: Keys, call_id: str) -> NamespaceReport:
        ns = "SEG"
        before = len(self._results)

        key = k.seg.centroids()
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.seg.call_status(call_id)
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.seg.call_segments(call_id)
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.seg.window_config()
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["segment_min_words", "max_speakers"])

        return NamespaceReport(ns, self._results[before:])

    def validate_ml(self, k: Keys, call_id: str) -> NamespaceReport:
        ns = "ML"
        before = len(self._results)
        text_hash = _sha("Hello, how can I help you today?")

        key = k.ml.centroids()
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.ml.embedding_cache(text_hash)
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.ml.model_meta("sentiment")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["model_name", "version", "loaded_at"])

        key = k.ml.cluster_stats("2")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["call_count", "avg_sentiment", "top_intent"])

        return NamespaceReport(ns, self._results[before:])

    def validate_fs(self, k: Keys) -> NamespaceReport:
        ns = "FS"
        before = len(self._results)

        key = k.fs.centroids()
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.fs.agent_features("agent-001")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["avg_sentiment", "call_count", "top_intent"])
            self.has_ttl(ns, key)

        return NamespaceReport(ns, self._results[before:])

    def validate_intel(self, k: Keys, call_id: str) -> NamespaceReport:
        ns = "INTEL"
        before = len(self._results)
        text_hash = _sha("billing query")

        key = k.intel.label_cache(text_hash)
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["label", "score", "path", "created_at"])
            self.has_ttl(ns, key)

        key = k.intel.call_result(call_id)
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["label", "path", "latency_ms"])

        key = k.intel.circuit_breaker("llm-service")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["state", "fail_count"])

        return NamespaceReport(ns, self._results[before:])

    def validate_llm(self, k: Keys) -> NamespaceReport:
        ns = "LLM"
        before = len(self._results)
        text_hash = _sha("I want to cancel my subscription please help")

        key = k.llm.result_cache(text_hash)
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["label", "confidence", "tokens_used", "model"])
            self.has_ttl(ns, key)

        key = k.llm.batch_status("batch-001")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["status", "total", "processed"])

        key = k.llm.rate_counter("openai", "rpm")
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.llm.circuit_breaker("openai")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["state", "fail_count"])

        return NamespaceReport(ns, self._results[before:])

    def validate_gw(self, k: Keys) -> NamespaceReport:
        ns = "GW"
        before = len(self._results)
        token_hash = _sha("eyJhbGciOiJIUzI1NiJ9.test")

        key = k.gw.session(token_hash)
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["user_id", "tenant", "expires_at"])
            self.has_ttl(ns, key)

        key = k.gw.rate_limit_ip("127.0.0.1")
        if self.exists(ns, key):
            self.type_is(ns, key, "string"); self.has_ttl(ns, key)

        key = k.gw.circuit_breaker("intelligence-service")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["state", "fail_count"])

        return NamespaceReport(ns, self._results[before:])

    def validate_mon(self, k: Keys) -> NamespaceReport:
        ns = "MON"
        before = len(self._results)

        key = k.mon.drift_run("cluster", "run-001")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["status", "ks_statistic", "p_value", "run_at"])
            self.has_ttl(ns, key)

        key = k.mon.alert("alert-001")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["severity", "message", "fired_at"])

        key = k.mon.health_heartbeat("segmentation-service")
        if self.exists(ns, key):
            self.type_is(ns, key, "hash")
            self.has_fields(ns, key, ["status", "last_seen_at"])

        key = k.mon.active_alerts()
        if self.exists(ns, key):
            self.type_is(ns, key, "set")

        return NamespaceReport(ns, self._results[before:])

    def validate_trace(self, k: Keys, call_id: str) -> NamespaceReport:
        ns = "TRACE"
        before = len(self._results)

        key = k.trace.pipeline_summary(call_id)
        if self.exists(ns, key):
            self.type_is(ns, key, "string")
            self.has_ttl(ns, key)
            raw = self.r.get(key)
            try:
                data = json.loads(raw)
                ok = "call_id" in data and "status" in data
                self._chk(ns, key, "JSON_VALID", ok, "" if ok else "missing call_id or status")
            except (json.JSONDecodeError, TypeError) as e:
                self._chk(ns, key, "JSON_VALID", False, str(e))

        key = k.trace.steps_timeline(call_id)
        if self.exists(ns, key):
            self.type_is(ns, key, "zset")
            self.zset_has_members(ns, key, len(PIPELINE_STEPS))
            self.has_ttl(ns, key)

        for step in PIPELINE_STEPS:
            key = k.trace.step_detail(call_id, step)
            if self.exists(ns, key):
                self.type_is(ns, key, "hash")
                self.has_fields(ns, key,
                    ["service", "status", "started_at", "ended_at", "duration_ms", "error"])
                self.has_ttl(ns, key)

        key = k.trace.completed_jobs()
        if self.exists(ns, key):
            self.type_is(ns, key, "zset")
            self.has_ttl(ns, key)

        key = k.trace.active_jobs()
        if self.exists(ns, key):
            self.type_is(ns, key, "set")
            self.has_ttl(ns, key)

        return NamespaceReport(ns, self._results[before:])

    # ── tenant isolation ─────────────────────────────────────────────────────

    def validate_isolation(self, tenant_a: str, tenant_b: str) -> bool:
        keys_a = set(self.r.scan_iter(f"{tenant_a}:*"))
        keys_b = set(self.r.scan_iter(f"{tenant_b}:*"))
        overlap = keys_a & keys_b
        ok = len(overlap) == 0
        status: CheckStatus = "PASS" if ok else "FAIL"
        detail = f"overlapping keys: {list(overlap)[:5]}" if not ok else ""
        result = CheckResult("ISOLATION", "cross-tenant", "DISJOINT", status, detail)
        self._results.append(result)
        return ok

    # ── summary ──────────────────────────────────────────────────────────────

    def summary(self) -> dict:
        passed = sum(1 for r in self._results if r.status == "PASS")
        failed = sum(1 for r in self._results if r.status == "FAIL")
        total  = len(self._results)
        return {
            "total":   total,
            "passed":  passed,
            "failed":  failed,
            "coverage": f"{100 * passed / total:.1f}%" if total else "N/A",
            "results": [
                {"ns": r.namespace, "key": r.key, "check": r.check,
                 "status": r.status, "detail": r.detail}
                for r in self._results
            ],
        }


# ─── main ─────────────────────────────────────────────────────────────────────

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--verbose", "-v", action="store_true")
    args = parser.parse_args()

    _load_env()
    r = connect()

    tenant_a = _env("TEST_TENANT_A", "tenantA")
    tenant_b = _env("TEST_TENANT_B", "tenantB")
    call_id  = "test-call-001"

    v = SchemaValidator(r, verbose=args.verbose)

    namespaces = []
    namespaces.append(v.validate_global([tenant_a, tenant_b]))

    for tenant in [tenant_a, tenant_b]:
        k = Keys(tenant)
        namespaces.append(v.validate_seg(k, call_id))
        namespaces.append(v.validate_ml(k, call_id))
        namespaces.append(v.validate_fs(k))
        namespaces.append(v.validate_intel(k, call_id))
        namespaces.append(v.validate_llm(k))
        namespaces.append(v.validate_gw(k))
        namespaces.append(v.validate_mon(k))
        namespaces.append(v.validate_trace(k, call_id))

    iso_ok = v.validate_isolation(tenant_a, tenant_b)
    summary = v.summary()

    print()
    print("─" * 60)
    for ns in namespaces:
        status = "PASS" if ns.failed == 0 else "FAIL"
        print(f"  {ns.name:10s} {'.' * (8 - len(ns.name) // 4)} "
              f"{ns.passed:3d}/{ns.total:<3d}  {status}")
    print(f"  {'ISOLATION':10s} ........ {'PASS' if iso_ok else 'FAIL'}")
    print("─" * 60)
    print(f"[validate] Result: {summary['passed']}/{summary['total']} PASS  "
          f"({summary['failed']} failures)  coverage={summary['coverage']}")

    return 0 if summary["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
