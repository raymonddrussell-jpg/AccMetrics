# =============================
# accmetrics_core.py
# =============================
from __future__ import annotations
import io
import json
import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

try:
    from scipy import stats as spstats
except Exception:  # SciPy optional; stats will be skipped if unavailable
    spstats = None

# -------------------------
# Config & helpers
# -------------------------
DEFAULT_MIN_N = 10
PROF_LEVEL_ALIASES = {
    # text → level number
    "advanced": 4,
    "proficient": 3,
    "pass": 3,
    "passing": 3,
    "basic": 2,
    "minimal": 1,
    "level 5": 5,
    "level 4": 4,
    "level 3": 3,
    "level 2": 2,
    "level 1": 1,
}
SUBJECT_ALIASES = {
    "english language arts": "ELA",
    "ela": "ELA",
    "reading": "ELA",
    "mathematics": "Math",
    "math": "Math",
    "algebra i": "Alg1",
    "algebra1": "Alg1",
    "biology": "Bio",
    "biology i": "Bio",
    "english ii": "Eng2",
    "us history": "USH",
    "u.s. history": "USH",
    "science": "Sci",
}
WINDOW_ALIASES = {"fall": "Fall", "winter": "Winter", "spring": "Spring", "summative": "Summative"}

CANON_COLS = [
    "STUDENT_ID",
    "DISTRICT_CODE",
    "SCHOOL_CODE",
    "SCHOOL_NAME",
    "TEACHER_NAME",
    "GRADE",
    "SUBJECT",
    "YEAR",
    "WINDOW",
    "SCALE_SCORE",
    "PROF_LVL",
]

HEADER_CANDIDATES = {
    "STUDENT_ID": ["student_id", "studentid", "id", "sid", "state_student_id"],
    "DISTRICT_CODE": ["district", "district_code", "distcode"],
    "SCHOOL_CODE": ["school", "school_code", "schoolid", "sch_code"],
    "SCHOOL_NAME": ["school_name", "schoolname"],
    "TEACHER_NAME": ["teacher", "teacher_name", "instructor"],
    "GRADE": ["grade", "grade_level", "studentgrade"],
    "SUBJECT": ["subject", "content", "testsubject", "test_name"],
    "YEAR": ["year", "schoolyear", "sy", "testyear"],
    "WINDOW": ["window", "term", "season", "administration"],
    "SCALE_SCORE": ["scale_score", "score", "overall scale score", "rit", "overall rit"],
    "PROF_LVL": ["prof_lvl", "performance_level", "ach_lvl", "level", "achievement level"],
}

# -------------------------
# Sniffer
# -------------------------

def _clean_columns(cols: Sequence[str]) -> List[str]:
    return [re.sub(r"\s+", " ", str(c)).strip() for c in cols]


def sniff_profile(df: pd.DataFrame) -> Tuple[str, float, List[str]]:
    """Return (profile, confidence, notes). Profiles: state_summative | benchmark_map | unknown."""
    cols = [c.lower().strip() for c in df.columns]
    notes = []
    score_vals = pd.to_numeric(df.iloc[:500].get(df.columns[pd.Series(cols).str.contains("rit|scale|score", regex=True)].columns[0], pd.Series([], dtype=float)), errors="coerce")
    has_prof = any(x in cols for x in ["prof_lvl", "performance_level", "achievement level", "ach_lvl", "level"])
    has_rit = any("rit" in c for c in cols)
    rng_score = (df.get(df.columns[0]).shape[0])
    conf = 0.3
    profile = "unknown"
    if has_prof:
        profile = "state_summative"
        conf += 0.4
        notes.append("Found PROF_LVL-like column")
    if has_rit:
        # RIT range typical 120–300; check first 500
        rit_ser = pd.to_numeric(df[[c for c in df.columns if "rit" in c.lower()][0]], errors="coerce")
        if rit_ser.between(120, 300).mean() > 0.5:
            profile = "benchmark_map"
            conf += 0.4
            notes.append("RIT column in typical range")
    if profile == "unknown":
        notes.append("Falling back to generic mapping")
    return profile, min(conf, 0.99), notes

# -------------------------
# Normalization
# -------------------------

