# Battery passport extractor

Extract EU battery passport fields from a battery cell datasheet PDF using the Claude API. Every
field comes back with its value, unit, the page it was found on, and a verbatim quote, and a
verification step checks that each quote really appears on that page.

**Live demo:** <https://battery-passport.streamlit.app/> (saved results from five datasheets)

## Setup

```
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then put your Anthropic API key in .env
```

## Usage

```
python -m battery_passport path/to/datasheet.pdf                 # extract -> outputs/<name>.json
python -m battery_passport path/to/datasheet.pdf --verify        # extract, then check quotes
python -m battery_passport path/to/datasheet.pdf --verify-only   # re-check saved JSON, no API call
```

Batch mode runs every PDF in `documents/` and prints a summary table (also saved to
`outputs/_batch_summary.json`). Files that already have output are reused, so you can resume:

```
python -m battery_passport --all --verify --limit 5   # at most 5 new API calls this run
python -m battery_passport --all --verify             # the rest
python -m battery_passport --all --verify-only        # re-check saved outputs, no API calls
python -m battery_passport --all --force              # re-extract everything
```

`--devset` processes only the 10 files in [evals/devset.json](evals/devset.json) (`make devset`).

Example field in the output (`outputs/<name>.json`, grouped as general / materials / performance /
durability / operating_conditions):

```json
"performance": {
  "nominal_voltage": {
    "value": 3.2, "unit": "V", "page": 6,
    "quote": "Typical Voltage 3.2V", "confidence": "high", "document_id": "LF280K.pdf"
  }
}
```

Values that depend on test conditions (capacity, cycle life, currents) are lists with one entry per
condition. If the datasheet doesn't state a value it is `null`; nothing is guessed or calculated.
Units are kept as stated.

## Web page

```
make app     # local page: saved outputs, or upload a PDF
make demo    # free: rebuild demo/, the results the public page shows
```

Each value is shown with its converted unit, page, quote and quote check. Locally, extraction only
runs when you press the button, and it calls the API. A deployed copy (without `ALLOW_EXTRACT=1`)
shows only the five saved results in [demo/](demo/) and needs no API key. Those come from the
single-call extractor, not the v1 or v2 runs scored below.

## Fields (25)

- **General:** manufacturer, model, battery type, weight, dimensions
- **Materials:** chemistry, cathode, anode, electrolyte
- **Performance:** rated capacity, nominal / min / max voltage, rated energy, max charge and discharge
  current, internal resistance, self-discharge, round-trip efficiency
- **Durability:** cycle life, end-of-life threshold, calendar life
- **Operating conditions:** charge, discharge and storage temperature ranges

The fields are defined in [battery_passport/schema.py](battery_passport/schema.py) (`python -m battery_passport.schema` prints the JSON Schema).
[docs/field_map.md](docs/field_map.md) maps each one to the Battery Pass data model; the passport
fields datasheets rarely contain (carbon footprint, recycled content, due diligence) are out of scope here.

## Accuracy

Scored against 100 values labelled by hand on 5 datasheets (EN and ZH+EN; LFP, NMC and sodium-ion).

| | v1 | v2 |
|---|---|---|
| Method | one call per file, field names only, free-form JSON | field descriptions and value rules, schema-enforced output, page and quote per value |
| Recall (labelled values found correctly) | 64% | 97% |
| Precision (returned values that are correct) | 56% | 96% |
| Values returned for fields labelled empty, or extra list entries | 18 | 1 |
| Page number matches the label | none given | 85% |
| Quotes found on the stated page | none given | 99 of 101 |

How to read this:

- The set is small, and some labels were written or tidied after seeing model output, so treat the v2
  figures as optimistic.
- Descriptive text fields (such as chemistry or manufacturer) count as correct when one wording
  contains the other. Battery type only needs the same form factor (and cell vs module or pack).
  Numbers must match, with the same unit.

What goes wrong:

- **v1:** ranges and dimensions returned as text, and whole condition tables returned as extra list
  entries.
- **v2:** an abbreviated manufacturer name; a label that infers
  chemistry from the model code, which the extractor is told not to do; and the end-of-life threshold
  (a different unit wording on one file, a value where the label is empty on another).

v2 makes one call per field group, because the API rejects the full schema in a single structured
request. Each call re-sends the PDF, so it used about 5 times the input tokens of v1. Prompt caching
was tried and dropped: the cache was written on every call and never read.

```
python -m battery_passport --gold --v1            # calls the API -> outputs/v1/
python -m battery_passport --gold --v2 --verify   # calls the API -> outputs/v2/
make eval-v1 eval-v2                              # free: score saved outputs -> evals/results/
```

## Tests

```
pip install -r requirements-dev.txt
make test        # 135 unit tests, under a second, never calls the API
```

## Datasheets

The PDFs used for development are third-party manufacturer documents and are not included in this
repo. [documents/SOURCES.md](documents/SOURCES.md) lists them; put your own PDFs in `documents/`.

## Limitations

- `--verify` confirms a quote appears on the stated page. It does not confirm the extracted value is
  correct. Spot-check values against the PDF.
- Model output varies between runs, so verify every extraction.
- Only fields a cell datasheet can contain are covered (no carbon footprint, recycled content, etc.).

## License

MIT, see [LICENSE](LICENSE).
