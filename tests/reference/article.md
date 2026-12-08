% Generated from the Typst sources of the paper (web edition) by
% paper-helper web-to-sphinx: do not edit, regenerate.

```{title} Web edition
```

# A Short Paper With Two Editions

```{raw} html
<div class="typst article-header"><style>/* Alignment */
mtable.right-align mtd,
mtable mtd.right-align,
mtable.left-align mtd.right-align,
mtable.aligned mtd:nth-child(odd) {
  justify-items: end;
  text-align: right;
}
mtable.cases mtd,
mtable.left-align mtd,
mtable mtd.left-align,
mtable.aligned mtd:nth-child(even),
math:is(:not([display])) > mtable.multiline-equation mtd {
  justify-items: start;
  text-align: left;
}
mtable.cases mtd,
mtable.aligned mtd,
mtable mtd.flushed,
mtable mtd.left-flush {
  padding-left: 0;
}
mtable.cases mtd,
mtable.aligned mtd,
mtable mtd.flushed,
mtable mtd.right-flush {
  padding-right: 0;
}

/* Tables */
mtable {
  math-style: inherit;
}
mtd {
  math-depth: auto-add;
  math-style: compact;
  math-shift: compact;
}

/* Equations */
mtable.multiline-equation mtd {
  math-depth: inherit;
  math-style: inherit;
  math-shift: inherit;
  padding: 0;
}
math > mtable.multiline-equation mtr:not(:last-child) mtd {
  padding-bottom: 0.5em;
}

/* Fractions */
mfrac {
  padding-inline: 0;
  margin-inline: 0.1em;
}

/* Accents */
mover[accent="true" i] > :first-child {
  font-feature-settings: "dtls";
}
mover.dotted[accent="true" i] > :first-child {
  font-feature-settings: "dtls" 0;
}

/* Other rules for scriptlevel, displaystyle and math-shift */
munder > :nth-child(2),
munderover > :nth-child(2) {
  math-shift: compact
}
munder[accentunder="true" i] > :not(:first-child),
mover[accent="true" i] > :not(:first-child) {
  math-depth: inherit;
  math-style: inherit;
  math-shift: inherit;
}</style><style>
/* web-content.css — styles of what web.typ emits inside a document: equations,
   drawings, figures, statements, algorithms, notes, bibliography, parts of an
   article header. Shipped with web.typ (same version, same folder); web.css
   holds the page around it (typography, layouts, navigation).

   Rules are scoped to a container of class "typst" with :where(), which adds
   no specificity. web.typ puts the class on <main> and on the article header.
   Another site (Sphinx, mdBook, ...) wraps the content it embeds in
   <div class="typst"> and loads this file unchanged, after its theme.
   Unscoped, because their names are specific enough: the endnotes (Typst puts
   them after <main>) and the parts of .article-header.

   Colors, fonts and the two theme switches are custom properties. web.css
   sets them on a standalone page; a host site sets them on .typst:
     --color-text  --color-text-muted  --color-bg  --color-sidebar-bg
     --color-border  --color-border-strong  --color-link
     --font-math  --font-heading
     --box-fill-share   100% on a light page, 0% on a dark one
     --frame-filter     none on a light page,
                        invert(1) hue-rotate(180deg) on a dark one */

/* ---------------------------------------------------------------------------
   Text blocks
   --------------------------------------------------------------------------- */

:where(.typst) p { margin: 0 0 1em; }
/* A bare <div> is a Typst block (a proof, a restated statement, ...). */
:where(.typst) > div:not([class]) { margin: 1em 0; }
/* Typst writes pixel sizes on <img> and em sizes on frame <svg>. */
:where(.typst) img { max-width: 100%; height: auto; }

/* ---------------------------------------------------------------------------
   Mathematics (MathML)
   --------------------------------------------------------------------------- */

:where(.typst) math { font-family: var(--font-math); }
:where(.typst) math[display="block"] { display: block math; margin: 1em 0; overflow-x: auto; overflow-y: hidden; }

/* An inline equation, <span class="im"><math/></span>, stays on the line of
   what touches it: the comma that follows, the bracket that opens before it.
   A browser may break a line on either side of an inline box such as <math>;
   in a span that does not wrap, between two invisible letters (U+2063), the
   equation breaks as a word does. */
:where(.typst) .im { white-space: nowrap; }
:where(.typst) .im::before, :where(.typst) .im::after { content: "\2063"; }

/* Numbered block equation: <div class="eq"><math/><div class="eq-num"/></div>.
   Both share one grid cell: the equation is centered on the full width and the
   number sits on the right, as in print. No track sizing is involved, which
   browsers resolve differently for block math. */
:where(.typst) .eq { display: grid; align-items: center; margin: 1em 0; }
:where(.typst) .eq > * { grid-area: 1 / 1; }
:where(.typst) .eq > :first-child { margin: 0; min-width: 0; padding-inline: 3.5em; }
:where(.typst) .eq > .eq-num { justify-self: end; color: var(--color-text-muted); }

/* ---------------------------------------------------------------------------
   SVG frames (html.frame): drawings, grids, algorithms.
   Black on transparent: a dark page inverts them.
   --------------------------------------------------------------------------- */

:where(.typst) svg {
  max-width: 100%;
  height: auto !important;
  filter: var(--frame-filter);
}
:where(.typst) figure > svg, :where(.typst) > svg { margin-inline: auto; }
/* A frame set as a block (a grid, a drawing) is spaced like a paragraph. */
:where(.typst) svg[style*="display: block"] { margin-block: 1em; }
:where(.typst) figure > svg[style*="display: block"] { margin-block: 0; }
/* A frame of text, <div class="no-shrink"><svg/></div> (a drawn equation, an
   algorithm): on a narrow screen it keeps its size, where a drawing shrinks
   with the page, and it scrolls sideways. */
:where(.typst) .no-shrink > svg { margin-inline: auto; }
:where(.typst) figure > .no-shrink > svg[style*="display: block"] { margin-block: 0; }
@media (max-width: 600px) {
  :where(.typst) .no-shrink { overflow-x: auto; overflow-y: hidden; }
  :where(.typst) .no-shrink > svg { max-width: none; }
}
/* Photographs keep their colors inside a frame that a dark page inverts. */
:where(.typst) svg image:is([*|href^="data:image/png"], [*|href^="data:image/jpeg"], [*|href^="data:image/gif"], [*|href^="data:image/webp"]) {
  filter: var(--frame-filter);
}
/* PDF figures reach HTML as SVG data URIs, usually black on transparent. */
:where(.typst) figure img[src^="data:image/svg+xml"] { filter: var(--frame-filter); }

/* ---------------------------------------------------------------------------
   Figures
   --------------------------------------------------------------------------- */

:where(.typst) figure { margin: 1.5em 0; text-align: center; }
:where(.typst) figcaption { font-size: 0.9em; color: var(--color-text-muted); margin-top: 0.5em; text-align: left; hyphens: manual; }
:where(.typst) .caption-label { font-weight: 600; color: var(--color-text); }

/* ---------------------------------------------------------------------------
   Theorem-like statements and boxes
   .env  : a figure with a string kind and no caption (class env-KIND)
   .box  : a Typst block with a fill or a stroke; colors come from Typst as
           --box-fill / --box-stroke; a dark page tints with the stroke
   --------------------------------------------------------------------------- */

:where(.typst) .env {
  margin: 1.2em 0;
  padding-left: 1em;
  border-left: 3px solid var(--color-border-strong);
}
:where(.typst) .env:has(> .box), :where(.typst) .env-plain { padding-left: 0; border-left: none; }

:where(.typst) .box {
  margin: 1em 0;
  padding: 0.8em 1em;
  border: 1px solid var(--box-stroke, transparent);
  border-left-width: 4px;
  border-radius: 4px;
  --box-tint: color-mix(in srgb, var(--box-stroke, var(--box-fill, transparent)) 16%, var(--color-bg));
  background: color-mix(in srgb, var(--box-fill, transparent) var(--box-fill-share), var(--box-tint));
}
:where(.typst) .env > .box { margin: 0; }
:where(.typst) .env p:last-child, :where(.typst) .box p:last-child { margin-bottom: 0; }

/* Emphasis around block content (an italic theorem body with paragraphs,
   lists, displayed equations) is a <div>, kept in line with the head. */
:where(.typst) div.em { display: inline; font-style: italic; }
:where(.typst) div.strong { display: inline; font-weight: bold; }
:where(.typst) div.em::before, :where(.typst) div.strong::before { content: " "; }
:where(.typst) div.em > p:first-child, :where(.typst) div.strong > p:first-child { display: inline; }
:where(.typst) div.em > p:first-child::after, :where(.typst) div.strong > p:first-child::after { content: ""; display: block; margin-bottom: 1em; }

:where(.typst) ol.enum-custom { list-style: none; padding-left: 2.5em; }
:where(.typst) ol.enum-custom > li > .enum-num { display: inline-block; min-width: 2em; margin-left: -2.5em; text-align: right; }

/* Epigraph, drop cap and end-of-proof mark, for templates that tag them */
:where(.typst) .epigraph { width: 55%; margin: 1em 0 1.5em auto; padding: 0; border-left: none; color: inherit; font-style: italic; font-size: 0.95em; }
:where(.typst) .epigraph .epigraph-author { text-align: right; font-style: normal; margin-top: 0.3em; }
:where(.typst) .epigraph .epigraph-author::before { content: "— "; }
:where(.typst) .epigraph .epigraph-author:empty { display: none; }
:where(.typst) .lettrine::first-letter { font-size: 2.5em; float: left; line-height: 1; margin-right: 2px; }
:where(.typst) .qed { display: block; text-align: right; }
@media (max-width: 600px) {
  :where(.typst) .epigraph { width: 85%; }
}

/* ---------------------------------------------------------------------------
   Algorithms set as text (`algo-lines` in web.typ): a table of one row per
   line. The line is a .algo-line whose class gives its indent level; the
   guides are 1px backgrounds, one per level. A cell before the line holds its
   number, a cell after it its comment.
   --------------------------------------------------------------------------- */

:where(.typst) .algo { text-align: left; hyphens: manual; }
:where(.typst) .algo table { border-collapse: collapse; margin: 0; font-size: inherit; }
:where(.typst) .algo td { border: none; padding: 0; vertical-align: baseline; background: none; }
:where(.typst) .algo td:has(~ td > .algo-line) { padding-right: 0.8em; text-align: right; color: var(--color-text-muted); }
:where(.typst) .algo td:has(> .algo-line) ~ td { padding-left: 1.5em; color: var(--color-text-muted); white-space: nowrap; }
:where(.typst) .algo-line {
  --algo-guide: linear-gradient(var(--color-border-strong), var(--color-border-strong));
  padding-block: 0.18em;
}
:where(.typst) .algo-line p { margin: 0; }
:where(.typst) .algo-line ul, :where(.typst) .algo-line ol { margin: 0.2em 0; }
:where(.typst) .algo-l1 { padding-left: 1.4em; background: var(--algo-guide) 0 0 / 1px 100% no-repeat; }
:where(.typst) .algo-l2 { padding-left: 2.8em; background: var(--algo-guide) 0 0 / 1px 100% no-repeat, var(--algo-guide) 1.4em 0 / 1px 100% no-repeat; }
:where(.typst) .algo-l3 { padding-left: 4.2em; background: var(--algo-guide) 0 0 / 1px 100% no-repeat, var(--algo-guide) 1.4em 0 / 1px 100% no-repeat, var(--algo-guide) 2.8em 0 / 1px 100% no-repeat; }
:where(.typst) .algo-l4 { padding-left: 5.6em; background: var(--algo-guide) 0 0 / 1px 100% no-repeat, var(--algo-guide) 1.4em 0 / 1px 100% no-repeat, var(--algo-guide) 2.8em 0 / 1px 100% no-repeat, var(--algo-guide) 4.2em 0 / 1px 100% no-repeat; }
:where(.typst) .algo-l5 { padding-left: 7.0em; background: var(--algo-guide) 0 0 / 1px 100% no-repeat, var(--algo-guide) 1.4em 0 / 1px 100% no-repeat, var(--algo-guide) 2.8em 0 / 1px 100% no-repeat, var(--algo-guide) 4.2em 0 / 1px 100% no-repeat, var(--algo-guide) 5.6em 0 / 1px 100% no-repeat; }
:where(.typst) .algo-l6 { padding-left: 8.4em; background: var(--algo-guide) 0 0 / 1px 100% no-repeat, var(--algo-guide) 1.4em 0 / 1px 100% no-repeat, var(--algo-guide) 2.8em 0 / 1px 100% no-repeat, var(--algo-guide) 4.2em 0 / 1px 100% no-repeat, var(--algo-guide) 5.6em 0 / 1px 100% no-repeat, var(--algo-guide) 7.0em 0 / 1px 100% no-repeat; }
@media (max-width: 600px) {
  :where(.typst) .algo td:has(> .algo-line) ~ td { white-space: normal; }
}

/* ---------------------------------------------------------------------------
   Notes and bibliography (roles emitted by Typst)
   --------------------------------------------------------------------------- */

section[role="doc-endnotes"] {
  margin-top: 2em;
  padding-top: 1em;
  border-top: 1px solid var(--color-border);
  font-size: 0.9em;
  color: var(--color-text-muted);
}
section[role="doc-endnotes"] ol { padding-left: 0; margin: 0; }
section[role="doc-endnotes"] li { margin-bottom: 0.5em; }
[role="doc-backlink"] { margin-right: 0.3em; }

:where(.typst) section[role="doc-bibliography"] { font-size: 0.92em; }
:where(.typst) section[role="doc-bibliography"] ul { padding-left: 0; }
:where(.typst) section[role="doc-bibliography"] li { margin-bottom: 0.6em; }
:where(.typst) section[role="doc-bibliography"] .prefix { margin-right: 0.5em; }

/* ---------------------------------------------------------------------------
   Parts of an article header (`article` in web.typ); its title and its place
   on the page are in web.css
   --------------------------------------------------------------------------- */

.article-header .authors { list-style: none; padding: 0; margin: 0 0 1rem; display: grid; gap: 0.5rem; }
.article-header .authors .name { font-weight: 600; }
.article-header .authors .affil { display: block; font-size: 0.9em; color: var(--color-text-muted); line-height: 1.4; }
.article-header .orcid, .article-header .email {
  font-family: var(--font-heading);
  font-size: 0.7em;
  vertical-align: 0.15em;
  padding: 0 0.35em;
  border: 1px solid var(--color-border-strong);
  border-radius: 1em;
  color: var(--color-text-muted);
}
.article-header .orcid:hover, .article-header .email:hover { color: var(--color-link); text-decoration: none; }
.article-header .date { color: var(--color-text-muted); }
.article-header .links { display: flex; flex-wrap: wrap; gap: 0.5rem; text-align: left; }
.article-header .links a {
  padding: 0.25rem 0.8rem;
  border: 1px solid var(--color-link);
  border-radius: 6px;
  font-family: var(--font-heading);
  font-size: 0.85rem;
}
.article-header .links a:hover { background: var(--color-link); color: var(--color-bg); text-decoration: none; }
.article-header .abstract { margin: 1.5rem 0 1rem; padding: 1rem 1.25rem; background: var(--color-sidebar-bg); border-radius: 6px; }
.article-header .abstract h2 { font-size: 1rem; border: none; margin: 0 0 0.5rem; padding: 0; }
.article-header .abstract p:last-child { margin-bottom: 0; }
.article-header .keywords { font-size: 0.9em; text-align: left; color: var(--color-text-muted); }
.article-header .meta { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 0.3em 1em; margin: 0 0 1rem; font-size: 0.9em; color: var(--color-text-muted); }
.article-header .meta dt { font-weight: 600; }
.article-header .meta dd { margin: 0; overflow-wrap: anywhere; }
</style><ul class="authors"><li><span class="name">Ada Lovelace</span> <a class="orcid" href="https://orcid.org/0000-0000-0000-0000" title="ORCID 0000-0000-0000-0000">iD</a><span class="affil">Analytical Engine Works, London</span></li><li><span class="name">Alan Turing</span><span class="affil">Bletchley Park</span></li></ul><p class="links"><a href="report.pdf">PDF</a></p></div>
```

