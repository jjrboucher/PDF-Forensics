# PDF Forensics Suite — Release Notes

## Version 1.4.2

**Build:** 2026-12-27 · **Database schema:** revision 11 (unchanged) ·
follows 1.4.1.

A fix release: data hidden in entries that the PDF standard does not
define is now reported.

### What changed

- **Entries the PDF standard does not define.** A PDF's Catalog, trailer
  and pages can hold keys that ISO 32000-2 does not define. Viewers ignore
  them, so they can carry data no one sees; a short script can add one
  without leaving an incremental update. Such keys were not recorded
  before. The application now lists every one, with its value, whether it
  is marked as a developer extension or private data, and for a file with
  incremental updates which revision added it.
- **Where to see them:** the PDF Metadata report (nonstandard: columns),
  Manipulation Detail (finding NONSTANDARD_ENTRY), a Non-standard Entries
  column in the Document Risk Dossier and the Document Risk Overview, and a
  Non-standard entries column in the triage workbook.
- **Review flag, not scored.** Some software writes keys of its own, so the
  finding adds nothing to the risk score; scores are unchanged.

**Upgrading from 1.4.1:** databases are used as they are. Analyse files
again (or run triage again) to record their non-standard entries.

## Version 1.4.1

**Released:** 2026-12-21 · **Build:** 2026-12-21i · **Database schema:**
revision 11 (additive; older databases are upgraded when opened) · follows
1.3.0.

Version 1.4.0 was not released on its own: 1.4.1 is the release after
1.3.0 and includes everything in 1.4.0 (see **Version 1.4.0** below), the
graphs made usable on large cases, with filters and saved views. 1.4.1
adds sharing of graphs, and makes the three spreadsheets easier to work
in: each now explains itself and has room for the examiner's review.

**Upgrading from 1.3.0:** databases are used as they are and upgraded on
first use. Generate graphs and workbooks again to get the new features;
timeline flags in databases analysed before 1.4.1 show "not recorded"
until they are analysed again.

### What changed

- **How to filter** and **Glossary** sheets in the Timeline Analysis,
  Document Risk Overview and triage workbooks: how to filter and sort,
  recipes for common questions (for example photos taken after the
  document, or files edited after creation), PivotTable recipes with the
  steps, and the meaning of every column and value.
- **Triage views** sheet: ready-made counts (by check, category, score
  range, producer, PDF version and so on), made when the workbook is
  written.
- **Excel tables** with **Review** and **Examiner notes** columns, and a
  print layout (landscape, one page wide, headings repeated).
- **Timeline Analysis** (workbook and HTML report): **Check** says which
  check flagged a timestamp; **Gap (hours)** how far apart the two dates
  are; **Time zone could explain** whether a missing timezone could
  account for it; **Row type** separates summary rows from timestamps.
  Flags in databases analysed before 1.4.1 show "not recorded"; analyse
  again to fill them.
- **Photo dates, two checks.** A photo taken after the document's last
  modification is flagged and scored as before (check renamed **Photo
  taken after last modification**). A photo taken after the document was
  created but not after its last modification is flagged **for review
  only** (**Photo taken after creation, before last modification**): it
  does not make the timeline inconsistent or add to the risk score. Both
  messages name the document date compared and the gap.
- **Document Risk Overview:** **Categories with findings**, the number of
  categories with at least one finding.
- **Triage:** **Created (UTC)**, **Modified (UTC)** as real dates, and
  **Date timezone**.
- **Export a graph for sharing.** A new button on the Graph screen (and
  the `share-graph` command) makes a copy of a graph, or of a set of group
  graphs, to send to an investigator: it opens without an internet
  connection, includes the full-size images for "Open image in new tab",
  carries the saved views and reports you add, and comes with a README and
  an MD5/SHA-256 manifest. The original graph is not changed. In the
  graph, **Share…** in the top bar gives the steps for that graph,
  starting with saving its view, with buttons to copy the graph's path
  (or the path of its set of group graphs) to paste into the export
  window.
