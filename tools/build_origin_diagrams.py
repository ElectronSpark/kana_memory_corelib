"""Verify the checked-in glyph set or reproduce its artwork offline.

--check needs only this repository. To reproduce, provide --raw with the three
original Commons SVG files identified in the source registry, --out with a
new external directory, and optionally --sharp with a local Node sharp module.
Output is never installed. Any PNG byte change requires independent review.
"""
from __future__ import annotations

import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)
INK, ACCENT, FAINT = '#1E3430', '#185C50', '#768D84'
WIDTH, HEIGHT = 960, 280
HIRAGANA_WIDTH = 640


def element(name, attrs=None):
    return ET.Element('{' + NS + '}' + name, attrs or {})


def recolor(value, mode):
    value = {'red':'#ff0000', 'black':'#000000', 'gray':'#808080', 'white':'#ffffff'}.get(value, value)
    if not value.startswith('#'):
        return value
    raw = value[1:]
    if len(raw) == 3:
        raw = ''.join(v * 2 for v in raw)
    if len(raw) != 6:
        return value
    r, g, b = [int(raw[i:i+2], 16) for i in (0, 2, 4)]
    if min(r, g, b) > 235:
        return value
    red = r > 100 and r > g * 1.6 and r > b * 1.6
    if mode == 'highlight':
        return ACCENT if red else FAINT
    return ACCENT if mode == 'cursive' else INK


def glyph_svg(record, charts, part_name, mode, column, *, panel_x=None):
    part = record['parts'][part_name]
    source_id = part.get("source_id", record["source_ids"][0])
    source_name, original = charts[source_id]
    expected = part.get("source_file", record.get("source_file", source_name))
    if expected != source_name or source_id not in record["source_ids"]:
        raise ValueError("SVG source mismatch")
    paths = list(original.iter('{' + NS + '}path'))
    rect = part['rect']
    width, height = rect[2:]
    # A common square around the supplied glyph bounds prevents distortion.
    side = max(width, height) * 1.12
    view_box = [rect[0] + width/2-side/2, rect[1]+height/2-side/2, side, side]
    panel = element('svg', {'x':str(18 + column*322 if panel_x is None else panel_x), 'y':'22', 'width':'236', 'height':'236',
        'viewBox':' '.join(f'{v:.4f}' for v in view_box), 'overflow':'hidden',
        'fill': FAINT if mode == 'highlight' else INK,
        'style':'fill-rule:evenodd;clip-rule:evenodd'})
    indices = part.get('path_indices_zero_based')
    selected = [paths[i] for i in indices] if indices is not None else list(original)
    clip_id = f'crop-{Path(source_name).stem}-{column}'
    defs = element('defs')
    clip = element('clipPath', {'id':clip_id, 'clipPathUnits':'userSpaceOnUse'})
    clip.append(element('rect', dict(zip(('x','y','width','height'), map(str,rect)))))
    defs.append(clip)
    panel.append(defs)
    clipped = element('g', {'clip-path':f'url(#{clip_id})'})
    for original_node in selected:
        node = deepcopy(original_node)
        for child in node.iter():
            if child.tag == '{'+NS+'}style':
                child.text = ''  # The classic chart's usedpart class is inlined below.
            for attr in ('fill', 'stroke'):
                if attr in child.attrib:
                    child.set(attr, recolor(child.get(attr), mode))
            style = child.get('style', '')
            if style:
                declarations = []
                for declaration in style.split(';'):
                    if ':' not in declaration:
                        continue
                    key, value = declaration.split(':', 1)
                    if key.strip() in {'fill', 'stroke'}:
                        value = recolor(value.strip(), mode)
                    declarations.append(key+':'+value)
                child.set('style', ';'.join(declarations))
            if 'usedpart' in child.get('class','').split():
                fill = ACCENT if mode == 'highlight' else INK
                child.set('style', child.get('style','')+';fill:'+fill)
        clipped.append(node)
    panel.append(clipped)
    return panel


