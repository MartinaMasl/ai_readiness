"""Evaluation metrics of the study, calculated from the database.

Only real respondents (codes not starting with "T") with a complete study
count: both assessments finished, each with all 12 subdimension results, and
the comparison questionnaire submitted. Excluded rows never count.

A. Metrics from the application's data
  A1  agreement of the scores between the formats
  A2  time per format and the gap in days between the two assessments
  A3  course of the chatbot conversation
  A4  order effects and whether the first report was seen first
B. Metrics from the comparison questionnaire
  B1  per format: ease of use, SEQ, expressiveness, perceived report accuracy
  B2  direct comparison: preference, more accurate report, free texts

The definitions (formulas) are printed with every table. Prints Markdown.

Run from the worker/ folder:
    uv run python scripts/study_metrics.py --remote > ../thesis/metrics_results.md
    uv run python scripts/study_metrics.py --remote --exclude R12 > ../thesis/metrics_without_R12.md
"""

import itertools
import json
import statistics
import sys
from datetime import datetime
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

import comparison  # noqa: E402
import scoring  # noqa: E402
import timing  # noqa: E402
from rubric import load_rubric  # noqa: E402
from show_log import query  # noqa: E402

RUBRIC = load_rubric()
SUBDIMENSIONS = [(d.name, s.name) for d in RUBRIC.dimensions for s in d.subdimensions]
COMPARISON = json.loads((Path(__file__).parent.parent / "src" / "comparison.json").read_text(encoding="utf-8"))
ITEMS = {q["id"]: q for s in COMPARISON["sections"] for q in s["items"]}


# --- statistics helpers ------------------------------------------------------

def describe(values: list[float]) -> str:
    """mean (SD); median [min–max]"""
    values = [v for v in values if v is not None]
    if not values:
        return "–"
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return (f"{statistics.mean(values):.2f} ({sd:.2f}); "
            f"{statistics.median(values):.2f} [{min(values):.2f}–{max(values):.2f}]")


def wilcoxon_exact(differences: list[float]) -> tuple[float, float, int] | None:
    """Wilcoxon signed-rank test, exact two-sided p by enumeration (zero
    differences dropped, average ranks for ties). Returns (W+, p, n used)."""
    d = [x for x in differences if x != 0]
    n = len(d)
    if n == 0:
        return None
    order = sorted(range(n), key=lambda i: abs(d[i]))
    ranks = [0.0] * n
    i = 0
    while i < n:  # average ranks for ties in |d|
        j = i
        while j + 1 < n and abs(d[order[j + 1]]) == abs(d[order[i]]):
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    w_plus = sum(r for r, x in zip(ranks, d) if x > 0)
    expected = sum(ranks) / 2
    observed = abs(w_plus - expected)
    extreme = sum(1 for signs in itertools.product((0, 1), repeat=n)
                  if abs(sum(r for r, s in zip(ranks, signs) if s) - expected) >= observed - 1e-9)
    return w_plus, extreme / 2 ** n, n


def test_text(differences: list[float]) -> str:
    result = wilcoxon_exact(differences)
    if result is None:
        return "all differences 0"
    w, p, n = result
    return f"W+ = {w:g}, n = {n}, exact p " + ("< 0.001" if p < 0.001 else f"= {p:.3f}")


def weighted_kappa(pairs: list[tuple[int, int]], categories=range(6)) -> float:
    """Cohen's kappa with quadratic weights for two raters on the 0–5 scale."""
    k = len(categories)
    n = len(pairs)
    observed = [[0] * k for _ in range(k)]
    for a, b in pairs:
        observed[a][b] += 1
    row = [sum(observed[i]) for i in range(k)]
    col = [sum(observed[i][j] for i in range(k)) for j in range(k)]
    weight = lambda i, j: (i - j) ** 2 / (k - 1) ** 2  # noqa: E731
    disagreement_obs = sum(weight(i, j) * observed[i][j] for i in range(k) for j in range(k)) / n
    disagreement_exp = sum(weight(i, j) * row[i] * col[j] for i in range(k) for j in range(k)) / n ** 2
    return 1 - disagreement_obs / disagreement_exp if disagreement_exp else float("nan")