- **Group index in a new tab.** In a set of group graphs, "Group N of M ·
  index" opens the index in a new tab, so the graph keeps its filters,
  exclusions and report images.
- **One graph, or one per group?** When the whole-case graph would be too
  large to read and you have not chosen yourself, Generate asks whether to
  make one graph per group of documents that share images instead, with
  the sizes of each choice and why you would pick it. Leaving out widely
  shared images is a separate choice in the same question, starting as set
  on the Graph screen; the sizes follow it as you change it. The largest
  group and the graph of documents that share nothing are sized
  separately, and the question says which would be large.
- **Any character in a graph's search boxes.** Underscores, plus and minus
  signs, brackets and the like can now be typed in a graph's filter and
  search boxes; before, the graph took them as zoom and pan keys. The
  keyboard zooms and pans the graph after you click the graph. Graphs made
  before build 2026-12-21e need to be generated again.
- **No more hidden nodes in graphs.** Nodes that settled on top of each
  other are moved apart after the layout settles: completely in graphs of
  up to 1,000 nodes, fanned out in larger ones. Any node with others still
  under it shows a "+N" badge, and the counter says how many piles there
  are.
- **Odd dates no longer stop a run.** A date in year 0, or one that its
  time zone pushes past the first or last day of the calendar, is shown
  as unreadable instead of stopping the triage workbook, a graph or a
  document's timeline. Dates before 1900, which Excel cannot hold, are
  kept as recorded with the UTC cell left blank.
- **Screens clear of the taskbar.** The Analysis, Graph and Reports screens
  now fit inside the desktop's work area, title bar included, so their
  status bar is no longer hidden behind the Windows taskbar.
- **Graphs say why a document is not drawn.** Clicking a document in the
  Documents pane that is not in the view explains why (excluded, all its
  images excluded, hidden by filters, or no record) and offers to bring it
  back. Documents dropped because all their images were excluded are
  listed in the Excluded pane and counted in reports. Copy details copies
  counts, analysis IDs and the last actions (no file names) to help
  diagnose a case with no record.

## Version 1.4.0 (not released separately; included in 1.4.1)

**Build:** 2026-12-10f (last 1.4.0 build) · **Database schema:** revision 10
(unchanged).

Version 1.4.0 makes the image graphs usable on large cases and makes every
graph state what it covers. The Graph Report Reference (technical and
plain-language) is rewritten for it; see also the Getting Started guide
(new section 6) and the CHANGELOG for each build.

### What changed

- **Graph a list of documents.** On Graph Analysis, choose Documents in a
  list: a text file of full paths, as for From list (for example the Path
  column of the triage spreadsheet). Only those documents are graphed,
  with their prior versions, and reuse is counted among them alone.
  Identical copies (yellow) and paths not in the case or not analysed
  (red, with reasons) are listed in the Generation Log. CLI: `--pdf-list`.
- **Every graph states what it covers.** A Documents pane lists the
  documents graphed, those with nothing to show in the scope, identical
  copies and files not graphed, with reasons, searchable by name or path;
  reports made from the graph state the same on the cover and list it at
  the end.
- **A new graph layout.** A View menu (Fit to screen, Reset layout,
  Exclude/Include all images, Clear all exclusions, Save/Load view), a tab
  strip on the right (Documents, Filters, Excluded, Report), a Report pane
  to check the images before generating, and a node counter.
- **Page nodes off by default.** Documents link straight to their images,
  each link labelled with its pages. Page nodes were half to four-fifths
  of the nodes of large graphs (325-file case: 23,432 nodes with pages,
  7,001 without). "Show pages as separate nodes" restores the 1.3.0
  layout.
- **Prior versions.** "Hide prior versions that add nothing" hides only
  versions whose every image is in the current version; version-reuse
  images can be excluded together; "Exclude this document and all its
  versions"; images removed between versions are marked with a bullseye
  (legend: Removed later, click to step through). New report: Forensic
  Reports → Image Analysis → **Images Removed Between Versions**.
