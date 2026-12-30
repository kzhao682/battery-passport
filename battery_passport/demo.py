"""Build the public demo's data (Day 7). Free: no API calls.

    make demo

For each hand-labelled datasheet, copy its saved output and the result of the quote check into
demo/<name>.json. The deployed app has no PDFs, so the check has to run here. demo/ is committed.
"""

import json
from pathlib import Path

from .labels import label_files
from .validate import verify_quotes

OUTPUTS_DIR = Path("outputs")
DOCUMENTS_DIR = Path("documents")
DEMO_DIR = Path("demo")


def build() -> list[Path]:
    """Write one demo file per labelled datasheet. Raises if an output or PDF is missing."""
    files = {}
    for pdf_name in label_files():
        stem = Path(pdf_name).stem
        result = json.loads((OUTPUTS_DIR / f"{stem}.json").read_text())
        problems, _ = verify_quotes(result, DOCUMENTS_DIR / pdf_name)
        files[stem] = {"result": result, "problems": problems}
    # Written only once every file has been read, so a failure leaves demo/ as it was.
    DEMO_DIR.mkdir(exist_ok=True)
    written = []
    for stem, data in files.items():
        target = DEMO_DIR / f"{stem}.json"
        target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
        written.append(target)
    return written


if __name__ == "__main__":
    for path in build():
        print(f"wrote {path}")