def days(a: str, b: str) -> float:
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() / 86400


def balanced(values_by_order: dict[str, list[float]]) -> str:
    """Order-balanced mean: the mean of the two order groups' means."""
    means = [statistics.mean(v) for v in values_by_order.values() if v]
    return f"{statistics.mean(means):.2f}" if len(means) == 2 else "–"


# --- loading -------------------------------------------------------------------

def load(remote: bool) -> list[dict]:
    people = {r["code"]: r for r in query(
        "SELECT code, role, format_order, consent_at, feedback_submitted_at FROM respondents "
        "WHERE code NOT LIKE 'T%'", remote)}
    assessments = query(
        "SELECT id, respondent_code, format, created_at, finished_at, first_report_viewed_at, state "
        "FROM conversations WHERE excluded = 0 AND respondent_code IS NOT NULL", remote)
    results = {}
    for r in query("SELECT conversation_id, dimension, subdimension, level, insufficient_evidence, entry "
                   "FROM subdimension_results", remote):
        results.setdefault(r["conversation_id"], {})[(r["dimension"], r["subdimension"])] = r
    answers = {}
    for a in query("SELECT respondent_code, question_id, answer, content_version FROM comparison_responses "
                   "WHERE excluded = 0", remote):
        answers.setdefault(a["respondent_code"], {})[a["question_id"]] = a
    for a in assessments:
        if a["respondent_code"] in people:
            a["state"] = json.loads(a["state"])
            a["results"] = results.get(a["id"], {})
            people[a["respondent_code"]][a["format"]] = a
    complete = []
    for code, p in sorted(people.items()):
        ok = all(f in p and p[f]["finished_at"] and len(p[f]["results"]) == len(SUBDIMENSIONS)
                 for f in ("chatbot", "questionnaire")) and p["feedback_submitted_at"]
        if ok:
            p["answers"] = answers.get(code, {})
            complete.append(p)
    return complete


def scores(assessment: dict) -> dict:
    levels = {key: assessment["results"][key]["level"] for key in SUBDIMENSIONS}
    dims = {d.name: scoring.dimension_score([levels[(d.name, s.name)] for s in d.subdimensions])
            for d in RUBRIC.dimensions}
    overall = scoring.overall_score(list(dims.values()))
    return {"sub": levels, "dim": dims, "overall": overall}


def active_minutes(assessment: dict) -> float | None:
    if assessment["format"] == "chatbot":
        actions = timing.chatbot_actions(assessment["state"]["transcript"])
    else:
        actions = timing.questionnaire_actions(assessment["state"], assessment["finished_at"])
    seconds = timing.active_seconds(actions)
    return None if seconds is None else seconds / 60


def pause_count(assessment: dict) -> int | None:
    if assessment["format"] == "chatbot":
        return timing.pauses(timing.chatbot_actions(assessment["state"]["transcript"]))
    return timing.pauses(timing.questionnaire_actions(assessment["state"], assessment["finished_at"]))


# --- report ----------------------------------------------------------------------

