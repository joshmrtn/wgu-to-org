#!/usr/bin/env python3
"""
wgu_to_org.py  --  Convert a saved WGU assessment page (rendered DOM) to clean Org-mode.

Why this exists:
  Browser "markdownloader" extensions dump the Angular rubric tables as raw HTML and
  silently drop the rubric aspect titles. LLMs (Gemini) will faithfully restructure the
  text but occasionally *reword* it ("Competent" -> "Competence"), which you can't trust
  when the rubric is your source of truth. This script does neither: it copies the exact
  characters out of the DOM. No model, no paraphrasing -- byte-for-byte fidelity.

How to get the input:
  On the assessment page, open DevTools (F12) -> Console, paste, Enter:
    (function(){const b=new Blob([document.documentElement.outerHTML],{type:'text/html'});
     const a=document.createElement('a');a.href=URL.createObjectURL(b);
     a.download='wgu_dom.html';a.click();})()

Usage:
  python wgu_to_org.py wgu_dom.html
  python wgu_to_org.py wgu_dom.html "Your Saved Task.org"
"""

import sys
import re
from pathlib import Path
from bs4 import BeautifulSoup, NavigableString, Tag

# Sections we emit, in document order, keyed by the page's stable anchor ids.
SECTIONS = [
    ("taskOverviewCompetencies", "Competencies"),
    ("taskOverviewIntroduction", "Introduction"),
    ("taskOverviewScenario", "Scenario"),
    ("taskInfoOverViewGiven", "Assumptions"),
    ("taskOverviewRequirements", "Requirements"),
    ("taskOverviewRubric", "Rubric"),
    ("taskInfoOverViewReferenceList", "Reference List"),
    ("taskOverviewWebLinks", "Web Links"),
    ("taskOverviewFileAttachments", "Supporting Documents"),
]


def norm(text):
    """Normalize whitespace only -- never change wording."""
    text = text.replace("\xa0", " ").replace(" ", " ").replace("​", "")
    text = text.replace("’", "'")  # curly apostrophe -> straight (optional, plain-text friendly)
    text = re.sub(r"[ \t]+", " ", text)
    return text.strip()


def inline(node):
    """Render an element's inline content to Org text, preserving emphasis and links verbatim."""
    out = []
    for child in node.children:
        if isinstance(child, NavigableString):
            out.append(str(child))
        elif isinstance(child, Tag):
            name = child.name.lower()
            if name == "br":
                out.append("\n")
            elif name in ("b", "strong"):
                out.append(wrap(inline(child), "*"))
            elif name in ("i", "em"):
                out.append(wrap(inline(child), "/"))
            elif name == "u":
                out.append(wrap(inline(child), "_"))
            elif name == "a":
                href = child.get("href", "")
                label = inline(child).strip()
                if href and label:
                    out.append(f"[[{href}][{label}]]")
                else:
                    out.append(label or href)
            else:
                out.append(inline(child))
    return "".join(out)


def wrap(text, marker):
    """Apply an Org emphasis marker so it hugs the text (Org requires no inner padding)."""
    stripped = text.strip()
    if not stripped:
        return text
    lead = " " if text[:1].isspace() else ""
    tail = " " if text[-1:].isspace() else ""
    return f"{lead}{marker}{stripped}{marker}{tail}"


def section_for(soup, anchor_id):
    a = soup.find("a", id=anchor_id)
    return a.find_parent("section") if a else None


def paragraphs(section):
    """Yield normalized Org lines for a prose section (Introduction/Scenario/etc.)."""
    lines = []
    for p in section.find_all("p"):
        txt = norm(inline(p))
        if not txt:
            continue
        # Word-pasted bullet paragraphs start with U+2022; render as an Org list item.
        if txt.startswith("•"):
            txt = "- " + txt.lstrip("• ").strip()
        lines.append(txt)
    return lines


LETTER_RE = re.compile(r"^([A-Z])\.\s")   # top level:      A. B. C. ...
NUM_RE = re.compile(r"^(\d+)\.\s")        # first sub-level: 1. 2. ...
ALPHA_RE = re.compile(r"^([a-z])\.\s")    # second sub:      a. b. c. ...
BULLET_RE = re.compile(r"^•\s*")          # first sub-level as a Word bullet


def norm_lines(text):
    """Normalize whitespace per line but keep <br>-derived line breaks."""
    text = text.replace("\xa0", " ").replace(" ", " ").replace("​", "").replace("’", "'")
    return "\n".join(re.sub(r"[ \t]+", " ", ln).strip() for ln in text.split("\n"))


def all_wrapped(p, tags):
    """True if the paragraph's entire visible text sits inside <tags> (e.g. a bold-only label)."""
    full = re.sub(r"\s+", " ", p.get_text("", strip=True)).strip()
    inner = re.sub(r"\s+", " ", "".join(e.get_text("", strip=True) for e in p.find_all(tags))).strip()
    return bool(inner) and inner == full


