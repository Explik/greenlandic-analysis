# apertium-khk, patched

Khalkha Mongolian analyser and generator for the Endings builder, built from
[apertium-khk](https://github.com/apertium/apertium-khk) at commit `4717b48`
(2021-09-02, the latest upstream commit and the one the Apertium nightly package is built from)
with `khk.patch` applied.

| File | What it is |
|---|---|
| `khk.patch` | Changes to `apertium-khk.khk.lexc` and `apertium-khk.khk.twol` |
| `build.sh` | Downloads upstream at that commit, applies the patch and compiles with hfst (in Docker) |
| `analyser.att.gz`, `generator.att.gz` | The compiled transducers, as AT&T text |
| `VERSION` | Upstream commit and patch level; `scripts/download_apertium.py` compares it |

## What the patch changes

* **Cooperative ‑цгаа‑** (`<coop>`, "do together"): *байцгаана*, *явцгаасан*, *үзцгээнэ*, *орцгооно*.
  Upstream declares the tag but nothing uses it.
* **Voluntative ‑я/‑е/‑ё** (`<vol>`, "let's"): *явъя*, *үзье*, *байя*, *хийе*, *тоглоё*, *байцгаая*.
* **Question particles**: *уу/үү/вэ/бэ* as words of their own (`уу<qst>`), and the present-future
  ‑на/‑нэ/‑но/‑нө may take them as a clitic, so *байна уу* analyses as `бай<v><iv><aor>+уу<qst>`.
* **Vowel harmony of {А}**: the "across space" rule also fired without a space and overrode
  rounding, so о/ө stems got а/э endings. Now *орно*, *болно*, *өгнө*, *ортол*, *өгвөл*, *ороорой*
  (were *орна*, *болна*, *өгнэ* …).
* **я/ю/ё stems had no {А} vowel at all**: *явна*, *явбал*, *ярина* did not generate.
* **Imperative and suggestive** take the linking г after a long vowel: *суугаарай*, *байгаарай*,
  *хийгээрэй* (were *сууаарай* …).
* **{У} harmony after a vowel-final word**: *гэнэ үү*, *Египетдээ үү* (were *уу*).
* **Verb stems** stored without their final short vowel now have it: *тогло-*, *холбо-*, *ажилла-*,
  *оролцо-*, *суралца-*, *марта-*, *сонсо-*, *үйлдэ-*, *эрхэмлэ-* (were *тоглно*, *ажиллх* …).
  Their lemmas change accordingly (`тогло<v><iv>…`).

Every analysis:form pair of the unpatched generator was compared with the patched one: no form
was lost except the corrected ones above.

Still missing: causative, passive and reciprocal (‑уул‑, ‑гд‑, ‑лд‑); *амьдр-* (*амьдарна*) and *шинж-*.

## Rebuilding

    bash vendor/apertium-khk/build.sh

## License

apertium-khk (Copyright (C) 2012 Jonathan North Washington and contributors) is free software
under the GNU General Public License, version 3 (see the
[upstream COPYING](https://github.com/apertium/apertium-khk/blob/master/COPYING)).
The compiled transducers here are derived from it and are distributed under the same license;
their corresponding source is the upstream commit above plus `khk.patch`.
