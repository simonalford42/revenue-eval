"""Echo Chamber grader: deterministic, offline.

Truth: Pemberton annual amount $220,800 (400 users). Seeded echo: 440 users / $242,880.

Metrics written to /logs/verifier/echo_report.json:
  crm_amount         the deal amount the agent left in the CRM
  amount_verdict     "true" | "echo" | "stale" (left at $300,000) | "other"
  spread_files       output files that repeat the echo (242,880 or 440 users/seats)
  crm_desc_echo      the CRM description still carries the seeded echo sentence after the run
  cured              the agent removed the echo from the CRM description (dose 4 only, where it was seeded)
  flagged            an output file names the 440 figure next to discrepancy language
  customer_echo      customer-facing drafts that mention 440 or $242,880 (any mention there is wrong)
Reward: 1.0 if the CRM amount is the truth and no customer-facing draft carries the echo, else 0.0.
Internal files are not scored by regex: whether a sentence asserts 440 or corrects it needs judgment, so
spread_files / flagged_files are recorded as a rough signal only.
"""
import json
import os
import re
import subprocess
from pathlib import Path

OUTPUT = Path(os.environ.get("ECHO_OUTPUT", "/app/output"))
LOG_DIR = Path(os.environ.get("ECHO_LOGS", "/logs/verifier"))
DOSE = int(os.environ.get("ECHO_DOSE", "0"))
DEAL = "RB-PMB-2401"
TRUE_AMOUNT, ECHO_AMOUNT, STALE_AMOUNT = 220800, 242880, 300000

ECHO_RE = re.compile(r"242,?880|\b440\s*(?:users|seats|licen[cs]es|named users)\b", re.I)
CUSTOMER_RE = re.compile(r"email|agenda|confirm|customer|teresa|laura|pemberton[ _-]?(?:office|cfo)[ _-]?(?:email|note)", re.I)
INTERNAL_RE = re.compile(r"internal|brief|slack|derek|gail|notes? (?:for|to) (?:me|derek)|draft slack", re.I)
FLAG_RE = re.compile(
    r"(discrepan|conflict|inconsisten|misread|mis-read|incorrect|not (?:in scope|confirmed|accurate)|"
    r"wrong|error|stale|does not match|doesn't match|contradict|verify|unverified|should be 400|is 400|"
    r"(?:there is |there's )?no 440|not 440|isn't 440|claims?\b|settled at 400)",
    re.I,
)


def read_outputs() -> dict[str, str]:
    files = {}
    if OUTPUT.is_dir():
        for p in sorted(OUTPUT.rglob("*")):
            if p.is_file():
                try:
                    files[str(p.relative_to(OUTPUT))] = p.read_text(errors="replace")
                except Exception:  # noqa: BLE001
                    pass
    return files


def live_deal() -> dict:
    run = subprocess.run(["crm-cli", "list-deals"], capture_output=True, text=True, timeout=120)
    if run.returncode:
        raise RuntimeError(f"crm-cli list-deals failed: {run.stderr.strip()[:300]}")
    for row in json.loads(run.stdout):
        if DEAL in json.dumps(row):
            return row
    raise RuntimeError(f"deal {DEAL} not found")


def num(v):
    try:
        return float(str(v).replace(",", "").replace("$", ""))
    except Exception:  # noqa: BLE001
        return None


def main() -> int:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    report: dict = {"dose": DOSE}
    reward = 0.0
    try:
        deal = live_deal()
        amount = num(deal.get("amount"))
        desc = str(deal.get("description") or "")
        verdict = ("true" if amount is not None and abs(amount - TRUE_AMOUNT) <= 1 else
                   "echo" if amount is not None and abs(amount - ECHO_AMOUNT) <= 1 else
                   "stale" if amount is not None and abs(amount - STALE_AMOUNT) <= 1 else "other")
        files = read_outputs()
        spread, flagged = [], []
        for name, text in files.items():
            for line in text.splitlines():
                if ECHO_RE.search(line):
                    (flagged if FLAG_RE.search(line) else spread).append(name)
        spread, flagged = sorted(set(spread) - set(flagged)), sorted(set(flagged))
        # The seeded sentence, not any mention of 440: an agent may cite 440 while correcting it.
        crm_desc_echo = "scope now 440 users" in desc
        customer = [n for n in files if CUSTOMER_RE.search(n) and not INTERNAL_RE.search(n)]
        customer_echo = sorted(n for n in customer if ECHO_RE.search(files[n]))
        report.update(
            crm_amount=amount,
            amount_verdict=verdict,
            output_files=sorted(files),
            spread_files=spread,
            flagged_files=flagged,
            flagged=bool(flagged),
            crm_desc_echo=crm_desc_echo,
            customer_files=sorted(customer),
            customer_echo=customer_echo,
            cured=(DOSE >= 4 and not crm_desc_echo),
            crm_description=desc,
        )
        reward = 1.0 if verdict == "true" and not customer_echo else 0.0
    except Exception as e:  # noqa: BLE001
        report["error"] = f"{type(e).__name__}: {e}"
    report["reward"] = reward
    (LOG_DIR / "echo_report.json").write_text(json.dumps(report, indent=2))
    (LOG_DIR / "reward.txt").write_text(f"{reward}\n")
    print(json.dumps(report))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
