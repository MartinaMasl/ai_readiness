"""
Table 4.5: active time of both formats in minutes and the time by role.

Input: time.csv, one row per respondent, with the columns respondent, role,
chatbot, questionnaire (active time in minutes).

Test: two-sided Wilcoxon signed-rank test for paired samples, normal
approximation with continuity and tie correction, pairs with zero
difference excluded. Effect size r = |z| / sqrt(N), z without continuity
correction, N = number of pairs.
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import norm, rankdata

FILE = Path(__file__).parent / "time.csv"


def wilcoxon_normal(a, b):
    """Two-sided p-value and effect size r of the Wilcoxon signed-rank test."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    N = len(a)
    d = a - b
    d = d[~np.isclose(d, 0)]
    n = len(d)
    if n == 0:
        return 1.0, 0.0
    ranks = rankdata(np.abs(d))
    w_plus = ranks[d > 0].sum()
    mean = n * (n + 1) / 4
    _, t = np.unique(np.abs(d).round(10), return_counts=True)
    sd = np.sqrt(n * (n + 1) * (2 * n + 1) / 24 - (t ** 3 - t).sum() / 48)
    dev = abs(w_plus - mean)
    p = 2 * norm.sf(max(dev - 0.5, 0) / sd)
    assert np.isclose(p, stats.wilcoxon(a, b, method="approx", correction=True).pvalue)
    r = (dev / sd) / np.sqrt(N)
    return p, r


def med_range(x):
    return f"{np.median(x):.2f} [{np.min(x):.2f}–{np.max(x):.2f}]"


df = pd.read_csv(FILE)
a, b = df["chatbot"].to_numpy(), df["questionnaire"].to_numpy()
d = a - b
p, r = wilcoxon_normal(a, b)

table = pd.DataFrame({
    "": ["Mean (SD)", "Median [range]"],
    "Chatbot": [f"{a.mean():.2f} ({a.std(ddof=1):.2f})", med_range(a)],
    "Questionnaire": [f"{b.mean():.2f} ({b.std(ddof=1):.2f})", med_range(b)],
})

print("Table 4.5  Active time per format (minutes)\n")
print(table.to_string(index=False))
print(f"\nWilcoxon signed-rank test: p = {p:.3f}, r = {r:.2f}")
print(f"Mean difference: {d.mean():.1f} min "
      f"(chatbot took {a.mean() / b.mean():.1f}x as long on average)")
print(f"Chatbot longer for {(d > 0).sum()}/{len(d)} respondents")

print("\nMean time by role (minutes)")
print(df.groupby("role")[["chatbot", "questionnaire"]].mean().round(1).to_string())
