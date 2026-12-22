"""English translation for every step of a breakdown.

* ``google``: Google Translate (``kal.translate``) from the language's code;
* ``llm``: one OpenAI call per word, given every step's form, analysis and
  ending, so the glosses stay consistent (house, houses, my houses, in my houses);
* ``auto``: Google first, then the LLM for steps Google left empty or copied unchanged.

The forms always come from the generator; only the English is produced here.
"""
from __future__ import annotations

import json
from typing import Any, Callable

from .build import Step
from .profiles import Language

METHODS = {"auto": "Auto (Google, then LLM)", "google": "Google Translate", "llm": "LLM (OpenAI)"}

Google = Callable[[list[str]], list[str]]
Llm = Callable[[list[Step], Language], list[str | None]]


def source_text(step: Step) -> str:
    """The text to translate: a bare stem (ateqar-) is translated through its citation word."""
    return step.citation or step.form.rstrip("-")


def unusable(src: str, out: str | None) -> bool:
    """A translation that is missing or just repeats the input."""
    return not out or not out.strip() or out.strip().lower() == src.strip().lower()


def translate_steps(steps: list[Step], lang: Language, method: str = "auto",
                    google: Google | None = None, llm: Llm | None = None) -> list[str]:
    """Fill ``Step.translation`` for every step; returns messages about unavailable services."""
    if method not in METHODS:
        raise ValueError(f"unknown method {method!r}")
    texts = [source_text(s) for s in steps]
    result: list[str | None] = [None] * len(steps)
    messages: list[str] = []

    if method in ("google", "auto"):
        if google is None:
            messages.append("Google Translate is not configured.")
        else:
            try:
                out = google(texts)
                result = [t if not unusable(src, t) else None for src, t in zip(texts, out)]
                if method == "google":   # keep echoes too: that is what Google said
                    result = [t or None for t in out]
            except Exception as exc:  # noqa: BLE001 - any failure falls back
                messages.append(f"Google Translate unavailable: {exc}")

    if method == "llm":
        todo = list(range(len(steps)))
    elif method == "auto":
        todo = [i for i, t in enumerate(result) if t is None]
    else:
        todo = []
    if todo:
        if llm is None:
            messages.append("The LLM is not configured (no OPENAI_API_KEY).")
        else:
            try:
                out = llm([steps[i] for i in todo], lang)
                for i, t in zip(todo, out):
                    if t and t.strip():
                        result[i] = t.strip()
            except Exception as exc:  # noqa: BLE001
                messages.append(f"LLM unavailable: {exc}")

    for s, t in zip(steps, result):
        s.translation = t
    return messages


# --------------------------------------------------------------------------
# OpenAI
# --------------------------------------------------------------------------

SYSTEM_PROMPT = """\
You translate the steps of a {language} word breakdown into English for a learner. \
Each step is a real {language} form made by a morphological generator, built up one \
ending at a time. Translate each form exactly as it is, keeping its number, case, \
possessor, tense and person, and keep the steps consistent with each other, e.g.

- house
- houses
- my houses
- in my houses

A form ending in "-" is a bare stem: give its basic meaning. Use the analysis and the \
ending meanings; give short glosses (a few words), not explanations.
"""

RESPONSE_SCHEMA: dict[str, Any] = {
    "name": "step_translations",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["translations"],
        "properties": {
            "translations": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["step", "english"],
                    "properties": {"step": {"type": "integer"}, "english": {"type": "string"}},
                },
            },
        },
    },
}


def build_messages(steps: list[Step], lang: Language) -> list[dict[str, str]]:
    payload = [
        {"step": i, "form": s.form, "analysis": s.analysis, "ending": s.ending,
         "ending_meaning": s.gloss, "note": s.note}
        for i, s in enumerate(steps)
    ]
    return [
        {"role": "system", "content": SYSTEM_PROMPT.format(language=lang.name)},
        {"role": "user", "content": json.dumps({"steps": payload}, ensure_ascii=False)},
    ]


def parse_response(content: str, n: int) -> list[str | None]:
    data = json.loads(content)
    out: list[str | None] = [None] * n
    for item in data.get("translations", []):
        i = item.get("step")
        if isinstance(i, int) and 0 <= i < n:
            out[i] = item.get("english") or None
    return out


def openai_translator(client, model: str) -> Llm:
    def run(steps: list[Step], lang: Language) -> list[str | None]:
        resp = client.chat.completions.create(
            model=model,
            messages=build_messages(steps, lang),
            response_format={"type": "json_schema", "json_schema": RESPONSE_SCHEMA},
            temperature=0.2,
        )
        msg = resp.choices[0].message
        if getattr(msg, "refusal", None):
            raise RuntimeError(f"the model refused: {msg.refusal}")
        return parse_response(msg.content, len(steps))
    return run