## Abstract

```{raw} html
<div class="typst article-header"><div class="abstract">This paper compiles to a PDF and to a self-contained web page from the same sections. The web edition keeps the mathematics as MathML, the statements and their numbers, the figures and every cross-reference. This is the demonstration paper of paper-helper; it reports no research.</div><p class="keywords"><strong>Keywords</strong>: typst, html export, mathml</p></div>
```

{#sec-intro}
## 1 Introduction

```{raw} html
<div class="typst"><p>Gauss is said to have found <a href="#eq-gauss">Equation 1</a> as a schoolboy <a href="#loc-4" id="loc-1" role="doc-biblioref">[1]</a>. We prove it in <a href="#sec-result">Section 2</a> and draw it in <a href="#fig-triangle">Figure 1</a><sup id="loc-2" role="doc-noteref"><a href="#loc-6">1</a></sup>.</p></div>
```

{#sec-result}
## 2 Result

```{raw} html
<div class="typst"><div class="env env-lemma" id="lem-pairing"><div><strong>Lemma 1 (Pairing).</strong> <em>For every <span class="im"><math><mi>𝑛</mi><mo>≥</mo><mn>1</mn></math></span> and <span class="im"><math><mn>1</mn><mo>≤</mo><mi>𝑘</mi><mo>≤</mo><mi>𝑛</mi></math></span>, the terms <span class="im"><math><mi>𝑘</mi></math></span> and <span class="im"><math><mi>𝑛</mi><mo>+</mo><mn>1</mn><mo>−</mo><mi>𝑘</mi></math></span> add up to <span class="im"><math><mi>𝑛</mi><mo>+</mo><mn>1</mn></math></span>.</em></div></div><div class="env env-theorem" id="thm-gauss"><div><strong>Theorem 1.</strong><div class="em"><p>For every <span class="im"><math><mi>𝑛</mi><mo>≥</mo><mn>1</mn></math></span>,</p><div class="eq" id="eq-gauss"><math display="block"><munderover><mo lspace="0em">∑</mo><mrow><mi>𝑘</mi><mo lspace="0em" rspace="0em">=</mo><mn>1</mn></mrow><mi>𝑛</mi></munderover><mi>𝑘</mi><mo>=</mo><mfrac><mrow><mi>𝑛</mi><mrow><mo stretchy="false">(</mo><mi>𝑛</mi><mo>+</mo><mn>1</mn><mo stretchy="false">)</mo></mrow></mrow><mn>2</mn></mfrac><mi>.</mi></math><div class="eq-num">(1)</div></div></div></div></div><div><em>Proof.</em> Write the sum twice, once in each order, and add term by term: by <a href="#lem-pairing">Lemma 1</a>, each of the <span class="im"><math><mi>𝑛</mi></math></span> columns adds up to <span class="im"><math><mi>𝑛</mi><mo>+</mo><mn>1</mn></math></span>. <span class="im"><math><mi>□</mi></math></span></div><figure class="fig fig-image" id="fig-triangle"><svg height="49pt" style="overflow: visible; width: 4.454545455em; height: 4.454545455em; display: block" viewbox="0 0 49 49" width="49pt" xmlns="http://www.w3.org/2000/svg" xmlns:h5="http://www.w3.org/1999/xhtml" xmlns:xlink="http://www.w3.org/1999/xlink"><g><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="none" stroke="#aaaaaa" stroke-linecap="butt" stroke-linejoin="miter" stroke-miterlimit="4" stroke-width="1" transform="translate(13)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="none" stroke="#aaaaaa" stroke-linecap="butt" stroke-linejoin="miter" stroke-miterlimit="4" stroke-width="1" transform="translate(26)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="none" stroke="#aaaaaa" stroke-linecap="butt" stroke-linejoin="miter" stroke-miterlimit="4" stroke-width="1" transform="translate(39)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(0 13)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(13 13)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="none" stroke="#aaaaaa" stroke-linecap="butt" stroke-linejoin="miter" stroke-miterlimit="4" stroke-width="1" transform="translate(26 13)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="none" stroke="#aaaaaa" stroke-linecap="butt" stroke-linejoin="miter" stroke-miterlimit="4" stroke-width="1" transform="translate(39 13)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(0 26)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(13 26)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(26 26)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="none" stroke="#aaaaaa" stroke-linecap="butt" stroke-linejoin="miter" stroke-miterlimit="4" stroke-width="1" transform="translate(39 26)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(0 39)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(13 39)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(26 39)"></path><path d="M 0 0m 0 5c 0 -2.75892 2.24108 -5 5 -5c 2.75892 0 5 2.24108 5 5c 0 2.75892 -2.24108 5 -5 5c -2.75892 0 -5 -2.24108 -5 -5" fill="#0074d9" fill-rule="nonzero" transform="translate(39 39)"></path></g></svg><figcaption><span class="caption-label">Figure 1: </span>The triangular number <span class="im"><math><mn>1</mn><mo>+</mo><mn>2</mn><mo>+</mo><mn>3</mn><mo>+</mo><mn>4</mn></math></span>: half of a <span class="im"><math><mn>4</mn><mo lspace="0.2222222222222222em" rspace="0.2222222222222222em">×</mo><mn>5</mn></math></span> rectangle, see <a href="#thm-gauss">Theorem 1</a>.</figcaption></figure><p>Typesetting is discussed in <a href="#loc-5" id="loc-3" role="doc-biblioref">[2]</a>.</p></div>
```

{#bibliography}
## Bibliography

```{raw} html
<div class="typst"><section role="doc-bibliography"><ul style="list-style-type: none"><li id="loc-4"><span class="prefix"><a href="#loc-1" role="doc-backlink">[1]</a></span> D. E. Knuth, “Literate Programming,” <em>The Computer Journal</em>, vol. 27, no. 2, pp. 97–111, 1984.</li><li id="loc-5"><span class="prefix"><a href="#loc-3" role="doc-backlink">[2]</a></span> L. Lamport, <em>LaTeX: A Document Preparation System</em>. Addison-Wesley, 1994.</li></ul></section><section role="doc-endnotes"><ol style="list-style-type: none"><li id="loc-6"><sup role="doc-backlink"><a href="#loc-2">1</a></sup>The drawing is rendered as an SVG image in the web edition.</li></ol></section></div>
```
