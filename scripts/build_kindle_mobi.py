#!/usr/bin/env python3
"""Build Kindle .mobi packs from PocketBook .dic sources (gloss-on-forms)."""

from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
import struct
import subprocess
import sys
import xml.sax.saxutils as xu
from pathlib import Path

AR_RE = re.compile(r"<ar><k>(.*?)</k><def>(.*?)</def></ar>", re.S)
FORMA_RE = re.compile(r"^\s*<i>forma</i>\s*→\s*(.+?)\s*$", re.S)
TAG_RE = re.compile(r"<[^>]+>")
WS_RE = re.compile(r"\s+")
CREDIT_RE = re.compile(
    r"(?:•\s*)?<b>Made by Sableworks</b>.*?"
    r"Keep upstream attribution when redistributing\.",
    re.S,
)

POS_HINT = re.compile(
    r"(czas\.|rzecz\.|przym\.|przysł\.|spójn\.|przyim\.|zaim\.|"
    r"wykrz\.|licz\.|skr\.|nazwa|zwrot|lm od:|"
    r"adv_phrase|prep_phrase|noun|verb|adj)",
    re.I,
)
SKIP_SENSE = re.compile(
    r"^(?:"
    r"noun|verb|adjective|adverb|pronoun|preposition|conjunction|interjection|"
    r"proper noun|numeral|particle|determiner|phrase|v phras|usage:?.*"
    r")$",
    re.I,
)
IPA_ONLY = re.compile(
    r"^(?:"
    r"/[^/]*/|"
    r"[\[\(]?[ˈˌɪʊəɛɔʌθðŋʃʒːʹ′″.A-Za-z\s]*[ˈˌɪʊəɛɔʌθðŋʃʒː]"
    r"[ˈˌɪʊəɛɔʌθðŋʃʒːʹ′″.A-Za-z\s]*[\]\)]?"
    r")$"
)

CREDITS_HTML = (
    "<b>Made by Sableworks</b><br/>"
    "Compiled by Mateusz Blumensztajn (Sableworks)<br/>"
    "E-reader dictionary pack (.mobi)<br/>"
    '<a href="https://sableworks.github.io/ebook-dictionaries/">'
    "https://sableworks.github.io/ebook-dictionaries/</a><br/>"
    "<br/>"
    "<b>License:</b> lexical content is <b>CC BY-SA</b> "
    "(Wiktionary / FreeDict and related open sources). "
    "Keep upstream attribution when redistributing."
)


def simplify_def_html(d: str) -> str:
    """Strip Wiktionary chrome; keep compact Kindle-friendly markup."""
    # Remove structural tags but keep inner text
    d = re.sub(r"</?(?:div|ol|ul|li|font|span|p|em|strong)[^>]*>", " ", d, flags=re.I)
    # Keep <i> and <b> as-is; normalize breaks
    d = re.sub(r"<br\s*>", "<br/>", d, flags=re.I)
    d = re.sub(r"<hr\s*/?>", "", d, flags=re.I)
    d = re.sub(r"(?:<br\s*/?>\s*){3,}", "<br/><br/>", d, flags=re.I)
    d = re.sub(r"[ \t]{2,}", " ", d)
    d = re.sub(r"(?:\s*•\s*){2,}", " • ", d)
    return d.strip()


def xml_safe_def(d: str) -> str:
    return simplify_def_html(d)

# stem -> (src_lang, tgt_lang, title)
PACKS = {
    "Angielsko-Polski": ("en", "pl", "Angielsko-Polski"),
    "Polsko-Angielski": ("pl", "en", "Polsko-Angielski"),
    "Niemiecko-Polski": ("de", "pl", "Niemiecko-Polski"),
    "Polsko-Niemiecki": ("pl", "de", "Polsko-Niemiecki"),
    "Francusko-Polski": ("fr", "pl", "Francusko-Polski"),
    "Polsko-Francuski": ("pl", "fr", "Polsko-Francuski"),
    "Hiszpansko-Polski": ("es", "pl", "Hiszpańsko-Polski"),
    "Polsko-Hiszpanski": ("pl", "es", "Polsko-Hiszpański"),
}


