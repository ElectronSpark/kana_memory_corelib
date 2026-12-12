"""Build the kanji_profiles teaching namespace from open-licensed upstream datasets.

Upstream sources:
- EDRDG KANJIDIC2 (kanjidic2.xml.gz) — CC BY-SA 4.0
- Unicode Unihan 17.0.0 (Unihan-17.0.0.zip) — Unicode License v3
- OpenCC dictionary tables (JPShinjitaiCharacters.txt, TSCharacters.txt) — Apache-2.0
"""
from __future__ import annotations

import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import re
import tempfile
import xml.etree.ElementTree as ET
import zipfile

REPO_ROOT = Path(__file__).resolve().parents[1]
KANJI_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")

# Explicit Kangxi-Kyujitai -> modern standard Chinese Traditional normalizations
KANGXI_KYUJITAI_TO_STD_TRAD: dict[str, str] = {
    "硏": "研",
    "愼": "慎",
    "槪": "概",
    "襃": "褒",
    "竝": "並",
    "倂": "併",
    "敍": "敘",
    "擧": "舉",
    "緖": "緒",
    "衞": "衛",
    "鄕": "鄉",
    "鬭": "鬥",
    "鷄": "雞",
    "眞": "真",
    "飮": "飲",
    "爲": "為",
    "僞": "偽",
    "祕": "秘",
    "步": "步",
    "每": "每",
    "黑": "黑",
}

