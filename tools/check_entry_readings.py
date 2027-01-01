"""Project one supplied JMdict entry onto its applicable forms and readings."""

from typing import NamedTuple


class LoanSource(NamedTuple):
    text: str
    language: str
    kind: str
    wasei: bool


def _texts(node, tag):
    return tuple(child.text for child in node.findall(tag))


def entry_readings(entry):
    """Return rows for a valid ElementTree entry in sense and spelling order.

    The first applicable reading in source order is main. A final None
    spelling groups kana-only readings. Sense numbers are one-based and
    include cross-reference-only senses and senses filtered out of a form.
    """
    forms = {form: [] for form in _texts(entry, "k_ele/keb")}
    kana = []
    for reading in entry.findall("r_ele"):
        text = reading.findtext("reb")
        if not forms or reading.find("re_nokanji") is not None:
            kana.append(text)
            continue
        allowed = _texts(reading, "re_restr")
        for form, readings in forms.items():
            if not allowed or form in allowed:
                readings.append(text)
    if kana:
        forms[None] = kana

    rows = []
    pos = ()
    for number, sense in enumerate(entry.findall("sense"), 1):
        # Inheritance follows source senses, even across skipped spellings.
        pos = _texts(sense, "pos") or pos
        spellings = _texts(sense, "stagk")
        allowed = _texts(sense, "stagr")
        xrefs = _texts(sense, "xref")
        glosses = _texts(sense, "gloss")
        # JMdict defaults an omitted source language to English.
        sources = tuple(
            LoanSource(node.text or "", node.get("{http://www.w3.org/XML/1998/namespace}lang", "eng"),
                       node.get("ls_type", "full"), node.get("ls_wasei") == "y")
            for node in sense.findall("lsource")
        )
        for form, readings in forms.items():
            if spellings and form not in spellings:
                continue
            applicable = tuple(r for r in readings if not allowed or r in allowed)
            if applicable:
                rows.append(dict(sense=number, form=form, main=applicable[0],
                                 others=applicable[1:], pos=pos, xrefs=xrefs,
                                 glosses=glosses, sources=sources))
    return rows