def _panels(hiragana, teaching_reference):
    if hiragana:
        # An unreferenced modern redraw is not an attested historical stage.
        # Keep its middle panel only in an explicitly separate reference image.
        panels = [('regular','plain'),('modern','plain')]
        if teaching_reference:
            panels.insert(1, ('cursive','cursive'))
    else:
        panels = [('regular','plain'),('regular','highlight'),('modern','plain')]
    return panels


def compose(record, charts, *, teaching_reference=False):
    hiragana = record['script'] == 'hiragana'
    if teaching_reference and not hiragana:
        raise ValueError('Only hiragana has a separate teaching reference')
    width = HIRAGANA_WIDTH if hiragana and not teaching_reference else WIDTH
    svg = element('svg', {'width':str(width), 'height':str(HEIGHT), 'viewBox':f'0 0 {width} {HEIGHT}'})
    svg.append(element('rect', {'width':str(width), 'height':str(HEIGHT), 'fill':'#FFFFFF'}))
    panels = _panels(hiragana, teaching_reference)
    for i, (part, mode) in enumerate(panels):
        panel_x = 42 + i*320 if hiragana and not teaching_reference else None
        svg.append(glyph_svg(record, charts, part, mode, i, panel_x=panel_x))
    if not hiragana:
        for x in (283, 605):
            svg.append(element('path', {'d':f'M{x-12} 140h28m-9 -9 9 9-9 9', 'fill':'none',
                                       'stroke':'#627B72', 'stroke-width':'3', 'stroke-linecap':'round',
                                       'stroke-linejoin':'round'}))
    return ET.tostring(svg, encoding='utf-8', xml_declaration=True)


SOURCES = {"glyph-hiragana-cc0", "glyph-katakana-cc0", "glyph-katakana-classic"}


def sources(root):
    lex = root / "lexicon_sources/content"
    source = json.loads((lex / "schema_manifest.json").read_bytes())["tables"]["source"]
    records = {}
    for name in source["shards"]:
        path = (lex / name).resolve()
        if not path.is_relative_to(lex.resolve()):
            raise ValueError("Shard outside source root")
        with path.open("rb") as lines:
            for line in lines:
                key, _, _, licence, extra = json.loads(line)
                if key not in SOURCES:
                    continue
                info = json.loads(extra)
                if key in records or info["license"] != licence:
                    raise ValueError("Duplicate SVG source or mismatched licence")
                records[key] = info
    if records.keys() != SOURCES:
        raise ValueError("Incomplete glyph source registry")
    return records


def load_charts(raw, registry):
    charts = {}
    for key, spec in registry.items():
        name = Path(spec.get("source_file") or spec["local_original"]).name
        path = (raw / name).resolve()
        if path.parent != raw.resolve():
            raise ValueError("SVG outside input directory")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != spec["sha256"]:
            raise ValueError(f"Original SVG hash mismatch: {name}")
        charts[key] = (name, ET.fromstring(data))
    return charts


def inventory(document, registry):
    records = document["records"]
    if document["schema_version"] != 1 or not records or document["record_count"] != len(records):
        raise ValueError("Invalid artwork inventory")
    seen, images = set(), set()
    for record in records:
        layout = record["source_layout_record"]
        script = record["script"]
        key = (script, record["kana_id"])
        if script not in {"hiragana", "katakana"} or key in seen:
            raise ValueError("Duplicate or invalid artwork key")
        seen.add(key)
        for field in ("script", "kana_id", "han_character"):
            if layout[field] != record[field]:
                raise ValueError(f"Artwork layout mismatch: {field}")
        ids = set(layout["source_ids"])
        if not ids or not ids <= registry.keys() or not ids <= set(record["source_ids"]):
            raise ValueError("Incomplete source attribution")
        licences = {registry[s]["license"] for s in ids}
        if not licences <= {"CC0-1.0", "CC-BY-SA-3.0"}:
            raise ValueError("Unreviewed SVG licence")
        licence = "CC-BY-SA-3.0" if "CC-BY-SA-3.0" in licences else "CC0-1.0"
        if record["license"] != licence:
            raise ValueError("Artwork licence mismatch")
        hira = script == "hiragana"
        if hira and (record["intermediate_status"] != "unverified_modern_illustration"
                     or record["review"]["kana_id"] != record["kana_id"]
                     or not set(record["review"]["source_ids"]) <= set(record["source_ids"])):
            raise ValueError("Hiragana review missing or inconsistent")
        if hira != ("reference_image" in record):
            raise ValueError("Teaching references must remain separate")
        for ref in ([False, True] if hira else [False]):
            prefix = "reference_" if ref else ""
            name = record[prefix + "image"]
            if Path(name).name != name or not name.endswith(".png") or name.lower() in images:
                raise ValueError("Unsafe or duplicate image filename")
            images.add(name.lower())
            size = (HIRAGANA_WIDTH if hira and not ref else WIDTH, HEIGHT)
            if size != (record[prefix + "width"], record[prefix + "height"]):
                raise ValueError("Unexpected dimensions")
            yield layout, ref, name, record[prefix + "sha256"]