# Explicit verified Japanese Shinjitai / Kangxi Kyujitai / Variant table
# Format: char -> (status_override, ja_pre_simplified, zh_traditional, zh_cn_simplified, custom_note)
EXPLICIT_KANJI_OVERRIDES: dict[str, tuple[str, list[str], list[str], list[str], str]] = {
    "研": ("shinjitai", ["硏"], ["研"], ["研"], "日本旧字体作「硏」（右旁开笔）；现代中日标准字形与大陆简体均作「研」。"),
    "硏": ("unsimplified", [], ["研"], ["研"], "「研」的旧字体／异体字形，中国大陆规范简体与现代通行繁体均作「研」。"),
    "慎": ("shinjitai", ["愼"], ["慎"], ["慎"], "日本旧字体作「愼」（从眞）；中国大陆规范简体与现代通行繁体均作「慎」。"),
    "概": ("shinjitai", ["槪"], ["概"], ["概"], "日本旧字体作「槪」；中国大陆规范简体与现代通行繁体均作「概」。"),
    "褒": ("shinjitai", ["襃"], ["褒"], ["褒"], "日本旧字体作「襃」；中国大陆规范简体与现代通行繁体均作「褒」。"),
    "並": ("shinjitai", ["竝"], ["並"], ["并"], "日本旧字体作「竝」；通行繁体作「並」，中国大陆规范简体合并为「并」。"),
    "併": ("shinjitai", ["倂"], ["併"], ["并"], "日本旧字体作「倂」；通行繁体作「併」，中国大陆规范简体合并为「并」。"),
    "叙": ("shinjitai", ["敍"], ["敘"], ["叙"], "日本旧字体作「敍」；通行繁体作「敘」，中国大陆规范简体作「叙」。"),
    "挙": ("shinjitai", ["擧"], ["舉"], ["举"], "日语新字体作「挙」（旧字体「擧」）；通行繁体作「舉」，中国大陆规范简体作「举」。"),
    "緒": ("shinjitai", ["緖"], ["緒"], ["绪"], "日本旧字体作「緖」（者中加点）；通行繁体作「緒」，中国大陆规范简体作「绪」。"),
    "衛": ("shinjitai", ["衞"], ["衛"], ["卫"], "日本旧字体作「衞」；通行繁体作「衛」，中国大陆规范简体作「卫」。"),
    "郷": ("shinjitai", ["鄕"], ["鄉"], ["乡"], "日语新字体作「郷」（旧字体「鄕」）；通行繁体作「鄉」，中国大陆规范简体作「乡」。"),
    "闘": ("shinjitai", ["鬭"], ["鬥"], ["斗"], "日语新字体作「闘」（旧字体「鬭」）；通行繁体作「鬥」，中国大陆规范简体合并为「斗」。"),
    "鶏": ("shinjitai", ["鷄"], ["雞"], ["鸡"], "日语新字体作「鶏」（旧字体「鷄」）；通行繁体作「雞」，中国大陆规范简体作「鸡」。"),
    "氷": ("shinjitai", ["冰"], ["冰"], ["冰"], "日语现行用「氷」，对应传统字形与中国大陆规范字形均为「冰」。"),
    "飮": ("unsimplified", [], ["飲"], ["饮"], "「飲」的旧字体字形，通行繁体作「飲」，中国大陆规范简体作「饮」。"),
    "呑": ("shinjitai", ["吞"], ["吞"], ["吞"], "日语常用「呑」，对应传统字形与中国大陆规范字形均为「吞」。"),
    "喩": ("shinjitai", ["喻"], ["喻"], ["喻"], "日语作「喩」，中国大陆规范字形与通行繁体作「喻」。"),
    "娯": ("shinjitai", ["娛"], ["娛"], ["娱"], "日语新字体作「娯」（旧字体「娛」），中国大陆规范简体作「娱」。"),
    "窓": ("shinjitai", ["窗"], ["窗"], ["窗"], "日语新字体作「窓」（旧字体「窗」），中国大陆规范简体与繁体均作「窗」。"),
    "篭": ("shinjitai", ["籠"], ["籠"], ["笼"], "日语扩张新字体作「篭」（正字「籠」），中国大陆规范简体作「笼」。"),
    "蝿": ("shinjitai", ["蠅"], ["蠅"], ["蝇"], "日语扩张新字体作「蝿」（正字「蠅」），中国大陆规范简体作「蝇」。"),
    "讃": ("shinjitai", ["讚"], ["讚"], ["赞"], "日语新字体作「讃」（旧字体「讚」），中国大陆规范简体作「赞」。"),
    "頚": ("shinjitai", ["頸"], ["頸"], ["颈"], "日语扩张新字体作「頚」（正字「頸」），中国大陆规范简体作「颈」。"),
    "頬": ("shinjitai", ["頰"], ["頰"], ["颊"], "日语新字体作「頬」（旧字体「頰」），中国大陆规范简体作「颊」。"),
    "駄": ("unsimplified", [], ["馱"], ["驮"], "日语作「駄」（太在下），中国大陆规范简体作「驮」（繁体「馱」）。"),
    "搾": ("unsimplified", [], ["榨"], ["榨"], "日语「搾」（しぼる，挤压/榨取）在现代汉语中通常对应「榨」。"),
    "芸": ("shinjitai", ["藝"], ["藝"], ["艺"], "日语新字体将「藝」简化为「芸」，对应中国大陆规范简体「艺」。"),
    "弁": ("shinjitai", ["辨", "辯", "瓣"], ["辨", "辯", "瓣"], ["辨", "辩", "瓣"], "日语新字体将「辨・辯・瓣」（及「弁当」的「便/辨」）合并简化为「弁」，按词分别对应大陆简体「辨 / 辩 / 瓣 / 便」。"),
    "予": ("shinjitai", ["豫"], ["豫", "預"], ["予", "预"], "日语「予」既保留本字「予」（给予），又作为「豫」的新字体简化；在「予定・予約・予算」等词中对应汉语「预 / 預」（在「猶予」中对应「豫」）。"),
    "欠": ("shinjitai", ["缺"], ["缺", "欠"], ["缺", "欠"], "日语以「欠」代用简化旧字「缺」（如「欠席→缺席」「不可欠→不可或缺」），同时保留「欠」（哈欠、欠缺）本字用法。"),
    "余": ("shinjitai", ["餘"], ["餘"], ["余"], "日语新字体与中国大陆简体均将「餘」（多余、剩余）合并简化为「余」。"),
    "台": ("shinjitai", ["臺"], ["臺", "颱"], ["台"], "日语新字体将「臺」简化为「台」（与大陆简体「台」同形；「台風」在繁体中作「颱風」）。"),
    "糸": ("shinjitai", ["絲"], ["絲"], ["丝"], "日语新字体将单字「絲」（丝线）简化为「糸」，对应大陆简体「丝」。"),
    "虫": ("shinjitai", ["蟲"], ["蟲"], ["虫"], "日语新字体与大陆简体均将「蟲」简化为「虫」。"),
    "缶": ("shinjitai", ["罐"], ["罐"], ["罐"], "日语新字体以「缶」作为「罐」（罐头）的简化字，汉语规范字作「罐」（古器名「缶」另存）。"),
    "浜": ("shinjitai", ["濱"], ["濱"], ["滨"], "日语新字体将「濱」（海滨）简化为「浜」，对应中国大陆规范简体「滨」。"),
    "冩": ("unsimplified", [], ["寫"], ["写"], "「写／寫」的异体字形，繁体作「寫」，中国大陆规范简体作「写」。"),
    "寳": ("unsimplified", [], ["寶"], ["宝"], "「宝／寶」的异体字形，繁体作「寶」，中国大陆规范简体作「宝」。"),
    "凾": ("unsimplified", [], ["函"], ["函"], "「函」的异体字形，中日通行字形与大陆简体均作「函」。"),
    "嶋": ("unsimplified", [], ["島"], ["岛"], "「島」的异体字形（常见于日本姓氏地名），繁体作「島」，大陆简体作「岛」。"),
    "廻": ("unsimplified", [], ["回"], ["回"], "「回」的异体字形，大陆规范简体与通行字形作「回」。"),
    "躰": ("kokuji", [], ["體"], ["体"], "日本异体／国字写法（同「体／體」），对应大陆简体「体」、繁体「體」。"),
    "埜": ("unsimplified", [], ["野"], ["野"], "「野」的古字／异体字形，通行字形作「野」。"),
    "夣": ("unsimplified", [], ["夢"], ["梦"], "「夢」的异体字形，繁体作「夢」，大陆简体作「梦」。"),
    "牕": ("unsimplified", [], ["窗"], ["窗"], "「窗」的异体字形，通行字形作「窗」。"),
    "猨": ("unsimplified", [], ["猿"], ["猿"], "「猿」的异体字形，通行字形作「猿」。"),
    "迯": ("kokuji", [], ["逃"], ["逃"], "日本异体字（同「逃」），对应汉语「逃」。"),
    "餝": ("unsimplified", [], ["飾"], ["饰"], "「飾」的异体字形，繁体作「飾」，大陆简体作「饰」。"),
    "偸": ("unsimplified", [], ["偷"], ["偷"], "「偷」的旧字形，大陆规范字形与通行繁体作「偷」。"),
    "弌": ("unsimplified", [], ["壹"], ["壹"], "「一／壹」的古大写异体字。"),
    "弍": ("unsimplified", [], ["貳"], ["贰"], "「二／貳」的古大写异体字，大陆简体作「贰」。"),
    "弎": ("unsimplified", [], ["叁"], ["叁"], "「三／叁」的古大写异体字。"),
    "貮": ("unsimplified", [], ["貳"], ["贰"], "「貳」的异体字形，大陆简体作「贰」。"),
    "艸": ("unsimplified", [], ["草"], ["草"], "「草」的本字／部首字形，现代通行作「草」。"),
    "苅": ("kokuji", [], ["刈"], ["刈"], "日本异体字（同「刈」），对应汉语「刈」。"),
    "菓": ("unsimplified", [], ["菓", "果"], ["果"], "日语「菓子」保留「菓」字；中国大陆《异体字整理表》将「菓」整理合并为「果」。"),
    "痲": ("unsimplified", [], ["麻"], ["麻"], "「麻」（麻痹）的异体字形，大陆规范字作「麻」。"),
    "縡": ("kokuji", [], [], [], "日本和制汉字（国字，读作「こと」，同「事」），大陆现代规范汉字无此字。"),
    "遉": ("kokuji", [], [], [], "日本和制用法汉字（国字，读作「さすが」，意为“不愧是”），大陆现代规范汉字无此字。"),
    "寔": ("unsimplified", [], ["實", "寔"], ["实"], "「實／实」的古异体字（大陆《第一批异体字整理表》并入「实」）。"),
    "尠": ("unsimplified", [], ["鮮", "尠"], ["鲜"], "日语训读「すくない」（少），古汉语同「鮮／鲜」（鲜少）。"),
    "惣": ("unsimplified", [], ["總"], ["总"], "日语「総／總」的异体字（常见于「惣菜」及人名），对应大陆简体「总」、繁体「總」。"),
    "咲": ("unsimplified", [], ["咲"], ["咲"], "日语常用汉字（咲く，开花）；古汉语为「笑」的古字（未收入《通用规范汉字表》，借形保留作「咲」）。"),
    "扱": ("unsimplified", [], ["扱"], ["扱"], "日语常用汉字（扱う，处理／操作）；古汉语罕用字（未收入《通用规范汉字表》，借形保留作「扱」）。"),
    "雰": ("unsimplified", [], ["雰"], ["雰"], "日语常用汉字（如「雰囲気」）；古汉语表雾气／雨雪纷纷（现代汉语借词“氛围”改用「氛」，字形对译保留「雰」）。"),
    "鞄": ("unsimplified", [], ["鞄"], ["鞄"], "日语常用作“皮包／书包”（かばん）；古汉语表制革工（未收入《通用规范汉字表》，借形保留作「鞄」）。"),
    "連": ("unsimplified", [], ["連"], ["连"], "日语「連」未作简化（沿用传统繁体「連」），对应中国大陆规范简体「连」（另在「連絡・連合・関連」等词中，日语以同音字「連」代写汉语「聯／联」）。"),
    "参": ("shinjitai", ["參"], ["參"], ["参"], "日语新字体与中国大陆简体均将「參」简化为「参」（大写数字“叁”在日语中亦常写作「参」）。"),
    "才": ("unsimplified", [], ["才"], ["才"], "日语未作简化，中国大陆规范简体亦作「才」（中日繁简同形）。"),
    "御": ("unsimplified", [], ["御"], ["御"], "日语未作简化，中国大陆规范简体亦作「御」（在「防御」等词中合并了「禦」）。"),
    "床": ("unsimplified", [], ["床"], ["床"], "日语与现代汉语通行字形均作「床」（异体字作「牀」）。"),
    "群": ("unsimplified", [], ["群"], ["群"], "日语与现代汉语通行字形均作「群」（异体字作「羣」）。"),
    "真": ("shinjitai", ["眞"], ["真"], ["真"], "日本旧字体作「眞」；现代汉语通行繁体与中国大陆规范简体均作「真」。"),
    "猫": ("unsimplified", [], ["貓"], ["猫"], "日语通用字形作「猫」（常用汉字表未设旧字体）；通行繁体作「貓」，中国大陆规范简体作「猫」。"),
}

