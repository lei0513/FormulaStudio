# Local patch to MathLive 0.111.4

The editor loads mathlive.js. Its ArrayAtom.addColumnBefore() and
addColumnAfter() call makeEmptyCell(this, !this.isMultiline), matching
addRowBefore()/addRowAfter(). Matrix columns therefore receive editable
placeholder atoms rather than invisible empty cells. Multiline equation
environments retain their original empty-cell behavior.

The command dispatcher also snapshots the completed state after
addColumnBefore/addColumnAfter, so programmatic column operations can be
undone and redone without losing the new placeholder cells.

mathlive.min.js and mathlive.mjs remain upstream copies and are not loaded by
the editor. UPSTREAM.json describes the original verified package, not a
checksum of this patched file. The original MIT license is retained.
