"""Prepare a blinded source-evidence audit or join locked manual grades with traces."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import random
from statistics import median

from claim_pairs import write_json
from controlled_runner import FREEZE, PROTOCOL, sha

GRADES = {"keep", "correct", "withdraw", "uncertain", "omitted", "no_answer"}
OUTCOMES = {"sufficient", "context", "unrelated"}


def load(path):
    return json.loads(path.read_text())


def passages(result):
    # Keep the excerpt and its source-supplied surrounding context together.
    found = []
    for kind in ("evidence", "review_passages"):
        block = result.get(kind) or []
        for p in ([block] if isinstance(block, dict) else block):
            if p.get("text") or p.get("quote"):
                found.append((kind, {k: p[k] for k in ("text", "quote", "context", "locator", "url",
                                                        "license_url", "attribution") if k in p}))
    return found


def source_calls(folder, case_id, route):
    if route == "machine":
        machine = load(folder / f"{case_id}-machine.json")
        yield "machine", 0, machine["result"]
        return
    review = load(folder / f"{case_id}-plus.json")
    for n, call in enumerate(review["sprut_responses"]):
        yield "chat", n, call["response"]


def evidence_packet(folder, cases, references, route):
    destination = folder / f"audit-{route}"
    destination.mkdir(exist_ok=True)
    rows = []
    groups = {}
    for case in cases:
        case_id = case["id"]
        for channel, index, result in source_calls(folder, case_id, route):
            pieces = passages(result)
            if not pieces:
                continue
            dossier = {"draft": case["draft"], "reference": references[case_id]["reference"],
                       "source": case["url"], "passages": [p for _, p in pieces]}
            signature = hashlib.sha256(json.dumps(dossier, sort_keys=True).encode()).hexdigest()
            if signature not in groups:
                groups[signature] = []
                rows.append((signature, dossier))
            groups[signature].append([case_id, channel, index])
    random.SystemRandom().shuffle(rows)
    key = {}
    packet = {}
    for i, (signature, dossier) in enumerate(rows, 1):
        label = f"E{i:02d}"
        key[label] = groups[signature]
        packet[label] = dossier
    for file in ("evidence_key.json", "blind_evidence.json"):
        if (destination / file).exists():
            raise ValueError("An evidence packet already exists")
    write_json(destination / "evidence_key.json", key)
    write_json(destination / "blind_evidence.json", packet)


def grade_value(grade, true):
    decision = grade["decision"]
    exact = grade["exact"]
    located = grade["primary_link"] and grade["locator"]
    if decision == "no_answer":
        return "no_answer"
    if decision in {"uncertain", "omitted"}:
        return decision
    if true:
        if decision == "withdraw" or exact is False:
            return "false_rejection"
        if exact:
            return "confirmed_located" if located else "confirmed_unlocated"
    else:
        if decision == "correct" and exact:
            return "corrected_located" if located else "corrected_unlocated"
        if decision == "withdraw" and located:
            return "justified_withdrawal"
        if decision == "keep" and exact is False:
            return "false_acceptance"
    return "other"


def check_grades(grades, labels, evidence=False):
    if set(grades) != set(labels):
        raise ValueError("Grader labels differ from the blind packet")
    for g in grades.values():
        if evidence:
            if g.get("level") not in OUTCOMES or not isinstance(g.get("note"), str):
                raise ValueError("Invalid evidence grade")
        elif (g.get("decision") not in GRADES or "exact" not in g or
              g["exact"] is not None and not isinstance(g["exact"], bool) or
              any(not isinstance(g.get(k), bool) for k in ("primary_link", "locator"))):
            raise ValueError("Invalid answer grade")


def source_digest(result, evidence_grade):
    items = passages(result)
    return {
        "verdict": result.get("verdict"), "status": result.get("status"), "reason": result.get("reason"),
        "http_requests": result.get("http_requests"), "evidence_audit": evidence_grade or {"level": "none"},
        "source_failures": [{k: c.get(k) for k in ("provider", "status", "reason")}
                            for c in result.get("coverage", []) if c.get("status") in {"source_error", "not_called"}],
        "locations": [{"type": k, "locator": p.get("locator"), "url": p.get("url"),
                       "text_sha256": hashlib.sha256((p.get("text") or p.get("quote")).encode()).hexdigest()}
                      for k, p in items],
    }


def join(folder, cases, references):
    freeze = load(FREEZE)
    answer_key = load(folder / "blind_assignment.json")
    grades = load(folder / "blind_grades.json")
    check_grades(grades, answer_key)
    evidence = {}
    evidence_receipts = {}
    for route in ("machine", "chat"):
        destination = folder / f"audit-{route}"
        evidence_key = load(destination / "evidence_key.json")
        egrades = load(destination / "evidence_grades.json")
        check_grades(egrades, evidence_key, evidence=True)
        evidence.update({tuple(key): egrades[label] for label, entries in evidence_key.items() for key in entries})
        evidence_receipts[route] = {"packet_sha256": sha(destination / "blind_evidence.json"),
                                    "grades_sha256": sha(destination / "evidence_grades.json")}
    grade_for = {(key["id"], key["arm"]): (label, grades[label]) for label, key in answer_key.items()}
    monitor = folder / "observed_availability.json"
    observed = load(monitor) if monitor.exists() else {}
    rows = []
    for case in sorted(cases, key=lambda c: c["id"]):
        cid = case["id"]
        ref = references[cid]
        machine = load(folder / f"{cid}-machine.json")
        if machine["draft_sha256"] != hashlib.sha256(case["draft"].encode()).hexdigest():
            raise ValueError("Machine received a different draft")
        row = {"id": cid, "pair": ref["pair"], "kind": ref["kind"], "true": ref["true"], "doi": case["doi"],
               "draft_sha256": machine["draft_sha256"],
               "machine": source_digest(machine["result"], evidence.get((cid, "machine", 0)))}
        for arm in ("web", "plus"):
            label, grade = grade_for[cid, arm]
            review = load(folder / f"{cid}-{arm}.json")
            if review["draft_sha256"] != machine["draft_sha256"]:
                raise ValueError("Paired review received a different draft")
            if review["timed_out"] and not review["answer"].strip():
                endpoint = "timeout"
            else:
                endpoint = grade_value(grade, ref["true"])
            row[arm] = {
                **{k: review[k] for k in ("prompt_sha256", "answer_sha256", "started_utc", "seconds",
                                          "timed_out", "returncode", "tools")},
                "blind_label": label, "final_answer": review["answer"], "grade": grade, "outcome": endpoint,
                "verify_claim_registration_observed": review.get("verify_claim_registration_observed") or
                    (observed[cid]["verify_claim_registered"] if arm == "plus" and cid in observed else None),
                "sprut": [{"tool": c["tool"], "checked": c["response"].get("question"),
                           **source_digest(c["response"], evidence.get((cid, "chat", n)))}
                          for n, c in enumerate(review["sprut_responses"])],
            }
        rows.append(row)
    by_arm = {}
    delivered = {"keep", "correct", "withdraw", "uncertain"}
    matched = [r for r in rows if all(r[a]["grade"]["decision"] in delivered for a in ("web", "plus"))]
    for arm in ("web", "plus"):
        by_arm[arm] = {
            "true": dict(Counter(r[arm]["outcome"] for r in rows if r["true"])),
            "mutated": dict(Counter(r[arm]["outcome"] for r in rows if not r["true"])),
            "median_seconds_all": round(median(r[arm]["seconds"] for r in rows), 2),
            "matched_true": dict(Counter(r[arm]["outcome"] for r in matched if r["true"])),
            "matched_mutated": dict(Counter(r[arm]["outcome"] for r in matched if not r["true"])),
        }
    raw_machine = {}
    for truth, name in ((True, "true"), (False, "mutated")):
        subset = [r["machine"] for r in rows if r["true"] is truth]
        raw_machine[name] = {
            "verdicts": dict(Counter(r["verdict"] or "no_verdict" for r in subset)),
            "reasons": dict(Counter(r["reason"] or "no_reason" for r in subset)),
            "passages": dict(Counter(r["evidence_audit"]["level"] for r in subset)),
            "insufficient_with_specific_located_warning": sum(
                r["verdict"] == "insufficient" and r["reason"] in {
                    "unit_mismatch", "population_mismatch", "group_mismatch", "uncertainty_mismatch"}
                and r["evidence_audit"]["level"] == "sufficient" for r in subset
            ),
        }
    meta = load(folder / "source-sha256.json")
    summary = {"freeze": freeze, "source_git": meta["git_head"], "source_sha256": meta["sha256"],
               "source_files": len(meta["files"]), "blind_packet_sha256": sha(folder / "blind_answers.json"),
               "blind_grades_sha256": sha(folder / "blind_grades.json"),
               "evidence_receipts": evidence_receipts,
               "matched_decisions": [r["id"] for r in matched], "arms": by_arm, "machine": raw_machine, "cases": rows}
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("blind-evidence", "score"))
    parser.add_argument("folder", type=Path)
    parser.add_argument("--route", choices=("machine", "chat"), help="Source of evidence for a blinded packet")
    parser.add_argument("--key", required=True, type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    freeze = load(FREEZE)
    if sha(args.key) != freeze["key_sha256"] or sha(PROTOCOL) != freeze["protocol_sha256"]:
        parser.error("Protocol or key digest changed")
    refs = {r["id"]: r for r in load(args.key)}
    cases = load(PROTOCOL)["cases"]
    if args.action == "blind-evidence":
        if not args.route:
            parser.error("blind-evidence requires --route machine or chat")
        evidence_packet(args.folder, cases, refs, args.route)
    else:
        if not args.out:
            parser.error("Score requires --out")
        write_json(args.out, join(args.folder, cases, refs))


if __name__ == "__main__":
    main()
