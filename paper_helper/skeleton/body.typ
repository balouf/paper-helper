// The sections, shared by both editions. Nothing here knows about HTML.
// TODO: adapt (split into one file per section if you like, included in order)

#import "template.typ": proof, theorem

= Introduction <sec:intro>

The question, and what it builds on @knuth1984. The answer is @thm:main.

= Result <sec:result>

#theorem[
  For every $n >= 1$,
  $ sum_(k=1)^n k = (n (n + 1)) / 2. $ <eq:sum>
] <thm:main>

#proof[
  Add the sum to itself in reverse order: each of the $n$ columns adds up to
  $n + 1$.
]
