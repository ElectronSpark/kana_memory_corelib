"""Count normalized section and identifier inventories without reading content."""


def _volume(value):
    return type(value) is int and value > 0


def _identifier(value):
    return isinstance(value, str) and bool(value.strip())


def audit_sections(sections, references, *, declared_total):
    """Compare a declared lesson total with the supplied section catalog.

    Catalog rows are (volume, unit_id, section_id, built). Only built sections
    contribute to lesson and unit counts. Reference rows are (citing_volume,
    target_volume, unit_id, section_id). A duplicate is a repeated reference
    within this projection. Valid cross-volume links are reported separately.
    References confer neither availability nor mastery.
    """
    if type(declared_total) is not int or declared_total < 0:
        raise ValueError("Invalid declared total")
    catalog = {}
    by_volume = {}
    units = {}
    for volume, unit, section, built in sections:
        if not (_volume(volume) and _identifier(unit) and _identifier(section)
                and type(built) is bool):
            raise ValueError("Invalid section")
        key = volume, unit, section
        if key in catalog:
            raise ValueError("Duplicate section")
        catalog[key] = built
        by_volume.setdefault(volume, 0)
        units.setdefault(volume, set())
        if built:
            by_volume[volume] += 1
            units[volume].add(unit)

    seen, duplicates = set(), set()
    unknown, unbuilt, cross_volume = set(), set(), set()
    for citing, volume, unit, section in references:
        if not (_volume(citing) and _volume(volume)
                and _identifier(unit) and _identifier(section)):
            raise ValueError("Invalid section reference")
        key = volume, unit, section
        ref = citing, *key
        if ref in seen:
            duplicates.add(ref)
            continue
        seen.add(ref)
        if citing not in by_volume or key not in catalog:
            unknown.add(ref)
        elif not catalog[key]:
            unbuilt.add(ref)
        elif citing != volume:
            cross_volume.add(ref)

    total = sum(by_volume.values())
    return dict(by_volume=by_volume, unit_counts={v: len(ids) for v, ids in units.items()},
                total=total, declared_total=declared_total, delta=total-declared_total,
                cross_volume=cross_volume, duplicates=duplicates, unknown=unknown,
                unbuilt=unbuilt)


def audit_identifiers(references):
    """Count (owner_volume, identifier) pairs with caller-verified ownership.

    Each identifier counts once per owning volume and once globally, even
    when shared by more than two volumes.
    """
    by_volume = {}
    owners = {}
    for volume, identifier in references:
        if not (_volume(volume) and _identifier(identifier)):
            raise ValueError("Invalid identifier reference")
        volumes = owners.setdefault(identifier, set())
        if volume not in volumes:
            volumes.add(volume)
            by_volume[volume] = by_volume.get(volume, 0) + 1
    return dict(by_volume=by_volume, within_total=sum(by_volume.values()),
                shared={key for key, volumes in owners.items() if len(volumes) > 1},
                unique_total=len(owners))