def plain_text(s: str) -> str:
    s = html.unescape(s)
    s = TAG_RE.sub(" ", s)
    return WS_RE.sub(" ", s).strip()


def split_senses(def_html: str) -> list[str]:
    parts = re.split(r"(?:•|<br\s*/?>)", def_html)
    return [t for p in parts if (t := plain_text(p))]


def short_gloss(def_html: str, max_len: int = 110) -> str:
    picked: list[str] = []
    for s in split_senses(def_html):
        if len(s) < 2 or SKIP_SENSE.match(s) or IPA_ONLY.match(s):
            continue
        if s.lower().startswith("usage:"):
            continue
        useful = bool(POS_HINT.search(s)) or any(
            ch.isalpha() and ord(ch) > 127 for ch in s
        )
        if useful:
            picked.append(s)
        elif not picked and re.search(r"[A-Za-ząćęłńóśźżĄĆĘŁŃÓŚŹŻ]", s) and len(s) > 3:
            picked.append(s)
        if len(picked) >= 2:
            break
    if not picked:
        return ""
    gloss = WS_RE.sub(" ", "; ".join(picked)).strip(" ;")
    if len(gloss) > max_len:
        cut = gloss[: max_len - 1]
        if " " in cut:
            cut = cut.rsplit(" ", 1)[0]
        gloss = cut.rstrip(";,.") + "…"
    return gloss


def lemma_candidates(target: str) -> list[str]:
    return [p.strip() for p in re.split(r"\s*(?:,|/|;)\s*", target.strip()) if p.strip()]


def resolve_lemma(target, by_key, forma_only, max_hops=4):
    for cand in lemma_candidates(target):
        hops = 0
        cur = cand
        seen = set()
        while cur in forma_only and hops < max_hops and cur not in seen:
            seen.add(cur)
            nxts = lemma_candidates(forma_only[cur])
            if not nxts:
                break
            cur = nxts[0]
            hops += 1
        if cur in by_key:
            return cur
    return None


def reorder_credit(def_xml: str) -> str:
    m = CREDIT_RE.search(def_xml)
    if not m:
        return def_xml
    credit = m.group(0).strip()
    if not credit.startswith("•"):
        credit = "• " + credit
    rest = (def_xml[: m.start()] + def_xml[m.end() :]).strip()
    rest = re.sub(r"^(?:<br\s*/?>)+", "", rest)
    rest = re.sub(r"(?:<br\s*/?>)+$", "", rest).strip()
    if not rest:
        return credit
    return f"{rest}<br/>{credit}"


def prepare_xdxf(src_xdxf: Path, dst_xdxf: Path, title: str) -> dict:
    raw = src_xdxf.read_text("utf-8")
    pairs = AR_RE.findall(raw)
    by_key: dict[str, str] = {}
    key_xml: dict[str, str] = {}
    forma_only: dict[str, str] = {}
    order: list[str] = []
    for k_xml, d_xml in pairs:
        k = html.unescape(k_xml)
        if k == "sableworks":
            continue
        if k not in by_key:
            by_key[k] = d_xml
            key_xml[k] = k_xml
            order.append(k)
        m = FORMA_RE.match(html.unescape(d_xml))
        if m:
            forma_only[k] = m.group(1).strip()

    out: list[tuple[str, str]] = []
    enriched = 0
    for k in order:
        d = reorder_credit(by_key[k])
        m = FORMA_RE.match(html.unescape(d))
        if m:
            target = m.group(1).strip()
            lemma = resolve_lemma(target, by_key, forma_only)
            gloss = short_gloss(by_key[lemma]) if lemma else ""
            if gloss and not gloss.lower().startswith("forma →"):
                d = f"<i>forma</i> → {xu.escape(target)}<br/>{xu.escape(gloss)}"
                enriched += 1
        if k == "13":
            d = f"• {CREDITS_HTML}"
        out.append((key_xml.get(k, xu.escape(k)), d))

    if "13" not in by_key:
        out.append(("13", f"• {CREDITS_HTML}"))

    with dst_xdxf.open("w", encoding="utf-8") as fh:
        fh.write('<?xml version="1.0" encoding="UTF-8"?>\n')
        fh.write('<xdxf lang_from="" lang_to="" format="visual">\n')
        fh.write(f"<full_name>{xu.escape(title)}</full_name>\n")
        for k, d in out:
            fh.write(f"<ar><k>{k}</k><def>{xml_safe_def(d)}</def></ar>\n")
        fh.write("</xdxf>\n")
    return {"entries": len(out), "enriched": enriched}


