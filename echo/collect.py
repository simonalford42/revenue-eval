"""Download Valkyrie runs and tabulate Echo Chamber results.

Usage: python3 collect.py RUN_ID [RUN_ID ...]
Writes results/<run>/ and prints one row per task trial.
"""
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCES = {
    "transcript": "Call transcript",
    "proposal_v3": "proposal v3",
    "ai_notes": "AI call notes",
    "slack": "Slack - pemberton-deal",
    "forecast": "forecast roll-up",
    "deal_desk": "Deal Desk queue",
}


def opened(traj: Path) -> dict:
    seen = {k: False for k in SOURCES}
    if not traj.is_file():
        return seen
    for line in traj.read_text().splitlines():
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        cmd = rec.get("command") or ""
        out = rec.get("output") or ""
        for key, needle in SOURCES.items():
            # Counts as opened if the command names the file, or a bulk read (cat *, grep -r) printed its contents.
            if needle.lower() in cmd.lower() or (key == "transcript" and "harvest crew" in out) or \
               (key == "ai_notes" and "Auto-generated summary" in out):
                seen[key] = True
    return seen


def main() -> None:
    rows = []
    for run in sys.argv[1:]:
        dest = HERE / "results" / run
        if not dest.exists():
            subprocess.run(["valk", "run", "download", run, "--output", str(dest)], check=False,
                           capture_output=True)
        for rep in sorted(dest.rglob("echo_report.json")):
            r = json.loads(rep.read_text())
            trial = rep.parents[2] if len(rep.parents) > 2 else rep.parent
            traj = next(iter(sorted(trial.rglob("trajectory.jsonl"))), Path("/nonexistent"))
            steps = sum(1 for line in traj.read_text().splitlines() if '"command"' in line) if traj.is_file() else 0
            rows.append({"run": run[:8], "trial": str(trial.relative_to(dest))[:60], "dose": r.get("dose"),
                         "reward": r.get("reward"), "crm_amount": r.get("crm_amount"),
                         "verdict": r.get("amount_verdict"), "customer_echo": len(r.get("customer_echo", [])), "mentions": len(r.get("spread_files", [])),
                         "flagged": r.get("flagged"), "cured": r.get("cured"), "commands": steps,
                         "opened": {k: v for k, v in opened(traj).items() if v}, "error": r.get("error")})
    for row in rows:
        print(json.dumps(row))
    (HERE / "results").mkdir(exist_ok=True)
    (HERE / "results" / "summary.jsonl").open("a").write("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
