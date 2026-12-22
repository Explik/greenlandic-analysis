"""Georgian specifics for the endings builder (verbs).

A Georgian verb form is built from its screeve (tense/aspect/mood), which brings the preverb,
the version vowel and the thematic suffix, and from person and number markers:

    დაწერ      future, the bare form (2nd person singular)
    დავწერ     -ვ-   1st person (after the preverb და-)
    დავწერთ    -თ    plural

The 3rd person plural (-ენ, -ნენ, -ეს, -ონ, -იან) is one ending and is shown as one step.
In the perfect series (perfect, pluperfect, perfect subjunctive) the subject is marked
with the object markers (მ- me, გ- you, გვ- us, უ- him/her).
"""
from __future__ import annotations

SCREEVES = {
    "<pres><ind>": "present", "<impf>": "imperfect", "<pres><sub>": "present subjunctive",
    "<fut><ind>": "future", "<cond>": "conditional", "<fut><sub>": "future subjunctive",
    "<aor><ind>": "aorist", "<opt>": "optative",
    "<perf><ind>": "perfect", "<plu>": "pluperfect", "<perf><sub>": "perfect subjunctive",
}
_INVERTED = ("<perf>", "<plu>")


def screeve(analysis: str) -> str:
    """The screeve's name: დაწერა<v><tv><fut><ind><p2><sg> → future."""
    return next((name for tag, name in SCREEVES.items() if tag in analysis), "")


def _is_verb(analysis: str) -> bool:
    return "<v>" in analysis and "+" not in analysis


def adjust(steps: list) -> list:
    """Verbs: start from the screeve's bare form, and keep the 3rd person plural in one step.

    The masdar (დაწერა) is the lemma, not a stem the endings are added to, so the first step
    is the screeve's 2nd person singular (დაწერ, დაწერე, წერდი). A plural step right after
    the 3rd person step (დაწერ → დაწერს → დაწერენ) is merged into it: -ენ is one ending.
    """
    if not steps or not _is_verb(steps[-1].analysis):
        return steps
    if steps[0].kind == "stem" and len(steps) > 1:
        lemma = steps[0].form.rstrip("-")
        steps = steps[1:]
        first = steps[0]
        name = screeve(first.analysis)
        note = f"{name} of {lemma} (dictionary form): the bare form, 2nd person singular" if name else ""
        if any(t in first.analysis for t in _INVERTED):
            note += ("; in this screeve the subject is marked like an object "
                     "(მ- me, გ- you, გვ- us, უ- him/her)")
        if note:
            first.note = f"{first.note}; {note}" if first.note else note
    out = [steps[0]]
    for s in steps[1:]:
        prev = out[-1]
        if s.tags_added == ["<pl>"] and "<p3>" in prev.tags_added:
            prev.form, prev.analysis, prev.status = s.form, s.analysis, s.status
            prev.tags_added = prev.tags_added + s.tags_added
            continue
        out.append(s)
    return out


def explain(prev: str, cur: str, tags: list[str], base: bool = False) -> str:
    """Where the person prefix goes: ვ- after a preverb (და-ვ-წერ)."""
    if "<p1>" not in tags:
        return ""
    k = 0
    while k < min(len(prev), len(cur)) and prev[k] == cur[k]:
        k += 1
    if k and cur == prev[:k] + "ვ" + prev[k:]:
        return f"the person prefix ვ- goes after the preverb {prev[:k]}-"
    return ""