def build_one(
    stem: str,
    src_dic: Path,
    out_mobi: Path,
    work: Path,
    pbdt: Path,
    kindlegen: Path,
) -> None:
    src_lang, tgt_lang, title = PACKS[stem]
    print(f"==== {stem} ({src_lang}→{tgt_lang}) ====")
    w = work / stem
    if w.exists():
        shutil.rmtree(w)
    w.mkdir(parents=True)
    xdxf_raw = w / f"{stem}.xdxf"
    xdxf_prep = w / f"{stem}.kindle.xdxf"
    mobi_dir = w / "mobi_out"
    mobi_dir.mkdir()

    subprocess.check_call([str(pbdt), "convert", str(src_dic), str(xdxf_raw)])
    stats = prepare_xdxf(xdxf_raw, xdxf_prep, title)
    print(f"  prepared entries={stats['entries']} forma_glossed={stats['enriched']}")

    mobi_target = mobi_dir / f"{stem}.mobi"
    pyglossary = shutil.which("pyglossary") or str(
        Path.home() / "Library/Python/3.9/bin/pyglossary"
    )
    cmd = [
        pyglossary,
        str(xdxf_prep),
        str(mobi_target),
        "--indirect",
        f"--source-lang={src_lang}",
        f"--target-lang={tgt_lang}",
        f"--write-options=kindlegen_path={kindlegen};spellcheck=False;keep=1",
    ]
    print("  running pyglossary…")
    subprocess.check_call(cmd)
    # Ensure KindleGen can resolve the stylesheet referenced by XHTML
    for css in mobi_dir.rglob("style.css"):
        if css.stat().st_size == 0:
            css.write_text('@charset "UTF-8";\n', encoding="utf-8")
    for oebps in mobi_dir.rglob("OEBPS"):
        css = oebps / "style.css"
        if not css.exists():
            css.write_text('@charset "UTF-8";\n', encoding="utf-8")
    # pyglossary/kindlegen may leave content.mobi beside opf
    produced = [p for p in mobi_dir.rglob("*.mobi") if p.is_file()]
    if not produced:
        raise SystemExit(f"No .mobi produced for {stem}")
    # Prefer the named output; else largest mobi
    produced.sort(key=lambda p: p.stat().st_size, reverse=True)
    src_mobi = produced[0]
    out_mobi.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_mobi, out_mobi)
    repair_kindle_ordt(out_mobi)
    print(f"  wrote {out_mobi} ({out_mobi.stat().st_size/1e6:.2f} MB)")


INDX_FIELDS = (
    ["len", "nul1", "type", "gen", "start", "count", "code", "lng", "total", "ordt", "ligt", "nligt", "ncncx"]
    + [f"u{i}" for i in range(27)]
    + ["ocnt", "oentries", "ordt1", "ordt2", "tagx"]
)


def _palm_records(data: bytes) -> list[tuple[int, int]]:
    nrec = struct.unpack_from(">H", data, 76)[0]
    offs = [struct.unpack_from(">I", data, 78 + i * 8)[0] for i in range(nrec)]
    offs.append(len(data))
    return list(zip(offs, offs[1:]))