def _map_columns(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str], List[str]]:
    notes = []
    mapping = {}
    lower = {c.lower().strip(): c for c in df.columns}
    out = pd.DataFrame()
    for canon, cands in HEADER_CANDIDATES.items():
        chosen = None
        # exact lower match
        for k, orig in lower.items():
            if k == canon.lower():
                chosen = orig
                break
        if not chosen:
            for cand in cands:
                for k, orig in lower.items():
                    if k == cand:
                        chosen = orig
                        break
                if chosen:
                    break
        if chosen is None:
            # loose contains match
            for k, orig in lower.items():
                if canon.replace("_", " ") in k:
                    chosen = orig
                    break
        if chosen:
            mapping[canon] = chosen
            out[canon] = df[chosen]
            if canon != chosen:
                notes.append(f"Mapped {chosen} → {canon}")
        else:
            out[canon] = np.nan
    return out, mapping, notes


def _norm_grade(x) -> Optional[int]:
    if pd.isna(x):
        return None
    s = str(x).strip().lower()
    if s in {"k", "kg", "kindergarten"}: return 0
    if s in {"pk", "pre-k", "prekindergarten", "prek"}: return -1
    m = re.search(r"\d+", s)
    return int(m.group()) if m else None


def _norm_subject(x) -> Optional[str]:
    if pd.isna(x):
        return None
    s = str(x).strip().lower()
    return SUBJECT_ALIASES.get(s, s.upper())


def _norm_window(x) -> Optional[str]:
    if pd.isna(x):
        return None
    s = str(x).strip().lower()
    return WINDOW_ALIASES.get(s, s.title())


def normalize(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str], List[str]]:
    tmp, mapping, notes = _map_columns(df)
    # clean strings
    for col in ["TEACHER_NAME", "SCHOOL_NAME", "DISTRICT_CODE", "SCHOOL_CODE", "SUBJECT", "WINDOW", "YEAR"]:
        if col in tmp:
            tmp[col] = tmp[col].astype(str).str.strip()
    # normalize fields
    tmp["GRADE"] = tmp["GRADE"].map(_norm_grade)
    tmp["SUBJECT"] = tmp["SUBJECT"].map(_norm_subject)
    tmp["WINDOW"] = tmp["WINDOW"].map(_norm_window)
    # numeric score
    tmp["SCALE_SCORE"] = pd.to_numeric(tmp["SCALE_SCORE"], errors="coerce")
    # PROF_LVL aliasing if text
    prof = tmp["PROF_LVL"]
    # try numeric coercion first
    prof_num = pd.to_numeric(prof, errors="coerce")
    mask_na = prof_num.isna() & prof.notna()
    if mask_na.any():
        prof_text = prof[mask_na].astype(str).str.strip().str.lower().map(PROF_LEVEL_ALIASES)
        prof_num.loc[mask_na] = prof_text
    tmp["PROF_LVL"] = pd.to_numeric(prof_num, errors="coerce")
    # year to int when looks like YYYY or YYYY-YY
    def _year_to_int(v):
        s = str(v)
        m = re.search(r"(20\d{2})", s)
        return int(m.group(1)) if m else np.nan
    tmp["YEAR"] = tmp["YEAR"].map(_year_to_int)
    return tmp, mapping, notes

# -------------------------
# Proficiency derivation with cut-maps (for benchmark/no PROF_LVL)
# -------------------------

def derive_proficiency(
    df: pd.DataFrame,
    cutmap: Optional[pd.DataFrame],
    proficient_levels: Sequence[int] = (3, 4, 5),
    profile: str = "state_summative",
) -> Tuple[pd.DataFrame, List[str]]:
    notes: List[str] = []
    out = df.copy()
    if profile == "state_summative" and out["PROF_LVL"].notna().any():
        out["IS_PROFICIENT"] = out["PROF_LVL"].isin(proficient_levels)
        drops = out["PROF_LVL"].isna().sum()
        if drops:
            notes.append(f"Dropped {drops} rows missing PROF_LVL")
        out = out[out["PROF_LVL"].notna()]
        return out, notes
    # Benchmark path: need cutmap
    if cutmap is None:
        out["IS_PROFICIENT"] = np.nan
        notes.append("No cut-map provided; proficiency suppressed")
        return out.dropna(subset=["SCALE_SCORE"]), notes
    req = {"subject", "grade", "window", "level", "cut_score"}
    if not req.issubset({c.lower() for c in cutmap.columns}):
        notes.append("Cut-map missing required columns; proficiency suppressed")
        out["IS_PROFICIENT"] = np.nan
        return out.dropna(subset=["SCALE_SCORE"]), notes
    cm = cutmap.copy()
    cm.columns = [c.lower() for c in cm.columns]
    cm["grade"] = cm["grade"].astype(str)
    cm_prof = cm[cm["level"].str.lower().isin(["proficient", "pass", "level 3", "3"])].copy()
    if cm_prof.empty:
        notes.append("Cut-map has no 'Proficient' rows; proficiency suppressed")
        out["IS_PROFICIENT"] = np.nan
        return out.dropna(subset=["SCALE_SCORE"]), notes
    # Key by subject+grade+window; ignore year for robustness (equated scales), but prefer exact match
    out["grade_key"] = out["GRADE"].astype(str)
    out["window_key"] = out["WINDOW"].fillna("Summative")
    out["subject_key"] = out["SUBJECT"]
    cm_prof["window_key"] = cm_prof["window"].fillna("Summative").map(_norm_window)
    cm_prof["subject_key"] = cm_prof["subject"].map(_norm_subject)
    out = out.merge(
        cm_prof[["subject_key", "grade", "window_key", "cut_score"]].rename(columns={"grade": "grade_key"}),
        on=["subject_key", "grade_key", "window_key"], how="left",
    )
    missing = out["cut_score"].isna().sum()
    if missing:
        notes.append(f"Cut-map missing for {missing} rows; proficiency suppressed for those rows")
    out["IS_PROFICIENT"] = out["SCALE_SCORE"] >= out["cut_score"]
    out = out.drop(columns=["grade_key", "window_key", "subject_key"])
    return out.dropna(subset=["SCALE_SCORE"]), notes

