#!/usr/bin/env python3
"""Build Kindle .mobi packs from PocketBook .dic sources (gloss-on-forms)."""

from __future__ import annotations

import hashlib
import html
import os
import re
import shutil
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
    print(f"  wrote {out_mobi} ({out_mobi.stat().st_size/1e6:.2f} MB)")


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
