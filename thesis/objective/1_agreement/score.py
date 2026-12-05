"""
Table 4.4 – Dimension and overall scores by format, plus the
respondent-level and role figures for the overall score.

Input: dimension_scores.csv (from dimension_scores.sql), one row per
respondent and dimension, with columns
    respondent, role, dimension, chatbot, questionnaire

Test: two-sided Wilcoxon signed-rank test for paired samples,
normal approximation with continuity and tie correction, zero
differences dropped (same settings as numiqo).
Effect size: r = |z| / sqrt(N), z without continuity correction,
N = number of pairs.

Required packages:  pip install pandas scipy
"""
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats
from scipy.stats import rankdata, norm

HERE = Path(__file__).parent       # CSV files are read from the script's folder

# ============ SETTINGS ============
FILE = "dimension_scores.csv"
DIMENSIONS = ["Data", "People", "Strategy", "Technology", "Overall"]   # table rows, in order
COL_DIM = "dimension"
COL_ID = "respondent"
COL_ROLE = "role"
COL_CHAT = "chatbot"
COL_QUEST = "questionnaire"
CSV_SEP = ","                    # ";" if Excel exported with semicolons
CSV_DECIMAL = "."                # "," if decimals use commas
ALPHA = 0.05


def to_level(score):
    return np.floor(score + 1e-9)


def load(dimension):
    df = pd.read_csv(HERE / FILE, sep=CSV_SEP, decimal=CSV_DECIMAL)
    df = df[df[COL_DIM] == dimension].reset_index(drop=True)
    for c in (COL_CHAT, COL_QUEST):
        df[c] = pd.to_numeric(df[c], errors="coerce")
    n = len(df)
    df = df.dropna(subset=[COL_CHAT, COL_QUEST]).reset_index(drop=True)
    if len(df) < n:
        print(f"! {dimension}: dropped {n - len(df)} incomplete pair(s)")
    return df


def wilcoxon_normal(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float)
    N = len(a)
    # Scores are thirds/twelfths, so float differences that are really equal
    # can differ in the last digits; rounding keeps them tied in the ranking.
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


rows, data = [], {}
for label in DIMENSIONS:
    df = load(label)
    data[label] = df
    a, b = df[COL_CHAT].to_numpy(), df[COL_QUEST].to_numpy()
    p, r = wilcoxon_normal(a, b)
    rows.append({
        "": label,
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
sig = table.loc[table["_p"] < ALPHA / k, ""].tolist()

pd.set_option("display.width", 200)
print("Table 4.4  Dimension and overall scores by format\n")
print(table.drop(columns="_p").to_string(index=False))
print(f"\nBonferroni threshold ({k} tests): alpha = {ALPHA / k:.3f}")
print("Significant after correction:", ", ".join(sig) or "none")

# ---- Respondent level, overall score ----
if "Overall" in data:
    df = data["Overall"].copy()
    df["diff"] = df[COL_CHAT] - df[COL_QUEST]
    eq = np.isclose(df["diff"], 0)
    lower, equal, higher = df[(df["diff"] < 0) & ~eq], df[eq], df[(df["diff"] > 0) & ~eq]
    mn, mx = df.loc[df["diff"].idxmin()], df.loc[df["diff"].idxmax()]
    print("\nOverall score, chatbot − questionnaire, per respondent")
    print(f"  lower:  {len(lower)}")
    print(f"  equal:  {len(equal)} {', '.join(equal[COL_ID])}")
    print(f"  higher: {len(higher)} {', '.join(higher[COL_ID])}")
    print(f"  range:  {mn['diff']:+.2f} ({mn[COL_ID]}) to {mx['diff']:+.2f} ({mx[COL_ID]})")
    if COL_ROLE in df:
        by_role = df.groupby(COL_ROLE).agg(
            n=(COL_ID, "count"),
            mean_difference=("diff", "mean"),
            chatbot_mean=(COL_CHAT, "mean"),
            questionnaire_mean=(COL_QUEST, "mean"))
        print("\nOverall score by role")
        print(by_role.round(2).to_string())