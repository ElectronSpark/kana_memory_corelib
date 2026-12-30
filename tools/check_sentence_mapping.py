"""Compare normalized lexical sentence mappings without reading content."""

from collections.abc import Mapping


def _identifier(value):
    return type(value) is int or (isinstance(value, str) and bool(value.strip()))


def _rows(rows, name, *, nullable=False):
    for row in rows:
        if not isinstance(row, (tuple, list)) or len(row) != 3:
            raise ValueError(f"Invalid {name} row")
        entry, sentence, sense = row
        if not (_identifier(entry) and _identifier(sentence)
                and (_identifier(sense) or (nullable and sense is None))):
            raise ValueError(f"Invalid {name} identifier")
        yield (entry, sentence), sense


def _check_fingerprints(values):
    if not isinstance(values, Mapping):
        raise ValueError("Expected sentence fingerprint mapping")
    for sentence, fingerprint in values.items():
        if not (_identifier(sentence) and isinstance(fingerprint, str) and fingerprint.strip()):
            raise ValueError("Invalid sentence fingerprint")


def audit_mapping(source, reviewed, active, *, source_version, reviewed_version, active_version,
                  reviewed_fingerprints=None, active_fingerprints=None,
                  pending_translation_sentences=()):
    """Audit one edition of (entry, sentence, sense) triples.

    Source has one row per pair. Only its sense may be None. Reviewed rows
    list all senses supported for active use in this edition. An absent pair
    has no supported mapping. Aligned triples require full agreement for the
    pair and do not imply eligibility for practice.

    Supply both sentence ID maps to check caller-computed fingerprints
    covering sentence content, associations and provenance. Missing or
    differing fingerprints exclude the whole shared sentence from alignment.
    Omitting both maps leaves every shared sentence stale. Staleness alone does not
    justify removing independently supported resources.

    The shared sentence report counts distinct pairs, even for dual senses.
    It intersects unresolved source pairs and aligned active pairs by sentence.
    Pending source translations are reported only within this intersection
    and have no effect on alignment. Independent lesson references are outside
    this lexical report.
    """
    versions = source_version, reviewed_version, active_version
    if not all(map(_identifier, versions)) or len(set(versions)) != 1:
        raise ValueError("Missing or inconsistent mapping versions")

    original = {}
    for pair, sense in _rows(source, "source", nullable=True):
        if pair in original:
            raise ValueError("Duplicate source pair")
        original[pair] = sense

    expected = set()
    senses = {}
    for pair, sense in _rows(reviewed, "reviewed"):
        if pair not in original:
            raise ValueError("Reviewed pair absent from source")
        triple = (*pair, sense)
        if triple in expected:
            raise ValueError("Duplicate reviewed mapping")
        expected.add(triple)
        senses.setdefault(pair, set()).add(sense)

    actual = set()
    for pair, sense in _rows(active, "active"):
        triple = (*pair, sense)
        if triple in actual:
            raise ValueError("Duplicate active mapping")
        actual.add(triple)

    unaligned = {pair for pair, sense in original.items() if sense is None}
    specified = original.keys() - unaligned
    missing = expected - actual
    unexpected = actual - expected
    mismatched = {row[:2] for row in missing | unexpected}
    comparable = {row[1] for row in expected} & {row[1] for row in actual}
    if reviewed_fingerprints is None and active_fingerprints is None:
        stale_sentences = comparable
    else:
        _check_fingerprints(reviewed_fingerprints)
        _check_fingerprints(active_fingerprints)
        stale_sentences = {
            sentence for sentence in comparable
            if sentence not in reviewed_fingerprints
            or reviewed_fingerprints[sentence] != active_fingerprints.get(sentence)
        }
    aligned = {row for row in expected
               if row[:2] not in mismatched and row[1] not in stale_sentences}
    aligned_pairs = {row[:2] for row in aligned}
    unresolved = original.keys() - senses.keys()
    unresolved_sentences = {sentence for _, sentence in unresolved}
    shared = unresolved_sentences & {sentence for _, sentence in aligned_pairs}
    pending = set()
    for sentence in pending_translation_sentences:
        if not _identifier(sentence):
            raise ValueError("Invalid pending translation sentence identifier")
        if sentence in shared:
            pending.add(sentence)
    return dict(
        unaligned=unaligned,
        specified=specified,
        unresolved=unresolved,
        shared_sentences=shared,
        unresolved_only_sentences=unresolved_sentences - shared,
        shared_aligned_pairs={pair for pair in aligned_pairs if pair[1] in shared},
        shared_unresolved_pairs={pair for pair in unresolved if pair[1] in shared},
        pending_translation_sentences=pending,
        changed_pairs={pair for pair in specified & senses.keys()
                       if original[pair] not in senses[pair]},
        dual={pair for pair, values in senses.items() if len(values) == 2},
        missing=missing,
        unexpected=unexpected,
        stale_sentences=stale_sentences,
        aligned=aligned,
    )


def clean_mapping(source, reviewed, active, *, embedded_entries, kana, annotations,
                  natural_translations, order_translations, support, **audit_options):
    """Return a cleaned in-memory snapshot without changing the supplied tables.

    Embedded and kana rows contain ordered (entry, sentence) references.
    Each resource table maps sentence IDs to payloads. The corresponding
    support key lists sentences with independent evidence for that resource.
    """
    active = list(active)
    audit = audit_mapping(source, reviewed, active, **audit_options)
    aligned = audit["aligned"]
    pairs = {(entry, sentence) for entry, sentence, _ in aligned}
    reverse = {}
    for entry, sentence, sense in aligned:
        reverse.setdefault(sentence, set()).add((entry, sense))

    def filter_rows(rows):
        return {key: [ref for ref in refs if tuple(ref) in pairs]
                for key, refs in rows.items()}

    # A reviewed link already absent from active was not removed by this pass.
    changed = {row[1] for row in active if tuple(row) not in aligned}
    fingerprints = audit_options.get("active_fingerprints") or {}
    result = dict(
        active=aligned,
        embedded_entries=filter_rows(embedded_entries),
        kana=filter_rows(kana),
        reverse_index=reverse,
        active_fingerprints={sentence: fingerprints[sentence]
                             for sentence in reverse.keys() - changed},
    )
    for name, resources in (("annotations", annotations),
                            ("natural_translations", natural_translations),
                            ("order_translations", order_translations)):
        supported = reverse.keys() | set(support.get(name, ()))
        result[name] = {key: value for key, value in resources.items() if key in supported}
    return result
