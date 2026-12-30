"""Audit the first seven stages from normalized, already built inventory rows."""

from collections import Counter


LESSON_KINDS = ("grammar", "vocabulary", "expression", "pronunciation")
ALTERNATE_COUNTS = {"expression": 52, "pronunciation": 33}


def _index(rows):
    items = {}
    for stage, identifier, kind in rows:
        if type(stage) is not int or not 1 <= stage <= 7:
            raise ValueError("Invalid stage")
        if not isinstance(identifier, str) or not identifier.strip():
            raise ValueError("Invalid identifier")
        allowed = ("kana_card", "pronunciation") if stage == 1 else LESSON_KINDS
        if kind not in allowed:
            raise ValueError("Invalid kind for stage")
        key = stage, identifier
        if key in items:
            raise ValueError("Duplicate stage identifier")
        items[key] = kind
    return items


def audit_lesson_counts(rows, *, alternate=None):
    """Count (stage, identifier, kind) rows without reclassifying lessons.

    A second inventory must cover the same identities. Without one, only
    compare the disputed totals when the undisputed counts match the full
    inventory. Deltas are observed minus alternate. Aggregate counts alone
    cannot identify which lessons differ.
    """
    items = _index(rows)
    counts = Counter(items.values())
    by_kind = {kind: counts[kind] for kind in LESSON_KINDS}
    total = sum(by_kind.values())
    first = sum(stage == 1 and kind == "pronunciation"
                for (stage, _), kind in items.items())
    later = total - first

    differences = baseline = None
    if alternate is not None:
        other = _index(alternate)
        if items.keys() != other.keys():
            raise ValueError("Mismatched inventory identities")
        differences = {key: (kind, other[key]) for key, kind in items.items()
                       if kind != other[key]}
        baseline = Counter(other.values())
    elif (counts["kana_card"] == 239 and first == 16 and later == 740
          and counts["grammar"] == 109 and counts["vocabulary"] == 562):
        baseline = ALTERNATE_COUNTS

    delta = None
    if baseline is not None:
        delta = {kind: counts[kind] - baseline[kind] for kind in ALTERNATE_COUNTS}
    return dict(kana_cards=counts["kana_card"], first_lessons=first,
                later_lessons=later, total=total, by_kind=by_kind,
                alternate_delta=delta, differences=differences)
