# Changelog: PDF Structure Explorer

All notable changes to PDF Structure Explorer and its guide, *Inside a PDF*, are recorded here. The explorer and the guide are versioned separately: the explorer as v1.x, the guide by edition.

## 1.1 - 2026-12-29

Explorer v1.1, with guide edition 1.1.

### Added

- **Detection of non-standard dictionary keys.** The explorer now checks the keys in these dictionaries against the keys that ISO 32000-1 and ISO 32000-2 define for each:
  - the trailer, or a cross-reference stream acting as the trailer;
  - the document catalog;
  - page tree nodes;
  - page objects;
  - the information dictionary.

  Each extra key is listed as a child of its dictionary in the Components pane, with its exact bytes highlighted in the raw data. Keys inside object streams are highlighted in the stream's decoded data.
- **Classification of extra keys**, following Annex E of ISO 32000-2:
  - **Not defined in ISO 32000:** no meaning in the standard and no developer prefix (for example `/Secretive (CYBER SECURITY)` in a catalog). Marked with a warning icon, highlighted by default when a file opens, and the parent dictionary also shows a warning icon.
  - **Developer-specific:** a prefix of up to four characters followed by `_` or `:` (second-class names, for example `/AAPL:Keywords`). Marked with a new tag icon.
  - **Private:** names starting with `XX` (third-class names). Marked with the tag icon.
  - **Custom entry:** any extra key in the information dictionary, which the standard permits. Marked with the tag icon.
- **Details for extra keys:**
  - the key, the dictionary it's in (with a link to it) and its decoded value;
  - a link to the object when the value is a reference;
  - an explanation of its class and why viewers don't display it;
  - a note when the key is standard in a different dictionary (for example `/Producer` in the catalog);
  - a note on keys commonly written by specific software (`/PTEX.…` from pdfTeX, `/DocChecksum` from some older Adobe software).
- **Glossary entry "Non-standard dictionary key"**, citing Annex E (ISO 32000-1 page 673). It counts undefined keys separately from permitted extension keys. The information dictionary entry now counts custom entries.
- **Printable summary:** every undefined key is listed under **Checks**, with its dictionary and value.
- **Guide, edition 1.1:**
  - new section in chapter 2, *Keys the standard doesn't define*, with a Forensic note and a Try it exercise;
  - note on custom information dictionary entries in chapter 9;
  - new row in the anomalies table (chapter 11) for keys not defined in ISO 32000;
  - Annex E (*Extending PDF: classes of names*) and Annex I (*PDF versions and compatibility*) added to the clause table;
  - the PDF Names list added to the sources;
  - new *Edition history* section.

### Changed

- **Anomalies sample:** its catalog now contains an undefined key, `/Secretive (CYBER SECURITY)`. The sample's description and its Try it exercise in the guide list it.
- **This guide (PDF edition) sample:** rebuilt from guide edition 1.1 (32 pages, previously 30). Its information dictionary has a custom `/Edition (1.1)` entry, used in the new Try it exercise.
- **"Learn more in the guide"** on a non-standard key opens the new section in chapter 2.
- **README.md:** new *Non-standard keys* section, updated icon descriptions, and updated descriptions of the guide and samples.
- **SHA256SUMS.txt:** regenerated for the new files.

### Known limitations

- Other dictionaries, such as fonts, annotations, resources and XObjects, aren't checked for non-standard keys yet.
- Custom properties in XMP metadata aren't flagged. XMP is extensible by design, so custom namespaces are expected.
- The key lists cover ISO 32000-1 and ISO 32000-2. A key defined only in PDF 2.0 isn't flagged when it appears in a PDF 1.x file.

### Files

| File | SHA-256 |
|---|---|
| `pdf-structure-explorer.html` | `f78fd209830720b435e28ac36181d7a8ec8ab436b6820d37bc20586e648a87c6` |
| `Inside-a-PDF-guide.pdf` | `cccb711028b6fa99fbb448641b91c11240c04f6fede5187058507edcf90edbe8` |

## 1.0 - 2026-11-04

First release: explorer v1.0, with guide edition 1.

### Added

- **Components pane:** the file's structure, grouped into file structure, document and metadata, pages, resources, other objects, and objects replaced or deleted in later revisions. Each component has a checkbox and a colour.
- **Page view:** pages rendered with pdf.js, with an outline around each selected component that has a position on the page.
- **Raw data pane:** Text, Hex and Decoded views, with selected components highlighted in their colours, and details for the selected component (byte range, ISO 32000 citation, references, checks).
- **Revision switcher:** shows the document as it was at each incremental update.
- **Comparison of the information dictionary with XMP metadata**, including which source the date rule favours.
- **Glossary** of the components found in the open file, with citations matched to the file's PDF version and links to the Arlington PDF Model.
- **The guide *Inside a PDF: a structural guide for digital forensic examiners*,** in the app, in a new tab, and as a PDF edition.
- **Eight teaching samples** with Try it exercises: Incremental update, Object streams, Linearized, Encrypted, Signed, Attachment and actions, Anomalies, and the guide's PDF edition.
- **Exports:** an interactive report (the explorer with the PDF built in) and a printable summary.

### Files

| File | SHA-256 |
|---|---|
| `pdf-structure-explorer.html` | `aa2fcf9b90f3fae9b185b53c902d8c4eaf39c8add1480ba778e469b78b3c5822` |
| `Inside-a-PDF-guide.pdf` | `a0ee6bc99a087480a79ecf72947ae0bdc85fea1a64e0004eb223d227938ffec1` |
