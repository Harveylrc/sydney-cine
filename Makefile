PY := .venv/bin/python

.PHONY: venv lint test check reading-refresh stamp

venv:
	python3.12 -m venv .venv
	$(PY) -m pip install -r requirements-dev.txt

lint:
	$(PY) -m ruff check .
	$(PY) -m ruff format --check .

test:
	$(PY) -m pytest -q

check: lint test

# After editing public/site.css: point every page's stylesheet link at the new
# fingerprint (first 8 hex of its md5), so phones never mix new pages with an old copy.
stamp:
	$(PY) -c "import hashlib,pathlib,re; p=pathlib.Path('public'); v=hashlib.md5((p/'site.css').read_bytes()).hexdigest()[:8]; [f.write_text(re.sub(r'/site\.css\?v=[0-9a-f]+', '/site.css?v='+v, f.read_text())) for f in p.glob('*/index.html')]; print('site.css?v='+v)"

# Reading's API answers Australian addresses only (DECISIONS 2026-10-19). Run this
# over the AU VPN about once a week: it fetches all three cinemas, saves
# cache/reading-latest.json, and commits and pushes it for the nightly job.
reading-refresh:
	$(PY) -m scrapers.reading --refresh
	git add cache/reading-latest.json
	git commit -m "Reading: refresh saved sessions" cache/reading-latest.json
	git -c credential.helper= -c 'credential.helper=!gh auth git-credential' push