# -------------------------
# Group metrics & rollups
# -------------------------

def _agg_metrics(g: pd.DataFrame) -> Dict[str, float]:
    n = len(g)
    mean = g["SCALE_SCORE"].mean()
    std = g["SCALE_SCORE"].std(ddof=1)
    prof_count = g["IS_PROFICIENT"].fillna(False).sum()
    prof_pct = round((prof_count / n) * 100.0, 1) if n else np.nan
    return {"n": n, "mean": mean, "std": std, "prof_count": prof_count, "prof_pct": prof_pct}


def group_metrics(df: pd.DataFrame, group_fields: Sequence[str], min_n: int = DEFAULT_MIN_N) -> Tuple[pd.DataFrame, pd.DataFrame]:
    rows = []
    excl = []
    for keys, g in df.groupby(list(group_fields), dropna=False):
        stats = _agg_metrics(g)
        if stats["n"] < min_n:
            excl.append(tuple(list(keys) + [stats["n"], "n<min_n"]))
            continue
        rows.append(tuple(list(keys) + [stats["n"], stats["mean"], stats["std"], stats["prof_count"], stats["prof_pct"]]))
    cols = list(group_fields) + ["n", "mean", "std", "prof_count", "prof_pct"]
    excl_cols = list(group_fields) + ["n", "reason"]
    return pd.DataFrame(rows, columns=cols), pd.DataFrame(excl, columns=excl_cols)


def school_rollups(df: pd.DataFrame, min_n: int = DEFAULT_MIN_N) -> Tuple[pd.DataFrame, pd.DataFrame]:
    # by subject
    by_subj, excl_subj = group_metrics(df, ["DISTRICT_CODE", "SCHOOL_CODE", "SCHOOL_NAME", "SUBJECT"], min_n)
    # overall per school
    overall, excl_overall = group_metrics(df, ["DISTRICT_CODE", "SCHOOL_CODE", "SCHOOL_NAME"], min_n)
    overall["SUBJECT"] = "Overall"
    all_rows = pd.concat([by_subj, overall], ignore_index=True)
    all_excl = pd.concat([excl_subj, excl_overall], ignore_index=True)
    return all_rows, all_excl


def district_rollups(df: pd.DataFrame, min_n: int = DEFAULT_MIN_N) -> Tuple[pd.DataFrame, pd.DataFrame]:
    by_subj, excl_subj = group_metrics(df, ["DISTRICT_CODE", "SUBJECT"], min_n)
    overall, excl_overall = group_metrics(df, ["DISTRICT_CODE"], min_n)
    overall["SUBJECT"] = "Overall"
    return pd.concat([by_subj, overall], ignore_index=True), pd.concat([excl_subj, excl_overall], ignore_index=True)

# -------------------------
# Statistical tests (optional)
# -------------------------

