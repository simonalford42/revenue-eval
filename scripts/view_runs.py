#!/usr/bin/env python3
"""Build a local HTML report of Valkyrie runs: per-task scores, every grading criterion, agent outputs, trajectory.

  python3 scripts/view_runs.py --agent modal-mini --watch 60     # all runs of an agent, refresh every 60 s
  python3 scripts/view_runs.py RUN_ID [RUN_ID ...]                # specific runs
  python3 scripts/view_runs.py --label rb-smoke-modal-mini

Writes runs_report.html (open it in a browser; with --watch it reloads itself) and caches downloads in
.runs_cache/. Criterion text for RevBench tasks comes from the fetched revbench/ folder, so run
scripts/fetch_revbench.sh first. Both RevBench grader formats (judge_core and llm_grader) are understood;
other graders (e.g. Echo) show their raw report.
"""
import argparse
import html
import json
import subprocess
import time
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".runs_cache"
TASKS = ROOT / "revbench" / "tasks"
TEXT_SUFFIXES = {".md", ".txt", ".csv", ".json", ".yaml", ".yml", ".html", ".log", ".py", ".sh"}
e = html.escape


def valk(*args: str):
    out = subprocess.run(["valk", *args, "--json"], capture_output=True, text=True)
    if out.returncode:
        raise SystemExit(f"valk {' '.join(args)} failed: {out.stderr.strip()[:300]}")
    return json.loads(out.stdout)


def list_runs(a) -> list[dict]:
    if a.run_ids:
        found = {r["id"]: r for r in valk("run", "list", "--wide", "--limit", "200")["benchmarks"]}
        return [found.get(i, {"id": i, "status": "?"}) for i in a.run_ids]
    args = ["run", "list", "--wide", "--limit", str(a.limit)]
    for flag, val in (("--agent", a.agent), ("--label", a.label), ("--benchmark", a.benchmark)):
        if val:
            args += [flag, val]
    return valk(*args)["benchmarks"]


def sync(run: dict) -> list[dict]:
    """Download finished tasks not yet cached; return task status rows."""
    tasks = valk("run", "tasks", run["id"])["tasks"]
    rdir = CACHE / run["id"]
    todo = [t["task_id"] for t in tasks if t["status"] in ("FINISHED", "ERROR", "FAILED")
            and not (rdir / t["task_id"] / ".done").exists()]
    if todo:
        subprocess.run(["valk", "run", "download", run["id"], "-o", str(rdir), "--task-ids", ",".join(todo)],
                       capture_output=True, text=True)
        for t in todo:
            (rdir / t).mkdir(parents=True, exist_ok=True)
            (rdir / t / ".done").touch()
    return tasks


def rubric_text(task: str) -> dict[str, str]:
    """Criterion id -> text from the local RevBench task (both grader formats)."""
    texts = {}
    tests = TASKS / task / "tests"
    for name, key, lst in (("rubric.json", "criterion", "criteria"), ("deterministic_checks.json", "description", "checks")):
        try:
            data = json.loads((tests / name).read_text())
        except (OSError, ValueError):
            continue
        for c in data.get(lst, []) if isinstance(data, dict) else []:
            if isinstance(c, dict) and "id" in c:
                crit = " [CRITICAL]" if c.get("critical") else ""
                texts[c["id"]] = f"{c.get(key) or c.get('criterion') or c.get('description') or ''}{crit}"
    return texts


def criteria_rows(report: dict, task: str) -> list[dict]:
    """Normalise both RevBench report formats to rows of id/type/passed/weight/text/note."""
    rows = []
    if isinstance(report.get("criteria"), list):  # judge_core format
        for c in report["criteria"]:
            ev = c.get("evidence") if isinstance(c.get("evidence"), dict) else {}
            note = ev.get("error") or ev.get("reason") or ""
            if ev.get("evidence"):
                note += f' | quote: "{ev["evidence"]}"'
            if "value" in ev or "values" in ev:
                note += f" | value: {ev.get('value', ev.get('values'))}"
            rows.append({"id": c.get("id"), "type": c.get("type", ""), "passed": bool(c.get("passed")),
                         "weight": c.get("weight", ""), "text": c.get("criterion", ""), "note": note.strip(" |"),
                         "error": bool(ev.get("error"))})
    for g in report.get("judges", []):  # llm_grader format (one block per judge model)
        texts = rubric_text(task)
        crit = set(report.get("critical_failed") or [])
        for c in g.get("criteria", []):
            cid = c.get("id")
            rows.append({"id": cid, "type": ("check" if str(cid).startswith("D") else "judge") + f" ({g.get('judge')})",
                         "passed": c.get("verdict") == "PASS", "weight": c.get("weight", ""),
                         "text": texts.get(cid, "") + (" [FAILED CRITICAL]" if cid in crit else ""),
                         "note": c.get("rationale", ""), "error": "missing from judge output" in str(c.get("rationale"))})
    return rows


