from __future__ import annotations

import csv
import io
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from backend.app.documents.ocr import extract_text_from_image_bytes


@dataclass
class DocumentSection:
    label: str
    text: str


@dataclass
class ParsedDocument:
    filename: str
    format: str
    full_text: str
    sections: list[DocumentSection] = field(default_factory=list)
    tables: list[list[list[str]]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)


class DocumentParser:
    """Extracts text, sections, and tables from PDF, DOCX, XLSX, PPTX, CSV, TXT, and Images."""

    IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}

    def parse_bytes(self, filename: str, content: bytes) -> ParsedDocument:
        ext = Path(filename).suffix.lower()

        if ext == ".pdf":
            return self._parse_pdf(filename, content)
        if ext == ".docx":
            return self._parse_docx(filename, content)
        if ext in {".xlsx", ".xlsm"}:
            return self._parse_xlsx(filename, content)
        if ext == ".pptx":
            return self._parse_pptx(filename, content)
        if ext == ".csv":
            return self._parse_csv(filename, content)
        if ext in self.IMAGE_EXTS:
            ocr = extract_text_from_image_bytes(content)
            return ParsedDocument(
                filename=filename,
                format="image_ocr",
                full_text=ocr.text,
                sections=[DocumentSection(label="OCR", text=ocr.text)],
                metadata={"ocr_success": ocr.success, "ocr_error": ocr.error},
            )

        text = content.decode("utf-8", errors="replace")
        return ParsedDocument(
            filename=filename,
            format=ext.lstrip(".") or "text",
            full_text=text,
            sections=[DocumentSection(label="Body", text=text)],
            metadata={"char_count": len(text)},
        )

    def parse_file(self, path: str | Path) -> ParsedDocument:
        p = Path(path)
        return self.parse_bytes(p.name, p.read_bytes())

    @staticmethod
    def _parse_pdf(filename: str, content: bytes) -> ParsedDocument:
        from pypdf import PdfReader

        reader = PdfReader(io.BytesIO(content))
        sections: list[DocumentSection] = []
        for idx, page in enumerate(reader.pages, start=1):
            txt = (page.extract_text() or "").strip()
            sections.append(DocumentSection(label=f"Page {idx}", text=txt))
        full = "\n\n".join(f"[{s.label}]\n{s.text}" for s in sections if s.text)
        return ParsedDocument(
            filename=filename,
            format="pdf",
            full_text=full,
            sections=sections,
            metadata={"page_count": len(reader.pages)},
        )

    @staticmethod
    def _parse_docx(filename: str, content: bytes) -> ParsedDocument:
        from docx import Document

        doc = Document(io.BytesIO(content))
        paragraphs = [p.text.strip() for p in doc.paragraphs if p.text.strip()]
        tables: list[list[list[str]]] = []
        for tbl in doc.tables:
            rows = [[cell.text.strip() for cell in row.cells] for row in tbl.rows]
            tables.append(rows)
        full = "\n".join(paragraphs)
        return ParsedDocument(
            filename=filename,
            format="docx",
            full_text=full,
            sections=[DocumentSection(label="Document", text=full)],
            tables=tables,
            metadata={"paragraph_count": len(paragraphs), "table_count": len(tables)},
        )

    @staticmethod
    def _parse_xlsx(filename: str, content: bytes) -> ParsedDocument:
        from openpyxl import load_workbook

        wb = load_workbook(io.BytesIO(content), data_only=True)
        sections: list[DocumentSection] = []
        tables: list[list[list[str]]] = []
        for sheet_name in wb.sheetnames:
            ws = wb[sheet_name]
            rows = [["" if cell is None else str(cell) for cell in row] for row in ws.iter_rows(values_only=True)]
            tables.append(rows)
            sheet_txt = "\n".join(" | ".join(r) for r in rows if any(c.strip() for c in r))
            sections.append(DocumentSection(label=f"Sheet: {sheet_name}", text=sheet_txt))
        full = "\n\n".join(f"[{s.label}]\n{s.text}" for s in sections if s.text)
        return ParsedDocument(
            filename=filename,
            format="xlsx",
            full_text=full,
            sections=sections,
            tables=tables,
            metadata={"sheet_count": len(wb.sheetnames)},
        )

    @staticmethod
    def _parse_pptx(filename: str, content: bytes) -> ParsedDocument:
        from pptx import Presentation

        prs = Presentation(io.BytesIO(content))
        sections: list[DocumentSection] = []
        tables: list[list[list[str]]] = []
        for idx, slide in enumerate(prs.slides, start=1):
            parts: list[str] = []
            for shape in slide.shapes:
                if getattr(shape, "has_text_frame", False) and shape.text_frame:
                    parts.append(shape.text_frame.text.strip())
                if getattr(shape, "has_table", False) and shape.table:
                    rows = [[cell.text.strip() for cell in r.cells] for r in shape.table.rows]
                    tables.append(rows)
            sections.append(DocumentSection(label=f"Slide {idx}", text="\n".join(p for p in parts if p)))
        full = "\n\n".join(f"[{s.label}]\n{s.text}" for s in sections if s.text)
        return ParsedDocument(
            filename=filename,
            format="pptx",
            full_text=full,
            sections=sections,
            tables=tables,
            metadata={"slide_count": len(prs.slides)},
        )

    @staticmethod
    def _parse_csv(filename: str, content: bytes) -> ParsedDocument:
        text = content.decode("utf-8", errors="replace")
        rows = list(csv.reader(io.StringIO(text)))
        return ParsedDocument(
            filename=filename,
            format="csv",
            full_text=text,
            sections=[DocumentSection(label="CSV", text=text)],
            tables=[rows],
            metadata={"row_count": len(rows)},
        )


document_parser = DocumentParser()