- **Filters.** Creation or modification date in UTC (each date converted
  from its own time zone; dates with no time zone, no date, or an
  unreadable date are never guessed at and have their own options), author,
  producer, creator, PDF version (the version in effect: the Catalog
  /Version where later than the header's) and documents, with counts. An amber line shows when
  filters are on; reports state the filters in force.
- **Saved views.** Filters, exclusions and the images added to the report
  saved to a file and loaded into any graph, with a notice of anything that
  did not apply; the file name includes the group in a set of group
  graphs. Each report item records the view it was added under.
- **Images in full.** Right-click → Open image in new tab: the image at
  full size from the extracted-images folder, matched by MD5; formats a
  browser cannot show are converted to PNG and labelled as such.
- **Large cases.** Leave out images shared by more than N documents (with
  a live count); one graph per group of documents that share images, with
  an index page that finds any document's group; an expected-size check
  before generating, with a warning and suggestions past about 3,000 nodes
  or 10,000 links. CLI: `--leave-out-shared-over N`, `--groups`.
- **Faster and steadier.** Bulk exclusions on large graphs are near
  instant (one batch instead of one call per node), and the layout stays
  still once settled; brought-back items are placed without moving the
  rest.
- **Document tooltips** show the full path, creation and modification
  dates (UTC and as recorded, Info and XMP), the PDF version in effect with
  each declaration (header, Catalog, XMP), and author, producer and
  creator.
- **Python 3.14 / Tcl/Tk 9 (Windows).** Runs no longer freeze the window
  (Tcl 9 does not report thread support the old way); pikepdf warnings go
  to the session log.

### Upgrading

No database change: databases from 1.3.0 are used as they are. Regenerate
graphs to get the new features. Full-size images come from the
extracted-images folder beside the database, which full parsing writes
by default (on the command line, a folder given with `--extract-dir` is
used with `graph --images-dir`).

## Version 1.3.0

**Released:** 2026-11-24 · **Build:** 2026-11-24c · **Database schema:** revision 10 (unchanged)

### What changed

- **Several files analysed at once.** Full parsing analyses PDFs in
  parallel, one process per file, and writes the results to the database
  in the order the files were selected, so the database is the same as
  when analysing one file at a time. A file and its prior versions are
  analysed together, so prior versions still reuse the parent's unchanged
  pages. The largest files are started first. Set how many with *Files
  processed at once* (*Auto* by default; *1* is the one-at-a-time behaviour
  of earlier versions), or with `--workers` on the command line.
- **Triage, Visual Overlay reports and graphs in parallel**, with the same
  setting (triage with a password list runs one file at a time).
- **Measured on 325 files (696 analyses, 19,902 pages):** with *Auto*
  (12 processes), analysis took 1,707 s against 3,806 s in 1.2.0 and the
  Visual Overlay reports 837 s against 3,125 s, with identical databases
  (all 16 tables) one at a time and with *Auto*. Build 2026-11-19 removes
  the remaining waits found in those runs (see the CHANGELOG).
- **The setting in view (build 2026-11-19b).** *Files processed at once*
  starts at *Auto* every session, and *Auto* adapts at the start of each
  step to the memory free and how busy the processors are. It is shown on
  the analysis, graphs and reports screens, in amber when it is not
  *Auto*, with an ⓘ panel explaining what *Auto* chooses on your
  computer and why.
- **Live progress in the logs.** The analysis status line counts files
  written, running and analysed but waiting to be written to the
  database, and states the order. The Generation Log has a live line per
  graph with its stage and a clock; the Report Log shows the Visual
  Overlay reports' progress, with a line for each document taking longer
  than 30 seconds.
- **Graphs and visual reports faster (build 2026-11-19d).** Large graphs
  are handed to pyvis without its search for duplicate links (most of a
  large graph's time), after a sample has been checked to come out
  identical; the Visual Overlay report decodes shared page images once per
  page and checks its layers without decoding them again, with identical
  output. psutil is now in the requirements, so *Auto* can adapt.
- **Long documents split by pages (build 2026-11-19e).** A document with
  many more overlays than the rest has its Visual Overlay report made in
  parts of consecutive pages by several processes, and joined in page
  order: the same report, faster. The performance log now also records
  the processor load during each step, and how much of it came from other
  programs.
- **Auto uses physical cores (build 2026-11-20).** One process per physical
  core (more processes than cores were measured to give no gain), up to
  24. The analysis log is drawn once a second by the window itself, so
  showing progress no longer slows the analysis down, and the visual
  reports estimate each page's work from a quick drawing of it, so slow
  pages start first.
- **Large cases (build 2026-11-20b).** The Document Comparison Matrix lists
  the 10,000 pairs of documents sharing the most images and states the
  total, as a case of thousands of documents can have millions of pairs;
  it is also much faster. The Processing Log stays quick with tens of
  thousands of files.
- **Very large cases (builds 2026-11-23 and 2026-11-24).** From two 12,745-file runs (analysis 13,150 s, then 1,405 s):
  - **Analysis much faster on drawings and image-heavy pages.** Walking a
    page's drawing operators no longer builds every operator's operands,
    and the overlap, off-page and transparency checks no longer grow with
    the square of a page's images. One 29-page document with 28,260 images
    took 3.3 hours of a 3.7-hour analysis.
  - **A watchdog:** a file making no progress for 30 minutes is stopped
    and recorded as timed out; *Skip a file…* stops one on request.
  - **Damaged files are analysed** from a copy MuPDF has repaired, with a
    structural warning saying so; before, 112 documents (2%) were not
    analysed. A reference to a missing object is now a finding, not a
    failure. New checks report cross-reference entries that do not point
    to their object, and zero-filled stretches such as a truncated tail.
  - **Encryption:** triage and analysis agree. A permissions-only file
    that only MuPDF can read is no longer taken for a locked one, and the
    Encrypted Files report shows the scheme and MD5 of locked files and
    groups identical copies.
  - **XMP** that is not well-formed is recorded as such, with the raw
    packet, instead of being silently replaced by an empty one. Very large
    images keep their EXIF. pikepdf's warnings go to the session log, not
    the console.
  - **Visual reports:** a heavy document and its versions are split by
    page range, so versions reuse its renders where pages are unchanged.
  - **Triage spreadsheet:** only the metadata fields each file has are
    written; a case with 756 metadata fields took 278 s to write before.
  - **Damaged page trees:** when the two PDF readers list different pages,
    the pages they share are paired by object number and examined; the
    others are named in a structural warning.
- **Screens:** on Forensic Reports the Visual report panel runs across the
  bottom with its settings on one line; the left-hand controls of the
  analysis, report and graph screens scroll when the window is short, the
  Run and Generate buttons and the status bar stay visible, the status
  message is cleared between screens, and tooltips stay on the screen.
- **Prior versions from the command line:** `analyze --prior-versions`.
- **Files with the same name** from different folders now get their own
  image and prior-version folders (`name`, `name_2`, …). Before, they
  shared one, so images were mixed and one file's prior versions could
  overwrite the other's.
- **Fewer false white-box overlays.** Fill colours given in a named colour
  space are now read in that space. Shapes drawn in a black spot colour
  (table borders, dark bands) were reported as white boxes with text
  painted on them; boxes in a spot colour at no ink (paper white) were
  missed. A colour that cannot be evaluated is read as before. Findings and
  risk scores change for documents that use such colours: analyse them
  again.
- **Visual Overlay report: white boxes that hide nothing are set aside.**
  Each white box is measured from the report's own renders: if removing it
  reveals nothing (blank paper beneath), it is listed in a collapsed
  *Hides nothing visible* group, still ticked and toggleable; boxes that
  reveal content are tagged *hides content*. Nothing is removed, and every
  document still gets its report. The index page has a sortable *Hides
  content* column.
- **Sturdier runs.** A worker process that crashes no longer stops the run:
  its files are re-run one at a time. Closing the window during a run stops
  the worker processes.
- **Tests.** A `tests/` folder with the application's automated tests, and
  `tests/compare_databases.py` to check that two runs over the same files
  produced identical databases.

### Upgrading

Replace the application folder with the 1.3.0 package. No database
migration is needed. To confirm on your own files that parallel analysis
gives the same results, analyse a folder once with *Files processed
at once* set to *1* and once with *Auto*, into two case folders, and run
`python tests/compare_databases.py first.db second.db`.

If you build an executable with the build kit, rebuild it from this
version: the entry points now include what a packaged executable needs to
run worker processes.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.3.0.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.3.0.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.3.0 (build 2026-11-20b)`.

---

## Version 1.2.0

**Released:** 2026-11-12 · **Build:** 2026-11-12 · **Database schema:** revision 10 (unchanged)

### What changed

- **Faster prior versions.** Pages of a prior version that are unchanged
  from the submitted file reuse its results instead of being analysed
  again; changed pages are analysed in full. Findings are unchanged.
- **Faster form handling.** A form drawn on many pages (a letterhead, a
  page template) is analysed once per document.
- **Much faster Visual Overlay reports.** Layer variants are built from
  the edited page alone where that renders identically, each page is
  opened and parsed once for all its layers, and prior versions reuse
  their parent's renders for unchanged pages.
- **Faster detectors.** Forms without images and the content-stream
  overlay detector do the same checks with far less work.
- **Finer timing.** The performance log times each page detector, and
  each document's visual report, separately.

### Upgrading

Replace the application folder with the 1.2.0 package. No database
migration is needed. To confirm on your own files that reused pages match
a full analysis, run once with the environment variable
PDF_FORENSICS_VERIFY_REUSE=1 (see the README).

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.2.0.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.2.0.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.2.0 (build 2026-11-12)`.

---

## Version 1.1.6

**Released:** 2026-11-02 · **Build:** 2026-11-02d · **Database schema:** revision 10 (unchanged)

### What changed

- **Visual Overlay reports, one per document.** The Visual Overlay card in
  the case index now opens an index page listing every document with
  overlay findings (sortable by overlays, pages or risk score, and
  filterable); each document's report opens in a new tab.
- **Image folders that Windows could not create** (names ending in a space
  or full stop, forbidden characters, reserved names, or paths beyond the
  Windows limit) no longer make an analysis fail.

### Upgrading

Replace the application folder with the 1.1.6 package. No database
migration is needed; regenerate the visual overlay reports to get the new
per-document layout.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.1.6.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.1.6.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.1.6 (build 2026-11-02d)`.

---

## Version 1.1.5

**Released:** 2026-11-02 · **Build:** 2026-11-02c · **Database schema:** revision 10 (unchanged)

### What changed

- **Faster with repeated images.** An image placed on many pages is now
  extracted and read once per document instead of once per page, and
  prior versions reuse their parent's images. Large documents with a logo
  or background on every page benefit most; findings are unchanged.
- **The window stays responsive.** Processing, reports and graphs run in
  the background, so the window no longer appears frozen during long runs;
  the progress line also counts the images written for the current
  document. Controls are locked until the run finishes.
- **Timeline spreadsheet:** the raw timestamp sits beside its UTC value,
  and the UTC column is a real Excel date-time.
- **Reports much faster on large cases.** Database indexes and planner
  statistics cut the slowest reports from minutes to seconds; existing
  databases gain them automatically.
- **Malformed text no longer fails an analysis.** Text a PDF stores
  incorrectly (unpaired UTF-16 surrogates) is saved with visible escapes
  instead of failing the whole document.
- **Performance log.** Each session writes a performance log with timings
  per file and per stage and system details, but no case number, file
  names or paths, so it can be shared if processing is slow.

### Upgrading

Replace the application folder with the 1.1.5 package. No database
migration or re-analysis is needed.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.1.5.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.1.5.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.1.5 (build 2026-11-02c)`.

---

## Version 1.1.4

**Released:** 2026-10-22 · **Build:** 2026-10-22g · **Database schema:** revision 10 (unchanged)

### What changed

- **Consistent paths.** Paths are shown and recorded with one kind of
  separator (on Windows, O:\pdf-forensics\work\extracted_images rather than
  O:/pdf-forensics/work\extracted_images), in the GUI, logs, reports and
  the case index.
- **Clearer choice of processing.** Two options under Processing, Triage
  (the default) and Full parsing; choosing Full parsing shows its options
  and the database, which only full parsing uses. A note under them says
  what each produces (full parsing does not write a triage spreadsheet).
- **Each triage run keeps its own spreadsheet.** A second triage run in
  the same session used to replace the first one's spreadsheet; each run's
  spreadsheet is now named with the time of that run.
- **Prior versions counter.** Processed now counts only the PDFs you
  selected; prior versions recovered from them have their own counter, so
  Processed no longer appears to exceed Selected.
- **README: a caveat about metadata.** What the application reports is
  what the PDF says, which may be inaccurate for benign or deliberate
  reasons; a new README section explains how to weigh such findings.

### Upgrading

Replace the application folder with the 1.1.4 package. No database
migration or re-analysis is needed.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.1.4.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.1.4.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.1.4 (build 2026-10-22g)`.

---

## Version 1.1.3

**Released:** 2026-10-22 · **Build:** 2026-10-22f · **Database schema:** revision 10 (unchanged)

### What changed

- **ExifTool attribution on each change.** The revision ExifTool wrote is
  named in the metadata-change finding and labelled in the Timeline
  Analysis report and spreadsheet.
- **Markers are checked.** An %EndExifToolUpdate marker attributes an
  update only if it matches the file's structure; a marker that does not
  is reported as possibly added or altered.
- **Caveat stated.** Every attribution notes that the marker is plain text
  and corroborates, rather than proves, which tool made a change.

### Upgrading

Replace the application folder with the 1.1.3 package. No database
migration is needed. Re-analyse documents to apply the changes.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.1.3.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.1.3.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.1.3 (build 2026-10-22f)`.

---

## Version 1.1.2

**Released:** 2026-10-22 · **Build:** 2026-10-22e · **Database schema:** revision 10 (unchanged)

### What changed

- **Metadata edits are now caught.** Fields changed by a later revision
  are reported with their old and new values (METADATA_REVISED), with a
  "silent edit" warning when no modification date changed; ExifTool's own
  update marker is recognised (EXIFTOOL_EDIT).
- **Info vs XMP comparison** now covers Creator, Author, Title, Subject and
  Keywords as well as Producer and the dates.
- **Version format:** a value such as "1.05" is now invalid; it previously
  counted as 1.5 and could hide a version anachronism.
- **XMP list fields** (such as dc:creator) are stored as plain text.

### Upgrading

Replace the application folder with the 1.1.2 package. No database
migration is needed. Re-analyse documents to apply the new checks.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.1.2.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.1.2.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.1.2 (build 2026-10-22e)`.

---

## Version 1.1.1

**Released:** 2026-10-22 · **Build:** 2026-10-22d · **Database schema:** revision 10 (unchanged)

### What changed

- **Timeline Analysis lists every revision in full.** Each prior version's
  timestamps are listed, even when unchanged from the next revision, and
  each prior version has its own section and verdict. The summary names
  the revisions examined and explains any %%EOF marker that is not a
  revision. (The checks already covered every revision in 1.1.0; the
  report now shows it.)
- **New Timeline Analysis spreadsheet,** listed under Spreadsheets in the
  case index: the full timeline plus a one-row-per-document summary.

### Upgrading

Replace the application folder with the 1.1.1 package. No database
migration is needed. Re-analyse documents to record their timelines
revision by revision; documents analysed with 1.1.0 still display.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.1.1.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.1.1.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.1.1 (build 2026-10-22d)`.

---

## Version 1.1.0

**Released:** 2026-10-22 · **Build:** 2026-10-22c · **Database schema:** revision 10

The first feature release after 1.0. The full change history is in
[`CHANGELOG.md`](CHANGELOG.md).

### What's new

- **Timeline Analysis report.** Every timestamp in a document and its
  earlier versions (document dates, edit history, comments, signatures,
  embedded files and photo capture dates), normalised to UTC and checked
  for chronological sense. Each document is marked CONSISTENT or
  INCONSISTENT; out-of-order timestamps are flagged with the reason, and
  an inconsistent timeline adds to the document risk score.
- **Info = XMP date columns** in the triage spreadsheet's metadata sheet
  and the PDF Metadata report: TRUE when the two creation (or
  modification) dates agree, FALSE when they do not.
- **Photo capture dates** (EXIF DateTimeOriginal) now appear in the EXIF &
  GPS report.
- **Technical Reference Guide:** Timeline Analysis (section 4.5), where
  a PDF version can be declared (4.3), and a new annex of PDF versions.

### Upgrading

Replace the application folder with the 1.1.0 package and keep your case
folders. The database is upgraded automatically (schema revision 10) when
opened. **Re-analyse** documents to build their timelines; documents
analysed with an earlier version show "NOT AVAILABLE" in the Timeline
Analysis report.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.1.0.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.1.0.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.1.0 (build 2026-10-22c)`.

---

## Version 1.0.3

**Released:** 2026-10-22 · **Build:** 2026-10-22b · **Database schema:** revision 9 (unchanged)

The third incremental update to 1.0.0. The full change history is in
[`CHANGELOG.md`](CHANGELOG.md).

### What changed

- **Invalid PDF versions are now reported.** A declared version that does
  not exist (only 1.0 to 1.7 and 2.0 do), in the header, the Catalog or the
  XMP metadata, is reported as VERSION_INVALID, and can no longer mask a
  genuine version gap.
- **Changed or conflicting version declarations are now reported.** When
  the XMP version disagrees with the version in effect, or a later update
  altered a version declaration (as metadata tools such as ExifTool do,
  since they cannot change the header), the file is reported as
  VERSION_CONFLICT, with each revision's declarations.
- **One report for all version problems.** The Version Anachronism report
  lists all three version findings, with a new Type column.

### Upgrading

Replace the application folder with the 1.0.3 package and keep your case
folders. No database migration is needed; the new finding types are added
to existing databases when they are opened. **Re-analyse** documents to
apply the new checks.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.0.3.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.0.3.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.0.3 (build 2026-10-22b)`.

---

## Version 1.0.2

**Released:** 2026-10-22 · **Build:** 2026-10-22 · **Database schema:** revision 9 (unchanged)

The second incremental update to 1.0.0. The full change history is in
[`CHANGELOG.md`](CHANGELOG.md).

### What changed

- **Command line: wildcards on Windows.** `analyze` and `triage` now
  expand patterns such as `*.pdf` themselves, so they work in Windows cmd
  and PowerShell as they already did on macOS and Linux. Exhibit prefixes
  in square brackets work in patterns (`"[010]*.pdf"`).
- **GUI: Locked counter.** After a password retry opens a file, it moves
  from Locked to Processed (with its images). The counter is reset at the
  start of each run, and triage now sets it too.

### Upgrading

Replace the application folder with the 1.0.2 package and keep your case
folders. No database migration is needed.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.0.2.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.0.2.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.0.2 (build 2026-10-22)`.

---

## Version 1.0.1

**Released:** 2026-10-21 · **Build:** 2026-10-21 · **Database schema:** revision 9 (unchanged)

The first incremental update to 1.0.0. The full change history is in
[`CHANGELOG.md`](CHANGELOG.md).

### What changed

- **Triage logging.** PyMuPDF's parser messages (for example "corrupt
  object stream") raised during triage are now written to the session log,
  labelled with the file or prior version that produced them, as analysis
  already did. Previously triage kept them off the terminal but did not
  log them.
- **Triage: prior versions of encrypted files.** Triage did not pass the
  password list, or the password that opened a file, to that file's prior
  versions, so a prior version of a password-protected file could not be
  opened: its metadata was missing and its status wrongly read "no
  password list supplied". A prior version is now tried first with the
  password that opened the current version, as analysis already does,
  then with the usual order and the supplied list. **Re-run triage** on
  cases with encrypted files that have prior versions. Analysis was not
  affected.
- **Triage: retry no longer replaces the spreadsheet.** When the
  end-of-run prompt re-triaged encrypted files with a password list, it
  overwrote the triage spreadsheet with only those files, losing every
  other row and the comments sheet. The retry is now merged in: the rows
  for those files (with their prior versions and comments) are updated in
  place and all other rows are kept. **If you used this prompt in 1.0.0,
  re-run triage on the full set**; the earlier spreadsheet was replaced.
- **Triage: comments from encrypted files.** Reviewer comments are now read
  from encrypted files that triage opened; previously none were.
- **Triage: no crash when nothing could be triaged.** A run (or retry) in
  which no file could be triaged no longer stops with an error, and leaves
  any existing spreadsheet unchanged.
- **Guides.** Every guide now states version 1.0.1, build 2026-10-21. Six
  in-app guides wrongly said "Released under the MIT License" on the
  cover; they now state the Apache License, Version 2.0, which is the
  application's license. No licensing terms changed.

### Upgrading

Replace the application folder with the 1.0.1 package and keep your case
folders. No database migration is needed: 1.0.0 databases open in 1.0.1
unchanged, and reports regenerated from them record build 2026-10-21.

### Verifying this release

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.0.1.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.0.1.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.0.1 (build 2026-10-21)`.

The known limitations and planned work listed for 1.0.0 below still apply.

---

## Version 1.0.0

**Released:** 2026-10-21 · **Build:** 2026-10-20 · **Database schema:** revision 9

First frozen release of the PDF Forensics Suite. Changes after this release
are issued as incremental updates (1.0.1, 1.0.2, …), each with its own build
date. The full change history is in [`CHANGELOG.md`](CHANGELOG.md).

### What 1.0 does

- **Detects alteration and concealment:** text overlays (annotations, stacked
  box-and-replace annotations, white boxes with painted text, text over text),
  image overlap, off-page and soft-mask concealment, DPI anomalies, font
  inconsistencies, version anachronism, unapplied redactions, modification
  after signing, and structural problems.
- **Analyses document history:** metadata, creator/producer, XMP and
  timeline checks; incremental updates, with genuine prior versions validated,
  extracted and analysed.
- **Accounts for every file:** each submitted file is recorded as analysed,
  identical copy of another file, encrypted and not opened, failed, or not
  found. Duplicates are noted on every report.
- **Opens encrypted PDFs** with a password list the examiner supplies, and
  records the outcome and the password that opened each file.
- **Reports:** 21 HTML reports, the Visual Overlay Report, relationship
  graphs, triage and Document Risk Overview spreadsheets, and a case index
  with a manifest of every output and its MD5.

### Requirements

Python 3.9 or newer, and the packages in `requirements.txt` (PyMuPDF, pikepdf,
Pillow, networkx, pyvis, openpyxl). See [`README.md`](README.md) for
installation and usage.

### Verifying this release

The release package is accompanied by a `SHA256SUMS.txt` file. To confirm
you have the unaltered release:

```bash
# Windows (PowerShell)
Get-FileHash PDF_Forensics_Suite_v1.0.0.zip -Algorithm SHA256

# macOS / Linux
sha256sum PDF_Forensics_Suite_v1.0.0.zip
```

The value must match the one in `SHA256SUMS.txt`. Running
`python pdf_forensics.py --version` should print `pdf_forensics 1.0.0 (build 2026-10-20)`.

### Known limitations

- Findings are leads to verify, not determinations; confirm each one
  independently before relying on it.
- On OCR-converted documents, tightly spaced OCR text can still produce some
  text-over-text findings. The detector was deliberately not tuned further, to
  avoid missing genuine overwrites.
- Large documents with many overlays take time in the Visual Overlay Report;
  a speed-up is planned for a later version.
- Tables of contents in the Word guides are refreshed in Word (right-click,
  Update Field, Update entire table).

### Planned for later versions

Parallel processing of batches; a faster Visual Overlay Report; an Examiner
Summary report; reassessment of OCR false positives; a producer-fingerprint
corpus; post-OCR edit detection; and optional AI-assisted analysis.
