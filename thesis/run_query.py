"""
Runs a SELECT from a .sql file on the study database (Cloudflare D1) and
saves the result as a CSV file with the same name next to it,
e.g. objective/2_time/time.sql -> objective/2_time/time.csv.

Usage (from any folder):
    python thesis/run_query.py thesis/objective/2_time/time.sql
    python thesis/run_query.py --all          (every .sql file in thesis/)

Needs the worker's tools (uv, pywrangler) and a Cloudflare login
(wrangler login). 
"""
import csv
import json
import subprocess
import sys
from pathlib import Path

THESIS = Path(__file__).resolve().parent
WORKER = THESIS.parent / "worker"
DATABASE = "ai-readiness"


def run(sql_file: Path) -> Path:
    # Comment lines are dropped: a command starting with "--" would be read as an option.
    sql = "\n".join(line for line in sql_file.read_text(encoding="utf-8").splitlines()
                    if not line.lstrip().startswith("--")).strip()
    command = ["uv", "run", "pywrangler", "d1", "execute", DATABASE,
               "--remote", "--json", "--command", sql]
    result = subprocess.run(command, cwd=WORKER, capture_output=True, text=True)
    if result.returncode != 0:
        sys.exit(f"{sql_file.name} failed:\n{result.stdout}\n{result.stderr}")
    output = result.stdout
    # pywrangler prints an info line first; the JSON starts at the first line beginning with "[".
    lines = output.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("["))
    rows = json.loads("\n".join(lines[start:]))[-1]["results"]
    out = sql_file.with_suffix(".csv")
    with open(out, "w", newline="", encoding="utf-8") as f:
        if rows:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    print(f"{sql_file.relative_to(THESIS)} -> {out.relative_to(THESIS)} ({len(rows)} rows)")
    return out


if __name__ == "__main__":
    if sys.argv[1:] == ["--all"]:
        files = sorted(p for p in THESIS.rglob("*.sql") if ".venv" not in p.parts)
    else:
        files = [Path(a).resolve() for a in sys.argv[1:]]
    if not files:
        sys.exit(__doc__)
    for f in files:
        run(f)