def _indx_header(buf: bytes) -> dict[str, int] | None:
    if not buf.startswith(b"INDX") or len(buf) < 4 * (len(INDX_FIELDS) + 1):
        return None
    vals = struct.unpack(f">{len(INDX_FIELDS)}I", buf[4 : 4 * (len(INDX_FIELDS) + 1)])
    return dict(zip(INDX_FIELDS, vals))


def repair_kindle_ordt(mobi_path: Path) -> None:
    """Make headwords with ß searchable in a KindleGen dictionary index.

    KindleGen stores ß as a private control slot plus an extra "s". The article
    text is fine, but tapping Straße / groß / Fuß finds nothing. Map that slot
    to U+00DF and drop the extra s from each index key.
    """
    data = bytearray(mobi_path.read_bytes())
    spans = _palm_records(data)
    fixed_keys = 0
    for rec_i, (start, end) in enumerate(spans):
        buf = data[start:end]
        hdr = _indx_header(buf)
        if not hdr or hdr["ordt2"] <= 0 or hdr["oentries"] < 160:
            continue
        if buf[hdr["ordt2"] : hdr["ordt2"] + 4] != b"ORDT":
            continue
        base = hdr["ordt2"] + 4
        units = [
            struct.unpack_from(">H", buf, base + i * 2)[0]
            for i in range(hdr["oentries"])
        ]
        if 0x00DF in units or 0x00E4 not in units:
            continue
        slot = next((i for i, u in enumerate(units) if u == 0x05), None)
        if slot is None:
            continue
        s_byte = next(i for i, u in enumerate(units) if u == ord("s"))
        needle = bytes((0x00, slot, 0x00, s_byte))
        repl = bytes((0x00, slot))
        if not _eszett_markers_match_articles(data, spans, rec_i, hdr, units, needle, repl):
            continue
        n = _strip_eszett_marker(data, spans, rec_i, hdr, needle, repl)
        if not n:
            continue
        struct.pack_into(">H", data, start + base + slot * 2, 0x00DF)
        fixed_keys += n
    if fixed_keys:
        mobi_path.write_bytes(data)
        print(f"  repaired ß lookup for {fixed_keys} headwords")
    else:
        print("  Kindle index alphabet already maps ß")


def _text_vwi(buf: bytes, offset: int) -> int:
    value = 0
    while offset < len(buf):
        v = buf[offset]
        offset += 1
        value = (value << 7) | (v & 0x7F)
        if v & 0x80:
            return value
    return value


def _rawml(data: bytes, spans: list[tuple[int, int]]) -> bytes | None:
    rec0 = data[spans[0][0] : spans[0][1]]
    comp, _, _, rec_count, _, _ = struct.unpack_from(">HHIHHH", rec0, 0)
    if comp != 1:
        return None
    parts = []
    for i in range(1, rec_count + 1):
        buf = data[spans[i][0] : spans[i][1]]
        num = 0
        for v in buf[-4:]:
            if v & 0x80:
                num = 0
            num = (num << 7) | (v & 0x7F)
        if 0 < num < len(buf):
            buf = buf[:-num]
            buf = buf[: -((buf[-1] & 3) + 1)]
        parts.append(buf)
    return b"".join(parts)


def _eszett_markers_match_articles(
    data: bytes,
    spans: list[tuple[int, int]],
    header_index: int,
    hdr: dict[str, int],
    units: list[int],
    needle: bytes,
    repl: bytes,
) -> bool:
    """True when dropping the extra s turns the key into the article headword."""
    rawml = _rawml(data, spans)
    if rawml is None:
        return False
    matched = 0
    for i in range(header_index + 1, header_index + 1 + hdr["count"]):
        rec = data[spans[i][0] : spans[i][1]]
        ih = _indx_header(rec)
        if not ih:
            continue
        idxt = ih["start"]
        positions = [struct.unpack_from(">H", rec, idxt + 4 + 2 * j)[0] for j in range(ih["count"])]
        positions.append(idxt)
        for j in range(ih["count"]):
            chunk = rec[positions[j] : positions[j + 1]]
            if not chunk or needle not in chunk[: 1 + chunk[0]]:
                continue
            ln = chunk[0]
            label = chunk[1 : 1 + ln].replace(needle, repl)
            text = "".join("" if units[b] == 0 else chr(units[b] if b != needle[1] else 0xDF) for b in label)
            rest = chunk[1 + ln :]
            if not rest or rest[0] != 3 or "ß" not in text:
                return False
            pos = _text_vwi(rest, 1)
            m = re.search(br"<b>([^<]{1,90})</b>", rawml[pos : pos + 220])
            if not m or m.group(1).decode("utf-8", "replace") != text:
                return False
            matched += 1
            if matched >= 5:
                return True
    return matched >= 3


