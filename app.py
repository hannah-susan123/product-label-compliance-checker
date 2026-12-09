"""Streamlit demo:  streamlit run app.py"""
import tempfile
from pathlib import Path

import pandas as pd
import streamlit as st

from labelcheck import ROOT
from labelcheck.pipeline import run_inspection

st.set_page_config(page_title="Label Compliance Checker", layout="wide")
st.title("Product Label Compliance Checker")
st.caption("Demo only - checks against a simplified UAE-style checklist, not an official standard.")

with st.sidebar:
    mode = st.radio("Extraction mode", ["offline", "auto", "online"],
                    help="offline = cached Gemini results only (sample data, no key needed); "
                         "auto = cache first, then Gemini; online = always call Gemini (needs GEMINI_API_KEY in .env)")
    use_samples = st.checkbox("Use built-in sample data", value=True)

images = st.file_uploader("Label images", type=["png", "jpg", "jpeg"], accept_multiple_files=True, disabled=use_samples)
invoice = st.file_uploader("Supplier invoice (PDF)", type=["pdf"], disabled=use_samples)

if st.button("Run inspection", type="primary"):
    if use_samples:
        label_paths = sorted((ROOT / "sample_data" / "labels").glob("*.png"))
        invoice_path = ROOT / "sample_data" / "invoice.pdf"
    else:
        if not images or not invoice:
            st.error("Upload at least one label image and the invoice PDF.")
            st.stop()
        tmp = Path(tempfile.mkdtemp())
        label_paths = []
        for f in images:
            (tmp / f.name).write_bytes(f.getbuffer())
            label_paths.append(tmp / f.name)
        invoice_path = tmp / invoice.name
        invoice_path.write_bytes(invoice.getbuffer())
    try:
        with st.spinner("Extracting and checking labels..."):
            st.session_state["ins"] = run_inspection(label_paths, invoice_path, mode=mode)
    except Exception as e:
        st.error(f"Inspection failed: {e}")

ins = st.session_state.get("ins")
if ins:
    counts = pd.Series([r.status for r in ins.results]).value_counts()
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("PASS", int(counts.get("PASS", 0)))
    c2.metric("REVIEW", int(counts.get("REVIEW", 0)))
    c3.metric("FAIL", int(counts.get("FAIL", 0)))
    c4.metric("Invoice findings", len(ins.invoice_findings))

    df = pd.DataFrame([{"File": r.filename, "SKU": r.label.sku, "Product": r.label.product_name,
                        "Status": r.status, "Issues": ", ".join(i.rule_id for i in r.issues) or "-",
                        "Languages": ", ".join(r.label.languages)} for r in ins.results])
    colour = {"PASS": "#C6EFCE", "REVIEW": "#FFEB9C", "FAIL": "#FFC7CE"}
    st.dataframe(df.style.map(lambda v: f"background-color: {colour.get(v, '')}", subset=["Status"]),
                 width="stretch", hide_index=True)

    st.subheader("Flags and suggestions")
    for r in ins.results:
        if r.status == "PASS":
            continue
        with st.expander(f"{r.status} - {r.label.sku} {r.label.product_name}"):
            for i in r.issues:
                st.markdown(f"**Missing:** {i.description}  \n**Suggestion:** {i.suggestion}")
                if i.draft_translation:
                    st.code(i.draft_translation, language=None)
            for f in r.invoice_findings:
                st.warning(f.detail)

    st.subheader("Invoice cross-check")
    st.write(f"Invoice **{ins.invoice.invoice_number}** from **{ins.invoice.supplier}** dated {ins.invoice.date}")
    for f in ins.invoice_findings:
        st.warning(f"[{f.kind}] {f.detail}")

    st.download_button("Download inspection package (.zip)", ins.package.read_bytes(),
                       file_name=ins.package.name, mime="application/zip")
