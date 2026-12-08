//! lipics_template.typ: LIPIcs layout for a report (not for Dagstuhl proceedings).
//! Source: https://github.com/balouf/paper-helper (the LIPIcs kit, MIT)
//! Version 1.0.0 (2026-12-08), checked with Typst 0.15.1.
//! Vendored copy: keep it unmodified and list local patches below. The same
//! kit serves several papers: a change belongs to all of them, in paper-helper
//! (`paper-helper sync --lipics` refreshes a copy).
//!   Local patches: none.
//!
//! It is para-lipics 0.1.3, https://typst.app/universe/package/para-lipics/
//! (MIT, Copyright (c) 2025 Nicolas M, Timothé A), a community reproduction of
//! lipics-v2021.cls, with the changes listed below.
//!
//! The kit ships with it: fonts/ (New Computer Modern Sans, see
//! fonts/README.md: compile with `--font-path fonts`), assets/ (the icons of
//! the author line, see assets/README.md) and two bibliography styles,
//! plainurl.csl (references in alphabetical order) and unsrturl.csl (in order
//! of first citation). It does not ship assets/cc-by.svg and
//! assets/lipics-logo-bw.svg, which only the footer of proceedings reads: call
//! `para-lipics` with `hide-lipics: true`.
//!
//! Changes from para-lipics 0.1.3:
//!   1. explicit `doi:` parameter: the line "Digital Object Identifier" only
//!      shows when a DOI is given (upstream always makes a Dagstuhl DOI from
//!      the event-* parameters);
//!   2. under `hide-lipics: true`, the empty yellow box of odd pages is not drawn;
//!   3. font families resolved locally: sans = New Computer Modern Sans (in
//!      fonts/), mono = DejaVu Sans Mono (embedded in the typst CLI); upstream
//!      asks for "CMU Sans Serif" and "New Computer Modern Mono";
//!   4. enumeration numbers sit on the baseline of the text (upstream raises
//!      them by 1.5pt);
//!   5. captions in the \small of LIPIcs (9pt, .9em) instead of .92em;
//!   6. upright enumeration numbers, also inside an italic statement;
//!   7. headings of levels 1 to 3 on a grid (number, text): a heading of two
//!      lines stays within the margins and its second line is aligned with the
//!      text of the heading, as in the LaTeX class;
//!   8. the abstract may hold several paragraphs (upstream wraps it in one
//!      `par`, which ignores the paragraph breaks);
//!   9. page numbers where the LaTeX class puts them (measured on a PDF made
//!      with lipics-v2021.cls): on the baseline of the running head on odd
//!      pages too (upstream sets them one line lower), 14.6mm left of the
//!      text on even pages (upstream: 10mm);
//!  10. `two-sided: false` centres the text on every page (margins of 35mm)
//!      instead of mirroring the margins of even and odd pages; the running
//!      heads still alternate.
//!
//! MIT License: permission is hereby granted, free of charge, to any person
//! obtaining a copy of this software and associated documentation files (the
//! "Software"), to deal in the Software without restriction, including without
//! limitation the rights to use, copy, modify, merge, publish, distribute,
//! sublicense, and/or sell copies of the Software, and to permit persons to whom
//! the Software is furnished to do so, subject to the following conditions: the
//! above copyright notice and this permission notice shall be included in all
//! copies or substantial portions of the Software. THE SOFTWARE IS PROVIDED "AS
//! IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT
//! LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE
//! AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE
//! LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
//! CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE
//! SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
#import "@preview/ctheorems:1.1.3": *

#let colors = (
  yellow: rgb(99%, 78%, 7%),
  gray: rgb(31%, 31%, 33%),
  bulletgray: rgb(60%, 60%, 61%),
  linegray: rgb(51%, 50%, 52%),
  lightgray: rgb(85%, 85%, 86%),
)

#let fonts = (
  sans: "New Computer Modern Sans", // patch 3
  serif: "New Computer Modern",
  math: "New Computer Modern Math",
  mono: "DejaVu Sans Mono", // patch 3
  smallcaps: "Libertinus Serif"
)

// DejaVu Sans Mono is integrated in the CLI
#let thm-triangle = text(sym.triangle.filled.r, font: "DejaVu Sans Mono", size: 1em, colors.gray)

