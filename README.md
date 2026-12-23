# Kalaallisut word analyser & generator

A Streamlit app for West Greenlandic morphology, built on the
[giella-kal](https://github.com/giellalt/lang-kal) finite-state transducers.

The home page (`app.py`) describes each page and links to it. The pages are listed in the sidebar.

**Reverse lookup** (`pages/0_Reverse_lookup.py`) has three sections:

1. **Analyse.** Splits a word into its root, derivational affixes, inflection and clitics, like Oqaasileriffik's [lookup](https://oqaasileriffik.gl/en/langtech/lookup/). For example:
   `Ilinniartissavassilu` → `ilinniar+Gram/IV+TIP+Der/vv+Gram/TV+SSA+Der/vv+V+Ind+1Pl+2PlO+LU`
2. **Generate back.** Feeds the chosen analysis to the generator and checks that it gives back the original word.
3. **Generator.** Shows each grammatical slot as a dropdown, like Oqaasileriffik's [lookdown](https://oqaasileriffik.gl/en/langtech/lookdown/?type=verb). The slots are stem, derivational affixes, mood, subject, object, case, number, possessor and clitic. Changing a dropdown generates the new word.

4. **Breakdown table** (separate page). Removes morphemes from the analysis one at a time and regenerates each intermediate word, building a table like this:

   | Stage | New information |
   | --- | --- |
   | Ilinniartip- | teaching |
   | Ilinniartippassi | I teach you |
   | Ilinniartissavassi | I will teach you |
   | Ilinniartissavassilu | and I will teach you |

   The "New information" column comes from Google Translate, Greenlandic → English or Danish. Bare stems (*ilinniartip-*) can't be translated, so their citation form (*ilinniartippaa*) is sent instead. Without Google credentials, the column shows a grammatical description of what each stage adds. The column can be edited, and the table can be downloaded as CSV.

5. **Breakdown map** (separate page). Shows the breakdown as an interactive graph (pyvis). The first (most likely) reading's stages run down a vertical spine; solid arrows add a morpheme (`+SSA`, `+LU`). Each stage branches sideways into alternative words that swap one ending, such as subject `1Pl → 3Sg` (*Ilinniartippassi* → *Ilinniartippaasi*), object, mood, case, number, possessor or the last clitic. Only forms the generator accepts are shown. The variations are broken down too, and variations that build on each other are linked (*Ilinniartippaasi* +SSA → *Ilinniartissavaasi* +LU → *Ilinniartissavaasilu*), so each chain runs down its own lane beside the original word. Each variation is also mutated once more, and where that gives a word already on the map the two are linked (*Ilinniartippara* ── `3SgO → 3PlO` ── *Ilinniartippakka*). The map is drawn free-form by default: a force-directed layout (networkx) that pins the readings' starts (marked START) at the top and the word (marked END) at the bottom. A *Columns* layout keeps the variations in rows below their stages. The word's other readings are drawn too. Each word appears once, so where readings pass through the same words their spines overlap, and words only other readings reach go in columns to the right, with alternative endings of their own. Each word is a two-part card: the Greenlandic word on top and its translation below (without Google credentials: what the stage adds, or which ending was swapped). Hover a word for its analyses. Below the map, a table lists every form on it, one row per word: its role (start, stage, alternative or end), the word it comes from and the change that leads to it, the translation, the readings it belongs to, how many links it has, and its analyses. The table can be downloaded as CSV.
6. **Breakdown RAG** (separate page). Gives a short breakdown for a learner, written by an OpenAI model. It takes a sentence or a single word. For each word, the transducers first retrieve candidate forms: the breakdown stages, alternatives that swap one ending, and the word with one derivational affix dropped. Google translations are added as hints when credentials exist. The model then chooses which candidates a learner needs and glosses each one. It can also add up to two contrasting forms per word. It refers to candidates by id, so every Greenlandic form shown comes from the generator, not the model:

   ```
   - biili = car
   - biileqar- = have a car
   - biileqarnanga = I don't have a car
   - biileqarpunga = I have a car (contrast)
   ```

   Below the breakdown are the candidates sent to the model, with the ones it chose marked, and its raw JSON response. The breakdown can be downloaded as Markdown.

7. **Endings builder** (separate page, `pages/4_Endings_builder.py`). Splits a **Greenlandic**, **Hungarian**, **Mongolian** (Khalkha) or **Georgian** word into its chain of endings and builds it up one ending at a time, using the giella-kal transducers for Greenlandic and [Apertium](https://apertium.org) transducers for the others. Every intermediate form is regenerated, and every step gets an English translation:

   | Form | Translation | Ending | Meaning of the ending | Note |
   | --- | --- | --- | --- | --- |
   | ház | house | | | |
   | házaim | my houses | -aim | plural; my | |
   | házaimban | in my houses | -ban | inessive: in | -ban/-ben: back vowels → -ban |

   An Apertium analysis lists grammatical features, not morphemes in order (`ház<n><pl><ine><px1sg>`). So each part of speech has slots (number, case, possessor, tense, person …) with a default value (`<sg>`, `<nom>`, present 3rd person). The word starts from its base form and switches its slots to their own values in written order (number, then possessor, then case). An ending whose intermediate form does not generate is merged into the next step. Endings that form one unit are merged too, such as the Hungarian possessed plural (plural + possessor: *-aim* "my … (plural)") and a verb's person ending.

   * **Translation:** *Auto* asks Google Translate first, then an OpenAI model for the steps Google left empty or copied unchanged. *Google* or *LLM* can also be chosen on their own. The LLM is given each step's form, analysis and ending, so its glosses stay consistent. The English column can be edited.
   * **Hungarian** sound changes are explained, for example *bot* + *-val* → *bottal* ("v assimilates to the final t"), *kéz* → *kézzel*, *toll* → *tollal*, *alma* → *almával* (final a lengthens), and vowel harmony (*-ban/-ben*). Apertium's Hungarian paradigms produce some wrong forms (*botkal* next to *bottal*), so every Hungarian form is checked with the LibreOffice Hunspell dictionary. A form the generator got wrong is replaced by the rule-built form when the dictionary accepts it (marked *corrected*). A form nothing confirms is marked *unverified*.
   * **Greenlandic** does not use slots: a word is a chain of derivational affixes, then one inflectional ending and any clitics. The steps come from the same breakdown as the Breakdown table (`kal/breakdown.py`), preceded by the bare root when the first stage already adds an affix: *ateq* → *ateqar-* → *ateqarpoq*. A bare stem (*ateqar-*) is translated through its citation word (*ateqarpoq*). Each step's ending is identified in learner notation by `kal/underlying.py`, from the affix lexicons of [giella-kal](https://github.com/giellalt/lang-kal) (`models/underlying.json`): -QAR, +TIP and -SSA for derivational affixes, {+vuq} for an ending whose shape depends on the stem, and +LU for clitics. An identification that rebuilds the generated form is marked *verified*. The learner line follows the word's written order, even when a step adds an affix before an ending shown earlier: /ilinniar +TIP -SSA {+vassi} +LU/ → *ilinniartissavassilu*. As with Mongolian, a negation -NNGIT that comes right before the ending is one step with it (/ajor -NNGIT {±laŋa}/ → *Ajunngilanga*: ajor- → Ajunngilanga, not built on *Ajorpunga*), and with the contrast toggle on, a verb is shown next to its opposite: *Ajunngilanga* → Positive: /ajor {+vuŋa}/ → *ajorpunga*; *Ajorpunga* → Negative: /ajor -NNGIT {±laŋa}/ → *ajunngilanga*. The contemporative swaps with its negative mood (*nerinani* ↔ *nerilluni*). For every language, the contrast form is translated like the steps.
   * **Georgian** nouns take postpositions as endings (*სახლი* → *სახლები* → *სახლებს* → *სახლებში*). Verbs use a patched Apertium build (`vendor/apertium-kat/`) that adds 35 regular transitive verbs (‑ებ, ‑ავ, ‑ი and no thematic suffix: *დაწერა, გაკეთება, დახატვა, გაგზავნა* …) in all eleven screeves, with subject agreement only. A verb starts from its screeve's bare form, the 2nd person singular, which brings the preverb, version vowel and thematic suffix; person and number markers follow, and prefixes are shown as such: /დაწერ ვ- +თ/ → *დავწერთ* (ვ- goes after the preverb და-). The 3rd person plural (‑ენ, ‑ნენ, ‑ეს, ‑იან) is one step. In the perfect series the subject takes the object markers, shown as a replaced marker: /გაგიკეთებია ±მ-/ → *გამიკეთებია*. Indirect, medial and irregular verbs (*უყვარს*, *ცეკვავს*, *ყოფნა*) and object agreement are not covered.
   * **Mongolian** uses a patched Apertium build (`vendor/apertium-khk/`). The patch adds the cooperative -цгаа- ("together"), the voluntative -я/-е/-ё ("let's") and the question particles уу/үү/вэ/бэ, and fixes vowel harmony and several verb stems. The negative past carries the tense with it (/яв +аагүй/ → *яваагүй*, not built on *явсан*). The definite past -в is added straight to the stem: /ав +ав/ → *авав*, /бол +ов/ → *болов* (not built on *авсан*). The intensive -чих- ("do completely, go ahead and do"), missing upstream, is shown as a stem before the ending, like the cooperative: бос- → босчих- → босчихов, /бос +чих +ов/; /ид +чих +эв/ → *идчихэв*, /яв +чих +сан/ → *явчихсан*. The negative present-future is built on the infinitive: /мэд +эх +гүй/ → *мэдэхгүй* (мэд- → мэдэх → мэдэхгүй). A verb made from a noun or adjective with -лА starts from that word: /нэр +лэ +дэг/ → *нэрлэдэг* (нэр → нэрлэ- → нэрлэдэг), /ажил +ла +на/ → *ажиллана*. A verb in -л whose vowel opens a cluster (тусал-, but туслах) is read the same way: /тус +л +ж/ → *тусалж* (тус → тусал- → тусалж). Such a stem takes the converb -ж/-ч on its open spelling after л and р (*тусалж*, *судалж*, *амарч*; upstream gave *туслаж*), on the cluster otherwise (*дамнаж*). A place adverb takes case endings: /энд +ээс/ → *эндээс* "from here". A noun in -лт starts from its verb and an adjective in -гүй ("without") from its root, though the dictionary lists them whole: /шалга +лт/ → *шалгалт*, /дур +гүй/ → *дургүй*, /ханга +лт +гүй/ → *хангалтгүй* "insufficient" (ханга- → хангалт → хангалтгүй; *хангалт*, missing from the dictionary, is marked unverified). Nouns in -гүй such as *бүсгүй* "girl" are left whole. The directive руу/рүү/луу/лүү is also read when written together with its word (*ажилруу*, *гэрлүү*), and built up in the standard spelling: /ажил + руу/ → *ажил руу*. The comitative -тай/-тэй/-той ("with"), which upstream lacks, is added: /хүүхэд ±дүүд +тэй/ → *хүүхдүүдтэй* "with the children", /ном +той/ → *номтой*. The imperfective verbal noun -аа/-ээ/-оо/-өө ("(who) is doing"), also missing upstream, is added: /ир +ээ/ → *ирээ*, /гар +аа/ → *гараа*, /бай +гаа/ → *байгаа*. The -лгүй ending ("likely to be", or "without being"), also missing upstream, takes the place of the infinitive's -х: байх → *байлгүй*, /бай +лгүй/; /яв +алгүй/ → *явалгүй*. A pronoun's -х form ("yours") is built on its genitive, which starts the learner line because it is irregular: чи → чиний → чинийх, /чиний +х/ → *чинийх*. A past or present-future verb is shown next to its opposite for contrast (*яваагүй* → Positive: /яв +сан/ → *явсан*; *явна* → Negative: /яв +ах +гүй/ → *явахгүй*). The cooperative is shown as a stem before the tense ending, so *Сайн байцгаана уу* builds up as /бай +цгаа +на + уу/: бай- → байцгаа- → байцгаана → байцгаана уу. Upstream Apertium's dictionary has only about 450 stems. `vendor/apertium-khk/extra.lexc` adds about 5,000 more, taken from Wiktionary and from the frequent words of Mongolian Wikipedia, so the analyser now reads 84% of the 5000 most frequent words of Mongolian Wikipedia (it read 20%). The passive -гд- ("be done"), missing upstream, is added to every transitive verb and shown as a stem before the ending: хаа- → хаагд- → хаагдсан, /хаа +гд +сан/; /бич +игд +сэн/ → *бичигдсэн*, /ид +эгд +сэн/ → *идэгдсэн*. Of the voice suffixes only the passive and the cooperative are covered.

   * **Ending notation.** The learner breakdown starts with the word's original endings, after the convention used for Greenlandic (`Qaqortoq+MIU`, `Qaqortoq-U{+vuq}`, `{±mi}`): **+** the ending is simply added (also when the stem changes, as in /kéz +ek/), **-** it eats the stem's last consonant (or Georgian's nominative -ი), **±** the ending itself changes (assimilation: -val/-vel, -vá/-vé, the subjunctive -j-). Hungarian *-val/-vel* and *-vá/-vé* are shown as written before assimilation, so the sound change is visible:

     ```
     /ház +aim +ban/ → házaimban
     /bot ±val/ → bottal
     /alma +k/ → almák
     /kéz +ek/ → kezek
     /ló +at/ → lovat
     /სახლი -ები -ს -ში/ → სახლებში
     ```

     For Hungarian, a changed stem is recognised, so the ending shown (with a plain **+**) is the one actually added: a shortened vowel (*kéz* → *kez-ek*), a v-stem (*ló* → *lov-at*, *tó* → *tav-ak*), a dropped vowel (*majom* → *majm-ok*) or a lengthened final vowel (*alma* → *almá-k*). A verb's person ending (person, number and definiteness at once) is added in one step: /olvas +om/ → *olvasom*, not built on the indefinite *olvasok*. The conditional and the subjunctive are added together with it (/olvas +nék/ → *olvasnék*), and the subjunctive's -j- is shown as written before it assimilates (/olvas ±jon/ → *olvasson*, /olvas ±junk/ → *olvassunk*, but /vár +jon/ → *várjon*). In the past tense the person ending is built on the past stem, since only the 3rd person singular has a linking vowel (*ültetett*): /ültet +t +em/ → *ültettem*, /olvas +t +am/ → *olvastam*. Apertium files some words under a shortened stem (*kezek* under *kez*); the base form is then recovered (*kéz*) when the analyser confirms it. A word Apertium files under the wrong paradigm is inflected like a donor word that has the right one (`hun.LIKE`): *kedd* "Tuesday" (upstream *keddöt*, no *kedden*) follows *tett*, so /kedd +en/ → *kedden*. A verb made from a noun with -l starts from the noun when the analyser reads it and the linking vowel follows its harmony: /ebéd +el +ni/ → *ebédelni* "to have lunch" (*ebéd* "lunch"), /szám +ol +ni/ → *számolni*. A verb with a preverb starts from the bare verb, and the preverb is shown before it: /el+ hoz +hat +om/ → *elhozhatom* (hoz → elhoz → elhozhat → elhozhatom); a prefixed verb Apertium lacks (*elhoz*) is read and generated as the preverb on the verb it has (`hun.PREVERBS`). A compound noun starts from its first word: /barát +nő/ → *barátnő*, /vasút +állomás/ → *vasútállomás*, both words read by the analyser (`hun.NOT_COMPOUND` lists look-alikes such as *szerelem*).

     Each step's notation is also in the table's *Notation* column.

   The table and a learner list (`- ház = house`) can be downloaded as CSV or Markdown.

8. **Sentence analyser** (separate page, `pages/5_Sentence_analyser.py`). Does what the Endings builder does for every word of a sentence, in the same four languages, with the same translation choices (*Auto*, *Google*, *LLM*). The logic is in `agg/sentence.py`:

   * The sentence is split into words, punctuation removed. For the Apertium languages, two neighbouring words are kept together when the analyser reads them as one unit, so the Mongolian question particle stays with its verb (*байцгаана уу*). On its own, *уу* would be read as the verb "drink!".
   * Each word is analysed and built up one ending at a time. Its default reading is the first one whose build-up gives back the word as written: Georgian *და* "and" is read as a nominative, not as the vocative of "sister", which builds *დავ*. Each word has its own reading choice and its own editable steps table.
   * A word the dictionary lacks, or one whose part of speech the builder does not cover, is kept as a single row and still translated.
   * The whole sentence is translated too: Google first, then an OpenAI model if Google fails or copies the sentence unchanged.

   An overview table gives each word's translation, endings and analysis:

   | Word | Translation | Endings |
   | --- | --- | --- |
   | Holnap | tomorrow | /holnap/ → holnap |
   | a | the | /a/ → a |
   | barátommal | with my friend | /barát +om ±val/ → barátommal |
   | moziba | to the cinema | /mozi +ba/ → moziba |
   | megyünk | we go | /men -gyünk/ → megyünk |

   The learner breakdown (the sentence, its translation, then each word's notation line and steps) can be downloaded as Markdown. All the steps of all the words can be downloaded as one CSV.

## Setup

```bash
pip install -r requirements.txt
python scripts/download_models.py   # optional: the app downloads the models on first run
streamlit run app.py
```

`scripts/download_models.py` downloads the latest nightly `analyser-kal` release (~17 MB) from GitHub. It extracts `analyser-gt-desc.hfstol` and `generator-gt-norm.hfstol` into `models/`. To refresh them, pass `--force`.

`scripts/build_underlying.py` builds `models/underlying.json`, the table of underlying morpheme forms that the Endings builder uses to identify Greenlandic endings. It reads the affix lexicons of `giellalt/lang-kal` at the commit the installed transducers were built from. The Endings builder also builds it on first use.

`scripts/download_apertium.py` downloads the Endings builder models (the page also does this on first use): the nightly `apertium-hun` package from the [Apertium apt repository](https://apertium.projectjj.com/apt/nightly/), unpacked in pure Python into `models/apertium/<code>/`. Mongolian and Georgian are not downloaded: the patched builds in `vendor/apertium-khk/` and `vendor/apertium-kat/` (GPL-3.0, see their READMEs) are copied into place, replacing an older copy. `bash vendor/apertium-khk/build.sh` and `bash vendor/apertium-kat/build.sh` rebuild them from upstream and their patch, using hfst (and lexd for Georgian) in Docker. `scripts/build_khk_lexicon.py` regenerates the Mongolian extra stems (`vendor/apertium-khk/extra.lexc`), and `scripts/check_khk_lexicon.py` checks them; see `vendor/apertium-khk/README.md`. Hungarian ships only lttoolbox binaries, which `agg/lttoolbox.py` converts to AT&T text, so no Apertium tools are needed. For Hungarian it also downloads the LibreOffice Hunspell dictionary (MPL 2.0 / LGPL 3+). Pass language codes to fetch only some, and `--force` to refresh.

The transducers are read with [pyhfst](https://pypi.org/project/pyhfst/), a pure-Python HFST optimized-lookup reader. No native HFST install is needed, so the app also runs on Windows.

### Google Translate (optional, for the Breakdown table page)

Translation uses the Cloud Translation API (v2 REST) and authenticates with **Application Default Credentials**. No API key is needed:

```bash
gcloud auth application-default login
```

The Cloud Translation API must be enabled on the project that is billed. That is the quota project stored in your ADC. If your ADC has no quota project, set one in a `.env` file in the project root (git ignores it). Template:

```dotenv
# .env
GOOGLE_CLOUD_PROJECT=your-gcp-project-id
```

If no credentials are available, the "New information" column falls back to grammatical descriptions.

### OpenAI (required for the Breakdown RAG page; optional for the Endings builder)

Put your API key in `.env`. You can also set the default model there; without it the page uses `gpt-4.1-mini`, and the model can be changed in the page's sidebar:

```dotenv
# .env
OPENAI_API_KEY=sk-...
OPENAI_MODEL=gpt-4.1-mini
```

Without a key, the page shows an error and lists the candidates it would have sent to the model.

You can link straight to a word: `http://localhost:8501/Reverse_lookup?lookup=illumi`.

## Layout

| Path | Purpose |
| --- | --- |
| `app.py` | Home page: describes each page and links to it |
| `pages/0_Reverse_lookup.py` | The analyser and generator page |
| `kal/fst.py` | Loads the transducers; provides `analyse()` and `generate()` |
| `pages/1_Breakdown_table.py` | The stage-by-stage breakdown page |
| `kal/breakdown.py` | Breakdown algorithm: peels off morphemes and regenerates each stage |
| `kal/translate.py` | Google Cloud Translation v2 client (Application Default Credentials) |
| `pages/3_Breakdown_RAG.py` | The learner breakdown page (OpenAI) |
| `kal/rag.py` | Retrieves candidate forms, builds the prompt, calls OpenAI and turns its answer into the breakdown |
| `kal/ui.py` | Cached loaders shared by all pages |
| `kal/tags.py` | Tag inventory and English glosses; `parse()` / `assemble()` convert between analysis strings and structured slots |
| `scripts/download_models.py` | Downloads the giella-kal models |
| `kal/underlying.py` | Identifies a Greenlandic word's morphemes in learner notation (`ateq-QAR{+vuq}`) |
| `scripts/build_underlying.py` | Builds `models/underlying.json` from the giella-kal affix lexicons |
| `pages/4_Endings_builder.py` | The endings builder page (Greenlandic, Hungarian, Mongolian, Georgian) |
| `agg/att.py` | Pure-Python AT&T transducer lookup; `ApertiumMorph` with `analyse()` / `generate()` |
| `agg/lttoolbox.py` | Converts lttoolbox `.bin` transducers to AT&T text |
| `agg/profiles.py` | Per-language slots, defaults, written order and ending glosses |
| `agg/build.py` | Builds a word up one ending at a time |
| `agg/hun.py` | Hungarian assimilation / harmony notes and form choice |
| `agg/khk.py` | Mongolian: the cooperative stem before the tense ending |
| `agg/kal.py` | Greenlandic: steps from `kal.breakdown`, each ending identified by `kal.underlying` |
| `agg/kat.py` | Georgian verbs: the screeve's bare form as the first step, the 3rd person plural as one ending |
| `agg/speller.py` | Hunspell checking via spylls |
| `agg/translate.py` | Translation of every step (Google, OpenAI, or both) |
| `agg/ui.py` | Cached loaders for the endings builder page |
| `scripts/download_apertium.py` | Downloads the Apertium models and the Hungarian Hunspell dictionary |
| `scripts/build_khk_lexicon.py` | Generates `vendor/apertium-khk/extra.lexc`, the Mongolian stems added to Apertium's dictionary |
| `scripts/check_khk_lexicon.py` | Checks `extra.lexc`: no analysis lost, and how much of Mongolian Wikipedia the analyser reads |
| `vendor/apertium-khk/` | Patched Mongolian transducers, their patch and build script |
| `vendor/apertium-kat/` | Patched Georgian transducers (verbs), their patch and build script |
| `tests/` | Round-trip tests (analyse → parse → assemble → generate) and headless UI tests |

Run the tests with `python -m pytest tests`.
