"""Run fresh Hermes web drafts and paired independent source checks on their exact text."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
import json
import os
from pathlib import Path
import random
import shutil
import signal
import sqlite3
import subprocess
import time
from datetime import datetime, timezone

from claim_pairs import freeze_source, isolated_profile, tool_log, tool_result, write_json


PROTOCOL_HASH = "61c28cb15f8786e48fb65547ccf3b4c91516fd8b2d4930fba033d3f74bfff36b"
ERRATUM_HASH = "f9a6450f6de2001bcbe93895b770a329bd50194eb02a770625fd6b75022049c0"


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def transcripts(db):
    if not db.exists():
        return []
    trace = []
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        for tool, content in conn.execute("select tool_name, content from messages where role='tool' order by id"):
            if tool and tool.startswith("mcp__sprut__"):
                trace.append({"tool": tool, "response": tool_result(content or "")})
    return trace


def ask(options, arm, case, protocol):
    path = options.output / f"{case['id']}-{arm}.json"
    draft_digest = None
    prompt = case["question"] + "\n\n" + protocol["draft_instruction"]
    if arm != "draft":
        draft = json.loads((options.output / f"{case['id']}-draft.json").read_text())
        draft_digest = digest(draft["answer"])
        if draft["protocol_sha256"] != PROTOCOL_HASH or draft_digest != draft["answer_sha256"]:
            raise ValueError("The frozen draft no longer matches its recorded digest")
        if not draft["answer"]:
            print("No draft to review", case["id"], flush=True)
            return
        prompt = f'{case["question"]}\n\nЧерновик:\n{draft["answer"]}\n\n{protocol["revision_instruction"]}'
    if arm == "plus":
        prompt += "\n" + protocol["plus_instruction"]
    if path.exists():
        previous = json.loads(path.read_text())
        if previous["prompt_sha256"] != digest(prompt) or previous["protocol_sha256"] != PROTOCOL_HASH:
            raise ValueError("An incompatible run exists in this directory")
        return
    run_review(options, arm, case["id"], prompt, path, PROTOCOL_HASH, draft_digest)


def run_review(options, arm, case_id, prompt, path, protocol_hash, draft_digest):
    """Execute one review with a fresh home, bounded tools and no shared history."""
    print("Started", case_id, arm, flush=True)
    with isolated_profile() as tmp:
        home = tmp / "profile"
        cwd = tmp / "empty"
        home.mkdir(mode=0o700)
        cwd.mkdir()
        selected = ["web"]
        plugin = options.plugin.resolve()
        shutil.copytree(plugin, home / "plugins" / plugin.name, ignore=shutil.ignore_patterns("__pycache__"))
        config = {
            "model": {"provider": "openai-codex", "default": "gpt-6.2-sol", "context_length": 250000},
            "agent": {"reasoning_effort": "high", "max_turns": 16, "run_budget_seconds": 180},
            "gateway": {"unmanaged_idle_exit_seconds": 5},
            "web": {"search_backend": "ddgs", "extract_backend": "mike-local-extract"},
            "plugins": {"enabled": [plugin.name]}, "mcp_servers": {}, "platform_toolsets": {"cli": selected},
        }
        if arm == "plus":
            selected.append("mcp-sprut")
            config["mcp_servers"]["sprut"] = {
                "command": str(options.python.absolute()), "args": ["-m", "sprut_search", "mcp", "--stdio"],
                "env": {"PYTHONPATH": str(options.snapshot), "PYTHONDONTWRITEBYTECODE": "1"},
            }
        (home / "config.yaml").write_text(json.dumps(config))
        shutil.copyfile(options.auth, home / "auth.json")
        (home / "auth.json").chmod(0o600)
        env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG", "PATH", "TMPDIR", "SSL_CERT_FILE")
               if k in os.environ}
        env.update(HERMES_HOME=str(home), HERMES_NO_UPDATE_CHECK="1", HERMES_CHECK_UPDATE="0", PYTHONUNBUFFERED="1")
        command = ["hermes", "chat", "--ignore-rules", "--oneshot", "--format", "stream-json",
                   "--provider", "openai-codex", "-m", "gpt-6.2-sol", "--reasoning", "high",
                   "-t", ",".join(selected), "--max-turns", "16", "--source", "tool", "-q", prompt]
        start = time.monotonic()
        started = datetime.now(timezone.utc).isoformat(timespec="seconds")
        timed_out = False
        with (tmp / "stream").open("w") as stream, (tmp / "errors").open("w") as errors:
            proc = subprocess.Popen(command, cwd=cwd, env=env, start_new_session=True, stdout=stream, stderr=errors)
            try:
                proc.wait(225)
            except subprocess.TimeoutExpired:
                timed_out = True
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(5)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
                    proc.wait()
        seconds = round(time.monotonic() - start, 2)
        answer = ""
        exit_event = None
        for line in (tmp / "stream").read_text(errors="replace").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict) and "exit_code" in event:
                exit_event, answer = event["exit_code"], event.get("text") or ""
        db = home / "state.db"
        counts, calls, order = tool_log(db)
        log_path = home / "logs" / "agent.log"
        registration = False
        if arm == "plus" and log_path.is_file():
            registration = any("MCP server 'sprut' (stdio): registered" in line and
                               "mcp__sprut__verify_claim" in line
                               for line in log_path.read_text(errors="replace").splitlines())
        write_json(path, {"protocol_sha256": protocol_hash, "prompt_sha256": digest(prompt),
                          "draft_sha256": draft_digest, "answer_sha256": digest(answer),
                          "case": case_id, "arm": arm, "started_utc": started,
                          "seconds": seconds, "returncode": proc.returncode, "exit_event": exit_event,
                          "timed_out": timed_out, "tools": counts, "source_order": order, "sprut_calls": calls,
                          "sprut_responses": transcripts(db), "verify_claim_registration_observed": registration,
                          "answer": answer})
    print("Finished", case_id, arm, seconds, len(answer), flush=True)


def blind(output, protocol, erratum_file):
    if hashlib.sha256(erratum_file.read_bytes()).hexdigest() != ERRATUM_HASH:
        raise ValueError("Incorrect locator erratum")
    erratum = json.loads(erratum_file.read_text())
    blind_dir = output / "blind"
    blind_dir.mkdir(exist_ok=True)
    key_path = output / "label-key.json"
    if key_path.exists():
        key = json.loads(key_path.read_text())
    else:
        key = {c["id"]: dict(zip(("A", "B"), random.SystemRandom().sample(["web", "plus"], 2)))
               for c in protocol["cases"]}
        write_json(key_path, key)
    for case in protocol["cases"]:
        case_id = case["id"]
        draft = json.loads((output / f"{case_id}-draft.json").read_text())
        answers = {}
        if draft["answer"]:
            for label, arm in key[case_id].items():
                report = json.loads((output / f"{case_id}-{arm}.json").read_text())
                if report["draft_sha256"] != digest(draft["answer"]):
                    raise ValueError("Revisions do not share a draft")
                answers[label] = report["answer"]
        packet = {"case": case, "grading": protocol["grading"], "draft": draft["answer"], "answers": answers}
        if case_id == erratum["case"]:
            packet["locator_erratum"] = erratum
        write_json(blind_dir / f"{case_id}.json", packet)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("arm", choices=("draft", "web", "plus", "blind"))
    parser.add_argument("protocol", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--auth", type=Path)
    parser.add_argument("--plugin", type=Path)
    parser.add_argument("--python", type=Path)
    parser.add_argument("--workers", default=3, type=int)
    parser.add_argument("--erratum", type=Path, default=Path(__file__).with_name("answer_pilot_locator.json"))
    options = parser.parse_args()
    if hashlib.sha256(options.protocol.read_bytes()).hexdigest() != PROTOCOL_HASH:
        parser.error("Protocol or questions changed")
    options.output = options.output.resolve()
    options.output.mkdir(parents=True, exist_ok=True)
    protocol = json.loads(options.protocol.read_text())
    if options.arm == "blind":
        blind(options.output, protocol, options.erratum)
        return
    if not options.auth or not options.auth.is_file() or not options.plugin or not options.plugin.is_dir():
        parser.error("Supply a local Hermes auth file and the web extractor plugin directory")
    with (options.output / f".{options.arm}.lock").open("a") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if options.arm == "plus":
            if not options.python or not options.python.is_file():
                parser.error("Supply a Python interpreter with the SPRUT MCP dependencies")
            options.snapshot = freeze_source(options.output)
        jobs = list(protocol["cases"])
        random.Random(20261128).shuffle(jobs)
        with ThreadPoolExecutor(max_workers=options.workers) as pool:
            list(pool.map(lambda case: ask(options, options.arm, case, protocol), jobs))


if __name__ == "__main__":
    main()
