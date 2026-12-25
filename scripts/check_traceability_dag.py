#!/usr/bin/env python3
"""Gate A verifier & generator for traceability_dag.json (Kahn 0-cycle + md sync).

Note on graph semantics:
- `depends_on` defines directed dependency edges (`dep -> node`) verified by
  Kahn topological sort (strictly 0 cycles).
- `CAL-*` nodes have `depends_on: []` (exogenous calibration inputs). Their
  `target_reqs` field is informational metadata only (validated for referential
  integrity against existing `REQ-*` nodes, never expanded as dependency edges).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import defaultdict, deque
from dataclasses import dataclass
from pathlib import Path

REQ_ID_RE = re.compile(r"\AREQ-[A-Z]+-\d{3}\Z")
CAL_ID_RE = re.compile(r"\ACAL-\d{3}\Z")
BACKTICK_ID_RE = re.compile(r"\A`((?:REQ-[A-Z]+-\d{3})|(?:CAL-\d{3}))`\Z")
BACKTICK_REQ_RE = re.compile(r"\A`(REQ-[A-Z]+-\d{3})`\Z")

CAL_SOURCE_PHASE = {
    "CAL-001": "phase_1a",
    "CAL-002": "phase_1a",
    "CAL-003": "phase_1a_and_1c",
}


@dataclass(frozen=True)
class ValidationResult:
    ok: bool
    node_count: int
    edge_count: int
    errors: tuple[str, ...]


def _parse_backtick_list(
    raw: str,
    pattern: re.Pattern[str],
    sep: str,
    context: str,
    errors: list[str],
) -> list[str]:
    """Strictly parse a delimited list of backtick-quoted IDs (fail-closed)."""
    stripped = raw.strip()
    if stripped in ("`-`", "-"):
        return []
    if not stripped:
        errors.append(f"{context}: empty dependency/target cell (use '-' if none).")
        return []

    parsed: list[str] = []
    seen: set[str] = set()
    for token in stripped.split(sep):
        tok = token.strip()
        m = pattern.fullmatch(tok)
        if not m:
            errors.append(f"{context}: malformed ID token {tok!r} in cell {raw!r}.")
            continue
        item_id = m.group(1)
        if item_id in seen:
            errors.append(f"{context}: duplicate ID {item_id!r} in cell {raw!r}.")
            continue
        seen.add(item_id)
        parsed.append(item_id)
    return sorted(parsed)


def parse_requirements_md(req_path: Path) -> tuple[dict[str, dict], list[str]]:
    """Extract Ch.7 REQ rows and Ch.8 CAL rows from 要件定義.md with strict checks."""
    try:
        text = req_path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        return {}, [f"Failed to read {req_path}: {exc}"]

    errors: list[str] = []

    try:
        ch1_6, rest7 = text.split("## 7. 要件追跡マトリクス", 1)
        ch7, rest8 = rest7.split("## 8. Category B", 1)
        ch8, rest9 = rest8.split("## 9. 用語集", 1)
        ch10 = rest9.split("## 10. Stage 1", 1)[1].split("## 付録 A", 1)[0]
    except (IndexError, ValueError):
        return {}, [
            "Missing required section headers (Ch.7 / Ch.8 / Ch.9 / Ch.10 / Appendix A)"
            " in 要件定義.md"
        ]

    nodes: dict[str, dict] = {}
    for line in ch7.splitlines():
        m = re.match(
            r"^\| `(REQ-[A-Z]+-\d{3})` \| ([^|]+) \| ([^|]+) \| ([^|]+) \| ([^|]+) \|",
            line,
        )
        if not m:
            continue
        req_id = m.group(1).strip()
        req_type = m.group(2).strip()
        priority = m.group(3).strip()
        stage = m.group(4).strip()
        deps_raw = m.group(5).strip()
        deps = _parse_backtick_list(
            deps_raw, BACKTICK_ID_RE, ",", f"Ch.7 {req_id}.depends_on", errors
        )
        if req_id in nodes:
            errors.append(f"Duplicate REQ ID in Ch.7: {req_id}")
        nodes[req_id] = {
            "id": req_id,
            "node_kind": "REQ",
            "req_type": req_type,
            "priority": priority,
            "stage": stage,
            "depends_on": deps,
        }

    for line in ch8.splitlines():
        m = re.match(r"^\| `(CAL-\d{3})` \| ([^|]+) \|", line)
        if not m:
            continue
        cal_id = m.group(1).strip()
        target_reqs = _parse_backtick_list(
            m.group(2), BACKTICK_REQ_RE, "/", f"Ch.8 {cal_id}.target_req", errors
        )
        if cal_id in nodes:
            errors.append(f"Duplicate CAL ID in Ch.8: {cal_id}")
        nodes[cal_id] = {
            "id": cal_id,
            "node_kind": "CAL",
            "req_type": "CAL",
            "priority": "Must",
            "stage": "stage_1",
            "source_phase": CAL_SOURCE_PHASE.get(cal_id, "phase_1a"),
            "depends_on": [],
            "target_reqs": target_reqs,
        }

    # Cross-chapter completeness check (Ch.1-6 and Ch.10 vs Ch.7/Ch.8)
    ch1_6_reqs = set(re.findall(r"^\| `(REQ-[A-Z]+-\d{3})` \|", ch1_6, re.M))
    ch7_reqs = {nid for nid, item in nodes.items() if item["node_kind"] == "REQ"}
    ch8_cals = {nid for nid, item in nodes.items() if item["node_kind"] == "CAL"}
    ch10_reqs = set(re.findall(r"`(REQ-[A-Z]+-\d{3})`", ch10))
    ch10_cals = set(re.findall(r"`(CAL-\d{3})`", ch10))

    if ch1_6_reqs != ch7_reqs:
        errors.append(
            f"Ch.1-6 vs Ch.7 REQ mismatch: diff={sorted(ch1_6_reqs ^ ch7_reqs)}"
        )
    if ch7_reqs != ch10_reqs:
        errors.append(
            f"Ch.7 vs Ch.10 REQ mismatch: diff={sorted(ch7_reqs ^ ch10_reqs)}"
        )
    if ch8_cals != ch10_cals:
        errors.append(
            f"Ch.8 vs Ch.10 CAL mismatch: diff={sorted(ch8_cals ^ ch10_cals)}"
        )

    return nodes, errors


def validate_dag_data(
    data: dict,
    expected_nodes: dict[str, dict] | None = None,
) -> ValidationResult:
    """Validate schema, referential integrity, Kahn 0-cycle, and optional md sync."""
    errors: list[str] = []

    if not isinstance(data, dict):
        return ValidationResult(False, 0, 0, ("Root JSON must be an object.",))

    if data.get("schema_version") != "1.0":
        errors.append(f"Unsupported schema_version: {data.get('schema_version')!r}")

    raw_nodes = data.get("nodes")
    if not isinstance(raw_nodes, list) or not raw_nodes:
        return ValidationResult(
            False, 0, 0, tuple(errors + ["'nodes' must be a non-empty list."])
        )

    node_map: dict[str, dict] = {}
    for idx, item in enumerate(raw_nodes):
        if not isinstance(item, dict):
            errors.append(f"nodes[{idx}] is not an object.")
            continue
        nid = item.get("id")
        kind = item.get("node_kind")
        deps = item.get("depends_on")
        if not isinstance(nid, str) or not (
            REQ_ID_RE.fullmatch(nid) or CAL_ID_RE.fullmatch(nid)
        ):
            errors.append(f"nodes[{idx}] has invalid id: {nid!r}")
            continue
        if nid in node_map:
            errors.append(f"Duplicate node id: {nid}")
            continue
        if kind not in ("REQ", "CAL"):
            errors.append(f"Node {nid} has invalid node_kind: {kind!r}")
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            errors.append(f"Node {nid} has invalid depends_on list.")
            continue
        if len(deps) != len(set(deps)):
            errors.append(f"Node {nid} contains duplicate entries in depends_on.")
        if nid in deps:
            errors.append(f"Self-loop detected on node {nid}.")
        node_map[nid] = item

    # Referential integrity & build adjacency for Kahn's algorithm
    adj: dict[str, list[str]] = defaultdict(list)
    indeg: dict[str, int] = {nid: 0 for nid in node_map}
    edge_count = 0

    for nid, item in node_map.items():
        deps = item.get("depends_on", [])
        if isinstance(deps, list):
            for dep in deps:
                if dep not in node_map:
                    errors.append(f"Node {nid} depends on unknown node: {dep}")
                elif dep != nid:
                    adj[dep].append(nid)
                    indeg[nid] += 1
                    edge_count += 1

        if item.get("node_kind") == "CAL":
            treqs = item.get("target_reqs")
            if not isinstance(treqs, list) or not all(
                isinstance(t, str) for t in treqs
            ):
                errors.append(f"CAL node {nid} must have a valid target_reqs list.")
            else:
                if len(treqs) != len(set(treqs)):
                    errors.append(
                        f"CAL node {nid} has duplicate entries in target_reqs."
                    )
                for tr in treqs:
                    if tr not in node_map or node_map[tr].get("node_kind") != "REQ":
                        errors.append(
                            f"CAL node {nid} target_reqs references unknown REQ: {tr}"
                        )

    # Kahn topological sort
    queue: deque[str] = deque(sorted(n for n, deg in indeg.items() if deg == 0))
    visited = 0
    while queue:
        cur = queue.popleft()
        visited += 1
        for nxt in sorted(adj[cur]):
            indeg[nxt] -= 1
            if indeg[nxt] == 0:
                queue.append(nxt)

    if visited != len(node_map):
        cycle_nodes = sorted(n for n, deg in indeg.items() if deg > 0)
        errors.append(
            f"Cycle detected by Kahn sort "
            f"({len(cycle_nodes)} nodes in cycle or downstream of cycle): "
            + ", ".join(cycle_nodes)
        )

    # Optional bidirectional sync check against 要件定義.md
    if expected_nodes is not None:
        actual_ids = set(node_map.keys())
        expected_ids = set(expected_nodes.keys())
        missing = sorted(expected_ids - actual_ids)
        extra = sorted(actual_ids - expected_ids)
        if missing:
            errors.append(f"Missing nodes compared to 要件定義.md: {missing}")
        if extra:
            errors.append(f"Extra nodes not in 要件定義.md: {extra}")
        for nid in sorted(actual_ids & expected_ids):
            actual_deps = sorted(node_map[nid].get("depends_on", []))
            exp_deps = expected_nodes[nid]["depends_on"]
            if actual_deps != exp_deps:
                errors.append(
                    f"Dependency drift on {nid}: json={actual_deps} vs md={exp_deps}"
                )
            for field in ("node_kind", "req_type", "priority", "stage"):
                if node_map[nid].get(field) != expected_nodes[nid].get(field):
                    errors.append(
                        f"Metadata drift on {nid}.{field}: "
                        f"json={node_map[nid].get(field)!r} "
                        f"vs md={expected_nodes[nid].get(field)!r}"
                    )
            if expected_nodes[nid]["node_kind"] == "CAL":
                actual_treqs = sorted(node_map[nid].get("target_reqs", []))
                exp_treqs = expected_nodes[nid]["target_reqs"]
                if actual_treqs != exp_treqs:
                    errors.append(
                        f"target_reqs drift on {nid}: "
                        f"json={actual_treqs} vs md={exp_treqs}"
                    )

    return ValidationResult(
        ok=len(errors) == 0,
        node_count=len(node_map),
        edge_count=edge_count,
        errors=tuple(errors),
    )


def build_dag_payload(req_path: Path) -> tuple[dict | None, list[str]]:
    """Build deterministic traceability_dag.json payload from 要件定義.md."""
    nodes_map, errors = parse_requirements_md(req_path)
    if errors:
        return None, errors
    payload = {
        "schema_version": "1.0",
        "source_document": req_path.name,
        "source_version": "1.2.1",
        "source_status": "frozen_v1_2_1",
        "nodes": list(nodes_map.values()),
    }
    return payload, []


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate or regenerate traceability_dag.json (Kahn 0-cycle)."
    )
    parser.add_argument(
        "--dag",
        type=Path,
        default=Path("traceability_dag.json"),
        help="Path to traceability_dag.json",
    )
    parser.add_argument(
        "--req-md",
        type=Path,
        default=Path("docs/要件定義/main.md"),
        help="Path to 要件定義.md",
    )
    parser.add_argument(
        "--write-dag",
        action="store_true",
        help="Regenerate traceability_dag.json deterministically from 要件定義.md",
    )
    parser.add_argument(
        "--no-md-sync",
        action="store_true",
        help="Skip 要件定義.md sync check (local synthetic unit testing only)",
    )
    args = parser.parse_args(argv)

    if args.write_dag:
        payload, build_errors = build_dag_payload(args.req_md)
        if build_errors or payload is None:
            for err in build_errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        res = validate_dag_data(payload, expected_nodes=None)
        if not res.ok:
            for err in res.errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1
        args.dag.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        print(
            f"WROTE: {args.dag} "
            f"({res.node_count} nodes, {res.edge_count} edges, 0 cycles)."
        )
        return 0

    if not args.dag.is_file():
        print(f"ERROR: DAG file not found: {args.dag}", file=sys.stderr)
        return 1

    try:
        data = json.loads(args.dag.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"ERROR: Invalid DAG file {args.dag}: {exc}", file=sys.stderr)
        return 1

    expected_nodes: dict[str, dict] | None = None
    if not args.no_md_sync:
        if not args.req_md.is_file():
            print(f"ERROR: Requirements file not found: {args.req_md}", file=sys.stderr)
            return 1
        expected_nodes, md_errors = parse_requirements_md(args.req_md)
        if md_errors:
            for err in md_errors:
                print(f"ERROR: {err}", file=sys.stderr)
            return 1

    result = validate_dag_data(data, expected_nodes=expected_nodes)
    if not result.ok:
        for err in result.errors:
            print(f"ERROR: {err}", file=sys.stderr)
        return 1

    print(
        f"PASS: traceability_dag.json verified "
        f"({result.node_count} nodes, {result.edge_count} edges, 0 cycles)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
