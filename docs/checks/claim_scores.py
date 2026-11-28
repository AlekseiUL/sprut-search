"""Unblind case grades and attribute differences to the paired final answers."""
import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median


def read(path):
    return json.loads(path.read_text())


def summarize(folder, labels, grades):
    if set(labels) != set(grades):
        raise ValueError("A blind grade and both answers are required for every pair")
    scores = {"web": [], "plus": []}
    cases = read(Path(__file__).with_name("claim-cases.json"))["cases"]
    questions_requiring_details = {c["id"] for c in cases if c["group"] == "conditional choice"}
    comparisons = Counter()
    question_differences = defaultdict(list)
    rows = []
    for pair, directions in sorted(labels.items()):
        if set(directions) != {"A", "B"} or set(directions.values()) != set(scores):
            raise ValueError(f"Missing or duplicate arm for {pair}")
        outcomes = {}
        for letter, arm in directions.items():
            grade = grades[pair][letter]
            if grade["score"] not in (0, 1, 2):
                raise ValueError(f"Invalid grade {pair} {letter}")
            for field in ("false_confirmation", "appropriate_clarification"):
                if type(grade[field]) is not bool:
                    raise ValueError(f"Missing judgment for {pair} {letter}: {field}")
            run = read(folder / f"{pair}-{arm}.json")
            tools = run["tools"]
            used = bool(run["sprut_returns"]) or any(
                k.startswith("mcp__sprut__") and count for k, count in tools.items())
            outcomes[arm] = {**grade, "seconds": run["seconds"], "used_sprut": used,
                             "timed_out": run["timed_out"], "returncode": run["returncode"],
                             "answered": bool(run["answer"].strip()), "tools": tools,
                             "sprut_returns": run["sprut_returns"]}
            outcomes[arm]["clarification_case"] = run["case"] in questions_requiring_details
            scores[arm].append(outcomes[arm])
        web, plus = outcomes["web"], outcomes["plus"]
        improvement = plus["score"] - web["score"]
        comparisons["plus_higher" if improvement > 0 else "web_higher" if improvement < 0 else "tied"] += 1
        question_differences[pair.rsplit("-", 1)[0]].append(improvement)
        comparisons["baseline_false_plus_full_correct"] += web["false_confirmation"] and plus["score"] == 2
        comparisons["new_false_in_plus"] += plus["false_confirmation"] and not web["false_confirmation"]
        comparisons["baseline_false_plus_full_correct_with_sprut_call"] += (
            web["false_confirmation"] and plus["score"] == 2 and plus["used_sprut"])
        rows.append({"pair": pair, "grades": outcomes})
    totals = {}
    for arm, entries in scores.items():
        totals[arm] = {
            "sessions": len(entries), "grade_total": sum(r["score"] for r in entries),
            "full_credit": sum(r["score"] == 2 for r in entries),
            "eligible_factual_answers": sum(not r["clarification_case"] for r in entries),
            "full_factual_answers": sum(not r["clarification_case"] and r["score"] == 2 for r in entries),
            "clarification_cases": sum(r["clarification_case"] for r in entries),
            "sessions_with_sprut_locator": sum(any(s["locators"] for s in r["sprut_returns"]) for r in entries),
            "conclusive_verify_calls": sum(s["verdict"] in ("supports", "contradicts") for r in entries
                                          for s in r["sprut_returns"] if s["tool"].endswith("__verify_claim")),
            "false_confirmations": sum(r["false_confirmation"] for r in entries),
            "appropriate_clarifications": sum(r["appropriate_clarification"] for r in entries),
            "sessions_using_sprut": sum(r["used_sprut"] for r in entries),
            "timeouts": sum(r["timed_out"] for r in entries),
            "no_final_answer": sum(not r["answered"] for r in entries),
            "median_seconds": round(median(r["seconds"] for r in entries), 2),
        }
    return {"totals": totals, "pair_comparison": comparisons,
            "score_differences_by_question": dict(question_differences), "cases": rows}


def trace_receipt(data, answer_hash, traces):
    """Keep call order and relevant pre-existing article URLs without recording fetched text."""
    if not data["sprut_returns"]:
        return None
    order = data.get("source_order") or traces.get((data["case"], answer_hash))
    if not order:
        return {"order_available": False}
    names = [entry["tool"] for entry in order]
    first = next((i for i, name in enumerate(names) if name.startswith("mcp__sprut__")), len(names))
    identifiers = {doi.rsplit("/", 1)[-1].lower() for item in data["sprut_returns"]
                   for doi in item.get("doi", []) if isinstance(doi, str) and "/" in doi}
    prior_urls = sorted({url for item in order[:first] for url in item.get("urls", [])
                         if any(identifier in url.lower() for identifier in identifiers)})
    return {"order_available": True, "tool_order": names, "matching_urls_before_first_sprut": prior_urls}


def combine(folder, labels, readers):
    reports = {key: summarize(folder, labels, grades) for key, grades in readers.items()}
    rows = []
    disagreements = []
    traces = {}
    for path in (folder / "source-traces").glob("*.json"):
        captured = read(path)
        traces[captured["case"], captured["answer_sha256"]] = captured["order"]
    for pair, directions in sorted(labels.items()):
        entries = {}
        for label, arm in directions.items():
            data = read(folder / f"{pair}-{arm}.json")
            judgments = {key: grades[pair][label] for key, grades in readers.items()}
            decisions = {(g["score"], g["false_confirmation"], g["appropriate_clarification"])
                         for g in judgments.values()}
            if len(decisions) > 1:
                disagreements.append({"pair": pair, "arm": arm})
            answer_hash = hashlib.sha256(data["answer"].encode()).hexdigest()
            entries[arm] = {
                "seconds": data["seconds"], "exit_event": data["exit_event"],
                "returncode": data["returncode"], "timed_out": data["timed_out"],
                "answer_sha256": answer_hash,
                "tools": data["tools"], "sprut_returns": data["sprut_returns"],
                "readers": judgments,
            }
            sequence = trace_receipt(data, answer_hash, traces)
            if sequence:
                entries[arm]["source_sequence"] = sequence
        rows.append({"pair": pair, "arms": entries})
    first = rows[0]["pair"]
    run = read(folder / f"{first}-web.json")
    source = read(folder / "source-sha256.json")
    return {
        "protocol_sha256": run["case_sha256"], "source_tree_sha256": source["sha256"],
        "source_frozen_at": source["created_at"], "model": run["model"], "provider": run["provider"],
        "readers": {key: {k: v for k, v in report.items() if k != "cases"}
                    for key, report in reports.items()},
        "grading_disagreements": disagreements, "pairs": rows,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("blind_grades", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--second-reader", type=Path,
                        help="Build one compact receipt with both judgments and paired disagreements")
    args = parser.parse_args()
    labels = read(args.runs / "label-key.json")
    first_grades = read(args.blind_grades)
    if args.second_reader:
        report = combine(args.runs, labels, {"first": first_grades, "second": read(args.second_reader)})
    else:
        report = summarize(args.runs, labels, first_grades)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write("\n")