def run_stats_tests(df: pd.DataFrame, factor: str, within: Sequence[str], min_n: int = DEFAULT_MIN_N) -> pd.DataFrame:
    if spstats is None:
        return pd.DataFrame(columns=list(within) + ["factor", "test", "levels", "n_per_level", "stat", "df", "p_value", "notes"])
    out = []
    for keys, g in df.groupby(list(within)):
        series_groups = [v.dropna().astype(float) for _, v in g.groupby(g[factor])['SCALE_SCORE']]
        levels = [str(k) for k in g[factor].dropna().unique()]
        sizes = [len(x) for x in series_groups]
        if len(series_groups) < 2 or min(sizes) < min_n:
            out.append(tuple(list(keys) + [factor, "skipped", ",".join(levels), str(sizes), np.nan, np.nan, np.nan, "min_n_not_met"]))
            continue
        if len(series_groups) == 2:
            stat, p = spstats.ttest_ind(series_groups[0], series_groups[1], equal_var=False)
            dfree = sum(s-1 for s in sizes)
            out.append(tuple(list(keys) + [factor, "t_test", ",".join(levels), str(sizes), float(stat), float(dfree), float(p), ""]))
        else:
            stat, p = spstats.f_oneway(*series_groups)
            dfree = len(series_groups) - 1
            out.append(tuple(list(keys) + [factor, "anova", ",".join(levels), str(sizes), float(stat), float(dfree), float(p), ""]))
    return pd.DataFrame(out, columns=list(within) + ["factor", "test", "levels", "n_per_level", "stat", "df", "p_value", "notes"])

# -------------------------
# Dedup policy for multi-file
# -------------------------

def deduplicate(df: pd.DataFrame, policy: str = "highest_score") -> Tuple[pd.DataFrame, Dict[str, int]]:
    key_cols = ["STUDENT_ID", "SUBJECT", "YEAR", "SCHOOL_CODE"]
    df = df.copy()
    df["_order"] = np.arange(len(df))
    stats = {"duplicates": 0, "kept": 0}
    if policy == "latest_window":
        window_rank = {"Fall": 1, "Winter": 2, "Spring": 3, "Summative": 4}
        df["_wrank"] = df["WINDOW"].map(window_rank).fillna(0).astype(int)
        df = df.sort_values([*key_cols, "_wrank", "SCALE_SCORE"], ascending=[True, True, True, False])
    elif policy == "file_priority":
        # assume a 'SOURCE_PRIORITY' column exists (set by caller)
        df["SOURCE_PRIORITY"] = df.get("SOURCE_PRIORITY", 0)
        df = df.sort_values([*key_cols, "SOURCE_PRIORITY", "SCALE_SCORE"], ascending=[True, True, True, False])
    else:  # highest_score
        df = df.sort_values([*key_cols, "SCALE_SCORE"], ascending=[True, True, True, False])
    # keep first per key
    before = len(df)
    df = df.drop_duplicates(subset=key_cols, keep="first")
    after = len(df)
    stats["duplicates"] = before - after
    stats["kept"] = after
    return df.drop(columns=[c for c in ["_order", "_wrank"] if c in df.columns]), stats

# -------------------------
# Projections (low/median/high)
# -------------------------

def _ols_trend(x: np.ndarray, y: np.ndarray) -> Tuple[float, float, float]:
    m = np.isfinite(x) & np.isfinite(y)
    x, y = x[m], y[m]
    if x.size < 2:
        return 0.0, (float(y[-1]) if y.size else float("nan")), 0.0
    A = np.vstack([x, np.ones_like(x)]).T
    slope, intercept = np.linalg.lstsq(A, y, rcond=None)[0]
    resid = y - (slope * x + intercept)
    sigma = float(np.sqrt(np.mean(resid**2)))
    return float(slope), float(intercept), sigma