def main() -> None:
    remote = "--remote" in sys.argv
    # --exclude R12,R05: leave these respondents out (for sensitivity analyses).
    excluded = (sys.argv[sys.argv.index("--exclude") + 1].split(",") if "--exclude" in sys.argv else [])
    people = [p for p in load(remote) if p["code"] not in excluded]
    n = len(people)
    out = []
    w = out.append
    for p in people:
        p["s_c"] = scores(p["chatbot"])
        p["s_q"] = scores(p["questionnaire"])
        first, second = (("chatbot", "questionnaire") if p["format_order"] == "chatbot_first"
                         else ("questionnaire", "chatbot"))
        p["first"], p["second"] = p[first], p[second]

    roles = {r: sum(1 for p in people if p["role"] == r) for r in ("technical", "business")}
    orders = {o: sum(1 for p in people if p["format_order"] == o) for o in ("chatbot_first", "questionnaire_first")}
    w("# Study metrics\n")
    w(f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} from the {'live' if remote else 'local'} database. "
      f"Complete respondents: **n = {n}** ({', '.join(p['code'] for p in people)}); "
      f"technical {roles['technical']}, business {roles['business']}; "
      f"chatbot first {orders['chatbot_first']}, questionnaire first {orders['questionnaire_first']}."
      + (f" Left out on purpose: {', '.join(excluded)}." if excluded else "") + "\n")
    w("Notation: for respondent *i* and subdimension *j*, *c<sub>ij</sub>* is the chatbot's level and "
      "*q<sub>ij</sub>* the questionnaire's (0–5); *d<sub>ij</sub> = c<sub>ij</sub> − q<sub>ij</sub>*. "
      "Descriptive values are given as mean (SD); median [min–max]. Tests are exact two-sided Wilcoxon "
      "signed-rank tests on paired differences (zero differences dropped); with this sample size they are indicative only.\n")

    # A1 -------------------------------------------------------------------------
    w("## A1. Agreement of the scores between the formats\n")
    pairs = [(p["s_c"]["sub"][k], p["s_q"]["sub"][k]) for p in people for k in SUBDIMENSIONS]
    N = len(pairs)
    exact = sum(1 for c, q in pairs if c == q)
    adjacent = sum(1 for c, q in pairs if abs(c - q) <= 1)
    diffs = [c - q for c, q in pairs]
    w("| Metric | Formula | Value |\n|---|---|---|")
    w(f"| Exact agreement | (1/N) Σ [c<sub>ij</sub> = q<sub>ij</sub>], N = n × 12 | {exact}/{N} = {exact / N:.1%} |")
    w(f"| Agreement within ±1 level | (1/N) Σ [\\|d<sub>ij</sub>\\| ≤ 1] | {adjacent}/{N} = {adjacent / N:.1%} |")
    w(f"| Mean difference (bias) | (1/N) Σ d<sub>ij</sub>; > 0 = chatbot higher | {statistics.mean(diffs):+.2f} |")
    w(f"| Mean absolute difference | (1/N) Σ \\|d<sub>ij</sub>\\| | {statistics.mean(abs(d) for d in diffs):.2f} |")
    w(f"| Chatbot higher / equal / lower | counts of d<sub>ij</sub> > 0, = 0, < 0 | "
      f"{sum(d > 0 for d in diffs)} / {sum(d == 0 for d in diffs)} / {sum(d < 0 for d in diffs)} |")
    w(f"| Weighted kappa | Cohen's κ, quadratic weights, all N pairs | {weighted_kappa(pairs):.2f} |")
    w("")

    w("Per subdimension (n pairs each):\n")
    w("| Dimension | Subdimension | Exact agreement | Mean chatbot | Mean questionnaire | Mean d |\n|---|---|---|---|---|---|")
    for key in SUBDIMENSIONS:
        cs = [p["s_c"]["sub"][key] for p in people]
        qs = [p["s_q"]["sub"][key] for p in people]
        ex = sum(1 for c, q in zip(cs, qs) if c == q)
        w(f"| {key[0]} | {key[1]} | {ex}/{n} | {statistics.mean(cs):.2f} | {statistics.mean(qs):.2f} | "
          f"{statistics.mean(c - q for c, q in zip(cs, qs)):+.2f} |")
    w("")

    w("Dimension and overall scores (score = mean of subdimensions; level = ⌊score⌋):\n")
    w("| | Chatbot | Questionnaire | Mean d (chatbot − questionnaire) | Same level | Test |\n|---|---|---|---|---|---|")
    for d in RUBRIC.dimensions:
        cs = [float(p["s_c"]["dim"][d.name]) for p in people]
        qs = [float(p["s_q"]["dim"][d.name]) for p in people]
        same = sum(1 for p in people if scoring.maturity_level(p["s_c"]["dim"][d.name])
                   == scoring.maturity_level(p["s_q"]["dim"][d.name]))
        # exact Fractions, so equal differences stay tied (floats would break ties and change the ranks)
        dd = [p["s_c"]["dim"][d.name] - p["s_q"]["dim"][d.name] for p in people]
        w(f"| {d.name} | {describe(cs)} | {describe(qs)} | {float(statistics.mean(dd)):+.2f} | {same}/{n} | {test_text(dd)} |")
    cs = [float(p["s_c"]["overall"]) for p in people]
    qs = [float(p["s_q"]["overall"]) for p in people]
    dd = [p["s_c"]["overall"] - p["s_q"]["overall"] for p in people]
    same = sum(1 for p in people if scoring.maturity_level(p["s_c"]["overall"]) == scoring.maturity_level(p["s_q"]["overall"]))
    w(f"| **Overall** | {describe(cs)} | {describe(qs)} | {float(statistics.mean(dd)):+.2f} | {same}/{n} | {test_text(dd)} |")
    w("")
    ie_c = sum(p["chatbot"]["results"][k]["insufficient_evidence"] for p in people for k in SUBDIMENSIONS)
    ie_q = sum(p["questionnaire"]["results"][k]["insufficient_evidence"] for p in people for k in SUBDIMENSIONS)
    w(f"Subdimensions flagged `insufficient_evidence`: chatbot {ie_c}/{N} ({ie_c / N:.0%}; at least one criterion "
      f"without evidence), questionnaire {ie_q}/{N} ({ie_q / N:.0%}; \"I don't know\" chosen).\n")

    w("Per respondent:\n")
    w("| Respondent | Role | Order | Overall chatbot | Overall questionnaire | d | Exact agreement (of 12) |\n|---|---|---|---|---|---|---|")
    for p in people:
        ex = sum(1 for k in SUBDIMENSIONS if p["s_c"]["sub"][k] == p["s_q"]["sub"][k])
        w(f"| {p['code']} | {p['role']} | {p['format_order']} | {scoring.display(p['s_c']['overall'])} | "
          f"{scoring.display(p['s_q']['overall'])} | {float(p['s_c']['overall'] - p['s_q']['overall']):+.2f} | {ex} |")
    w("")

    # A2 -------------------------------------------------------------------------
    w("## A2. Time per format and gap between the assessments\n")
    w("Definitions: **active time** = Σ of the gaps between consecutive actions, gaps > "
      f"{timing.PAUSE_LIMIT_SECONDS // 60} min counted as 0 (pauses). Chatbot actions: every message from the first "
      "question to the last answer; questionnaire actions: first question shown, first and last time of each answer, "
      "Finish. **Wall-clock time** = finished_at − start. **Gap** = start of the second assessment − finish of the "
      "first, in days.\n")
    rows = {}
    for f in ("chatbot", "questionnaire"):
        rows[f] = {
            "active": [active_minutes(p[f]) for p in people],
            "wall": [days(p[f]["created_at"], p[f]["finished_at"]) * 1440 for p in people],
            "pauses": [pause_count(p[f]) for p in people],
        }
    w("| Minutes | Chatbot | Questionnaire |\n|---|---|---|")
    w(f"| Active time | {describe(rows['chatbot']['active'])} | {describe(rows['questionnaire']['active'])} |")
    w(f"| Wall-clock time | {describe(rows['chatbot']['wall'])} | {describe(rows['questionnaire']['wall'])} |")
    w(f"| Pauses > {timing.PAUSE_LIMIT_SECONDS // 60} min (count) | {describe(rows['chatbot']['pauses'])} | "
      f"{describe(rows['questionnaire']['pauses'])} |")
    act = [(c, q) for c, q in zip(rows["chatbot"]["active"], rows["questionnaire"]["active"]) if c is not None and q is not None]
    w(f"\nActive time, chatbot − questionnaire (paired, n = {len(act)}): mean {statistics.mean(c - q for c, q in act):+.2f} min, "
      f"ratio of means {statistics.mean(c for c, _ in act) / statistics.mean(q for _, q in act):.1f}×; "
      f"{test_text([c - q for c, q in act])}.\n")
    gaps = [days(p["first"]["finished_at"], p["second"]["created_at"]) for p in people]
    w(f"Gap between the assessments (days): {describe(gaps)}; same day: "
      f"{sum(1 for g in gaps if g < 1)}/{n}.\n")
    w("| Respondent | Chatbot active | Questionnaire active | Gap (days) |\n|---|---|---|---|")
    for p, c, q, g in zip(people, rows["chatbot"]["active"], rows["questionnaire"]["active"], gaps):
        w(f"| {p['code']} | {c:.1f} | {q:.1f} | {g:.2f} |" if c is not None and q is not None
          else f"| {p['code']} | {c} | {q} | {g:.2f} |")
    w("")

    # A3 -------------------------------------------------------------------------
    w("## A3. Course of the chatbot conversation\n")
    w("Definitions per conversation: **chatbot questions** = chatbot messages excluding the intro and the closing "
      "message (opening questions of the 12 topics + follow-ups + clarifications + redirects); **follow-ups, "
      "clarifications, redirects** = sums of the per-subdimension counters in the log; **respondent messages / "
      "words** = messages and words written by the respondent. Limits (rubric 0.15): follow-ups 1 per subdimension "
      "and 2 per dimension (max 8 per conversation), clarifications 3 and redirects 2 per subdimension.\n")
    metrics = {k: [] for k in ("questions", "follow_ups", "clarifications", "redirects", "messages", "words",
                               "follow_up_subdims", "budget_dims")}
    for p in people:
        entries = [json.loads(p["chatbot"]["results"][k]["entry"]) for k in SUBDIMENSIONS]
        transcript = p["chatbot"]["state"]["transcript"]
        chatbot_msgs = [m for m in transcript if m["role"] == "chatbot"]
        metrics["questions"].append(len(chatbot_msgs) - 2)  # intro and closing message
        metrics["follow_ups"].append(sum(e["counters"]["follow_ups"] for e in entries))
        metrics["clarifications"].append(sum(e["counters"]["clarifications"] for e in entries))
        metrics["redirects"].append(sum(e["counters"]["redirects"] for e in entries))
        answers = [m["text"] for m in transcript if m["role"] == "respondent"]
        metrics["messages"].append(len(answers))
        metrics["words"].append(sum(len(a.split()) for a in answers))
        metrics["follow_up_subdims"].append(sum(1 for e in entries if e["counters"]["follow_ups"] > 0))
        per_dim = {}
        for (dim, _), e in zip(SUBDIMENSIONS, entries):
            per_dim[dim] = per_dim.get(dim, 0) + e["counters"]["follow_ups"]
        metrics["budget_dims"].append(sum(1 for v in per_dim.values() if v >= RUBRIC.rules.max_follow_ups_per_dimension))
    labels = {
        "questions": "Chatbot questions", "follow_ups": "Follow-ups", "clarifications": "Clarifications",
        "redirects": "Redirects (off topic)", "messages": "Respondent messages", "words": "Respondent words",
        "follow_up_subdims": "Subdimensions with a follow-up (of 12)",
        "budget_dims": "Dimensions where the follow-up budget was used up (of 4)",
    }
    w("| Per conversation | mean (SD); median [min–max] | Total |\n|---|---|---|")
    for key, label in labels.items():
        w(f"| {label} | {describe(metrics[key])} | {sum(metrics[key])} |")
    w(f"\nWords per respondent message: {sum(metrics['words']) / sum(metrics['messages']):.1f}.\n")

    # A4 -------------------------------------------------------------------------
    w("## A4. Order effects\n")
    w("Definitions: groups by `format_order`. **First report seen** = the first assessment's report was opened on "
      "the report page (`first_report_viewed_at`) before the second assessment started (the compare page does "
      "not count). **Order-balanced mean** = mean of the two order groups' means, so each order weighs 50 %.\n")
    groups = {o: [p for p in people if p["format_order"] == o] for o in ("chatbot_first", "questionnaire_first")}
    w("| | Chatbot first | Questionnaire first | Order-balanced | All |\n|---|---|---|---|---|")
    def row(label, fn, fmt="{:.2f}"):
        vals = {o: [fn(p) for p in g] for o, g in groups.items()}
        allv = [fn(p) for p in people]
        cells = [f"{fmt.format(statistics.mean(v))} (n={len(v)})" if v else "–" for v in vals.values()]
        w(f"| {label} | {cells[0]} | {cells[1]} | {balanced(vals)} | {fmt.format(statistics.mean(allv))} |")
    row("Overall score, chatbot", lambda p: float(p["s_c"]["overall"]))
    row("Overall score, questionnaire", lambda p: float(p["s_q"]["overall"]))
    row("Overall d (chatbot − questionnaire)", lambda p: float(p["s_c"]["overall"] - p["s_q"]["overall"]), "{:+.2f}")
    row("Exact agreement (of 12)", lambda p: sum(1 for k in SUBDIMENSIONS if p["s_c"]["sub"][k] == p["s_q"]["sub"][k]))
    row("Active time chatbot (min)", lambda p: active_minutes(p["chatbot"]) or 0)
    row("Active time questionnaire (min)", lambda p: active_minutes(p["questionnaire"]) or 0)
    row("Score of the first assessment", lambda p: float(scores(p["first"])["overall"]))
    row("Score of the second assessment", lambda p: float(scores(p["second"])["overall"]))
    seen = [p for p in people if p["first"]["first_report_viewed_at"]
            and p["first"]["first_report_viewed_at"] < p["second"]["created_at"]]
    not_seen = [p["code"] for p in people if p not in seen]
    w(f"\nFirst report seen before the second assessment: {len(seen)}/{n}"
      + (f" (not seen: {', '.join(not_seen)})." if not_seen else "."))
    w("")

    # B1 -------------------------------------------------------------------------
    w("## B1. Comparison questionnaire, per format\n")
    w("Scale answers are stored as option index 0–6 and reported as 1–7 (1 = strongly disagree / very difficult, "
      "7 = strongly agree / very easy). **d** = chatbot − questionnaire per respondent (paired).\n")
    w("| Construct | Chatbot | Questionnaire | Mean d | Chatbot higher / equal / lower | Test |\n|---|---|---|---|---|---|")
    versions = {a["content_version"] for p in people for a in p["answers"].values()}
    for c_id, q_id in (("C1", "Q1"), ("C2", "Q2"), ("C3", "Q3"), ("C4", "Q4")):
        cs = [int(p["answers"][c_id]["answer"]) + 1 for p in people]
        qs = [int(p["answers"][q_id]["answer"]) + 1 for p in people]
        dd = [c - q for c, q in zip(cs, qs)]
        w(f"| {ITEMS[c_id]['construct']} ({c_id}/{q_id}) | {describe(cs)} | {describe(qs)} | {statistics.mean(dd):+.2f} | "
          f"{sum(x > 0 for x in dd)} / {sum(x == 0 for x in dd)} / {sum(x < 0 for x in dd)} | {test_text(dd)} |")
    w(f"\nContent version(s) of the answers: {', '.join(sorted(versions))}.\n")

    # B2 -------------------------------------------------------------------------
    w("## B2. Direct comparison\n")
    for q_id in ("X1", "X3"):
        item = ITEMS[q_id]
        counts = [sum(1 for p in people if int(p["answers"][q_id]["answer"]) == i) for i in range(len(item["options"]))]
        w(f"**{q_id}. {item['question']}**\n")
        w("| Answer | Count | Share |\n|---|---|---|")
        for option, count in zip(item["options"], counts):
            w(f"| {option} | {count} | {count / n:.0%} |")
        by_order = {o: [item["options"][int(p["answers"][q_id]["answer"])] for p in g] for o, g in groups.items()}
        w("\nBy order: " + "; ".join(f"{o}: " + ", ".join(f"{opt} {v.count(opt)}" for opt in item["options"] if v.count(opt))
                                   for o, v in by_order.items()) + "\n")
    preferred = {p["code"]: ITEMS["X1"]["options"][int(p["answers"]["X1"]["answer"])] for p in people}
    for q_id in ("X2", "X4"):
        w(f"**{q_id}. {ITEMS[q_id]['question']}**\n")
        texts = [(p["code"], p["answers"].get(q_id, {}).get("answer", "").strip()) for p in people]
        texts = [(c, t) for c, t in texts if t]
        if not texts:
            w("(no answers)\n")
        for code, text in texts:
            extra = f" (prefers: {preferred[code]})" if q_id == "X2" else ""
            w(f"- {code}{extra}: \"{' '.join(text.split())}\"")
        w(f"\n{len(texts)}/{n} answered.\n")

    print("\n".join(out))


if __name__ == "__main__":
    main()
