"""Summarize supplied sense evidence for editorial review only."""

from collections.abc import Mapping


_NOTES = ("contrast", "value", "counterexample")


def _text(value):
    return value.strip() if isinstance(value, str) else ""


def assess_senses(senses, observations):
    """Assess declared (form, sense) pairs independently.

    Each observation names a form, sense and canonical origin (the same ID
    for a repost, subtitle or repeated item from the same source). Register
    describes the original use. Only spoken and written uses contribute to
    frequency and scenes. Counts measure distinct sources, not raw tokens.
    Questions can supply qualitative evidence only. A replacement judgment
    describes whether the sense remains necessary after changing the setting.
    A direction names the field in which that same judgment was made.
    Contrast and value are supplied evidence notes, not scores.

    Each purpose checks usage, contrast and comprehension value.
    Common need requires necessity and multiple scenes. Directional
    expansion requires an observed use marked necessary in a named field.
    Replaceable uses need a scene for contextual help or a counterexample
    for lookup. Counterexamples hold all other purposes at candidate.

    Unattributed and whole-form observations cannot support a sense.
    Review indicates evidence for human consideration, never authorization.
    """
    groups = {}
    for form, sense in senses:
        key = _text(form), _text(sense)
        if not all(key) or key in groups:
            raise ValueError("Expected distinct nonblank form and sense pairs")
        groups[key] = []

    for row in observations:
        key = _text(row.get("form")), _text(row.get("sense"))
        if key in groups and _text(row.get("origin")):
            groups[key].append(row)
    return {key: _summarize(rows) for key, rows in groups.items()}


def _same_value(old, new):
    # Container equality would equate nested False with 0, or 1 with 1.0.
    if type(old) is not type(new):
        return False
    if isinstance(old, Mapping):
        return old.keys() == new.keys() and all(
            _same_value(old[key], new[key]) for key in old)
    if isinstance(old, (list, tuple)):
        return len(old) == len(new) and all(
            _same_value(a, b) for a, b in zip(old, new))
    return old == new


def _changed_fields(old, new):
    if not isinstance(old, Mapping) or not isinstance(new, Mapping):
        raise ValueError("Expected observation mappings")
    return {key for key in old.keys() | new.keys()
            if key not in old or key not in new
            or not _same_value(old[key], new[key])}


def preview_sense_change(host, previous, candidate, *, target, open_directions):
    """Preview edits to one sense's notes in aligned observation snapshots.

    Supply the live snapshot, the exact basis for the edit and the proposed
    snapshot in the same order. Compare every row before summarizing because
    different senses can have identical summaries. Only the caller's open
    directions can receive edits. The result confers no approval.
    """
    if (not isinstance(target, tuple) or len(target) != 2
            or not all(_text(part) and part == _text(part) for part in target)):
        raise ValueError("Expected a normalized form and sense pair")
    if not isinstance(open_directions, (set, frozenset)) or not all(
            _text(field) for field in open_directions):
        raise ValueError("Expected a set of open directions")
    if (not all(isinstance(rows, (list, tuple)) for rows in (host, previous, candidate))
            or len(previous) != len(host) or len(candidate) != len(host)):
        raise ValueError("Stale or misaligned observation snapshots")

    changed = False
    for old, basis, new in zip(host, previous, candidate):
        if _changed_fields(old, basis):
            raise ValueError("Stale observation snapshot")
        fields = _changed_fields(old, new)
        if not fields:
            continue
        if ((_text(old.get("form")), _text(old.get("sense"))) != target
                or not _text(old.get("origin"))
                or _text(old.get("direction")) not in open_directions):
            raise ValueError("Observation outside the requested sense or open directions")
        for key in fields:
            if key not in _NOTES or (key in new and not _text(new[key])):
                raise ValueError("Only evidence notes can be edited")
        changed = True
    if not changed:
        raise ValueError("Expected a change to the target sense")
    return assess_senses([target], candidate)


def _summarize(rows):
    frequency = {"spoken": 0, "written": 0}
    sources = {}
    judgments = set()
    lookup_example = False
    notes = {name: set() for name in _NOTES}
    for row in rows:
        register = _text(row.get("register"))
        if register not in ("spoken", "written", "question"):
            counterexample = _text(row.get("counterexample"))
            if counterexample:
                notes["counterexample"].add(counterexample)
            continue
        for field, texts in notes.items():
            note = _text(row.get(field))
            if note:
                texts.add(note)
                if field == "counterexample":
                    lookup_example = True
        replacement = _text(row.get("replacement"))
        if replacement in ("required", "replaceable"):
            judgments.add(replacement)
        if register in frequency:
            registers, scenes, fields = sources.setdefault(
                _text(row["origin"]), (set(), set(), set()))
            registers.add(register)
            direction = _text(row.get("direction"))
            if replacement == "required" and direction:
                fields.add(direction)
            scene = _text(row.get("scene"))
            if scene:
                scenes.add(scene)

    # Ambiguous copies cannot establish an additional register or scene.
    distinct_scenes = set()
    directions = set()
    for registers, scenes, fields in sources.values():
        if len(registers) == 1:
            frequency[next(iter(registers))] += 1
            if len(fields) == 1:
                directions.update(fields)
            if len(scenes) == 1:
                distinct_scenes.update(scenes)

    dependency = "conflict" if len(judgments) > 1 else next(iter(judgments), "unknown")
    supported = {
        "frequency": any(frequency.values()),
        "scenes": len(distinct_scenes) >= 2,
        "dependency": dependency == "required",
        "contrast": bool(notes["contrast"]),
        "value": bool(notes["value"]),
    }
    gaps = sorted(field for field, present in supported.items() if not present)
    evidence = {
        **supported,
        "required": dependency == "required",
        "replaceable": dependency == "replaceable",
        "direction": bool(directions),
        "scene": bool(distinct_scenes),
        "counterexample": lookup_example,
    }
    purposes = {}
    for purpose, criteria in (
        ("common", ("scenes", "required")),
        ("direction", ("direction", "required")),
        ("context", ("scene", "replaceable")),
        ("lookup", ("counterexample", "replaceable")),
    ):
        fields = ("frequency", "contrast", "value") + criteria
        missing = sorted(name for name in fields if not evidence[name])
        contested = purpose != "lookup" and notes["counterexample"]
        purposes[purpose] = dict(
            reasons=sorted(name for name in fields if evidence[name]),
            gaps=missing,
            status="candidate" if missing or contested else "review",
        )
    return dict(frequency=frequency, scenes=sorted(distinct_scenes), dependency=dependency,
                directions=sorted(directions), purposes=purposes,
                contrast=sorted(notes["contrast"]), value=sorted(notes["value"]),
                counterexamples=sorted(notes["counterexample"]), gaps=gaps,
                status="candidate" if gaps or notes["counterexample"] else "review")