def audit_origins(document, registry, *, cards, originals, pngs):
    """Trace artwork to supplied originals and explicit card links without rendering.

    originals and pngs map basenames to bytes. hash_match only compares bytes
    against the registered digest. It cannot establish provenance or rights.
    cards contains (card_id, lesson_id, script, kana_id, image) per direct link.
    Reference images need no direct card link. Totals refer to the LIB-63 r2
    snapshot and are reported separately from structural inventory errors.
    """
    items = list(inventory(document, registry))
    issues = []

    def status(files, name, digest):
        if name not in files:
            result = "missing"
        elif hashlib.sha256(files[name]).hexdigest() != digest:
            result = "mismatch"
        else:
            return "hash_match"
        issues.append(f"{result}: {name}")
        return result

    sources = {}
    for key, spec in sorted(registry.items()):
        name = Path(spec.get("source_file") or spec["local_original"]).name
        sources[key] = dict(file=name, license=spec["license"], images=[],
                            status=status(originals, name, spec["sha256"]))
    if registry.keys() != SOURCES or len({s["file"].casefold() for s in sources.values()}) != 3:
        issues.append("unexpected originals")

    scripts = {"hiragana": 0, "katakana": 0}
    licenses = {"CC0-1.0": 0, "CC-BY-SA-3.0": 0}
    for record in document["records"]:
        scripts[record["script"]] += 1
        licenses[record["license"]] += 1

    images = {}
    for layout, ref, name, digest in items:
        used = set()
        for part_name, _ in _panels(layout["script"] == "hiragana", ref):
            part = layout["parts"][part_name]
            key = part.get("source_id", layout["source_ids"][0])
            if key not in layout["source_ids"]:
                raise ValueError(f"Undeclared SVG source: {name}")
            filename = sources[key]["file"]
            if part.get("source_file", layout.get("source_file", filename)) != filename:
                raise ValueError(f"SVG source mismatch: {name}")
            used.add(key)
        for key in used:
            sources[key]["images"].append(name)
        share = any(sources[key]["license"] == "CC-BY-SA-3.0" for key in used)
        images[name] = dict(script=layout["script"], kana_id=layout["kana_id"],
                            reference=ref, sources=sorted(used), cards=[], lessons=[],
                            license="CC-BY-SA-3.0" if share else "CC0-1.0",
                            status=status(pngs, name, digest))
    for name in sorted(pngs.keys() - images.keys()):
        issues.append(f"unexpected PNG: {name}")

    linked = set()
    for card, lesson, script, kana, name in cards:
        image = images.get(name)
        if not all(isinstance(v, str) and v.strip() for v in (card, lesson)):
            raise ValueError("Invalid card or lesson identifier")
        if not image or (script, kana) != (image["script"], image["kana_id"]):
            raise ValueError(f"Card artwork mismatch: {card}")
        link = (card, lesson, name)
        if link in linked:
            raise ValueError(f"Duplicate card link: {card}")
        linked.add(link)
        image["cards"].append(card)
        image["lessons"].append(lesson)
    for name, image in images.items():
        for field in ("cards", "lessons"):
            image[field] = sorted(set(image[field]))
        if not image["reference"] and not image["cards"]:
            issues.append(f"unlinked: {name}")
    for source in sources.values():
        source["images"].sort()
        for field in ("cards", "lessons"):
            source[field] = sorted({v for n in source["images"] for v in images[n][field]})

    special = "katakana-3064.png"
    shared = {name for name, image in images.items()
              if not image["reference"] and image["license"] == "CC-BY-SA-3.0"}
    if (shared != {special} or images[special]["script"] != "katakana"
            or "glyph-katakana-classic" not in images[special]["sources"]
            or sources["glyph-katakana-classic"]["license"] != "CC-BY-SA-3.0"):
        issues.append("unexpected attribution")
    if (scripts != {"hiragana": 48, "katakana": 48} or len(images) != 144
            or licenses != {"CC0-1.0": 95, "CC-BY-SA-3.0": 1}):
        issues.append("unexpected totals")
    return dict(sources=sources, images=images, scripts=scripts, licenses=licenses,
                links=[dict(card=card, lesson=lesson, image=name)
                       for card, lesson, name in sorted(linked)],
                card_count=len({card for card, _, _ in linked}), issues=issues)