def read_task(rdir: Path, task: str) -> dict:
    tdir = rdir / task
    info = {"reward": None, "report": {}, "outputs": [], "trajectory": None, "logs": []}
    for f in tdir.rglob("reward.txt"):
        try:
            info["reward"] = float(f.read_text().strip())
        except ValueError:
            pass
    for f in tdir.rglob("grading_report.json"):
        info["report"] = json.loads(f.read_text())
    for f in sorted(tdir.rglob("*")):
        if not f.is_file() or f.name.endswith((".tar.gz", ".zip")) or f.name == ".done":
            continue
        rel = f.relative_to(tdir).as_posix()
        if "verifier" in rel:
            continue
        if f.name == "trajectory.json":
            info["trajectory"] = f
        elif "/app/output" in f"/{rel}" or rel.startswith("artifacts/app"):
            info["outputs"].append(f)
        else:
            info["logs"].append(f)
    return info


def file_block(f: Path, base: Path) -> str:
    rel = f.relative_to(base).as_posix()
    if f.suffix.lower() in TEXT_SUFFIXES and f.stat().st_size < 400_000:
        return (f"<details><summary><code>{e(rel)}</code> ({f.stat().st_size:,} B)</summary>"
                f"<pre>{e(f.read_text(errors='replace'))}</pre></details>")
    return f'<div><a href="{f.as_uri()}"><code>{e(rel)}</code></a> ({f.stat().st_size:,} B, open locally)</div>'


def trajectory_block(path: Path) -> str:
    try:
        data = json.loads(path.read_text())
    except ValueError:
        return "<p>trajectory unreadable</p>"
    msgs = data.get("messages", []) if isinstance(data, dict) else []
    info = data.get("info", {}) if isinstance(data, dict) else {}
    head = f"<p>{len(msgs)} messages · exit status: <b>{e(str(info.get('exit_status')))}</b></p>"
    items = []
    for i, m in enumerate(msgs):
        content = m.get("content")
        if isinstance(content, list):
            content = "\n".join(str(c.get("text", c)) if isinstance(c, dict) else str(c) for c in content)
        content = str(content or "")
        short = content if len(content) < 6000 else content[:3000] + "\n…\n" + content[-2500:]
        items.append(f'<div class="msg {e(m.get("role", ""))}"><b>{i} · {e(m.get("role", ""))}</b><pre>{e(short)}</pre></div>')
    return head + f"<details><summary>show steps</summary>{''.join(items)}</details>"


def task_section(run: dict, t: dict, rdir: Path) -> tuple[str, dict]:
    task = t["task_id"]
    info = read_task(rdir, task) if t["status"] in ("FINISHED", "ERROR", "FAILED") else None
    rows = criteria_rows(info["report"], task) if info else []
    npass = sum(r["passed"] for r in rows)
    nerr = sum(r["error"] for r in rows)
    crit = (info or {}).get("report", {}).get("critical_failed") or []
    summary = {"task": task, "status": t["status"], "reward": info["reward"] if info else None,
               "passed": f"{npass}/{len(rows)}" if rows else "", "judge_errors": nerr, "critical": len(crit),
               "error": t.get("error_message") or (info or {}).get("report", {}).get("error"),
               "anchor": f"{run['id'][:8]}-{task}"}
    if not info:
        return f'<section id="{summary["anchor"]}"><h3>{e(task)} — {e(t["status"])}</h3></section>', summary
    rows.sort(key=lambda r: (r["passed"], str(r["id"])))
    trs = "".join(
        f'<tr class="{"pass" if r["passed"] else "fail"}{" err" if r["error"] else ""}"><td>{e(str(r["id"]))}</td>'
        f'<td>{"✓" if r["passed"] else "✗"}</td><td>{e(str(r["weight"]))}</td><td>{e(r["type"])}</td>'
        f'<td>{e(r["text"])}</td><td>{e(r["note"])}</td></tr>' for r in rows)
    report = info["report"]
    extra = ""
    if not rows and report:
        extra = f"<details open><summary>grading report</summary><pre>{e(json.dumps(report, indent=1)[:20000])}</pre></details>"
    if report.get("crm_changes"):
        extra += f"<details><summary>CRM changes</summary><pre>{e(json.dumps(report['crm_changes'], indent=1)[:20000])}</pre></details>"
    body = (f'<section id="{summary["anchor"]}"><h3>{e(task)} — reward {e(fmt(info["reward"]))}</h3>'
            + (f'<p class="bad">Error: {e(str(summary["error"]))}</p>' if summary["error"] else "")
            + (f'<p class="bad">Failed critical: {e(", ".join(crit))} (zeroes the reward)</p>' if crit else "")
            + (f'<p class="bad">{nerr} judge call(s) errored; those criteria count as failed.</p>' if nerr else "")
            + (f'<table><tr><th>id</th><th></th><th>w</th><th>type</th><th>criterion</th><th>grader note</th></tr>{trs}</table>' if rows else "")
            + extra
            + "<h4>Agent outputs</h4>" + ("".join(file_block(f, rdir / task) for f in info["outputs"]) or "<p>none</p>")
            + ("<h4>Trajectory</h4>" + trajectory_block(info["trajectory"]) if info["trajectory"] else "")
            + (f"<details><summary>other files ({len(info['logs'])})</summary>"
               + "".join(file_block(f, rdir / task) for f in info["logs"][:40]) + "</details>" if info["logs"] else "")
            + "</section>")
    return body, summary


