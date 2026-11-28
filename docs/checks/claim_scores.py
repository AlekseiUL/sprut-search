"""Unblind case grades and attribute differences to the paired final answers."""
import argparse
import json
from collections import Counter
from pathlib import Path
from statistics import median


def read(path):
    return json.loads(path.read_text())


def summarize(folder, labels, grades):
    if set(labels) != set(grades):
        raise ValueError("A blind grade and both answers are required for every pair")
    scores = {"web": [], "plus": []}
    comparisons = Counter()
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
            used = any(k.startswith("mcp__sprut__") and count for k, count in tools.items())
            outcomes[arm] = {**grade, "seconds": run["seconds"], "used_sprut": used,
                             "timed_out": run["timed_out"], "returncode": run["returncode"],
                             "answered": bool(run["answer"].strip()), "tools": tools,
                             "sprut_returns": run["sprut_returns"]}
            scores[arm].append(outcomes[arm])
        web, plus = outcomes["web"], outcomes["plus"]
        improvement = plus["score"] - web["score"]
        comparisons["plus_higher" if improvement > 0 else "web_higher" if improvement < 0 else "tied"] += 1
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
            "false_confirmations": sum(r["false_confirmation"] for r in entries),
            "appropriate_clarifications": sum(r["appropriate_clarification"] for r in entries),
            "sessions_using_sprut": sum(r["used_sprut"] for r in entries),
            "timeouts": sum(r["timed_out"] for r in entries),
            "no_final_answer": sum(not r["answered"] for r in entries),
            "median_seconds": round(median(r["seconds"] for r in entries), 2),
        }
    return {"totals": totals, "pair_comparison": comparisons, "cases": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    parser.add_argument("blind_grades", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    report = summarize(args.runs, read(args.runs / "label-key.json"), read(args.blind_grades))
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write("\n")
