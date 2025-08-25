# =============================
# app.py (Streamlit GUI)
# =============================
import io
import pandas as pd
import streamlit as st

from accmetrics_core import (
    run_accmetrics, scenario_projections, _norm_subject
)

st.set_page_config(page_title="AccMetrics", layout="wide")

st.title("AccMetrics — Accountability Metrics & Projections")
st.caption("Drop files. Autodetect. Clean outputs. Teacher → School → District.")

@st.cache_data(show_spinner=False)
def read_any(upload) -> pd.DataFrame:
    if upload is None:
        return pd.DataFrame()
    data = upload.read()
    bio = io.BytesIO(data)
    try:
        if upload.name.lower().endswith((".xlsx", ".xls")):
            return pd.read_excel(bio)
        return pd.read_csv(io.BytesIO(data))
    except Exception:
        return pd.read_csv(io.BytesIO(data), sep="\t")

with st.sidebar:
    st.header("Settings")
    min_n = st.number_input("Min n per group", min_value=1, value=10, step=1)
    dedup_policy = st.selectbox("Dedup policy", ["highest_score", "latest_window", "file_priority"], index=0)
    tests = st.multiselect("Run statistical tests on factors", options=["GENDER", "ETHNIC"], help="Requires those columns in data; n≥min per subgroup")
    st.divider()
    st.caption("Optional: upload cut‑map CSV (subject,grade,window,level,cut_score)")
    cm_file = st.file_uploader("Cut‑map (CSV)", type=["csv"]) 

st.subheader("Upload assessment files (CSV/XLSX)")
uploads = st.file_uploader("Files", type=["csv","xlsx","xls"], accept_multiple_files=True)

if uploads:
    frames = [read_any(u) for u in uploads]
    cutmap = read_any(cm_file) if cm_file else None
    with st.spinner("Running metrics…"):
        out = run_accmetrics(frames, cutmap=cutmap if cm_file and not cutmap.empty else None, min_n=int(min_n), tests=tests or None, dedup_policy=dedup_policy)
    st.success("Done.")

    st.markdown("### Summary")
    st.json(out.summary)

    st.markdown("### Groups")
    st.dataframe(out.groups, use_container_width=True)
    st.download_button("Download groups.csv", out.groups.to_csv(index=False).encode(), file_name="groups.csv")

    st.markdown("### Teacher Accountability")
    st.dataframe(out.teachers, use_container_width=True)
    st.download_button("Download teachers.csv", out.teachers.to_csv(index=False).encode(), file_name="teachers.csv")

    st.markdown("### Schools")
    st.dataframe(out.schools, use_container_width=True)
    st.download_button("Download schools.csv", out.schools.to_csv(index=False).encode(), file_name="schools.csv")

    st.markdown("### District")
    st.dataframe(out.district, use_container_width=True)
    st.download_button("Download district.csv", out.district.to_csv(index=False).encode(), file_name="district.csv")

    if out.exclusions is not None and not out.exclusions.empty:
        st.markdown("### Group Exclusions")
        st.dataframe(out.exclusions, use_container_width=True)
        st.download_button("Download exclusions.csv", out.exclusions.to_csv(index=False).encode(), file_name="exclusions.csv")

    if out.teacher_exclusions is not None and not out.teacher_exclusions.empty:
        st.markdown("### Teacher Exclusions")
        st.dataframe(out.teacher_exclusions, use_container_width=True)

    if out.school_exclusions is not None and not out.school_exclusions.empty:
        st.markdown("### School Exclusions")
        st.dataframe(out.school_exclusions, use_container_width=True)

    if out.district_exclusions is not None and not out.district_exclusions.empty:
        st.markdown("### District Exclusions")
        st.dataframe(out.district_exclusions, use_container_width=True)

    if out.tests is not None and not out.tests.empty:
        st.markdown("### Statistical Tests")
        st.dataframe(out.tests, use_container_width=True)
        st.download_button("Download tests.csv", out.tests.to_csv(index=False).encode(), file_name="tests.csv")

    st.divider()
    st.markdown("### Projections (Low / Median / High)")
    st.caption("Upload a cuts CSV including historical rows to enable projections. Then group your aggregates and run per subject×grade.")
    proj_subject = st.text_input("Subject (e.g., ELA, Math, Alg1)")
    proj_grade = st.text_input("Grade (e.g., 3, 4, Alg1)")
    if st.button("Compute Projections", disabled=(not proj_subject or not proj_grade or cm_file is None)):
        hist = out.groups.groupby(["YEAR"]).agg(n=("n","sum"), mean=("mean","mean"), std=("std","mean")).reset_index()
        res = scenario_projections(hist.rename(columns={"YEAR":"YEAR"}), read_any(cm_file), subject=_norm_subject(proj_subject), grade=str(proj_grade))
        st.dataframe(res, use_container_width=True)
        st.download_button("Download projections.csv", res.to_csv(index=False).encode(), file_name="projections.csv")
else:
    st.info("Upload at least one CSV/XLSX assessment file to begin.")
