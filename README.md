# Kalaallisut word analyser & generator

A Streamlit app for West Greenlandic morphology, built on the
[giella-kal](https://github.com/giellalt/lang-kal) finite-state transducers.

1. **Analyse.** Splits a word into its root, derivational affixes, inflection and clitics, like Oqaasileriffik's [lookup](https://oqaasileriffik.gl/en/langtech/lookup/). For example:
   `Ilinniartissavassilu` → `ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO+LU`
2. **Generate back.** Feeds the chosen analysis to the generator and checks that it gives back the original word.
3. **Generator.** Shows each grammatical slot as a dropdown, like Oqaasileriffik's [lookdown](https://oqaasileriffik.gl/en/langtech/lookdown/?type=verb). The slots are stem, derivational affixes, mood, subject, object, case, number, possessor and clitic. Changing a dropdown generates the new word.

## Setup

```bash
pip install -r requirements.txt
python scripts/download_models.py   # optional: the app downloads the models on first run
streamlit run app.py
```

`scripts/download_models.py` downloads the latest nightly `analyser-kal` release (~17 MB) from GitHub. It extracts `analyser-gt-desc.hfstol` and `generator-gt-norm.hfstol` into `models/`. To refresh them, pass `--force`.

The transducers are read with [pyhfst](https://pypi.org/project/pyhfst/), a pure-Python HFST optimized-lookup reader. No native HFST install is needed, so the app also runs on Windows.

You can link straight to a word: `http://localhost:8501/?lookup=illumi`.

## Layout

| Path | Purpose |
| --- | --- |
| `app.py` | The Streamlit UI |
| `kal/fst.py` | Loads the transducers; provides `analyse()` and `generate()` |
| `kal/tags.py` | Tag inventory and English glosses; `parse()` / `assemble()` convert between analysis strings and structured slots |
| `scripts/download_models.py` | Downloads the giella-kal models |
| `tests/` | Round-trip tests (analyse → parse → assemble → generate) and headless UI tests |

Run the tests with `python -m pytest tests`.
