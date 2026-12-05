"""
Table 4.4: dimension and overall scores of both formats, the difference
per respondent and the overall score by role.

Input: dimension_scores.csv, one row per respondent and dimension, with the
columns respondent, role, dimension, chatbot, questionnaire.

Test: two-sided Wilcoxon signed-rank test for paired samples, normal
approximation with continuity and tie correction, pairs with zero
difference excluded. Effect size r = |z| / sqrt(N), z without continuity
correction, N = number of pairs. Bonferroni correction for the five tests.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import norm, rankdata

FILE = Path(__file__).parent / "dimension_scores.csv"
DIMENSIONS = ["Data", "People", "Strategy", "Technology", "Overall"]
ALPHA = 0.05


def to_level(score):
    """Maturity level: the score rounded down."""
    return np.floor(score + 1e-9)


def wilcoxon_normal(a, b):
    """Two-sided p-value and effect size r of the Wilcoxon signed-rank test."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    N = len(a)
    # Scores are multiples of 1/12, so equal differences can differ in the
    # last digits of a float; rounding keeps them tied in the ranking.
    d_all = np.round(a - b, 9)
    d = d_all[d_all != 0]
    n = len(d)
    if n == 0:
        return 1.0, 0.0
    ranks = rankdata(np.abs(d))
    w_plus = ranks[d > 0].sum()
    mean = n * (n + 1) / 4
    _, t = np.unique(np.abs(d), return_counts=True)
    sd = np.sqrt(n * (n + 1) * (2 * n + 1) / 24 - (t ** 3 - t).sum() / 48)
    dev = abs(w_plus - mean)
    p = 2 * norm.sf(max(dev - 0.5, 0) / sd)
    assert np.isclose(p, stats.wilcoxon(d_all, method="approx", correction=True).pvalue)
    r = (dev / sd) / np.sqrt(N)
    return p, r


def med_range(x):
    return f"{np.median(x):.2f} [{np.min(x):.2f}–{np.max(x):.2f}]"


scores = pd.read_csv(FILE)
rows = []
for dimension in DIMENSIONS:
    df = scores[scores["dimension"] == dimension]
    a, b = df["chatbot"].to_numpy(), df["questionnaire"].to_numpy()
    p, r = wilcoxon_normal(a, b)
    rows.append({
        "": dimension,
        "Chatbot, median [range]": med_range(a),
        "Questionnaire, median [range]": med_range(b),
        "Mean difference": f"{np.mean(a - b):.2f}".replace("-", "−"),
        "Same level": f"{int((to_level(a) == to_level(b)).sum())}/{len(df)}",
        "p": f"{p:.3f}",
        "r": f"{r:.2f}",
        "_p": p,
    })

table = pd.DataFrame(rows)
k = len(DIMENSIONS)
significant = table.loc[table["_p"] < ALPHA / k, ""].tolist()

pd.set_option("display.width", 200)
print("Table 4.4  Dimension and overall scores by format\n")
print(table.drop(columns="_p").to_string(index=False))
print(f"\nBonferroni threshold ({k} tests): alpha = {ALPHA / k:.3f}")
print("Significant after correction:", ", ".join(significant) or "none")

overall = scores[scores["dimension"] == "Overall"].reset_index(drop=True)
overall["diff"] = overall["chatbot"] - overall["questionnaire"]
equal = np.isclose(overall["diff"], 0)
lower = overall[(overall["diff"] < 0) & ~equal]
higher = overall[(overall["diff"] > 0) & ~equal]
lowest, highest = overall.loc[overall["diff"].idxmin()], overall.loc[overall["diff"].idxmax()]
print("\nOverall score, chatbot − questionnaire, per respondent")
print(f"  lower:  {len(lower)}")
print(f"  equal:  {equal.sum()} {', '.join(overall[equal]['respondent'])}")
print(f"  higher: {len(higher)} {', '.join(higher['respondent'])}")
print(f"  range:  {lowest['diff']:+.2f} ({lowest['respondent']}) to "
      f"{highest['diff']:+.2f} ({highest['respondent']})")

by_role = overall.groupby("role").agg(
    n=("respondent", "count"),
    mean_difference=("diff", "mean"),
    chatbot_mean=("chatbot", "mean"),
    questionnaire_mean=("questionnaire", "mean"))
print("\nOverall score by role")
print(by_role.round(2).to_string())