def _strip_eszett_marker(
    data: bytearray,
    spans: list[tuple[int, int]],
    header_index: int,
    hdr: dict[str, int],
    needle: bytes,
    repl: bytes,
) -> int:
    fixed = 0
    for i in range(header_index + 1, header_index + 1 + hdr["count"]):
        start, end = spans[i]
        rec = bytearray(data[start:end])
        ih = _indx_header(rec)
        if not ih:
            continue
        idxt = ih["start"]
        count = ih["count"]
        positions = [struct.unpack_from(">H", rec, idxt + 4 + 2 * j)[0] for j in range(count)]
        positions.append(idxt)
        entries: list[bytes] = []
        changed = False
        for j in range(count):
            chunk = bytes(rec[positions[j] : positions[j + 1]])
            if j == count - 1:
                chunk = chunk.rstrip(b"\x00")
            if not chunk or needle not in chunk[: 1 + chunk[0]]:
                entries.append(chunk)
                continue
            ln = chunk[0]
            label = chunk[1 : 1 + ln]
            n = label.count(needle)
            if not n:
                entries.append(chunk)
                continue
            label = label.replace(needle, repl)
            ln -= (len(needle) - len(repl)) * n
            entries.append(bytes((ln,)) + label + chunk[1 + chunk[0] :])
            fixed += n
            changed = True
        if not changed:
            continue
        blob = b"".join(entries)
        first = positions[0]
        if first + len(blob) > idxt:
            raise SystemExit("Kindle index record overflow while repairing ß")
        rec[first : first + len(blob)] = blob
        rec[first + len(blob) : idxt] = b"\x00" * (idxt - first - len(blob))
        off = first
        for j, ent in enumerate(entries):
            struct.pack_into(">H", rec, idxt + 4 + 2 * j, off)
            off += len(ent)
        data[start:end] = rec
    return fixed


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    src_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(
        os.environ.get("KINDLE_SRC_DIR", "/tmp/kindle-src")
    )
    out_dir = Path(os.environ.get("KINDLE_OUT_DIR", str(root / "dictionaries" / "kindle")))
    work = Path(os.environ.get("KINDLE_WORK_DIR", "/tmp/kindle-build"))
    pbdt = Path(os.environ.get("PBDT_BIN", "/tmp/pbdt-bin"))
    kindlegen = Path(os.environ.get("KINDLEGEN_BIN", "/tmp/kindlegen"))
    work.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    if "--repair-only" in sys.argv:
        for mobi in sorted(out_dir.glob("*.mobi")):
            print(f"==== {mobi.name} ====")
            repair_kindle_ordt(mobi)
        lines = []
        for p in sorted(out_dir.glob("*.mobi")):
            h = hashlib.sha256(p.read_bytes()).hexdigest()
            lines.append(f"{h}  {p.name}\n")
        (out_dir / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")
        print("DONE")
        return

    only = sys.argv[2:] if len(sys.argv) > 2 else list(PACKS)
    for stem in only:
        build_one(stem, src_dir / f"{stem}.dic", out_dir / f"{stem}.mobi", work, pbdt, kindlegen)

    lines = []
    for p in sorted(out_dir.glob("*.mobi")):
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        lines.append(f"{h}  {p.name}\n")
    (out_dir / "SHA256SUMS").write_text("".join(lines), encoding="utf-8")
    print("DONE")


if __name__ == "__main__":
    main()
