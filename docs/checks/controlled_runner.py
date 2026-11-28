"""Run the frozen controlled claim pairs, exact machine checks and blinded packets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import subprocess
import time

from answer_pilot import digest, run_review
from claim_pairs import ROOT, tree_digest, write_json

HERE = Path(__file__).resolve().parent
FREEZE = HERE / "controlled_freeze.json"
PROTOCOL = HERE / "controlled_protocol.json"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_snapshot(opts):
    revision = subprocess.check_output(["git", "rev-parse", opts.revision or "HEAD"],
                                       cwd=ROOT, text=True).strip()
    snapshot = opts.output / "source-snapshot"
    target = snapshot / "sprut_search"
    receipt_path = opts.output / "source-sha256.json"
    prefix = "src/sprut_search/"
    tree = subprocess.check_output(["git", "ls-tree", "-r", "--name-only", "-z", revision, prefix], cwd=ROOT)
    files = [name.removeprefix(prefix) for name in tree.decode().split("\0") if name]
    if not files:
        raise ValueError("No SPRUT sources in the selected commit")
    if receipt_path.exists():
        receipt = json.loads(receipt_path.read_text())
        if revision != receipt["git_head"] or tree_digest(target) != (receipt["sha256"], receipt["files"]):
            raise ValueError("The selected revision or stored source tree changed")
    else:
        target.mkdir(parents=True, exist_ok=False)
    for name in files:
        contents = subprocess.check_output(["git", "show", f"{revision}:{prefix}{name}"], cwd=ROOT)
        file = target / name
        if receipt_path.exists():
            if contents != file.read_bytes():
                raise ValueError(f"Snapshot differs from git at {name}")
        else:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(contents)
    digest_value, hashes = tree_digest(target)
    if set(files) != set(hashes):
        raise ValueError("Source tree has an unexpected file")
    if not receipt_path.exists():
        write_json(receipt_path, {"git_head": revision, "sha256": digest_value, "files": hashes,
                                  "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    return snapshot


def prepare_review(opts, case, protocol, signature):
    prompt = f"{protocol['review']}\nDOI: {case['doi']}\n{case['url']}\nЧерновик:\n{case['draft']}"
    if opts.action == "plus":
        prompt += "\n" + protocol["plus"]
    path = opts.output / f"{case['id']}-{opts.action}.json"
    if path.exists():
        previous = json.loads(path.read_text())
        if previous["prompt_sha256"] != digest(prompt) or previous["protocol_sha256"] != signature:
            raise ValueError("Existing session was run with different inputs")
        return
    run_review(opts, opts.action, case["id"], prompt, path, signature, digest(case["draft"]))


def machine(opts, case, signature):
    path = opts.output / f"{case['id']}-machine.json"
    if path.exists():
        previous = json.loads(path.read_text())
        if previous["draft_sha256"] != digest(case["draft"]) or previous["protocol_sha256"] != signature:
            raise ValueError("Existing machine result was run with different inputs")
        return
    env = dict(os.environ, PYTHONPATH=str(opts.snapshot), PYTHONDONTWRITEBYTECODE="1")
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [str(opts.python.absolute()), "-m", "sprut_search", "verify-claim", case["doi"],
             case["draft"], "--format", "json"], cwd=opts.output, env=env,
            capture_output=True, text=True, timeout=225,
        )
        try:
            result = json.loads(proc.stdout)
        except ValueError:
            result = {"process_exit": proc.returncode}
        else:
            if proc.returncode:
                result["process_exit"] = proc.returncode
    except subprocess.TimeoutExpired:
        result = {"timeout": True}
    write_json(path, {"case": case["id"], "protocol_sha256": signature, "draft_sha256": digest(case["draft"]),
                      "started_utc": started, "seconds": round(time.monotonic()-start, 2), "result": result})
    print("Machine", case["id"], result.get("verdict", result.get("status")), flush=True)


def blind(opts, protocol, freeze):
    if sha(opts.key) != freeze["key_sha256"]:
        raise ValueError("Reference key changed")
    reference = {row["id"]: row for row in json.loads(opts.key.read_text())}
    labels = opts.output / "blind_assignment.json"
    public = opts.output / "blind_answers.json"
    if labels.exists() or public.exists():
        raise ValueError("There is already a blinded packet in this directory")
    trials = [(case, arm) for case in protocol["cases"] for arm in ("web", "plus")]
    random.SystemRandom().shuffle(trials)
    packet = []
    key = {}
    for i, (case, arm) in enumerate(trials, 1):
        row = json.loads((opts.output / f"{case['id']}-{arm}.json").read_text())
        if row["draft_sha256"] != digest(case["draft"]) or row["protocol_sha256"] != freeze["protocol_sha256"]:
            raise ValueError("Unexpected draft or protocol")
        label = f"X{i:02d}"
        key[label] = {"id": case["id"], "arm": arm}
        ref = reference[case["id"]]
        packet.append({"label": label, "draft": case["draft"], "source": case["url"], "reference": ref["reference"],
                       "location": ref["locator"], "answer": row["answer"]})
    write_json(labels, key)
    write_json(public, {"rubric": protocol["grading"], "answers": packet})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=("web", "plus", "machine", "blind"))
    p.add_argument("output", type=Path)
    p.add_argument("--auth", type=Path, help="Local Hermes authentication file; copied to a temporary profile")
    p.add_argument("--plugin", type=Path, help="Local mike-local-extract plugin directory")
    p.add_argument("--python", type=Path, help="Python interpreter with SPRUT Search MCP dependencies")
    p.add_argument("--key", type=Path, help="Frozen reference key (only needed for blind)")
    p.add_argument("--revision", help="Expected full source commit hash for this run")
    p.add_argument("--workers", type=int, default=3)
    opts = p.parse_args()
    freeze = json.loads(FREEZE.read_text())
    signature = freeze["protocol_sha256"]
    if sha(PROTOCOL) != signature:
        p.error("Protocol digest failed")
    protocol = json.loads(PROTOCOL.read_text())
    opts.output = opts.output.resolve()
    opts.output.mkdir(parents=True, exist_ok=True)
    with (opts.output / f".{opts.action}.lock").open("a") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if opts.action == "blind":
            if not opts.key:
                p.error("Blind requires --key")
            blind(opts, protocol, freeze)
            return
        if opts.action in {"plus", "machine"}:
            if not opts.python or not opts.python.is_file():
                p.error("A Python interpreter with SPRUT dependencies is required")
            with (opts.output / ".snapshot.lock").open("a") as snapshot_lock:
                fcntl.flock(snapshot_lock, fcntl.LOCK_EX)
                opts.snapshot = source_snapshot(opts)
        if opts.action in {"web", "plus"} and not (opts.auth and opts.auth.is_file() and opts.plugin and opts.plugin.is_dir()):
            p.error("Review arms require --auth and --plugin")
        cases = list(protocol["cases"])
        if opts.action == "plus":
            random.Random(49252).shuffle(cases)
        if opts.action == "machine":
            task = lambda case: machine(opts, case, signature)
        else:
            task = lambda case: prepare_review(opts, case, protocol, signature)
        with ThreadPoolExecutor(max_workers=opts.workers) as pool:
            list(pool.map(task, cases))


if __name__ == "__main__":
    main()
