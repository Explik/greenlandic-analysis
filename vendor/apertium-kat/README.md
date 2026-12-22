# apertium-kat, patched

Georgian analyser and generator for the Endings builder, built from
[apertium-kat](https://github.com/apertium/apertium-kat) at commit `beda20d`
(2024-02-08, the commit the Apertium nightly package `0.1.0+g50~beda20d0` is built from)
with `kat.patch` applied.

| File | What it is |
|---|---|
| `kat.patch` | Changes to `apertium-kat.kat.lexd` and `apertium-kat.kat.twol` |
| `build.sh` | Downloads upstream at that commit, applies the patch and compiles with lexd and hfst (in Docker) |
| `analyser.att.gz`, `generator.att.gz` | The compiled transducers, as AT&T text |
| `VERSION` | Upstream commit and patch level; `scripts/download_apertium.py` compares it |

## What the patch changes

Upstream has the verb paradigm but a single verb, *აშენება*. The patch adds verbs and fixes the
paradigm where those verbs need it.

* **35 regular transitive verbs**, in one lexicon per thematic suffix (columns: preverb, version vowel, root):
  * ‑ებ: *აშენება, გაკეთება, მომზადება, დალაგება, გამოყენება, გაგრძელება, შესრულება, დამთავრება,
    შეფასება, ჩატარება, გასწორება, შემოწმება, დატოვება, დაბრუნება, გამოცხადება, მოგვარება, დამატება, გაზიარება*
  * ‑ავ: *დახატვა, დამალვა, შენახვა, დაბეჭდვა, მოხარშვა, გარეცხვა, დახურვა, დაფარვა, დაკარგვა, დახარჯვა, დათესვა, დარეკვა*
  * ‑ი: *გაგზავნა, გაყიდვა, აწონვა*
  * no thematic suffix: *დაწერა, შეჭმა*

  Lemmas are perfective masdars (with the preverb), as upstream's *აშენება* is.
* **All eleven screeves** for subject person and number: present, imperfect, present subjunctive,
  future, conditional, future subjunctive, aorist, optative, perfect, pluperfect and perfect subjunctive.
  Tags are upstream's: `დაწერა<v><tv><fut><ind><p1><pl>` → *დავწერთ*.
* **3rd plural after thematic ‑ი** is ‑ან: *გზავნიან* (was *გზავნიინ*). The `{e}` of ‑ენ/‑ონ is now ა after ი.
* **Pluperfect and perfect subjunctive without ‑ინ‑** for verbs that are not ‑ებ verbs: *დაეწერა*,
  *დაეხატოს*, *გაეგზავნა* (the ‑ინ‑ forms such as *გაეკეთებინა* stay for ‑ებ verbs). The perfect of
  ‑ი verbs and of verbs without a thematic suffix drops the thematic vowel: *გაუგზავნია*, *დაუწერია*.

Every analysis:form pair of the unpatched generator was compared with the patched one: no pair
was lost, and only verb forms were added.

Still missing:
* the perfect of ‑ავ verbs (*დაუხატავს*);
* ‑ობ and ‑ამ verbs;
* verbs whose aorist ends in ‑ო (*გააღო*, *დაიწყო*) or changes the root vowel (*შევცვალე*, *გავზარდე*);
* intransitive, medial and indirect verbs (*ცეკვავს*, *უყვარს*, *აქვს*);
* suppletive verbs (*ყოფნა*, *მისვლა*, *თქმა*);
* object agreement (*მწერს*, *გწერ*).

## Rebuilding

    bash vendor/apertium-kat/build.sh

To compare with upstream, build it unpatched into `upstream/`; each build also writes every
analysis:form pair to `pairs.txt.gz`:

    NOPATCH=1 OUTSUB=upstream bash vendor/apertium-kat/build.sh

## License

apertium-kat (by its authors and contributors, see upstream's `AUTHORS`) is free software under
the GNU General Public License, version 3 (see the
[upstream COPYING](https://github.com/apertium/apertium-kat/blob/master/COPYING)).
The compiled transducers here are derived from it and are distributed under the same license;
their corresponding source is the upstream commit above plus `kat.patch`.