FALSE_FRIEND_WARNINGS: dict[str, str] = {
    "芸": "注意：日语「芸」是「藝」的简化字（对应大陆简体「艺」，如「芸術＝艺术」），不是大陆简体表示“芸香、芸芸众生”的「芸」！",
    "浜": "注意：日语「浜」是「濱」（海滨）的简化字（对应大陆简体「滨」，如「横浜＝横滨」），在汉语中“浜”另读 bāng（小河沟）。",
    "予": "注意：日语「予定・予約・予算」中的「予」对应汉语「预 / 預」（预定、预约、预算），并非仅作“给予”讲。",
    "欠": "注意：日语「欠席・欠点・不可欠」中的「欠」实为「缺」的代用简化字，对应大陆简体「缺」。",
    "弁": "注意：日语「弁」合并了「辨・辯・瓣」（及「弁当」的「便/辨」），阅读时需结合词义还原。",
    "缶": "注意：日语「缶」（かん）在现代常用作「罐」（罐头、易拉罐）的简化字。",
    "糸": "注意：日语单字「糸」（いと）即汉语「丝 / 絲」（丝线），勿仅当作偏旁部首。",
}

WORD_MERGER_PREFIX_RULES: list[tuple[str, str, str]] = [
    ("予定", "预定", "預定"),
    ("予約", "预约", "預約"),
    ("予算", "预算", "預算"),
    ("予想", "预想", "預想"),
    ("予備", "预备", "預備"),
    ("予防", "预防", "預防"),
    ("予選", "预选", "預選"),
    ("予告", "预告", "預告"),
    ("予習", "预习", "預習"),
    ("予言", "预言", "預言"),
    ("予感", "预感", "預感"),
    ("予測", "预测", "預測"),
    ("猶予", "犹豫", "猶豫"),
    ("弁護士", "辩护士", "辯護士"),
    ("弁護", "辩护", "辯護"),
    ("答弁", "答辩", "答辯"),
    ("弁論", "辩论", "辯論"),
    ("弁解", "辩解", "辯解"),
    ("弁明", "辩明", "辯明"),
    ("代弁", "代辩", "代辯"),
    ("雄弁", "雄辩", "雄辯"),
    ("詭弁", "诡辩", "詭辯"),
    ("弁別", "辨别", "辨別"),
    ("弁当", "便当", "便當"),
    ("花弁", "花瓣", "花瓣"),
    ("安全弁", "安全瓣", "安全瓣"),
    ("弁膜", "瓣膜", "瓣膜"),
    ("欠伸", "欠伸", "欠伸"),
    ("台風", "台风", "颱風"),
]

