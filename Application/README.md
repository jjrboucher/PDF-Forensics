# PDF Forensics Suite

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
![Version](https://img.shields.io/badge/version-1.4.2-informational)
![Python](https://img.shields.io/badge/python-3.9%2B-blue)

A forensic analysis toolkit for PDF documents. The PDF Forensics Suite examines
one or more PDFs for signs of alteration: overlaid or hidden content, reused
images, inconsistent metadata, incremental-update history and more. It scores
what it finds, and produces self-contained HTML reports, relationship graphs,
Excel spreadsheets and a case index to support a digital forensic examination.

It runs as a desktop application with a graphical interface, or headlessly from
the command line for scripted and batch work.

> **The tool points the examiner to where to look; it does not make
> determinations.** Its findings and risk scores are leads to verify, not
> conclusions about authenticity or intent. Every finding should be confirmed
> independently before it is relied upon.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start (graphical interface)](#quick-start-graphical-interface)
- [Command line](#command-line)
- [Reports](#reports)
- [Case folder layout](#case-folder-layout)
- [Working with large batches](#working-with-large-batches)
- [Encrypted PDFs](#encrypted-pdfs)
- [Documentation](#documentation)
- [Forensic handling](#forensic-handling)
- [A caveat about metadata](#a-caveat-about-metadata)
- [If processing is slow](#if-processing-is-slow)
- [Versioning](#versioning)
- [Disclaimer](#disclaimer)
- [License](#license)
- [Author](#author)

## Features

**Alteration and concealment**
- Text overlay detection: annotations placed over page text (including a
  covering box stacked with a replacement-text annotation), white boxes drawn
  over content with new text painted on them, and text drawn over other text.
- Visual Overlay reports, one per document with an index page: each affected
  page shown as layers you can switch on
  and off, from the page as received to the original content underneath, with
  white-box alterations shown step by step. A self-check verifies that the
  layers reproduce the page as received; if they do not, the page is shown as
  received rather than as a possibly misleading reconstruction. White boxes
  that hide nothing (blank paper beneath) are listed in a collapsed group,
  still toggleable, and the index can be sorted by the overlays that hide
  content.
- Image analysis: overlapping and off-page images, soft-mask concealment,
  DPI/resolution anomalies, and cross-document image reuse.
- Metadata edits: fields changed by a later revision (with a warning when no
  modification date changed), Info vs XMP disagreements, and attribution of
  an update to ExifTool when its own update marker matches the file's
  structure (corroborative, not proof: the marker is plain text).
- Non-standard entries: keys that ISO 32000-2 does not define in the
  Catalog, the trailer or a page, which viewers ignore and which can hide
  data, listed with their values and the revision that added them (a
  review flag, not scored).
- Font consistency analysis, unapplied redactions, and PDF version checks:
  versions that do not exist, version declarations that disagree or were
  changed by a later update, and features newer than the version a file
  declares.

**Document history and provenance**
- Metadata, creator/producer and XMP analysis, with timeline anomaly checks.
- Incremental-update (`%%EOF`) analysis, with **prior versions** extracted and
  analysed in their own right. Each candidate is validated first: a linearized
  file's first-page section and fragments that are not usable PDFs are reported
  as such rather than treated as earlier versions.
- Signature coverage (modified after signing) and structural integrity checks.

**Accounting for every file**
- Every submitted file is recorded with its outcome: analysed, identical copy
  of a file already analysed, encrypted and not opened, failed, or not found.
- Byte-identical copies submitted under different names are detected and listed
  (Duplicate Submissions report); every other report notes them so they are not
  mistaken for missed files.
- Password-protected PDFs can be opened with a list of candidate passwords you
  supply (see [Encrypted PDFs](#encrypted-pdfs)).

**Outputs**
- 23 interactive HTML reports (sortable, filterable, exportable to CSV),
  including a Timeline Analysis of every timestamp of every revision of each
  document, normalised to UTC (also as an Excel spreadsheet), and the images
  removed between a document's versions.
- Relationship graphs of reused images across pages and documents (see
  *Relationship graphs* below).
- Excel triage spreadsheet, Document Risk Overview spreadsheet and Timeline
  Analysis spreadsheet, each an Excel table with Review and Examiner notes
  columns, a print layout, and sheets of ready-made views, filtering tips
  and a glossary.
- A **case index**: one landing page linking to every output for the case, with
  a manifest of output files and their MD5 hashes.
- All results stored in a SQLite database for repeatable, auditable review.

**Relationship graphs**
- Graph the whole case, a list of documents (for example the Path column of
  the triage spreadsheet), or one graph per group of documents that share
  images, with an index page that finds any document's group. Images shared
  by many documents (logos, letterheads) can be left out, and the expected
  size is checked before generating, with suggestions for a graph too large
  to read.
- Filters by creation or modification date (in UTC), author, producer,
  creator, PDF version and document, each with counts. Exclusions, filters
  and the images chosen for a report are saved as a view and loaded again,
  and every report made from a graph states the scope, filters and
  exclusions in force.
- Each graph lists what it covers and what it leaves out, with reasons;
  prior versions are drawn with the images removed between versions marked;
  nodes that settle on top of one another are moved apart or badged.
- **Export a graph for sharing** (or `share-graph`): a copy that opens
  without an internet connection, with its full-size images, saved views, a
  README and an MD5/SHA-256 manifest. **Share…** in the graph gives the
  steps, with the paths to copy.

**Large cases**
- Several PDFs processed at once, one process each, largest first, with
  results written in the order the files were selected, so they are the
  same as one at a time. Triage, Visual Overlay reports and graphs run in
  parallel too.

## Requirements

- Python 3.9 or newer
- The packages in [`requirements.txt`](requirements.txt): PyMuPDF, pikepdf,
  Pillow, networkx, pyvis, openpyxl and psutil. psutil lets *Auto* (files
  processed at once) see free memory and how busy the processors are;
  without it, *Auto* uses the most the computer supports and the log says
  so.

## Installation

```bash
git clone https://github.com/jjrboucher/PDF-Forensics.git
cd PDF-Forensics/Application

# (Recommended) create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

pip install -r requirements.txt
```

## Quick start (graphical interface)

```bash
python pdf_forensics.py
```

1. On first launch you are asked to read and acknowledge a short disclaimer.
   The acknowledgement is recorded (date, user, computer and disclaimer
   version) and written to every session log.
2. Enter a case number. All output for the session is organised under it.
3. **Analyse PDFs:** add files with *Add files*, *Add folder* or *From list*,
   optionally choose a *Password list…*, and run the analysis (or run a quick
   triage instead). *Files processed at once* sets how many PDFs are
   processed in parallel (triage, analysis, visual reports and graphs);
   *Auto* suits most computers. The setting is shown on the analysis,
   graphs and reports screens, starts at *Auto* every session, and is
   amber when set to a number; ⓘ beside it explains what *Auto*
   chooses on your computer.
4. **Generate reports and graphs** from the resulting database.
5. Open the **case index** (`{case}_index.html` in the results folder) as the
   starting point for review.

## Command line

Run `python pdf_forensics.py <command> --help` for the full options of any
command. `python pdf_forensics.py --version` prints the version and build.

| Command | Purpose |
|---|---|
| `analyze` | Full forensic analysis of PDFs into a case database |
| `triage` | Fast scan of PDFs into an Excel spreadsheet |
| `report` | Generate HTML reports from a case database |
| `graph` | Generate an image-relationship graph from a case database |
| `share-graph` | Export a graph, or a set of group graphs, for sharing |

```bash
# Full analysis into a case folder (with a case number for the session)
python pdf_forensics.py --case 2026-0001 analyze file1.pdf file2.pdf -o /path/to/case

# Analyse the files named in a text file, trying a list of candidate passwords
python pdf_forensics.py --case 2026-0001 analyze -l selected.txt -p passwords.txt -o /path/to/case

# Also extract and analyse prior versions; analyse 4 files at a time
python pdf_forensics.py --case 2026-0001 analyze -l selected.txt --prior-versions -w 4 -o /path/to/case

# Fast triage to Excel
python pdf_forensics.py --case 2026-0001 triage *.pdf -o triage.xlsx

# List report IDs, then generate all reports (or selected ones) plus the visual report
python pdf_forensics.py report case.db --list
python pdf_forensics.py --case 2026-0001 report case.db --visual -o /path/to/reports
python pdf_forensics.py --case 2026-0001 report case.db -r metadata text_overlay

# Relationship graph (scope: all_placements, cross_page or cross_document)
python pdf_forensics.py --case 2026-0001 graph case.db -s cross_document -o graph.html

# Graph only the documents in a list, one graph per group, leaving out
# images shared by more than 20 documents
python pdf_forensics.py --case 2026-0001 graph case.db -s all_placements -l selected.txt --groups --leave-out-shared-over 20 -o graph.html

# Export a graph (or a group index page) for sharing, with a saved view
python pdf_forensics.py share-graph graph.html --add all_placements_view_2026-12-21.json
```

Wildcards such as `*.pdf` work on every platform: on Windows (cmd and
PowerShell), where the shell does not expand them, the application expands
them itself. Quote a pattern that contains spaces, for example
`"Exhibits\[010]*.pdf"`; square brackets in file names are matched
literally.

Key options:

| Option | Commands | Meaning |
|---|---|---|
| `-l`, `--pdf-list` | analyze, triage, graph | Text file of PDF paths, one per line (graph: only those documents, with their prior versions) |
| `-p`, `--password-list` | analyze, triage | Text file of candidate passwords, one per line |
| `-o` | all | Output folder (analyze, report) or file (triage, graph) |
| `-d`, `--database` | analyze | Database path |
| `--force` | analyze | Re-analyse files already in the database |
| `--no-store-images` | analyze | Do not store image data in the database |
| `--prior-versions` | analyze | Also extract and analyse prior versions (incremental updates) |
| `-w`, `--workers` | analyze, report | Files analysed (or visual reports made) at the same time: `auto` (default) or a number; `1` for one at a time |
| `--no-prior-versions` | triage | Do not add rows for prior versions |
| `-r`, `--reports` | report | Report IDs to generate (default: all) |
| `--visual` | report | Also generate the Visual Overlay reports (one per document, with an index) |
| `-s`, `--scope` | graph | `all_placements`, `cross_page` or `cross_document` |
| `--separate-versions` | graph | Treat prior versions as separate documents |
| `--leave-out-shared-over N` | graph | Leave out images shared by more than N documents |
| `--groups` | graph | One graph per group of documents that share images, with an index page |
| `--show-pages` | graph | A node for every page between document and image (the 1.3.0 layout) |
| `--images-dir` | graph | Folder of extracted images for *Open image in new tab* (default: beside the database) |
| `--add FILE …` | share-graph | Saved views and reports to include |
| `--no-images`, `--no-zip` | share-graph | Do not copy the full-size images; do not zip the package |

## Reports

| Group | Reports |
|---|---|
| Document Overview & Provenance | Encrypted Files · Document Risk Summary · Document Risk Dossier · PDF Metadata · Creator / Producer Analysis · EXIF & GPS Data · Incremental Updates (%%EOF Analysis) · Version Anachronism · Timeline Analysis |
| Manipulation & Alteration | Concealment Overview · Manipulation Detail · Text Overlay Detection · Font Consistency Analysis · Overlap & Concealment Detail · DPI / Resolution Analysis |
| Image Analysis | High-Risk Images · Off-Page Images · Stamp / Signature Reuse Candidates · Images Removed Between Versions |
| Cross-Document & Review | Duplicate Submissions · Cross-Document Image Reuse · Document Comparison Matrix · Document Comments |

Also produced: the **Visual Overlay reports** (an index page linking one
report per document), the **Document Risk Overview**
spreadsheet, the **triage** spreadsheet, relationship **graphs**, and the
**case index**. Each report states the version and build that produced it and
the database it was built from.

## Case folder layout

```
<case folder>/
├── {case}_index.html                 Case index: start here
├── {case}_forensics_{timestamp}.db   Analysis database (one per analysis run)
├── reports/                          HTML reports and spreadsheets
├── graph_reports/                    Relationship graphs
├── extracted_images/                 Images extracted from each document
├── pdf_versions/                     Prior versions recovered from incremental updates
└── logs/                             Session logs (build, acknowledgement, every step)
```

The case index groups outputs by the analysis database they were produced from,
warns when one database's outputs come from more than one build, and offers
*Copy path* for files a browser cannot open (spreadsheets, databases).

## Working with large batches

- **Triage first.** Triage is fast. Review the triage spreadsheet, copy the
  *Path* column for the documents that warrant full analysis into a text file,
  and load it with *From list* (or `-l`). Exhibit-number prefixes such as
  `[010]` in file names are supported throughout.
- **Work on a local copy** of the case folder where possible. Cloud-synced
  folders (e.g. OneDrive) compete with the application for disk access.
- Untick *Store extracted images in database* (or use `--no-store-images`)
  when you do not need image data kept in the database.
- **Several files at once.** *Files processed at once* (`--workers`) runs
  triage, analysis, the Visual Overlay reports and the graphs in parallel,
  one process each. *Auto* uses one process per physical processor core
  (with psutil; otherwise the logical processors less one) and allows
  about 4 GB of memory per process, up to 24; it is decided again at the
  start of each step and chooses fewer when free memory is short (about
  2 GB free per process) or other programs are keeping the processors
  busy, and the log states the number and why. The largest files are started
  first; results are written in the order the files were selected, so they
  are the same as one file at a time (choose *1* to do exactly that).
  Finished results waiting for their turn are kept in memory up to 4 GB (or
  15% of the computer's memory, if less) and on disk beyond that. Triage with
  a password list runs one file at a time. Lower the number if the computer
  runs short of memory, or to leave it free for other work. More processes
  are not always faster: they share the processor's memory bandwidth and
  cache, so each runs slower than one alone.

## Encrypted PDFs

Encrypted PDFs are opened with passwords **you supply**; the tool does not
guess, generate or brute-force passwords, and files are only ever read.

- For each file it tries the empty password first (which opens
  *permissions-only* files), then passwords already found to work in the run,
  then your list in order.
- A prior version recovered from an encrypted file is tried first with the
  password that opened that file, since an earlier version normally shares
  its encryption, and then in the same order as above. This applies in both
  analysis and triage.
- The list is a plain text file, one password per line, read exactly as written
  (leading/trailing spaces and a leading `#` are part of the password). It is
  chosen for each run and is not kept by the application.
- If no list was supplied, or the list did not open a file, the file is set
  aside and the run continues. At the end, the application offers to try a
  password list on just those files. After a triage run, the rows for those
  files (with their prior versions and comments) are updated in the same
  triage spreadsheet, and every other row is kept.
- In triage, the reviewer comments of an encrypted file that was opened are
  extracted with the password that opened it.
- The **Encrypted Files** report lists every encrypted PDF and the password that
  opened it, or that none did. It contains passwords and should be handled with
  the same care as the password list.

## Building an executable

The `build_exe/` folder builds a Windows executable with PyInstaller, so the
application can run on a computer without Python. Run it on Windows, from
the `Application` folder's copy:

- `build_exe\build_windows_onefile.bat` builds a single file,
  `PDF_Forensics_Suite.exe`, in the `Application` folder. It unpacks itself
  on each launch (a few seconds) and keeps its branding settings in a
  `branding.json` beside it.
- `build_exe\build_windows.bat` builds a folder, `PDF_Forensics_Suite\`,
  that starts faster; distribute the whole folder.

Each script makes a temporary virtual environment, installs the
requirements and PyInstaller, builds, prints the version and the SHA-256 of
the executable, and removes everything it created except the result (on a
failure it leaves them in place for troubleshooting). Run the executable
with no arguments for the interface, or with a command (`analyze`, `report`
…) for the command line. Antivirus software sometimes flags unsigned
PyInstaller executables; publishing the hash, or code-signing, helps.

## Documentation

Guides are in [`Documentation/`](Documentation):

| Guide | Audience |
|---|---|
| `00_Getting_Started.docx` | Running an analysis, step by step |
| `01a_Risk_Scoring_Technical.docx` / `01b_Risk_Scoring_Broader.docx` | How risk is scored (technical / plain language) |
| `02a_HTML_Reports_Technical.docx` / `02b_HTML_Reports_Broader.docx` | Every report explained (technical / plain language) |
| `03a_Graph_Reports_Technical.docx` / `03b_Graph_Reports_Broader.docx` | Relationship graphs (technical / plain language) |

A separate **Technical Reference Guide** covers detection logic, false
positives, counter-verification procedures and chain of custody in depth.

## Forensic handling

- **Source files are never modified.** PDFs are opened for reading only;
  prior versions are written as separate files in the case folder.
- **Everything is logged.** Each session log records the version and build,
  the disclaimer acknowledgement, the files processed, password lists used
  (path and MD5, not contents), each file's outcome, and any parser
  warnings PyMuPDF raised while analysing or triaging a file (kept off the
  terminal and labelled with the file they came from).
- **Findings are leads, not conclusions.** Soft indicators are labelled as
  such, and each report section points back to its source data so findings can
  be verified independently. See also [A caveat about metadata](#a-caveat-about-metadata).
- **Reproducibility.** Every output records the build that produced it, and the
  case index records each output's MD5.

## A caveat about metadata

The application reports what is written in the PDF: the dates, application
names, authors, version numbers and other metadata fields recorded in each
version of the document. It cannot know whether those values are true. A
value may be inaccurate for reasons that range from deliberate anti-forensics
(a field edited to mislead) to entirely benign ones, such as a PDF
application or library that writes a field incorrectly, leaves it out of
date, or omits it.

Findings that rest on metadata are therefore leads to examine, not
conclusions. Two common situations produce findings that have an innocent
explanation:

- **A document edited with several applications.** A PDF created with
  application A, edited with application B (producing a second version) and
  edited again with application C (a third version) records a different
  producing application in each version. The application flags the change
  between versions for your attention, and it adds to the document's risk
  score (METADATA_REVISED, and METADATA_MISMATCH where an application updated
  only one of the Info dictionary and the XMP metadata). If the document's
  known history accounts for those applications, the inconsistency has a
  proper explanation.
- **An application that does not write every field.** Some software updates
  one metadata store but not the other, does not update a modification date
  when it saves, or leaves a field out of a later version altogether. Each of
  these can raise a finding for your review (an Info/XMP mismatch, a field
  removed by a later version, a timeline inconsistency) whose cause is how
  the software behaves rather than any attempt to deceive.

Weigh each finding against everything else known about the document: how it
was produced and handled, the software its authors use, its content, and the
other findings. Verify independently anything you rely on; the Technical
Reference Guide describes counter-verification procedures for each artifact.

## If processing is slow

Each session writes a performance log, `logs/performance_{timestamp}.log`,
beside the session log. It records system details (operating system, CPU
count, memory, Python and library versions, and whether the case folder is
on a local or a network drive), the options of each run, and for each file
its size, page and image counts and the time spent in each processing
stage, plus the time taken by each report, spreadsheet and graph.

The performance log contains no case number, file names or paths. Files are
identified only by their MD5 hash, which you can match against the case
index or the database to see which file was slow. If processing takes
longer than expected, the log can be shared with the developer to help find
where to optimise. Review it before sending, as with anything leaving your
case.

Two things commonly slow processing regardless of the application: a case
folder on a network or removable (USB) drive (every image file and
database write goes to the slower device; process to an internal disk and
copy the case folder afterwards), and real-time antivirus scanning of each
new file in the case folder. Storing extracted images in the database also
adds considerably to the time on a slower drive; it is needed only for image
thumbnails in the reports and graph, and the images are written to the
output folder either way.

Prior versions recovered from incremental updates reuse the results of
pages that are unchanged from the submitted file, which saves most of the
time they used to take. Two environment variables control this, set before
starting the application (for example `set PDF_FORENSICS_VERIFY_REUSE=1` in
a Windows command prompt): `PDF_FORENSICS_PAGE_REUSE=0` analyses every page
in full, and `PDF_FORENSICS_VERIFY_REUSE=1` analyses reused pages in full
as well and compares the two. The performance log counts the pages reused,
verified and mismatched; a verification run on your own files confirms
that reuse gives the same results as a full analysis. Verification also
covers form XObjects, which are analysed once per document and reused on
later pages (forms reused, verified and mismatched), the faster paths of
two detectors, and the Visual Overlay reports, which reuse prior versions'
renders for unchanged pages.

Analysis and the Visual Overlay reports run several files at once (see
*Several files at once* under Working with large batches). On a computer
with few cores or little memory, *Auto* chooses fewer processes; if the
computer becomes unresponsive, choose a lower number. The performance log
records the number of processes used (`workers=` in the run's options)
and, for each step, what *Auto* chose and why (machine numbers only).

To confirm that two runs over the same files gave the same results (for
example one file at a time and several at once), compare their databases:
`python tests/compare_databases.py first.db second.db` compares every table
row by row, ignoring only run times and the case folder in paths, and
prints no file contents. The `tests/` folder also holds the application's
automated tests (`python -m unittest discover -s tests -t .`).

## Versioning

This is **version 1.4.2** (build 2026-12-27), a fix release after 1.4.1
(released 2026-12-21): it reports entries that the PDF standard does not
define in the Catalog, trailer or pages. Version 1.4.1 was the feature
release after 1.3.0; version 1.4.0 was not released separately, and its
changes are part of 1.4.1. Version 1.0.0 was the first frozen release. Changes after 1.0 are released
as incremental updates (1.0.1, 1.0.2, …) and new features raise the minor
version (1.1.0); each release has its own build marker.
`python pdf_forensics.py --version` prints the version and build you are
running. See [`RELEASE_NOTES.md`](RELEASE_NOTES.md) for what changed in
this release and [`CHANGELOG.md`](CHANGELOG.md) for the full history.

## Disclaimer

This software is provided free of charge and "as is," without warranty of
any kind, express or implied, including but not limited to warranties of
accuracy, reliability, merchantability, or fitness for a particular purpose.
Every reasonable effort has been made to ensure the software performs
reliably and produces accurate results, but no assurance or guarantee is
given that it is free of errors or that its output is complete or correct.

You assume all risk arising from your use of this software, including but
not limited to any loss of data, corruption of source files, or reliance on
an incorrect or incomplete finding. As with any forensic tool, every finding
produced by this software should be independently verified using a second
method before being relied upon in a report, examination, or proceeding.

Because this software is distributed free of charge, the author accepts no
liability for damages of any kind arising from its use, and no monetary
remedy is available. This disclaimer is in addition to, and does not limit,
the warranty disclaimer and limitation of liability set out in the Apache
License 2.0 under which this software is distributed.

## License

Licensed under the Apache License, Version 2.0. See the [`LICENSE`](LICENSE)
file or <http://www.apache.org/licenses/LICENSE-2.0>, and the
[`NOTICE`](NOTICE) file for attribution.

The accompanying course and Technical Reference Guide are distributed
separately under the Creative Commons Attribution 4.0 International License
(CC BY 4.0).

## Author

- **Author:** Jacques Boucher
- **Email:** jjrboucher@gmail.com
- **Repository:** <https://github.com/jjrboucher/PDF-Forensics/>
