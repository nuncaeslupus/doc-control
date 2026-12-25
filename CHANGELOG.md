# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Release dates are those of the
[GitHub releases](https://github.com/nuncaeslupus/doc-control/releases), which carry the full
generated notes. The project is not yet stable: the API may still change.

## [Unreleased]

### Added
- Ruff `S` (bandit) security lint rules and Hypothesis fuzz tests for garbled `.docx` input.
- Build provenance attestations for the PyPI distributions and the Windows release assets.
- OpenSSF Scorecard workflow, Code of Conduct and this changelog.
- `revision.list` shows every tracked change: also those in text boxes and comments, and of table properties, numbering, custom XML and equations. The ones accept and reject cannot resolve carry `resolvable: false`. `revision.accept` and `revision.reject` report what is left in the whole document (`remaining`), with a warning when that is not zero; `doc.info` gives the same count.
- `DOC_CONTROL_ROOTS` (a setting of the Windows bundle too) limits doc-control to chosen folders. Off by default.
- Limits on what a file may unpack to: 256 MB a part, 1 GB in all (`DOC_CONTROL_MAX_PART_MB`, `DOC_CONTROL_MAX_PACKAGE_MB`).

### Fixed
- A write through a symlink edits the file it points at; the link used to be replaced by a copy.
- Accepting or rejecting a change marked on a whole equation run no longer fails with `INTERNAL`.
- The MCP server answers a request line it cannot process and keeps serving.
- A document nested too deeply is refused with `UNSUPPORTED_CONTENT`, not `INTERNAL`.

### Changed
- A read-only document is refused (`DOC_READ_ONLY`) before anything is written; it used to be overwritten on Linux and macOS.
- Every warning is in the envelope's `warnings`. `result.warnings` stays as a copy for one release.
- The first write beside a document says where its backups and history are kept. That folder is hidden on Windows, and its log no longer holds the document's full path.
- Live LibreOffice is reached through a pipe private to the user, not a localhost port. `DOC_CONTROL_LO_PORT` brings the port back; the snap still uses port 2002.
- Refreshing fields with LibreOffice states its load options: read-only, no link updates, no document macros.
- `layout.apply` can change a header or footer that later sections inherit (it was refused): sections left inheriting follow the change, as in Word, and a warning names them. Give a later section its current text to keep it.
- Accepting a tracked deletion of a section break, or rejecting a tracked new one, removes the break whoever tracked it. A warning says so, and the next section keeps the headers and footers it inherited.

## [0.10.2] - 2026-11-26

### Added
- Security policy, contribution policy and issue forms; `llms.txt`; PyPI keywords and classifiers.

### Fixed
- The ODT parity gate masks the recalculated DATE field.

### Changed
- Re-vendored claude-arsenal (5.10.4 to 5.33.1) and adopted its review policy.

## [0.10.1] - 2026-10-20

### Changed
- README renders on PyPI; vendored claude-arsenal bundle updated.

## [0.10.0] - 2026-10-20

### Added
- `recipe.run` on the document open in Word (live engine).

### Changed
- Relicensed from Apache-2.0 to MIT.
- README rewritten.

## [0.9.0] - 2026-10-19

### Added
- `review.list`, comment quotes and paired replacements in read operations.

## [0.8.4] - 2026-10-18

### Changed
- Live: Word's tracked deletions are kept across plain writes.

## [0.8.3] - 2026-10-16

### Fixed
- Live: a stray `^J` folder no longer hides the real one.

## [0.8.2] - 2026-10-16

### Fixed
- Live: OneDrive's `^J` comma escape maps to the local folder.

## [0.8.1] - 2026-10-15

### Added
- Installer hands the `.mcpb` extension to Claude Desktop.
- Documentation for installing on Windows without Python.

### Changed
- `history.undo` covers style and comment writes.

## [0.8.0] - 2026-10-15

### Added
- Winget manifest generator.
- Output schemas for every operation; rewritten operation descriptions.

## [0.7.2] - 2026-10-15

### Added
- Live: plain (untracked) writes in Word and LibreOffice.

## [0.7.1] - 2026-10-15

### Added
- `history.adopt` for moved documents.
- Plain writes with `"tracked": false`.
- Opt-in update notice.
- Packaged assets attached to releases.

## [0.7.0] - 2026-10-15

### Added
- MCP server honours `DOC_CONTROL_AUTHOR`; sharper tool definitions.
- Live Word gate over MCP stdio.
- Logo as the exe and installer icon.

### Changed
- **Breaking:** uniform `resource.action` operation names and direct write tools.

## [0.6.4] - 2026-10-15

### Added
- Captions, cross-references and index marks; headers and footers in `layout.apply`.
- Match levels and a retry ladder for find, `anchor.resolve`, `live.select`, `term.rename` and `history.search`.
- Frozen Windows build, `.mcpb` bundle for Claude Desktop and per-user installer.
- Dockerfile for the stdio MCP server; publication to the official MCP Registry.

### Fixed
- Revision accept and reject resolve table row revisions.

## [0.6.3] - 2026-10-14

### Added
- Tracked edits, revisions and comments in notes, headers and footers.
- `note.add`, `sections.list`, `table.get`, `layout.get`, `fields.list`, `toc.insert`, `fields.update`, `layout.apply`.
- Tracked table row insert and delete.
- `live.places`: MCP App buttons that move Word.

## [0.6.2] - 2026-10-14

### Added
- Reads across stories (notes, headers, footers); footprint and undo per part.
- Live select centred, with a cursor mode.

## [0.6.1] - 2026-10-14

### Added
- Open documents listed and found by bare file name.
- Index of every story (footnotes, endnotes, headers, footers).
- Logo and generated README hero.

### Fixed
- A tracked deletion over a whole table reads as in the file.

## [0.6.0] - 2026-10-13

### Added
- Live engine: protocol, dispatch and `live.*` operations; LibreOffice Writer (UNO) and Word (COM) adapters.
- Lock awareness that names the app and tells a left-over lock.

### Fixed
- No Word Find string for text with a soft or no-break hyphen.

## [0.5.1] - 2026-10-13

### Added
- `.odt` layout; real-Word check script.

## [0.5.0] - 2026-10-13

### Added
- Read operations accept `.odt`.
- Cross-mark phrases for repeated paragraphs; `query_word` in find.

### Changed
- Faster cold single-paragraph path.

## [0.4.1] - 2026-10-13

### Added
- Locate phrases across paragraph marks, with Word Find syntax.
- `.txt` `text_mode` (auto, blocks, lines).

## [0.4.0] - 2026-10-13

### Added
- Read operations accept UTF-8 `.txt` and `.md`.

### Fixed
- The empty-headings recipe only touches built-in Heading 1-9 styles.

## [0.3.0] - 2026-10-13

Covers the earlier 0.1.0 and 0.2.0 development steps, released together.

### Added
- Bundled docx-fixer recipes with round-trip cases; context-aware recipes.
- In-process Python API with bulk paragraph reads.
- Structure detection for parts, style-marked chapters and front matter.
- `page.estimate` and sentence and dialogue segmentation.
- Writer safety and performance gates; generated operation and error references.

[Unreleased]: https://github.com/nuncaeslupus/doc-control/compare/v0.10.2...HEAD
[0.10.2]: https://github.com/nuncaeslupus/doc-control/compare/v0.10.1...v0.10.2
[0.10.1]: https://github.com/nuncaeslupus/doc-control/compare/v0.10.0...v0.10.1
[0.10.0]: https://github.com/nuncaeslupus/doc-control/compare/v0.9.0...v0.10.0
[0.9.0]: https://github.com/nuncaeslupus/doc-control/compare/v0.8.4...v0.9.0
[0.8.4]: https://github.com/nuncaeslupus/doc-control/compare/v0.8.3...v0.8.4
[0.8.3]: https://github.com/nuncaeslupus/doc-control/compare/v0.8.2...v0.8.3
[0.8.2]: https://github.com/nuncaeslupus/doc-control/compare/v0.8.1...v0.8.2
[0.8.1]: https://github.com/nuncaeslupus/doc-control/compare/v0.8.0...v0.8.1
[0.8.0]: https://github.com/nuncaeslupus/doc-control/compare/v0.7.2...v0.8.0
[0.7.2]: https://github.com/nuncaeslupus/doc-control/compare/v0.7.1...v0.7.2
[0.7.1]: https://github.com/nuncaeslupus/doc-control/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/nuncaeslupus/doc-control/compare/v0.6.4...v0.7.0
[0.6.4]: https://github.com/nuncaeslupus/doc-control/compare/v0.6.3...v0.6.4
[0.6.3]: https://github.com/nuncaeslupus/doc-control/compare/v0.6.2...v0.6.3
[0.6.2]: https://github.com/nuncaeslupus/doc-control/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/nuncaeslupus/doc-control/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/nuncaeslupus/doc-control/compare/v0.5.1...v0.6.0
[0.5.1]: https://github.com/nuncaeslupus/doc-control/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/nuncaeslupus/doc-control/compare/v0.4.1...v0.5.0
[0.4.1]: https://github.com/nuncaeslupus/doc-control/compare/v0.4.0...v0.4.1
[0.4.0]: https://github.com/nuncaeslupus/doc-control/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/nuncaeslupus/doc-control/releases/tag/v0.3.0
