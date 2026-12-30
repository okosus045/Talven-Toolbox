# PaperArrange 0.2.0
Native Rust GUI and CLI for locally arranging trusted static PDF pages by number: merge, reorder, descending ranges, repetitions. No rendering, extraction, execution of PDF actions, viewer launch, network, or original modifications.
[Русский README](README.ru.md)

    cargo run --release -- gui
    cargo run --release -- inspect first.pdf
    cargo run --release -- preview --part first.pdf 3,1,5-2 --part second.pdf all
    cargo run --release -- merge --part first.pdf 3,1 --part second.pdf all --output arranged.pdf --apply
    cargo test --no-default-features

GUI: add parts, move up/down, remove, edit page specification, validate + preview, review page order, export validated snapshot to explicit new filename. CLI merge requires --apply. Existing files are never overwritten; failed write can leave a partial newly created file. The report/preview contains part and page numbers, not actual pages or data. No content is visually rendered.

Lopdf 0.36 parsing runs in a separate local process with timeout (1–90 seconds), cancellation, Unix CPU/address-space bounds; no total Windows memory limit. Up to 16 parts, 16 MiB per file, 48 MiB total, 500 pages per input/output, 64 MiB bounded new PDF, 100,000 graph/copy operations and depth128. Conservative refusal of encryption and incremental/hybrid xref markers (including escaped names; may falsely reject), annotations, actions, forms, names/outline trees, attachments, external-file streams, permissions and optional-content structures. Checks declared page tree/page count, parent refs, dimensions and known static structures; lopdf is not a strict conformance validator and can tolerate malformed syntax. Compressed structural streams may be decoded internally, not rendered page streams. Isolated process is not a full sandbox.

Fresh catalog and page tree, copy selected visual properties/resources/contents, resolve inherited geometry/resources, no original document metadata/bookmarks. Output is reloaded and checked for expected page count and static graph before export. Visual fidelity unverified; unsupported cases can be refused. Output may retain unused/shared resources associated with omitted pages. Not a security or privacy sanitizer, not an assurance of absent malware; use only trusted PDFs you may edit and check the final file before sharing.

Linux synthetic fixtures and real CLI checked, GUI compilation checked; Windows and visual GUI execution unverified. MIT.

**Native 0.2.0 migration**: the prior Python 0.1.0 implementation remains available for rollback. The new build does not use Python at runtime. Windows runtime and visual GUI testing remain unverified.

[Native 0.2.0 source archive](PaperArrange-0.2.0-native-source.zip)