def scenario_projections(history_agg: pd.DataFrame, cut_history: pd.DataFrame, subject: str, grade: str, window: str = "Summative", seed: int = 0) -> pd.DataFrame:
    h = history_agg.copy()
    h = h.sort_values("YEAR")
    c = cut_history.copy()
    c.columns = [str(x).upper() for x in c.columns]
    c = c[(c["SUBJECT"].map(_norm_subject) == subject) & (c["GRADE"].astype(str) == str(grade)) & (c["WINDOW"].map(_norm_window) == window)]
    if len(h) < 2 or c.empty:
        return pd.DataFrame({"SCENARIO": ["LOW", "MEDIAN", "HIGH"], "PROJ_LOW": [np.nan]*3, "PROJ_MEDIAN": [np.nan]*3, "PROJ_HIGH": [np.nan]*3, "N_YEARS_USED": [min(len(h), len(c))]*3, "MODE": ["agg"]*3})
    xh = h["YEAR"].to_numpy(float)
    yh = h["mean"].to_numpy(float)
    xc = c["YEAR"].to_numpy(float)
    yc = c["CUT_SCORE"].to_numpy(float)
    last_year = int(min(xh.max(), xc.max()))
    last_row = h[h["YEAR"] == last_year].iloc[0]
    mean_last, std_last, n_last = float(last_row["mean"]), float(last_row["std"]), int(last_row["n"])
    slope_m, b_m, sig_m = _ols_trend(xh, yh)
    slope_c, b_c, sig_c = _ols_trend(xc, yc)
    t_next = last_year + 1
    mean_next = slope_m * t_next + b_m
    cut_next = slope_c * t_next + b_c
    scenarios = {
        "LOW":    {"mean_shift": (mean_next - mean_last) - sig_m, "cut_shift": +sig_c},
        "MEDIAN": {"mean_shift": (mean_next - mean_last),        "cut_shift": 0.0},
        "HIGH":   {"mean_shift": (mean_next - mean_last) + sig_m, "cut_shift": -sig_c},
    }
    rng = np.random.default_rng(seed)
    sims = []
    for name, s in scenarios.items():
        mu = mean_last + s["mean_shift"]
        sigma = std_last if std_last > 0 else 1.0
        cut = cut_next + s["cut_shift"]
        B = 4000
        samples = rng.normal(mu, sigma, size=(B, n_last))
        pct = (samples >= cut).mean(axis=1) * 100.0
        q = np.quantile(pct, [0.2, 0.5, 0.8])
        sims.append({"SCENARIO": name, "PROJ_LOW": float(q[0]), "PROJ_MEDIAN": float(q[1]), "PROJ_HIGH": float(q[2]), "N_YEARS_USED": int(len(h)), "MODE": "agg"})
    return pd.DataFrame(sims)

# -------------------------
# Orchestrator
# -------------------------
@dataclass
class RunOutputs:
    groups: pd.DataFrame
    exclusions: pd.DataFrame
    teachers: pd.DataFrame
    teacher_exclusions: pd.DataFrame
    schools: pd.DataFrame
    school_exclusions: pd.DataFrame
    district: pd.DataFrame
    district_exclusions: pd.DataFrame
    tests: Optional[pd.DataFrame]
    summary: Dict


def run_accmetrics(
    frames: List[pd.DataFrame],
    cutmap: Optional[pd.DataFrame] = None,
    min_n: int = DEFAULT_MIN_N,
    tests: Optional[List[str]] = None,
    dedup_policy: str = "highest_score",
) -> RunOutputs:
    notes_all: List[str] = []
    # sniff + normalize each
    normed = []
    for i, raw in enumerate(frames):
        profile, conf, notes = sniff_profile(raw)
        nr, mapping, notes2 = normalize(raw)
        nr["_PROFILE"] = profile
        nr["_CONF"] = conf
        notes_all.extend([f"file[{i}]: "+n for n in notes + notes2])
        normed.append(nr)
    df = pd.concat(normed, ignore_index=True)
    # clean score and drop rows without numeric score
    before = len(df)
    df = df.dropna(subset=["SCALE_SCORE"]).copy()
    dropped_non_numeric = before - len(df)
    # derive proficiency
    df, prof_notes = derive_proficiency(df, cutmap, profile="state_summative" if df["PROF_LVL"].notna().any() else "benchmark_map")
    notes_all.extend(prof_notes)
    # deduplicate
    df, dd_stats = deduplicate(df, policy=dedup_policy)
    # Teacher, School, District groupings
    teachers, t_excl = group_metrics(df, ["DISTRICT_CODE", "SCHOOL_CODE", "TEACHER_NAME", "GRADE", "SUBJECT"], min_n)
    schools, s_excl = school_rollups(df, min_n)
    district, d_excl = district_rollups(df, min_n)
    # Primary group table: GRADE × SUBJECT × TEACHER_NAME if present
    has_teacher = df["TEACHER_NAME"].notna().any()
    gb_fields = ["GRADE", "SUBJECT"] + (["TEACHER_NAME"] if has_teacher else [])
    groups, g_excl = group_metrics(df, gb_fields, min_n)
    # Optional tests
    tests_df = None
    if tests:
        for fac in tests:
            part = run_stats_tests(df.dropna(subset=[fac]), fac, within=["GRADE", "SUBJECT"], min_n=min_n)
            tests_df = part if tests_df is None else pd.concat([tests_df, part], ignore_index=True)
    summary = {
        "rows_in": int(before),
        "rows_dropped_non_numeric_score": int(dropped_non_numeric),
        "duplicates_removed": int(dd_stats["duplicates"]),
        "groups_valid": int(len(groups)),
        "teacher_groups_valid": int(len(teachers)),
        "school_groups_valid": int(len(schools)),
        "district_groups_valid": int(len(district)),
        "notes": notes_all,
    }
    return RunOutputs(groups, g_excl, teachers, t_excl, schools, s_excl, district, d_excl, tests_df, summary)
