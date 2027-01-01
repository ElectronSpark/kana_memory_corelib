"""Compare question evidence across editions without reading learning records."""

from collections.abc import Mapping
from itertools import chain
from unicodedata import normalize


_FIELDS = ("meaning", "mode", "answer", "cue")


def _has_evidence(value):
    return isinstance(value, str) and bool(value.strip())


def _identifier(value):
    return type(value) is int or _has_evidence(value)


def _listening(row):
    mode = row.get("mode")
    return isinstance(mode, str) and (mode == "listen" or mode.startswith("listen-to-"))


def _validate(edition):
    if not isinstance(edition, Mapping):
        raise ValueError("Expected a question mapping")
    for key, row in edition.items():
        if not _identifier(key):
            raise ValueError("Invalid question identifier")
        if not isinstance(row, Mapping):
            raise ValueError("Expected a question evidence mapping")


def compare_questions(previous, current):
    """Compare two mappings from question IDs to normalized evidence.

    Callers supply stable nonblank strings for the tested meaning (meaning),
    skill and direction (mode), accepted answers and grading conditions
    (answer), and the effective prompt, available aids and audible cues (cue).
    Evidence must reflect what the learner can use, including any effect of
    pronunciation guides or a new voice. Names, paths and positions alone
    are not evidence. For listening tasks (listen or listen-to-*), if either
    edition supplies prompt, compare the actual audible task separately.
    Its key must distinguish different audible excerpts of the same text.
    Omit it in both editions only for aggregate comparisons where cue
    already includes the full task. Other fields are ignored.

    A known difference takes precedence over incomplete evidence. Otherwise
    missing, blank or non-string evidence requires review. Added and removed
    describe IDs only. This function makes no changes to scores.
    """
    _validate(previous)
    _validate(current)
    old_ids, new_ids = set(previous), set(current)
    unchanged, review, reasons = set(), set(), {}
    for key in old_ids & new_ids:
        before, after = previous[key], current[key]
        differences = set()
        incomplete = False
        fields = _FIELDS
        if (_listening(before) and _listening(after)
                and ("prompt" in before or "prompt" in after)):
            fields = (*fields, "prompt")
        for field in fields:
            old, new = before.get(field), after.get(field)
            if not (_has_evidence(old) and _has_evidence(new)):
                incomplete = True
            elif old != new:
                differences.add(field)
        if differences:
            reasons[key] = differences
        elif incomplete:
            review.add(key)
        else:
            unchanged.add(key)

    return dict(unchanged=unchanged, changed=set(reasons), reasons=reasons,
                review=review, added=new_ids - old_ids, removed=old_ids - new_ids)


def audit_retirements(previous, current, actions, *, revision):
    """Audit explicit retirement actions against a revised, playable snapshot.

    Each action is keyed by old question ID and supplies kind, revision and
    a set of successor IDs. A replacement needs exactly one named successor.
    Even an extra stale ID requires review. Splits and withdrawals need a
    separate audit. No link is inferred from position, context or cue.

    Supply normalized strings for target meaning, mode, grading conditions
    (answer), dependencies and explanation. Use an explicit value for no
    dependencies. Confirmation records a link only and leaves old answers
    and both snapshots untouched.
    """
    for table in (previous, current, actions):
        _validate(table)
    if not _identifier(revision):
        raise ValueError("Invalid revision")

    confirmed, review, separate = {}, {}, set()
    retiring = {key for key, row in actions.items()
                if _identifier(row.get("revision")) and row["revision"] == revision}
    claims = {}
    for old_id, action in actions.items():
        reasons = set()
        if old_id not in previous:
            reasons.add("previous")
        if old_id in current:
            reasons.add("active")
        if old_id not in retiring:
            review[old_id] = reasons | {"revision"}
            continue

        kind = action.get("kind")
        if kind in ("split", "withdraw"):
            if reasons:
                review[old_id] = reasons
            else:
                separate.add(old_id)
            continue
        if kind != "replace":
            review[old_id] = reasons | {"kind"}
            continue

        ids = action.get("successors")
        if not isinstance(ids, (set, frozenset)) or len(ids) != 1:
            review[old_id] = reasons | {"successors"}
            continue
        new_id = next(iter(ids))
        if not _identifier(new_id) or new_id not in current or new_id in retiring:
            review[old_id] = reasons | {"successors"}
            continue

        claims.setdefault(new_id, []).append(old_id)
        after = current[new_id]
        if not _identifier(after.get("revision")) or after["revision"] != revision:
            reasons.add("revision")
        if old_id in previous:
            before = previous[old_id]
            for field in ("meaning", "mode", "answer", "dependencies", "explanation"):
                old, new = before.get(field), after.get(field)
                if not (_has_evidence(old) and _has_evidence(new)) or old != new:
                    reasons.add(field)
        if reasons:
            review[old_id] = reasons

    for new_id, owners in claims.items():
        if len(owners) > 1:
            for old_id in owners:
                review.setdefault(old_id, set()).add("successors")
        elif owners[0] not in review:
            confirmed[owners[0]] = new_id
    return dict(confirmed=confirmed, review=review, separate=separate)


def _prompt_key(text):
    return "".join(normalize("NFKC", text).casefold().split())


def plan_cue_recheck(previous, current, question_id, revealed, alternatives):
    """Plan one short task for a cue-only revision in one comparison scope.

    Supply editions for the same scope and alternatives reviewed for the
    current revision. Here cue identifies the target cue, prompt the actual
    short task. Both editions need stable example IDs and prompts. revealed
    is a set of exposed example IDs across revisions and modes.

    Eligible rows have an explicit empty set of answer hints (hints) and
    an explanation specific to this task and revised cue. Callers must
    account for indirect and audible disclosures in hints. Literal answer
    matching alone cannot detect them. Present only task before an attempt
    and reserve on_failure for feedback after failure.
    """
    impact = compare_questions(previous, current)
    if question_id not in previous or question_id not in current:
        return {"status": "skip"}
    before, after = previous[question_id], current[question_id]
    if question_id in impact["unchanged"]:
        if _listening(after) and "prompt" not in after:
            return {"status": "review"}
        return {"status": "skip"}
    if (impact["reasons"].get(question_id) != {"cue"}
            or not isinstance(revealed, (set, frozenset))
            or not all(map(_has_evidence, revealed))):
        return {"status": "review"}

    exposed = set()
    for row in (before, after):
        if not all(_has_evidence(row.get(k)) for k in (*_FIELDS, "example", "prompt")):
            return {"status": "review"}

    # One revealed example can have different prompts across sources.
    # Scan them all before choosing a task, even for one-shot alternatives.
    if revealed:
        alternatives = tuple(alternatives)
        for row in chain(previous.values(), current.values(), alternatives):
            if (isinstance(row, Mapping) and _has_evidence(row.get("example"))
                    and row["example"] in revealed and _has_evidence(row.get("prompt"))):
                exposed.add(_prompt_key(row["prompt"]))

    answer = _prompt_key(before["answer"])
    for row in chain((after,), alternatives):
        if not isinstance(row, Mapping) or any(row.get(k) != after[k] for k in _FIELDS):
            continue
        if not all(_has_evidence(row.get(k)) for k in ("example", "prompt", "explanation")):
            continue
        if row["example"] in revealed or row.get("hints") != set():
            continue
        prompt = _prompt_key(row["prompt"])
        if prompt in exposed or answer in prompt:
            continue
        return {"status": "ready",
                "task": {"example": row["example"], "prompt": row["prompt"]},
                "on_failure": row["explanation"]}
    return {"status": "review"}