def requirements(section):
    """Turn the flat requirements prose into an Org heading tree with derived IDs.

    WGU numbers rubric aspects (A, A1, B1, B2a, ...) but often omits those IDs in the
    requirements prose. The first bullet/number under a letter is that letter's #1, and
    a/b/c under a numbered item become <id>a/b/c -- matching the rubric. Bold group titles
    (the short bold label above a lettered part) merge into the following letter heading;
    italic "Note:" paragraphs stay as body text (never numbered).
    """
    out = []
    letter = None          # current top-level letter (A, B, ...)
    l2n = 0                # counter for first sub-level under the current letter
    l2id = None            # id of the current first-sub item (e.g. B2), for a/b/c to attach to
    l3n = 0                # counter for a/b/c under the current sub item
    pending_label = None   # a bold group title awaiting its letter heading

    for p in section.find_all("p"):
        rendered = norm_lines(inline(p))
        if not rendered.strip():
            continue
        first = rendered.lstrip()

        mL, mN, mA, mB = LETTER_RE.match(first), NUM_RE.match(first), ALPHA_RE.match(first), BULLET_RE.match(first)
        if mL:
            letter, l2n, l2id, l3n = mL.group(1), 0, None, 0
            rest = first[mL.end():].strip()
            head = f"{letter}. {pending_label}: {rest}" if pending_label else f"{letter}. {rest}"
            pending_label = None
            out.append(f"** {head}")
        elif (mN or mB) and letter:
            l2n += 1
            l3n = 0
            l2id = f"{letter}{l2n}"
            rest = first[(mN or mB).end():].strip()
            out.append(f"*** {l2id}. {rest}")
        elif mA and (l2id or letter):
            l3n += 1
            base = l2id or letter
            aid = f"{base}{chr(ord('a') + l3n - 1)}"
            rest = first[mA.end():].strip()
            out.append(f"**** {aid}. {rest}")
        elif all_wrapped(p, ["b", "strong"]) and len(first) < 80:
            # bold group title -> fold into next letter heading (plain text; the heading
            # is already emphasized, so drop the redundant bold markers)
            pending_label = norm(p.get_text(" ", strip=True))
        else:
            out.extend(ln.strip() for ln in rendered.split("\n") if ln.strip())  # boilerplate / Note

    node = section.find(string=lambda t: t and "File name may contain" in t)
    if node:
        block = node.find_parent("div")
        fr = [norm(x) for x in block.get_text("\n", strip=True).split("\n") if norm(x)]
        if fr:
            out.append("** File Restrictions")
            out.extend(fr)
    return out


def weblinks(section):
    """Each web link is an <a href> wrapped in a div with a following description."""
    out = []
    for a in section.find_all("a", href=True):
        href = a.get("href")
        label = norm(a.get_text(" ", strip=True))
        desc = norm(a.parent.get_text(" ", strip=True))
        if desc.startswith(label):
            desc = desc[len(label):].strip()
        line = f"- [[{href}][{label}]]"
        if desc:
            line += f" -- {desc}"
        out.append(line)
    return out


def attachments(section):
    """Supporting Documents: filenames (possibly as download links)."""
    out = []
    links = section.find_all("a", href=True)
    if links:
        for a in links:
            out.append(f"- [[{a.get('href')}][{norm(a.get_text(' ', strip=True))}]]")
    else:
        text = norm(section.get_text(" ", strip=True))
        text = re.sub(r"^Supporting Documents\s*", "", text)
        if text:
            out.append(f"- {text}")
    return out


def rubric(section):
    """Emit rubric aspects as flat headings: ** CODE: TITLE / *** level / description."""
    out = []
    for grid in section.select("div.rubric-grid"):
        label = grid.select_one(".form__item__label")
        title_line = norm(label.get_text(" ", strip=True)) if label else ""
        title_line = re.sub(r"\s*:\s*", ": ", title_line, count=1)
        out.append(f"** {title_line}" if title_line else "** (untitled aspect)")
        for cell in grid.select("app-rubric-result"):
            t = cell.select_one(".rubric-result__title")
            d = cell.select_one(".rubric-result__description")
            level = norm(t.get_text(" ", strip=True)) if t else "?"
            desc = norm(inline(d)) if d else ""
            out.append(f"*** {level}")
            if desc:
                out.append(desc)
        out.append("")
    return out


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    src = Path(sys.argv[1])
    dst = Path(sys.argv[2]) if len(sys.argv) > 2 else src.with_suffix(".org")

    soup = BeautifulSoup(src.read_text(encoding="utf-8"), "html.parser")

    # Title line from the Competencies block (the "<code> : <competency name>" line)
    comp = section_for(soup, "taskOverviewCompetencies")
    comp_line = ""
    if comp:
        first_p = comp.find("p")
        if first_p:
            comp_line = norm(first_p.get_text(" ", strip=True))

    lines = []
    lines.append(f"#+TITLE: {src.stem} -- {comp_line}".rstrip(" -"))
    lines.append("#+OPTIONS: toc:nil")
    lines.append("")

    for anchor_id, heading in SECTIONS:
        sec = section_for(soup, anchor_id)
        if not sec:
            continue
        if heading == "Rubric":
            body = rubric(sec)
        elif heading == "Requirements":
            body = requirements(sec)
        elif heading == "Web Links":
            body = weblinks(sec)
        elif heading == "Supporting Documents":
            body = attachments(sec)
        else:
            body = paragraphs(sec)
        if not any(line.strip() for line in body):
            continue  # skip sections the page left empty (Scenario, Assumptions, ...)
        lines.append(f"* {heading}")
        lines.extend(body)
        lines.append("")

    text = "\n".join(lines).rstrip() + "\n"
    text = re.sub(r"\n{3,}", "\n\n", text)  # collapse runs of blank lines
    dst.write_text(text, encoding="utf-8")
    print(f"Wrote {dst}  ({len(text.splitlines())} lines)")


if __name__ == "__main__":
    main()
