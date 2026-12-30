"""Audit supplied quote readings without loading or rewriting content."""

from collections.abc import Mapping


def _valid_key(key):
    return (isinstance(key, tuple) and len(key) == 3
            and all(type(part) is int or (isinstance(part, str) and part.strip())
                    for part in key))


def _group(fields, rows):
    groups = {}
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != 4:
            raise ValueError("Expected a field key, start, surface and reading")
        key, start, surface, reading = row
        if (not _valid_key(key) or key not in fields
                or type(start) is not int or start < 0
                or not isinstance(surface, str) or not surface.strip()
                or not isinstance(reading, str) or not reading.strip()
                or not fields[key].startswith(surface, start)):
            raise ValueError("Invalid or misaligned quote reading")
        groups.setdefault(key, []).append(tuple(row))
    return groups


def audit_quote_readings(fields, targets, existing):
    """Compare explicit whole-form readings at individual text positions.

    Map (lesson, edition, field) keys to plain text. Both row sequences use
    (key, start, surface, reading) with zero-based Python character offsets.
    Targets must be disjoint. Only a target with no intersecting annotation
    is missing. Conflicts contain existing rows, including repeated matches.
    Unrelated annotations are validated but excluded from the result.
    """
    if not isinstance(fields, Mapping) or any(
            not _valid_key(key) or not isinstance(text, str)
            for key, text in fields.items()):
        raise ValueError("Expected plain text indexed by lesson, edition and field")

    required = _group(fields, targets)
    annotations = _group(fields, existing)
    missing, matched, conflicts = set(), set(), set()
    for key, rows in required.items():
        previous_end = 0
        for target in sorted(rows, key=lambda row: row[1]):
            _, start, surface, _ = target
            if start < previous_end:
                raise ValueError("Overlapping quote targets")
            previous_end = start + len(surface)
            hits = [row for row in annotations.get(key, ())
                    if row[1] < previous_end and start < row[1] + len(row[2])]
            if not hits:
                missing.add(target)
            elif hits == [target]:
                matched.add(target)
            else:
                conflicts.update(hits)
    return {"missing": missing, "matched": matched, "conflicts": conflicts}