def run(root, raw=None, out=None, node="node", sharp="sharp"):
    artwork = root / "glyph_origins"
    doc = json.loads((artwork / "manifest.json").read_bytes())
    registry = sources(root)
    items = list(inventory(doc, registry))
    if {name for _, _, name, _ in items} != {p.name for p in artwork.glob("*.png")}:
        raise ValueError("Checked-in artwork inventory mismatch")
    for _, _, name, digest in items:
        if hashlib.sha256((artwork/name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"Checked-in artwork hash mismatch: {name}")
    report = dict(primary=doc["record_count"], references=sum(ref for _,ref,_,_ in items),
                  checked=len(items), regenerated=False)
    if raw is None and out is None:
        return report
    out = out.resolve()
    if out.is_relative_to(root.resolve()) or out.is_relative_to(raw.resolve()):
        raise ValueError("Output must be outside the repository and original inputs")
    charts = load_charts(raw, registry)
    out.mkdir(parents=True, exist_ok=False)
    svg_dir, png_dir = out / "svg", out / "png"
    svg_dir.mkdir()
    png_dir.mkdir()
    jobs = []
    for layout, ref, name, _ in items:
        svg = svg_dir / Path(name).with_suffix(".svg")
        svg.write_bytes(compose(layout, charts, teaching_reference=ref))
        jobs.append([str(svg), str(png_dir/name)])
    runner = """
    const fs=require('fs'), sharp=require(process.argv[1]);
    const jobs=JSON.parse(fs.readFileSync(0,'utf8'));
    (async()=>{for(const [src,dst] of jobs){await sharp(src).png().toFile(dst)}})()
    .catch(e=>{console.error(e);process.exit(1)});
    """
    subprocess.run([node, "-e", runner, sharp], input=json.dumps(jobs), text=True, check=True)
    mismatch = [name for _, _, name, digest in items
                if hashlib.sha256((png_dir/name).read_bytes()).hexdigest() != digest]
    if mismatch:
        raise ValueError(f"Regenerated PNGs differ, review required: {mismatch}")
    (png_dir/"manifest.json").write_bytes((artwork/"manifest.json").read_bytes())
    return dict(report, regenerated=True)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--core", type=Path, default=ROOT)
    cli.add_argument("--check", action="store_true")
    cli.add_argument("--raw", type=Path)
    cli.add_argument("--out", type=Path)
    cli.add_argument("--node", default="node")
    cli.add_argument("--sharp", default="sharp")
    args = cli.parse_args()
    if args.check and (args.raw or args.out):
        cli.error("--check only reads the existing inventory")
    if not args.check and not (args.raw and args.out):
        cli.error("Provide --check or both --raw and --out")
    print(json.dumps(run(args.core, args.raw, args.out, args.node, args.sharp)))