def fmt(x) -> str:
    return "—" if x is None else f"{x:.3f}"


CSS = """body{font:14px system-ui,sans-serif;margin:24px;max-width:1400px}table{border-collapse:collapse;width:100%;margin:8px 0}
td,th{border:1px solid #ddd;padding:4px 6px;vertical-align:top;text-align:left}tr.pass td:nth-child(2){color:#1a7f37}
tr.fail td:nth-child(2){color:#cf222e;font-weight:bold}tr.err{background:#fff4e5}pre{white-space:pre-wrap;background:#f6f8fa;
padding:8px;max-height:500px;overflow:auto}section{border-top:2px solid #ccc;margin-top:24px}.bad{color:#cf222e}
.msg.assistant pre{background:#eef6ff}.msg.user pre{background:#f6f8fa}.hide-pass tr.pass{display:none}h2{margin-top:32px}"""


def build(a) -> Path:
    runs = list_runs(a)
    parts, summaries = [], []
    for run in runs:
        rdir = CACHE / run["id"]
        tasks = sync(run)
        model = run.get("model") or "(agent default)"
        parts.append(f'<h2>{e(run.get("agent_name", "?"))} · {e(model)} · {e(run.get("label") or "")} · '
                     f'<code>{run["id"][:8]}</code> · {e(run.get("status", ""))} · score {e(str(run.get("final_score")))}</h2>')
        for t in tasks:
            body, s = task_section(run, t, rdir)
            s.update(run=run["id"][:8], agent=run.get("agent_name"), model=model, label=run.get("label") or "")
            parts.append(body)
            summaries.append(s)
    rows = "".join(
        f'<tr><td><a href="#{s["anchor"]}">{e(s["task"])}</a></td><td>{e(s["run"])}</td><td>{e(str(s["agent"]))}</td>'
        f'<td>{e(s["model"])}</td><td>{e(s["label"])}</td><td>{e(s["status"])}</td><td><b>{fmt(s["reward"])}</b></td>'
        f'<td>{e(s["passed"])}</td><td class="{"bad" if s["judge_errors"] else ""}">{s["judge_errors"] or ""}</td>'
        f'<td class="{"bad" if s["critical"] else ""}">{s["critical"] or ""}</td><td class="bad">{e(str(s["error"] or ""))[:200]}</td></tr>'
        for s in summaries)
    refresh = f'<meta http-equiv="refresh" content="{a.watch}">' if a.watch else ""
    page = (f"<!DOCTYPE html><html><head><meta charset='utf-8'>{refresh}<title>Valkyrie runs</title><style>{CSS}</style></head>"
            f"<body><h1>Valkyrie runs</h1><p>Updated {time.strftime('%H:%M:%S')}"
            f"{f' · refreshing every {a.watch}s' if a.watch else ''} · "
            "<label><input type=checkbox onchange=\"document.body.classList.toggle('hide-pass',this.checked)\"> show failed criteria only</label></p>"
            "<table><tr><th>task</th><th>run</th><th>agent</th><th>model</th><th>label</th><th>status</th><th>reward</th>"
            f"<th>criteria passed</th><th>judge errors</th><th>critical failed</th><th>error</th></tr>{rows}</table>"
            + "".join(parts) + "</body></html>")
    a.out.write_text(page)
    return a.out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("run_ids", nargs="*")
    p.add_argument("--agent")
    p.add_argument("--label")
    p.add_argument("--benchmark")
    p.add_argument("--limit", type=int, default=20)
    p.add_argument("--watch", type=int, default=0, help="rebuild every N seconds (page reloads itself)")
    p.add_argument("--out", type=Path, default=ROOT / "runs_report.html")
    p.add_argument("--no-open", action="store_true")
    a = p.parse_args()
    out = build(a)
    print(f"wrote {out}")
    if not a.no_open:
        webbrowser.open(out.as_uri())
    while a.watch:
        time.sleep(a.watch)
        build(a)
        print(f"refreshed {time.strftime('%H:%M:%S')}")


if __name__ == "__main__":
    main()
