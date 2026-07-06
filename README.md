# wgu-to-org

Turn a WGU performance-assessment page into clean, **verbatim** Org-mode (or Markdown) —
the rubric copied byte-for-byte, and the requirements as a proper heading tree.

WGU assessment pages are notoriously hard to get into plain text:

- **Browser "download as Markdown" extensions choke on the rubric.** It's rendered with
  Angular tables, so they dump raw `<table>` HTML — and they silently drop the rubric
  *aspect titles* (the short heading that labels each rubric row, e.g. "B2a: ...").
- **Asking an LLM to clean it up is risky.** Models faithfully *reword* as they restructure
  (a real example: "Competent" quietly became "Competence"). When the rubric is your source
  of truth for passing, you can't trust that.

This tool does neither. It reads the **rendered DOM** and *copies the characters* — no model,
no paraphrasing. What the page says is what you get.

## What you get

- **Rubric** as flat headings, exactly as written (placeholders shown here — real rubric
  text is copied through untouched):
  ```
  ** B2a: SOME RUBRIC ASPECT
  *** Not Evident
  ... the criterion text for this level, copied verbatim ...
  *** Approaching Competence
  ... the criterion text for this level, copied verbatim ...
  *** Competent
  ... the criterion text for this level, copied verbatim ...
  ```
- **Requirements** as a heading tree with derived IDs. WGU numbers rubric aspects
  (`A`, `B1`, `B2a`, `C1` …) but usually omits those IDs in the requirements prose. The
  first bullet/number under a letter is that letter's `#1`, and `a/b/c` under a numbered
  item become `B2a/b/c` — matching the rubric (placeholders below; your actual text is
  preserved verbatim):
  ```
  ** A. Some Requirement: some specific thing you must do ...
  *** A1. A sub-item under part A
  *** A2. Another sub-item under part A
  ** B. Another Requirement: some other thing you must do ...
  *** B1. A sub-item under part B
  *** B2. A sub-item under part B that has its own sub-parts:
  **** B2a. A sub-sub-item under B2
  ```
  Bold group titles fold into the letter heading; italic "Note:" lines stay as un-numbered
  body text; file name/size/type rules become a `** File Restrictions` heading.

## Requirements

- Python 3.8+
- [`beautifulsoup4`](https://pypi.org/project/beautifulsoup4/) — `pip install beautifulsoup4`
- Optional, for Markdown output: [`pandoc`](https://pandoc.org/)

## Usage

**1. Save the rendered page.** Install the one-click bookmarklet: open
`install-bookmarklet.html` in your browser and drag the **Save WGU task** button onto your
bookmarks toolbar (dragging avoids paste-corruption of the code). Then, on any WGU
assessment page, click it. You get an `.html` file named after the task — the filename
follows the page's own title (roughly `<Course Code> Task <N> - <Task Title>.html`).

> No bookmarklet? Paste this in the DevTools console instead — it downloads the same file:
> ```js
> (function(){var b=new Blob([document.documentElement.outerHTML],{type:'text/html'});var a=document.createElement('a');a.href=URL.createObjectURL(b);a.download='wgu_dom.html';a.click();})()
> ```

**2. Convert to Org.** The `.org` inherits the input's name (no output name needed):

```sh
python wgu_to_org.py "Your Saved Task.html"
```

**3. (Optional) Convert to Markdown** with pandoc:

```sh
pandoc -f org -t gfm "Your Saved Task.org" -o "Your Saved Task.md"
```

## How it works

The parser keys off the page's stable structure — section anchors (`taskOverviewRubric`,
`taskOverviewRequirements`, …), the rubric grids (`div.rubric-grid`), and the aspect-title
labels — and emits text with no rewriting. Emphasis (`*bold*`), links (`[[url][label]]`),
and section boundaries are preserved; nothing is summarized or reordered.

## Caveats

- **Pinned to WGU's current (mid-2026) Angular markup.** If WGU redesigns their assessment
  pages, the selectors will need updating. It's a small, single-file script — easy to fix.
- **Tested against the courses I had on hand.** I haven't seen a task nest deeper than
  `B2a`; a fourth requirement level would currently flatten. If you hit an odd layout, open
  an issue with the Requirements section and it's usually a small tweak.
- **Unmaintained by design.** I built this for my own last few WGU courses and graduate
  soon. Forks and PRs are welcome — take it and run.

## License

MIT — see `LICENSE`.