#let thm-base = thmbox.with(
  base: none,
  titlefmt: it => text(font: fonts.sans)[#thm-triangle *#it*],
  namefmt: x => text(font: fonts.sans)[(#x)],
  separator: text(font: fonts.sans)[*.*#h(0.2em)],
  bodyfmt: x => emph(x),
  inset: 0em
)

#let theorem = thm-base("theorem", "Theorem")
#let definition = thm-base("definition", "Definition")
#let lemma = thm-base("lemma", "Lemma")
#let observation = thm-base("observation", "Observation")
#let corollary = thm-base("corollary", "Corollary")

#let prf-base = thmproof.with(
  titlefmt: it => text(font: fonts.sans, colors.gray)[*#it*],
  separator: text(font: fonts.sans, colors.gray)[*.*#h(0.2em)],
  inset: 0em
)
#let proof = prf-base("proof", "Proof")

#let para-lipics(
  title: none,
  title-running: none,
  authors: (),
  author-running: none,
  abstract: none,
  keywords: [],
  category: none,
  related-version: none,
  supplement: none,
  acknowledgements: none,
  funding: none,
  copyright: none,
  ccs-desc: none,
  doi: none, // patch 1: explicit DOI (no DOI line when none and no event-*)
  line-numbers: false,
  hide-lipics: false,
  two-sided: true, // patch 10: false centres the text block on every page
  anonymous: false,
  author-columns: false,
  // ============ EDITOR-ONLY ARGUMENTS ============ //
  event-editors: none,
  event-no-eds: 0,
  event-long-title: none,
  event-short-title: none,
  event-acronym: none,
  event-year: none,
  event-date: none,
  event-location: none,
  event-logo: none,
  series-volume: none,
  article-no: none,
  // ============ CONTENT ============ //
  content,
) = {
  let str-event-year = if event-year != none { str(event-year) } else { "" }
  let str-article-no = if article-no != none { str(article-no) } else { "" }
  // patch 1: make the Dagstuhl DOI only when an event is declared
  let doi = if doi != none { doi } else if event-acronym != none {
    "10.4230/LIPIcs." + event-acronym + "." + str-event-year + "." + str-article-no
  } else { none }

  if title-running == none {
    title-running = title
  }

  let bot-margin = 3.5mm

  set page(
    "a4",
    // patch 10
    margin: (top: 35.5mm, bottom: 36.5mm + bot-margin)
      + if two-sided { (inside: 32mm, outside: 38mm) } else { (x: 35mm) },
    header: context {
      let current-page = counter(page).get().at(0)
      if current-page == 1 { return [] }
      set text(11pt, font: fonts.sans, weight: "bold")
      if calc.even(current-page) {
        place(bottom + left, dx: -14.6mm, [#current-page]) // patch 9
        place(bottom + left, title-running)
      } else {
        // patch 9: author and page number on the baseline of the header, as on even pages
        place(bottom + left, if anonymous { text(red)[Anonymous author(s)] } else { author-running })
        place(bottom + right, dx: 16mm, [#current-page])
      }
    },
    header-ascent: 10.8mm,
    footer-descent: bot-margin,
    footer: context {
      let current-page = counter(page).get().first()
      // for the first page, and if hide-lipics is false:
      // display the event, license, and publisher info in the footer
      if current-page == 1 {
        if hide-lipics { return }
        set text(weight: "medium", size: 7.5pt, tracking: 0.45pt)
        set par(leading: 3pt, spacing: 3pt)
        // EVENT INFO 1
        // grid.cell(colspan: 2,
        //   block(align(horizon + center, event-logo), width: 23mm, height: 5.5mm)
        // ),
        // grid.cell(
        //   inset: (left: 1.3mm),
        //   event-location,
        // ),
        // LICENSE INFO
        grid(
          columns: 2,
          align: bottom,
          column-gutter: 5pt,
          link("https://creativecommons.org/licenses/by/4.0/", image("assets/cc-by.svg", height: .5cm)),
          [
            © #if anonymous { text(red)[Anonymous author(s)] } else { copyright }\;\
            licensed under Creative Commons License CC-BY 4.0],
        )
        // EVENT INFO 2
        let last-page = counter(page).final().first()
        if event-long-title != none [#event-long-title. \ ]
        if event-editors != none [
          #if event-no-eds > 1 [Editors] else [Editor]: #event-editors\;
        ]
        if article-no != none [Article No. #article-no\; pp. #article-no:1--#article-no:#last-page]
        // PUBLISHER INFO
        grid(
          columns: 2,
          align: bottom,
          column-gutter: 5pt,
          image("assets/lipics-logo-bw.svg", height: 2em),
          [
            #link("https://www.dagstuhl.de/lipics/")[
              Leibniz International Proceedings in Informatics
            ] \
            #link("https://www.dagstuhl.de")[
              Schloss Dagstuhl -- Leibniz-Zentrum für Informatik, Dagstuhl Publishing, Germany
            ]
          ],
        )
      }
      // for odd pages (except the first):
      // display a yellow box on the right of the footer
      // if hide-lipics is false, display the short event title
      // patch 2: no yellow box at all under hide-lipics
      else if calc.odd(current-page) and not hide-lipics {
        let footer-box-text = if hide-lipics [] else [*#event-short-title*]
        block(width: 100%, place(right, dx: 4cm, dy: 9mm, align(horizon + left, box(
          inset: 2mm,
          width: 4cm,
          height: 7mm,
          fill: colors.yellow,
          text(tracking: 1.5pt, spacing: 1pt, colors.gray, font: fonts.sans, footer-box-text),
        ))))
      }
    },
  )
  set text(10pt, font: fonts.serif)
  show smallcaps: set text(font: fonts.smallcaps)
  show math.equation: set text(font: fonts.math)
  set par(justify: true)
  set footnote.entry(separator: {
    line(length: 40mm, stroke: colors.linegray)
    v(1.3mm)
  })
  show footnote.entry: it => context {
    place(dy: -1mm, text(6pt, numbering(it.note.numbering, ..counter(footnote).get())))
    h(3mm)
    it.note.body
  }

  // Line numbering
  let line-nbing(num) = text(font: fonts.sans, size: 5pt, numbering("1", num))
  set par.line(numbering: line-nbing) if line-numbers
  show selector(figure).or(footnote.entry): set par.line(numbering: none) if line-numbers
  // rely on ctheorems internals to select theorem envs (may break in the future)
  show figure.where(kind: "thmenv"): set par.line(numbering: line-nbing) if line-numbers

  // First page metadata
  {
    set par(spacing: 0cm, leading: 0.63em)

    // Counteract the first page margin
    v(-8mm)

    // Main article title
    par(spacing: 0cm, leading: 1em, text(
      17.28pt,
      tracking: 0.6pt,
      spacing: 85%,
      weight: "bold",
      font: fonts.sans,
      title,
    ))

    v(5.5mm)

    // Authors and affiliations
    grid(
      columns: 1,
      ..authors.map(author => {
        // if anonymization is enabled
        if anonymous {
          return {
            text(12pt, spacing: 80%, tracking: -0.1pt, weight: 600, red)[Anonymous author]
            v(2mm)
            text(size: 9pt, tracking: 0.12pt, red)[Anonymous affiliation]
            v(3.5mm)
          }
        }
        // author name
        text(12pt, spacing: 80%, tracking: -0.1pt, weight: 600, author.name)
        // author email
        if "email" in author {
          h(5pt)
          box(link("mailto:" + author.email, image("assets/fa5-envelope-regular.svg", width: 1em)))
        }
        // author website
        if "website" in author {
          h(5pt)
          box(link(author.website, image("assets/fa5-home-solid.svg", width: 1em)))
        }
        // author ORCID
        if "orcid" in author {
          h(5pt)
          box(link("https://orcid.org/" + author.orcid, image("assets/orcid.svg", height: 1em)))
        }
        v(2mm)
        // author affiliations
        text(size: 9pt, tracking: 0.12pt, author.affiliations)
        v(3.5mm)
      })
    )

    v(2.1mm)

    grid(
      columns: (7mm, auto, 1fr), column-gutter: 1.6mm,
      place(dy: 6.5pt, line(length: 100%, stroke: colors.linegray)),
      text(11pt, font: fonts.sans, tracking: 0.01em, weight: "bold")[Abstract],
      place(dy: 6.5pt, line(length: 100%, stroke: colors.linegray)),
    )

    v(3.1mm)
    // patch 8: paragraphs of the abstract follow each other as lines do, the
    // next ones indented as in the text
    block(above: 0pt, below: 0pt, {
      set par(leading: 2.1mm, spacing: 2.1mm, first-line-indent: 15pt)
      set text(size: 9pt)
      abstract
    })
    v(5mm)

    // Other metadata
    {
      let lipics-metadata(title, content) = {
        if content == none {
          return none
        }
        set par(leading: 0.6em)
        text(
          size: 9pt,
          tracking: 0.1pt,
          weight: 700,
          font: fonts.sans,
          colors.gray,
          title,
        )
        h(2mm)
        text(size: 9pt, content)
      }

      set par(leading: 0.5em)
      grid(columns: 1, row-gutter: 4.6mm, ..(
        // ACM Classification
        lipics-metadata([2012 ACM Subject Classification], ccs-desc),
        // Keywords
        lipics-metadata([Keywords and phrases], keywords),
        // Digital Object Identifier (patch 1: absent when doi == none)
        lipics-metadata([Digital Object Identifier], if doi != none { link("https://doi.org/" + doi, doi) } else { none }),
        // Category
        lipics-metadata([Category], category),
        // Related version
        lipics-metadata([Related Version], related-version),
        // Supplementary material
        lipics-metadata([Supplementary Material], supplement),
        // Funding acknowledgments
        lipics-metadata([Funding], if funding != none {
          if anonymous { text(red)[Anonymous funding] } else { funding }
        } else { none }),
        // General acknowledgements
        lipics-metadata([Acknowledgements], if acknowledgements != none {
          if anonymous { text(red)[Anonymous acknowledgments] } else { acknowledgements }
        } else { none }),
      ).filter(md => md != none))
    }
  }
  v(1.4mm)

  // Headings setup
  set heading(numbering: "1.1")
  show heading.where(level: 1): it => {
    set par(justify: false) // patch 7: titles are ragged right
    let nb-block = if it.numbering == none { none } else {
      block(fill: colors.yellow, outset: (top: 0.7mm, bottom: -0.7mm),
        height: 5mm, width: 5.9mm,
        align(center, text(font: fonts.sans, size: 12pt,
          numbering(it.numbering, ..counter(heading).at(it.location()))
        ))
      )
    }
    // patch 7
    let title = text(font: fonts.sans, size: 12pt, it.body)
    if nb-block == none { title } else { grid(columns: (5.9mm, 1fr), column-gutter: 5mm, nb-block, title) }
    v(1.5mm)
  }
  show heading.where(level: 2).or(heading.where(level: 3)): it => {
    set text(font: fonts.sans, size: 12pt)
    set par(justify: false) // patch 7
    // patch 7
    block(above: 7mm, below: 5mm, if it.numbering == none { it.body } else {
      grid(columns: (auto, 1fr), column-gutter: 5mm,
        numbering(it.numbering, ..counter(heading).at(it.location())), it.body)
    })
  }
  show heading.where(level: 4): it => context {
    v(5.5mm)
    par(first-line-indent: 0cm, {
      set text(font: fonts.sans, size: 10.5pt)
      if it.numbering != none {
        numbering(it.numbering, ..counter(heading).get())
        h(2mm)
      }
      it.body
    })
    v(2.5mm)
  }
  show heading.where(level: 5): it => context {
    v(4mm)
    text(size: 10pt, font: fonts.sans, it.body)
    linebreak()
    v(2.5mm)
  }

  // Code font
  show raw: set text(font: fonts.mono, size: 1.2em)

  // Paragraph settings for the rest of the document
  set par(first-line-indent: 15pt, spacing: 0.65em, leading: 0.62em)

  // Lists
  set list(body-indent: 5mm, spacing: 2.5mm, marker: place(dy: 3.5pt, box(
    width: 2.4mm, height: 1.2mm, fill: colors.bulletgray,
  )))

  // Enumerations
  set enum(body-indent: 5mm, spacing: 2.5mm, full: true, numbering: (..nums, last) => {
    let nbings = ("1.", "a.", "i.", "A.")
    let depth = nums.pos().len()
    let nbing = nbings.at(nums.pos().len(), default: "A.")
    // patch 4: number on the baseline (upstream raises it by 1.5pt)
    text(font: fonts.sans, fill: colors.gray, style: "normal")[*#numbering(nbing, last)*] // patch 6
  })

  // Bibliography
  set bibliography(style: "association-for-computing-machinery", title: none)
  // set bibliography(style: "institute-of-electrical-and-electronics-engineers")
  show bibliography: it => {
    grid(
      columns: (7mm, auto, 1fr),
      // align: horizon,
      column-gutter: 1.6mm,
      place(dy: 6.5pt, line(length: 100%, stroke: colors.linegray)),
      text(11pt, font: fonts.sans, tracking: 0.01em, weight: "bold")[References],
      place(dy: 6.5pt, line(length: 100%, stroke: colors.linegray)),
    )
    show grid.cell.where(x: 0): it => {
      set align(right)
      // Typst 0.14+ wraps bibliography cell content in opaque pdf-marker-tag
      // and direct-link elements. Instead of navigating the tree, we restyle
      // the text content via a show rule and render the cell body directly.
      set text(size: .9em, font: fonts.sans, fill: colors.gray, weight: "bold")
      it.body
      h(.8em)
    }
    // set grid(column-gutter: 4em)
    v(.5em)
    set text(size: .95em)
    
    it
  }

  // Figures, tables, listings
  show figure.where(
    kind: table
  ): set figure.caption(position: top)
  
  show figure.caption: it => context {
    set align(left)
    set text(size: .9em) // patch 5
    align(horizon, {})
    box(fill: color.yellow, inset: 1.4mm)
    let n = numbering(it.numbering, ..counter(figure.where(kind: it.kind)).get())
    h(3mm)
    text(font: fonts.sans, weight: "bold")[#it.supplement #n]
    h(2mm)
    text(it.body)
  }
  set table(stroke: (col, row) => (
    top: if row <= 1 { 0.5pt } else { 0pt },
    bottom: 0.5pt,
  ))

  // Math
  show: thmrules.with(qed-symbol: $square$)
  
  // Content
  content
}
