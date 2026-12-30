PY = .venv/bin/python

.PHONY: setup schema devset devset-verify verify batch test labels eval v1 eval-v1 v2 eval-v2 app demo

setup:            ## create the venv and install dependencies
	python3 -m venv .venv && .venv/bin/pip install -r requirements.txt

schema:           ## print the JSON Schema Claude is asked to fill
	$(PY) -m battery_passport.schema

devset:           ## extract the 10 dev-set datasheets (reuses existing outputs)
	$(PY) -m battery_passport --devset --verify

devset-verify:    ## free: re-check saved dev-set outputs against the PDFs
	$(PY) -m battery_passport --devset --verify-only

verify:           ## free: re-check every saved output (usage: make verify F=documents/LF280K.pdf)
	$(PY) -m battery_passport $(F) --verify-only

batch:            ## all PDFs in documents/, 5 new API calls at a time
	$(PY) -m battery_passport --all --verify --limit 5

test:             ## free: unit tests, never calls the API
	$(PY) -m pytest -q

app:              ## local page with upload; the Extract button calls the API
	ALLOW_EXTRACT=1 $(PY) -m streamlit run battery_passport/app.py --server.address localhost

demo:             ## free: rebuild demo/, the results the public page shows
	$(PY) -m battery_passport.demo

labels:           ## free: write blank gold-label templates for the Day 3 files (never overwrites)
	$(PY) -m battery_passport.labels

eval:             ## free: score outputs/ against the hand-labelled gold set
	$(PY) -m battery_passport.evaluate

v1:               ## CALLS THE API (ask Kevin first): v1 baseline on the 5 gold files -> outputs/v1/
	$(PY) -m battery_passport --gold --v1

eval-v1:          ## free: score outputs/v1/ against the gold labels
	$(PY) -m battery_passport.evaluate --outputs-dir outputs/v1

v2:               ## CALLS THE API (ask Kevin first): v2 on the 5 gold files -> outputs/v2/
	$(PY) -m battery_passport --gold --v2 --verify

eval-v2:          ## free: score outputs/v2/ against the gold labels
	$(PY) -m battery_passport.evaluate --outputs-dir outputs/v2
