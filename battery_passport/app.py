"""Web page: each extracted field with its source.

    make app        # local: saved outputs and PDF upload

By default (as deployed) it only shows the committed results in demo/ and cannot call the API.
ALLOW_EXTRACT=1, which `make app` sets, adds saved outputs and upload. The only API call is behind
the "Extract" button, and its result is kept in outputs/app/ so a file is never paid for twice.
"""

import hashlib
import json
import os
import sys
import tempfile
from pathlib import Path

import anthropic
import streamlit as st

# `streamlit run` puts only this file's folder on the path, so add the repo root for the package.
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from battery_passport.demo import DEMO_DIR
from battery_passport.extract import ExtractionError, extract
from battery_passport.labels import field_paths
from battery_passport.normalize import normalize
from battery_passport.validate import validate, verify_quotes

OUTPUTS_DIR = Path("outputs")
APP_DIR = OUTPUTS_DIR / "app"
DOCUMENTS_DIR = Path("documents")


def _show(value) -> str:
    """One table cell. Ranges and dimensions become 'min 0, max 55'."""
    if value is None:
        return ""
    if isinstance(value, dict):
        return ", ".join(f"{k} {v:g}" if isinstance(v, float) else f"{k} {v}"
                         for k, v in value.items() if v is not None)
    return f"{value:g}" if isinstance(value, float) else str(value)


def table_rows(result: dict, problems: list[str] | None) -> list[dict]:
    """One row per value, plus one per field the datasheet doesn't state (the gaps).

    problems is verify_quotes()'s list, or None if the quotes weren't checked.
    """
    result = normalize(result)
    rows = []
    for path, is_list in field_paths():
        group, name = path.split(".")
        item = result.get(group, {}).get(name)
        entries = item if isinstance(item, list) else [item]
        filled = [(i, ev) for i, ev in enumerate(entries)
                  if isinstance(ev, dict) and ev.get("value") is not None]
        if not filled:
            rows.append({"field": path, "status": "not stated"})
        for i, ev in filled:
            key = f"{path}[{i}]" if is_list else path
            if problems is None:
                status = "quote not checked"
            elif any(p.startswith(f"{key}:") for p in problems):
                status = "CHECK QUOTE"
            else:
                status = "quote found"
            normalized = ev.get("normalized")
            rows.append({
                "field": path,
                "status": status,
                "value": _show(ev["value"]),
                "unit": ev.get("unit") or "",
                "normalized": (f"{_show(normalized['value'])} {normalized['unit']}"
                               if normalized else ev.get("normalize_note", "")),
                "page": ev.get("page"),
                "quote": ev.get("quote") or "",
                "conditions": ev.get("conditions") or "",
                "confidence": ev.get("confidence") or "",
                "note": ev.get("note") or "",
            })
    return rows


def show_result(result: dict, pdf_path: Path | None) -> None:
    problems = None
    if pdf_path is not None and pdf_path.exists():
        problems, _ = verify_quotes(result, pdf_path)
    else:
        st.info("The PDF isn't in documents/, so quotes can't be checked.")
    show_table(result, problems)


def show_table(result: dict, problems: list[str] | None) -> None:
    rows = table_rows(result, problems)
    found = sum(r["status"] != "not stated" for r in rows)
    st.write(f"{found} values, {len(rows) - found} fields not stated, "
             f"{len(problems or [])} quotes to check")
    st.dataframe(rows, hide_index=True, height=600)
    for message in validate(result) + (problems or []):
        st.warning(message)


def saved_view() -> None:
    saved = sorted(p for d in (OUTPUTS_DIR, APP_DIR) for p in d.glob("*.json")
                   if not p.name.startswith("_"))
    if not saved:
        st.info("No saved outputs yet.")
        return
    path = st.selectbox("Saved output", saved, format_func=str)
    result = json.loads(path.read_text())
    stem = path.parent == APP_DIR and path.stem.rsplit("-", 1)[0] or path.stem
    show_result(result, DOCUMENTS_DIR / f"{stem}.pdf")


def demo_view() -> None:
    files = sorted(DEMO_DIR.glob("*.json"))
    if not files:
        st.info("No demo results yet.")
        return
    path = st.selectbox("Datasheet", files, format_func=lambda p: p.stem)
    data = json.loads(path.read_text())
    show_table(data["result"], data["problems"])


def upload_view() -> None:
    upload = st.file_uploader("Datasheet PDF", type="pdf")
    if upload is None:
        return
    data = upload.getvalue()
    name = Path(upload.name).name  # never let an uploaded name choose the folder
    saved = APP_DIR / f"{Path(name).stem}-{hashlib.sha256(data).hexdigest()[:8]}.json"
    with tempfile.TemporaryDirectory() as folder:
        pdf_path = Path(folder) / name
        pdf_path.write_bytes(data)
        if not saved.exists():
            st.write("Extracting sends this PDF to the Claude API and costs credits.")
            if not st.button("Extract (paid API call)"):
                return
            try:
                with st.spinner("Extracting..."):
                    result, usage = extract(pdf_path)
            except (ExtractionError, anthropic.APIError) as e:
                st.error(f"Extraction failed: {e}")
                return
            APP_DIR.mkdir(parents=True, exist_ok=True)
            saved.write_text(json.dumps(result, indent=2, ensure_ascii=False))
            st.success(f"Tokens: {usage['input_tokens']:,} in, {usage['output_tokens']:,} out")
        show_result(json.loads(saved.read_text()), pdf_path)


def main() -> None:
    st.set_page_config(page_title="Battery passport extractor", layout="wide")
    st.title("Battery passport extractor")
    st.caption("Model output, not reviewed by a person. On 5 hand-labelled datasheets the extractor "
               "found 97% of the labelled values. That set is small and was partly tidied after "
               "seeing model output, so treat the figure as optimistic.")
    if os.environ.get("ALLOW_EXTRACT") != "1":
        demo_view()
        return
    mode = st.radio("Source", ["Saved output", "Upload a PDF"], horizontal=True)
    saved_view() if mode == "Saved output" else upload_view()


if __name__ == "__main__":
    main()
