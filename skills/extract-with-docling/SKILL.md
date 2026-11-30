---
name: extract-with-docling
description: Use the local Docling CLI to recover text, reading order and tables from a difficult PDF, scan or office document. Use when a document reader loses columns, the user requests OCR or structured table data, or the user asks for Docling.
---

# Extract a document with Docling

Start with the local source file. Find out which pages, fields or tables the user needs. If a regular document reader already preserves them, use that result unless the user asked for Docling.

1. Check `docling --version` in the shell that will run the conversion. If it is missing and the user wants Docling, follow [Playbook tools](../../tools/tools.md#tools-for-skills-and-documents). The first PDF conversion can download model weights. The local pipeline processes the document on the user's computer.
2. Choose a fresh output directory so existing exports keep their names and contents. For readable text, run `docling --to md --output "./extracted" "./input.pdf"`. For tables and page references, use `--to json`. For a scanned page, enable OCR with `--ocr`. Use `--no-ocr` when checking a PDF with a reliable text layer.
3. For a table, inspect the JSON cells, row and column positions, merged headers and page references. Compare the values and units you will quote with the rendered source page. For scanned text, check uncertain characters against the page. Report any unreadable cells and cite the source page when available.

Use a remote document service only if the user chose that destination for this file. [Docling CLI reference](https://docling-project.github.io/docling/reference/cli/)
