from __future__ import annotations

import hashlib
import shutil
from collections import defaultdict
from pathlib import Path
from typing import Any

from PIL import Image


class LocalFileManager:
    """Safe Windows file search, extraction, OCR, duplicate scan, and approval-gated organization."""

    EXCLUDED_SEGMENTS = {".git", "node_modules", ".venv", "__pycache__", ".ssh", ".gnupg"}
    TEXT_EXTS = {".txt", ".md", ".py", ".ts", ".tsx", ".json", ".yaml", ".yml", ".csv", ".log"}

    def __init__(self, default_roots: list[Path] | None = None) -> None:
        home = Path.home()
        self.default_roots = default_roots or [
            p for p in [home / "Documents", home / "Downloads", home / "Desktop", Path.cwd()] if p.exists()
        ]
        self._watchdog_events: list[dict[str, str]] = []
        self._observer: Any = None

    def start_watchdog(self, paths: list[str] | None = None) -> bool:
        try:
            from watchdog.events import FileSystemEventHandler
            from watchdog.observers import Observer

            events_buf = self._watchdog_events

            class _Handler(FileSystemEventHandler):
                def on_any_event(self, event: Any) -> None:
                    if not event.is_directory:
                        events_buf.append({"event_type": event.event_type, "path": str(event.src_path)})
                        if len(events_buf) > 100:
                            del events_buf[:-100]

            observer = Observer()
            targets = [Path(p) for p in paths] if paths else self.default_roots[:2]
            scheduled = 0
            for t in targets:
                if t.exists() and t.is_dir():
                    observer.schedule(_Handler(), str(t), recursive=False)
                    scheduled += 1
            if scheduled > 0:
                observer.start()
                self._observer = observer
                return True
        except Exception:
            pass
        return False

    def stop_watchdog(self) -> None:
        if self._observer is not None:
            try:
                self._observer.stop()
                self._observer.join(timeout=2)
            except Exception:
                pass
            self._observer = None

    def recent_watchdog_events(self) -> list[dict[str, str]]:
        return list(self._watchdog_events[-30:])

    def _is_excluded(self, path: Path) -> bool:
        return any(part in self.EXCLUDED_SEGMENTS for part in path.parts)

    def search(self, query: str = "", directory: str | None = None, limit: int = 30, search_content: bool = True) -> list[dict[str, Any]]:
        roots = [Path(directory)] if directory else self.default_roots
        q = query.lower().strip()
        matches: list[dict[str, Any]] = []

        for root in roots:
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if len(matches) >= limit:
                    return matches
                if self._is_excluded(path) or not path.is_file():
                    continue
                name_match = not q or q in path.name.lower()
                content_match = False
                if not name_match and search_content and q and path.suffix.lower() in self.TEXT_EXTS and path.stat().st_size < 512_000:
                    try:
                        text = path.read_text(encoding="utf-8", errors="ignore").lower()
                        content_match = q in text
                    except Exception:
                        pass
                if name_match or content_match:
                    stat = path.stat()
                    matches.append(
                        {
                            "name": path.name,
                            "path": str(path),
                            "size_bytes": stat.st_size,
                            "extension": path.suffix.lower(),
                            "modified_ts": stat.st_mtime,
                            "match_type": "name" if name_match else "content",
                        }
                    )
        return matches

    def extract_text(self, file_path: str) -> dict[str, Any]:
        p = Path(file_path)
        if not p.exists() or not p.is_file():
            return {"error": f"File not found: {file_path}"}
        ext = p.suffix.lower()
        try:
            if ext == ".pdf":
                from pypdf import PdfReader

                reader = PdfReader(str(p))
                text = "\n".join((pg.extract_text() or "") for pg in reader.pages)
                return {"path": str(p), "format": "pdf", "text": text}
            if ext == ".docx":
                from docx import Document

                doc = Document(str(p))
                return {"path": str(p), "format": "docx", "text": "\n".join(par.text for par in doc.paragraphs)}
            if ext in {".xlsx", ".xlsm"}:
                from openpyxl import load_workbook

                wb = load_workbook(str(p), data_only=True)
                lines = []
                for name in wb.sheetnames:
                    for row in wb[name].iter_rows(values_only=True):
                        lines.append(" | ".join("" if c is None else str(c) for c in row))
                return {"path": str(p), "format": "xlsx", "text": "\n".join(lines)}
            if ext in {".png", ".jpg", ".jpeg", ".bmp", ".tiff"}:
                import pytesseract

                text = pytesseract.image_to_string(Image.open(p))
                return {"path": str(p), "format": "ocr", "text": text}
            return {"path": str(p), "format": ext.lstrip(".") or "text", "text": p.read_text(encoding="utf-8", errors="replace")}
        except Exception as exc:
            return {"path": str(p), "error": str(exc)}

    def find_duplicates(self, directory: str) -> list[list[str]]:
        root = Path(directory)
        if not root.exists():
            return []
        hashes: dict[str, list[str]] = defaultdict(list)
        for p in root.iterdir():
            if p.is_file() and p.stat().st_size < 50_000_000:
                digest = hashlib.sha256(p.read_bytes()).hexdigest()
                hashes[digest].append(str(p))
        return [paths for paths in hashes.values() if len(paths) > 1]

    def organize_directory(self, directory: str, approved: bool = False) -> dict[str, Any]:
        """Plan or execute file organization by category; moves strictly require approved=True."""
        root = Path(directory)
        if not root.exists() or not root.is_dir():
            return {"error": f"Directory not found: {directory}"}

        category_map = {
            ".pdf": "Documents",
            ".docx": "Documents",
            ".xlsx": "Spreadsheets",
            ".csv": "Spreadsheets",
            ".txt": "Documents",
            ".png": "Images",
            ".jpg": "Images",
            ".jpeg": "Images",
            ".zip": "Archives",
            ".exe": "Installers",
            ".msi": "Installers",
        }
        planned_moves: list[dict[str, str]] = []
        for p in root.iterdir():
            if p.is_file():
                folder = category_map.get(p.suffix.lower(), "Other")
                planned_moves.append({"src": str(p), "dst": str(root / folder / p.name), "category": folder})

        if not approved:
            return {
                "ok": False,
                "requires_approval": True,
                "planned_moves": planned_moves,
                "message": "Approval required before moving local files.",
            }

        moved: list[dict[str, str]] = []
        for item in planned_moves:
            dst = Path(item["dst"])
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(item["src"], str(dst))
            moved.append(item)
        return {"ok": True, "moved_count": len(moved), "moved": moved}


file_manager = LocalFileManager()
