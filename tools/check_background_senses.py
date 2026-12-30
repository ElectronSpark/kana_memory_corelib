"""Locate skipped background senses in supplied reading and listening tasks."""


def _identifier(value):
    return isinstance(value, str) and bool(value.strip()) and value == value.strip()


def _key(row):
    return row.get("form"), row.get("sense"), row.get("mode"), row.get("task_id")


def assess_background_senses(skipped, dependencies, evidence):
    """Report options and original proof references without awarding credit.

    The caller scopes inputs to one compatible version and main course,
    verifies formal judgments and supplies canonical attempt IDs. Each
    dependency links the sense's teaching section to a later main task
    (task_id). Only read/listen dependencies in skipped sections are shown.
    Replacement is offered only if every matching use allows it.

    Original main judgments follow the same form, sense, mode and task
    across visits. Actions describe options only and never create proofs.
    """
    if not isinstance(skipped, (set, frozenset)) or not all(map(_identifier, skipped)):
        raise ValueError("Expected a set of skipped teaching section IDs")

    results = {}
    for row in dependencies:
        section = row.get("section")
        if row.get("mode") not in ("read", "listen"):
            continue
        if not _identifier(section):
            raise ValueError("Expected a teaching section ID")
        if section not in skipped:
            continue
        key = _key(row)
        replacement = row.get("replacement")
        if not all(map(_identifier, key)) or replacement not in ("required", "replaceable"):
            raise ValueError("Incomplete background sense dependency")
        item = results.setdefault(key, dict(
            sections=set(), actions={"supplement", "replace", "skip"}, proofs=set()))
        item["sections"].add(section)
        if replacement == "required":
            item["actions"].discard("replace")

    for judgment in evidence:
        key = _key(judgment)
        attempt = judgment.get("attempt")
        if (judgment.get("track") == "main" and judgment.get("qualified") is True
                and judgment.get("answerable", True) is True and _identifier(attempt)
                and all(map(_identifier, key)) and key in results):
            results[key]["proofs"].add(attempt)
    return results
