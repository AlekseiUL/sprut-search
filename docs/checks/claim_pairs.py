"""Run isolated Hermes chats or produce blinded inputs for an independent reader."""
import argparse
from collections import Counter
from contextlib import ExitStack, contextmanager
from concurrent.futures import ThreadPoolExecutor
import fcntl
import hashlib
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import random
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
from urllib.parse import urlsplit, urlunsplit

CASES = Path(__file__).with_name("claim-cases.json")
ROOT = Path(__file__).resolve().parents[2]
CASE_HASH = "19e9d1cd3da3e61d474e92ec129061d58410cdf92b2e9f23b4254e347a3e74f0"


def write_json(path, data):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=path.name, delete=False) as output:
        json.dump(data, output, ensure_ascii=False, indent=2)
        output.write("\n")
    os.replace(output.name, path)


def tree_digest(source):
    hashes = {}
    for file in sorted(source.rglob("*")):
        if file.is_file() and "__pycache__" not in file.parts and file.suffix != ".pyc":
            hashes[file.relative_to(source).as_posix()] = hashlib.sha256(file.read_bytes()).hexdigest()
    manifest = json.dumps(hashes, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(manifest).hexdigest(), hashes


def freeze_source(output):
    """One fresh importable source tree shared by every SPRUT-enabled session."""
    snapshot = output.resolve() / "source-snapshot"
    target = snapshot / "sprut_search"
    receipt = output / "source-sha256.json"
    if not receipt.exists():
        if target.exists():
            raise ValueError("Incomplete prior source snapshot; use a new output directory")
        snapshot.mkdir()
        shutil.copytree(ROOT / "src" / "sprut_search", target,
                        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        digest, files = tree_digest(target)
        if tree_digest(ROOT / "src" / "sprut_search")[0] != digest:
            raise ValueError("Source changed while preparing the snapshot; use a fresh output directory")
        rev = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
        write_json(receipt, {"sha256": digest, "files": files, "git_head": rev.stdout.strip(),
                             "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds")})
    elif tree_digest(target)[0] != json.loads(receipt.read_text())["sha256"]:
        raise ValueError("Stored SPRUT source differs from its frozen digest")
    return snapshot


def tool_result(text):
    if text.startswith("<untrusted_tool_result") and "\n\n" in text:
        text = text.split("\n\n", 1)[1].split("</untrusted_tool_result>", 1)[0]
    try:
        data = json.loads(text)
        if isinstance(data.get("result"), str):
            data = json.loads(data["result"])
        return data if isinstance(data, dict) else {}
    except (AttributeError, ValueError):
        return {}


def primary_links(tool, data):
    if tool == "web_search":
        section = data.get("data")
        items = section.get("web", []) if isinstance(section, dict) else []
    elif tool == "web_extract":
        items = data.get("results", [])
    else:
        return []
    links = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            url = urlsplit(item.get("url") or "")
            if url.scheme in ("https", "http") and url.hostname and "@" not in url.netloc:
                links.append(urlunsplit((url.scheme, url.netloc, url.path, "", "")))
        except (TypeError, ValueError):
            continue
    return links


def tool_log(db):
    counts = Counter()
    results = []
    source_order = []
    public_arguments = {}
    if not db.exists():
        return counts, results, source_order
    with sqlite3.connect(db.as_uri() + "?mode=ro", uri=True) as conn:
        for role, calls, name, content, tool_id in conn.execute(
                "select role,tool_calls,tool_name,content,tool_call_id from messages order by id"):
            if role == "assistant" and calls:
                for call in json.loads(calls):
                    function = call["function"]
                    counts[function["name"]] += 1
                    if function["name"].startswith("mcp__sprut__"):
                        args = function.get("arguments") or {}
                        if isinstance(args, str):
                            try:
                                args = json.loads(args)
                            except ValueError:
                                continue
                        if not isinstance(args, dict):
                            continue
                        public_arguments[call.get("id")] = {
                            k: v for k, v in args.items() if k in {
                                "claim", "doi", "locator", "identifier", "question", "query_en",
                                "row", "column", "table", "source", "method", "value", "intent",
                            }
                        }
            if role != "tool" or not name:
                continue
            if name in ("web_search", "web_extract"):
                source_order.append({"tool": name, "urls": primary_links(name, tool_result(content or ""))})
            if not name.startswith("mcp__sprut__"):
                continue
            source_order.append({"tool": name, "result_index": len(results)})
            data = tool_result(content or "")
            evidence = data.get("evidence", [])
            if isinstance(evidence, dict):
                evidence = [evidence]
            results.append({
                "tool": name, "arguments": public_arguments.get(tool_id, {}),
                "checked_question": data.get("question"), "checked_doi": data.get("doi"),
                "status": data.get("status"),
                "verdict": data.get("verdict"),
                "claims": len(data.get("claims") or []),
                "locators": [item.get("locator") for item in (evidence or []) if isinstance(item, dict)],
                "doi": [item.get("doi") or item.get("id") for item in data.get("records", [])],
                "reason": data.get("reason") or data.get("gaps") or [],
            })
    return dict(counts), results, source_order


def close_test_gateway(home):
    """Newer Hermes CLIs start an idle gateway for each isolated oneshot client."""
    auth = home / "auth.json"
    auth.unlink(missing_ok=True)
    state = home / "gateway_state.json"
    if not state.is_file():
        return
    try:
        data = json.loads(state.read_text())
        pid = int(data["pid"])
        if pid <= 1 or Path(data["hermes_home"]).resolve() != home.resolve():
            return
        argv = subprocess.run(["ps", "-p", str(pid), "-o", "command="], capture_output=True, text=True)
        if "gateway run" not in argv.stdout or "--idle-exit" not in argv.stdout:
            return
        os.kill(pid, signal.SIGTERM)
        for _ in range(100):
            time.sleep(.1)
            os.kill(pid, 0)
    except (FileNotFoundError, KeyError, ValueError, ProcessLookupError):
        pass


@contextmanager
def isolated_profile():
    with tempfile.TemporaryDirectory(prefix="sprut-pair-", ignore_cleanup_errors=True) as name:
        tmp = Path(name)
        try:
            yield tmp
        finally:
            close_test_gateway(tmp / "profile")


def attempt(options, spec, job):
    case, arm, repetition = job
    key = f"{case['id']}-{repetition}-{arm}"
    output = options.output / f"{key}.json"
    if output.exists():
        prior = json.loads(output.read_text())
        if prior["case_sha256"] != CASE_HASH or prior["model"] != options.model:
            raise ValueError(f"Incompatible saved case {key}")
        return
    print("Started", key, flush=True)
    with isolated_profile() as tmp:
        home = tmp / "profile"
        cwd = tmp / "empty"
        home.mkdir(mode=0o700)
        cwd.mkdir()
        selected = ["web"]
        config = {"model": {"provider": options.provider, "default": options.model, "context_length": 250000},
                  "agent": {"reasoning_effort": "high", "max_turns": 16, "run_budget_seconds": 180},
                  "gateway": {"unmanaged_idle_exit_seconds": 5},
                  "web": {"search_backend": "ddgs", "extract_backend": options.extractor},
                  "mcp_servers": {}, "platform_toolsets": {"cli": selected}}
        if options.plugin:
            plugin = options.plugin.resolve()
            shutil.copytree(plugin, home / "plugins" / plugin.name, ignore=shutil.ignore_patterns("__pycache__"))
            config["plugins"] = {"enabled": [plugin.name]}
        if arm == "plus":
            selected.append("mcp-sprut")
            config["mcp_servers"]["sprut"] = {
                "command": str(options.python.absolute()), "args": ["-m", "sprut_search", "mcp", "--stdio"],
                "env": {"PYTHONPATH": str(options.snapshot), "PYTHONDONTWRITEBYTECODE": "1"},
            }
        (home / "config.yaml").write_text(json.dumps(config), encoding="utf-8")
        dest = home / "auth.json"
        shutil.copyfile(options.auth, dest)
        dest.chmod(0o600)
        env = {k: os.environ[k] for k in ("HOME", "USER", "LOGNAME", "LANG", "PATH", "TMPDIR", "SSL_CERT_FILE")
               if k in os.environ}
        env.update(HERMES_HOME=str(home), HERMES_NO_UPDATE_CHECK="1", HERMES_CHECK_UPDATE="0",
                   PYTHONUNBUFFERED="1")
        command = ["hermes", "chat", "--ignore-rules", "--oneshot", "--format", "stream-json",
                   "--provider", options.provider, "-m", options.model, "--reasoning", "high",
                   "-t", ",".join(selected), "--max-turns", "16", "--source", "tool",
                   "-q", case["question"] + " " + spec["common_instruction"]]
        start = time.monotonic()
        with (tmp / "events").open("w") as stdout, (tmp / "errors").open("w") as stderr:
            process = subprocess.Popen(command, env=env, cwd=cwd, stdout=stdout, stderr=stderr,
                                       start_new_session=True)
            timeout = False
            try:
                process.wait(225)
            except subprocess.TimeoutExpired:
                timeout = True
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                    try:
                        process.wait(5)
                    except subprocess.TimeoutExpired:
                        os.killpg(process.pid, signal.SIGKILL)
                        process.wait()
        duration = round(time.monotonic() - start, 2)
        answer = ""
        exit_event = None
        for line in (tmp / "events").read_text(errors="replace").splitlines():
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if "exit_code" in event:
                exit_event = event["exit_code"]
                answer = event.get("text") or ""
        tools, sources, order = tool_log(home / "state.db")
        write_json(output, {"case": case["id"], "arm": arm, "repetition": repetition,
                            "case_sha256": CASE_HASH, "model": options.model, "provider": options.provider,
                            "seconds": duration, "returncode": process.returncode, "exit_event": exit_event,
                            "timed_out": timeout, "tools": tools, "sprut_returns": sources,
                            "source_order": order if sources else [], "answer": answer})
    print("Finished", key, process.returncode, duration, len(answer), flush=True)


def blind(options, spec):
    blind_dir = options.output / "blind"
    blind_dir.mkdir(exist_ok=True)
    key_path = options.output / "label-key.json"
    expected = [f"{c['id']}-{n}" for c in spec["cases"] for n in range(1, options.repetitions + 1)]
    if key_path.is_file():
        mapping = json.loads(key_path.read_text())
        if set(mapping) != set(expected):
            raise ValueError("Blinding key belongs to a different number of pairs")
    else:
        mapping = {}
        chooser = random.SystemRandom()
        for key in expected:
            arms = ["web", "plus"]
            chooser.shuffle(arms)
            mapping[key] = dict(zip(("A", "B"), arms))
        write_json(key_path, mapping)
    for case in spec["cases"]:
        for repetition in range(1, options.repetitions + 1):
            key = f"{case['id']}-{repetition}"
            pair = {}
            for label, arm in mapping[key].items():
                path = options.output / f"{key}-{arm}.json"
                if not path.exists() and options.partial:
                    break
                pair[label] = json.loads(path.read_text())["answer"]
            if len(pair) == 2:
                write_json(blind_dir / f"{key}.json", {"question": case["question"], "answers": pair})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("web", "plus", "both", "blind"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--partial", action="store_true", help="Blind completed pairs only")
    parser.add_argument("--auth", type=Path, help="Hermes authentication file, read locally into a temporary profile")
    parser.add_argument("--plugin", type=Path, help="Optional local Hermes web extraction plugin directory")
    parser.add_argument("--extractor", default="auto")
    parser.add_argument("--provider", default="openai-codex")
    parser.add_argument("--model", default="gpt-6.2-sol")
    parser.add_argument("--python", type=Path, default=Path(sys.executable),
                        help="Python with the MCP extra installed")
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--repetitions", type=int, default=2)
    options = parser.parse_args()
    if hashlib.sha256(CASES.read_bytes()).hexdigest() != CASE_HASH:
        parser.error("Frozen questions or reference answers have changed")
    spec = json.loads(CASES.read_text())
    options.output.mkdir(parents=True, exist_ok=True)
    if options.action == "blind":
        blind(options, spec)
        return
    if not options.auth or not options.auth.is_file():
        parser.error("A local Hermes auth file is required")
    arms = ["web", "plus"] if options.action == "both" else [options.action]
    with ExitStack() as locks:
        for arm in sorted(arms):
            handle = locks.enter_context((options.output / f".{arm}.lock").open("a"))
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                parser.error(f"Another {arm} runner is using this output directory")
        if "plus" in arms:
            options.snapshot = freeze_source(options.output)
        jobs = [(case, arm, rep) for rep in range(1, options.repetitions + 1)
                for case in spec["cases"] for arm in arms]
        random.Random(20261128).shuffle(jobs)
        with ThreadPoolExecutor(max_workers=options.workers) as pool:
            list(pool.map(lambda job: attempt(options, spec, job), jobs))


if __name__ == "__main__":
    main()