PREFERRED_T2S_PRIMARY: dict[str, str] = {
    "畫": "画",
    "乾": "干",
    "俱": "俱",
    "像": "像",
    "剋": "克",
    "哩": "哩",
    "徵": "征",
    "昇": "升",
    "甦": "苏",
    "祕": "秘",
    "線": "线",
    "蒐": "搜",
    "藉": "借",
    "覆": "覆",
    "谿": "溪",
    "臺": "台",
    "檯": "台",
    "颱": "台",
    "餘": "余",
    "蟲": "虫",
    "絲": "丝",
}


def load_opencc_map(path: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 2:
            out[parts[0]] = parts[1].split()
    return out


def load_kanjidic2(kanjidic2_gz: Path) -> dict[str, dict]:
    kd2: dict[str, dict] = {}
    with gzip.open(kanjidic2_gz, "rb") as fh:
        for _, elem in ET.iterparse(fh, events=("end",)):
            if elem.tag == "character":
                lit = elem.findtext("literal")
                misc = elem.find("misc")
                grade = misc.findtext("grade") if misc is not None else None
                strokes = [
                    int(x.text)
                    for x in (misc.findall("stroke_count") if misc is not None else [])
                    if x.text and x.text.isdigit()
                ]
                jlpt = misc.findtext("jlpt") if misc is not None else None
                rm = elem.find("reading_meaning")
                ons: list[str] = []
                kuns: list[str] = []
                meanings: list[str] = []
                if rm is not None:
                    for rmg in rm.findall("rmgroup"):
                        for r in rmg.findall("reading"):
                            rt = r.get("r_type")
                            if rt == "ja_on" and r.text:
                                ons.append(r.text)
                            elif rt == "ja_kun" and r.text:
                                kuns.append(r.text.replace(".", "・"))
                        for m in rmg.findall("meaning"):
                            if not m.attrib and m.text:
                                meanings.append(m.text)
                is_kokuji = any("kokuji" in m.lower() for m in meanings)
                clean_meanings = [m for m in meanings if "kokuji" not in m.lower()]
                if lit:
                    kd2[lit] = {
                        "grade": int(grade) if grade and grade.isdigit() else None,
                        "strokes": strokes[0] if strokes else None,
                        "jlpt": int(jlpt) if jlpt and jlpt.isdigit() else None,
                        "on": ons,
                        "kun": kuns,
                        "meanings_en": clean_meanings,
                        "kokuji": is_kokuji,
                    }
                elem.clear()
    return kd2


def _cp_to_char(s: str) -> str:
    s = s.split("<")[0].strip()
    return chr(int(s[2:], 16)) if s.startswith("U+") else s


def load_unihan(unihan_zip: Path) -> tuple[set[str], set[str], set[str], dict[str, list[str]], dict[str, int]]:
    tgh: set[str] = set()
    joyo: set[str] = set()
    jinmei: set[str] = set()
    mandarin: dict[str, list[str]] = {}
    unihan_strokes: dict[str, int] = {}
    with zipfile.ZipFile(unihan_zip) as zf:
        for line in zf.read("Unihan_OtherMappings.txt").decode("utf-8").splitlines():
            if line and not line.startswith("#"):
                cp, fld, _ = line.split("\t")[:3]
                c = _cp_to_char(cp)
                if fld == "kTGH":
                    tgh.add(c)
                elif fld == "kJoyoKanji":
                    joyo.add(c)
                elif fld == "kJinmeiyoKanji":
                    jinmei.add(c)
        for line in zf.read("Unihan_Readings.txt").decode("utf-8").splitlines():
            if line and not line.startswith("#"):
                cp, fld, val = line.split("\t")[:3]
                if fld == "kMandarin":
                    mandarin[_cp_to_char(cp)] = val.split()
        for line in zf.read("Unihan_IRGSources.txt").decode("utf-8").splitlines():
            if line and not line.startswith("#"):
                cp, fld, val = line.split("\t")[:3]
                if fld == "kTotalStrokes":
                    unihan_strokes[_cp_to_char(cp)] = int(val.split()[0])
    return tgh, joyo, jinmei, mandarin, unihan_strokes


def build_kanji_profiles_document(
    corelib_root: Path,
    unihan_zip: Path,
    kanjidic2_gz: Path,
    opencc_dir: Path,
    vocab_catalog_json: Path,
) -> dict:
    jp2t_char = load_opencc_map(opencc_dir / "JPShinjitaiCharacters.txt")
    t2s_char = load_opencc_map(opencc_dir / "TSCharacters.txt")
    kd2 = load_kanjidic2(kanjidic2_gz)
    tgh, joyo, jinmei, mandarin, unihan_strokes = load_unihan(unihan_zip)

    vc = json.loads(vocab_catalog_json.read_text(encoding="utf-8"))["payload"]["WORD_LESSONS"]
    course_words_by_kanji: dict[str, list[dict]] = {}
    all_word_forms: set[str] = set()
    single_char_zh_glosses: dict[str, list[str]] = {}

    for wl in vc:
        form = wl["title"]
        ks = list(dict.fromkeys(KANJI_RE.findall(form)))
        if not ks:
            continue
        all_word_forms.add(form)
        rec = {
            "id": wl["id"],
            "form": form,
            "reading": wl.get("reading", ""),
            "meaning": wl.get("meaning", ""),
        }
        if len(form) == 1 and form in ks and wl.get("meaning"):
            single_char_zh_glosses.setdefault(form, []).append(wl["meaning"])
        for c in ks:
            course_words_by_kanji.setdefault(c, []).append(rec)

    lex_words_by_kanji: dict[str, list[dict]] = {}
    for wf in sorted((corelib_root / "lexicon_sources/content").glob("word.*.jsonl")):
        for line in wf.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            wid, form, reading, gloss = row[0], row[1], row[2], row[3]
            payload = json.loads(row[6])
            zh_gloss = payload.get("chinese_gloss") or gloss
            forms_here = [form] + [ke.get("text", "") for ke in payload.get("kanji", []) if ke.get("text")]
            seen_k: set[str] = set()
            for f in forms_here:
                ks = KANJI_RE.findall(f)
                if ks:
                    all_word_forms.add(f)
                    if len(f) == 1 and f == form and zh_gloss and not re.search(r"[a-zA-Z]{3}", str(zh_gloss)):
                        single_char_zh_glosses.setdefault(f, []).append(str(zh_gloss))
                    for c in ks:
                        if c not in seen_k:
                            seen_k.add(c)
                            lex_words_by_kanji.setdefault(c, []).append({
                                "id": wid,
                                "form": form,
                                "reading": reading,
                                "gloss": str(zh_gloss)[:48],
                            })

    all_kanji = sorted(set(course_words_by_kanji) | set(lex_words_by_kanji))

    def build_character_profile(c: str) -> dict:
        kinfo = kd2.get(c, {})
        is_kokuji = kinfo.get("kokuji", False)

        if c in EXPLICIT_KANJI_OVERRIDES:
            status, pre_simp, zh_trad, zh_simp, note = EXPLICIT_KANJI_OVERRIDES[c]
        elif is_kokuji:
            status = "kokuji"
            pre_simp = []
            zh_trad = []
            zh_simp = []
            note = "日本和制汉字（国字），由日本本土造出，无传统简化前旧字体，中国大陆《通用规范汉字表》亦无对应简化字。"
        else:
            raw_kyu = [x for x in jp2t_char.get(c, []) if x != c] if c in jp2t_char else []
            if raw_kyu:
                status = "shinjitai"
                pre_simp = raw_kyu
                zh_trad = list(dict.fromkeys(KANGXI_KYUJITAI_TO_STD_TRAD.get(k, k) for k in raw_kyu))
            else:
                status = "unsimplified"
                pre_simp = []
                zh_trad = [KANGXI_KYUJITAI_TO_STD_TRAD.get(c, c)]

            simp_list: list[str] = []
            for tr in zh_trad:
                if tr in PREFERRED_T2S_PRIMARY:
                    simp_list.append(PREFERRED_T2S_PRIMARY[tr])
                elif tr in t2s_char:
                    cands = [x for x in t2s_char[tr] if x in tgh] or t2s_char[tr]
                    simp_list.append(cands[0])
                else:
                    simp_list.append(tr)
            zh_simp = list(dict.fromkeys(simp_list))

            if status == "shinjitai":
                kyu_str = " / ".join(pre_simp)
                simp_str = " / ".join(zh_simp)
                if zh_simp == [c]:
                    note = f"日语新字体简化字，简化前旧字体为「{kyu_str}」；中国大陆规范简体同样简化为「{c}」（中日简化同形）。"
                elif zh_simp == pre_simp or zh_simp == zh_trad:
                    note = f"日语新字体简化字，简化前旧字体为「{kyu_str}」；中国大陆未对该字作简化，规范字形仍作「{simp_str}」。"
                else:
                    note = f"日语新字体简化字，简化前旧字体为「{kyu_str}」；中国大陆采用不同简化方案，规范简体作「{simp_str}」。"
            else:
                simp_str = " / ".join(zh_simp)
                if zh_simp == [c]:
                    note = f"日语未作简化（沿用传统字形「{c}」）；中国大陆规范简体亦作「{c}」（中日繁简同形）。"
                else:
                    note = f"日语未作简化（保留传统繁体字形「{c}」）；对应中国大陆规范简体作「{simp_str}」。"

        if status == "kokuji":
            category = "kokuji"
        elif status == "unsimplified":
            category = "same_all" if zh_simp == [c] else "ja_unsimplified_zh_simplified"
        else:
            if zh_simp == [c]:
                category = "shared_simplification"
            elif zh_simp == pre_simp or zh_simp == zh_trad:
                category = "ja_only_simplified"
            else:
                category = "ja_zh_divergent"

        py = (
            mandarin.get(c)
            or (mandarin.get(zh_simp[0]) if zh_simp else None)
            or (mandarin.get(zh_trad[0]) if zh_trad else None)
            or []
        )
        c_words = course_words_by_kanji.get(c, [])
        l_words = lex_words_by_kanji.get(c, [])

        return {
            "character": c,
            "codepoint": f"U+{ord(c):04X}",
            "in_course_pack": bool(c_words),
            "in_lexicon": bool(l_words),
            "joyo": c in joyo,
            "jinmeiyo": c in jinmei,
            "grade": kinfo.get("grade"),
            "jlpt": kinfo.get("jlpt"),
            "strokes": kinfo.get("strokes") or unihan_strokes.get(c),
            "ja_simplification_status": status,
            "ja_pre_simplified": pre_simp,
            "zh_cn_simplified": zh_simp,
            "zh_traditional": zh_trad,
            "comparison_category": category,
            "orthography_note_zh": note,
            "false_friend_warning_zh": FALSE_FRIEND_WARNINGS.get(c),
            "on_readings": kinfo.get("on", []),
            "kun_readings": kinfo.get("kun", []),
            "mandarin_pinyin": list(dict.fromkeys(py)),
            "meanings_zh": list(dict.fromkeys(single_char_zh_glosses.get(c, [])))[:4],
            "meanings_en": kinfo.get("meanings_en", [])[:6],
            "course_words": c_words[:24],
            "course_word_count": len(c_words),
            "lexicon_words": l_words[:24],
            "lexicon_word_count": len(l_words),
        }

    characters_table = {c: build_character_profile(c) for c in all_kanji}

    def expand_iteration(s: str) -> str | None:
        if "々" not in s:
            return None
        out: list[str] = []
        for ch in s:
            if ch == "々" and out and KANJI_RE.match(out[-1]):
                out.append(out[-1])
            else:
                out.append(ch)
        res = "".join(out)
        return res if res != s else None

    def build_word_form_entry(form: str) -> dict:
        k_list = list(dict.fromkeys(KANJI_RE.findall(form)))
        has_kokuji = any(
            characters_table.get(k, {}).get("ja_simplification_status") == "kokuji"
            for k in k_list
        )
        simp_chars: list[str] = []
        trad_chars: list[str] = []
        notes: list[str] = []
        i = 0
        n = len(form)
        while i < n:
            matched_rule = None
            for pat, s_rep, t_rep in WORD_MERGER_PREFIX_RULES:
                if form.startswith(pat, i):
                    matched_rule = (pat, s_rep, t_rep)
                    break
            if matched_rule:
                pat, s_rep, t_rep = matched_rule
                simp_chars.append(s_rep)
                trad_chars.append(t_rep)
                i += len(pat)
                continue
            ch = form[i]
            prof = characters_table.get(ch)
            if prof is not None:
                if ch == "予":
                    s_c, t_c = "予", "予"
                else:
                    s_c = prof["zh_cn_simplified"][0] if prof["zh_cn_simplified"] else ch
                    t_c = prof["zh_traditional"][0] if prof["zh_traditional"] else ch
                simp_chars.append(s_c)
                trad_chars.append(t_c)
                if prof["ja_simplification_status"] == "kokuji" and not prof["zh_cn_simplified"]:
                    notes.append(f"「{ch}」为日本和制汉字（国字），保留原字形。")
                elif prof.get("false_friend_warning_zh"):
                    notes.append(prof["false_friend_warning_zh"])
            else:
                simp_chars.append(ch)
                trad_chars.append(ch)
            i += 1

        simp_form = "".join(simp_chars)
        trad_form = "".join(trad_chars)
        return {
            "form": form,
            "kanji_list": k_list,
            "zh_cn_simplified_form": simp_form,
            "zh_traditional_form": trad_form,
            "iteration_expanded_simplified": expand_iteration(simp_form),
            "iteration_expanded_traditional": expand_iteration(trad_form),
            "has_kokuji": has_kokuji,
            "note_zh": " ".join(dict.fromkeys(notes)) if notes else None,
        }

    word_forms_table = {f: build_word_form_entry(f) for f in sorted(all_word_forms)}
    return {
        "format": "kanamemory-teaching-namespace",
        "version": 1,
        "name": "kanji_profiles",
        "payload": {
            "schema_version": 1,
            "revision": "kanji-profiles-20261212-v1",
            "source_ids": ["edrdg-kanjidic2", "D-UNIHAN", "opencc-apache2"],
            "characters": characters_table,
            "word_forms": word_forms_table,
        },
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corelib-root", type=Path, default=REPO_ROOT)
    parser.add_argument("--unihan-zip", type=Path, required=True, help="Path to Unihan-17.0.0.zip")
    parser.add_argument("--kanjidic2-gz", type=Path, required=True, help="Path to kanjidic2.xml.gz")
    parser.add_argument(
        "--opencc-dir",
        type=Path,
        required=True,
        help="Directory containing OpenCC JPShinjitaiCharacters.txt and TSCharacters.txt",
    )
    parser.add_argument(
        "--vocab-catalog-json",
        type=Path,
        default=None,
        help="Optional joined vocabulary_catalog.json; if omitted, joined automatically from content_sources",
    )
    parser.add_argument("--output", type=Path, required=True, help="Output path for kanji_profiles.json")
    args = parser.parse_args()

    corelib_root = args.corelib_root.resolve()
    import content_source_split as splitter

    with tempfile.TemporaryDirectory() as tmp_dir:
        if args.vocab_catalog_json is not None:
            vc_path = args.vocab_catalog_json.resolve()
        else:
            vc_path = Path(tmp_dir) / "vocabulary_catalog.json"
            splitter.join_document(
                corelib_root / "content_sources/full/teaching/vocabulary_catalog",
                vc_path,
                overwrite=True,
            )
        doc = build_kanji_profiles_document(
            corelib_root=corelib_root,
            unihan_zip=args.unihan_zip.resolve(),
            kanjidic2_gz=args.kanjidic2_gz.resolve(),
            opencc_dir=args.opencc_dir.resolve(),
            vocab_catalog_json=vc_path,
        )

    out_path = args.output.resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    chars = doc["payload"]["characters"]
    wforms = doc["payload"]["word_forms"]
    cats = Counter(p["comparison_category"] for p in chars.values())
    print(
        json.dumps(
            {
                "output": str(out_path),
                "characters": len(chars),
                "course_characters": sum(1 for p in chars.values() if p["in_course_pack"]),
                "word_forms": len(wforms),
                "categories": dict(cats),
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
