from __future__ import annotations

import difflib
import re
from dataclasses import dataclass, field
from typing import Any

from backend.app.documents.parser import ParsedDocument


@dataclass
class ComparisonResult:
    baseline_name: str
    target_name: str
    similarity_ratio: float
    common_statements: list[dict[str, Any]] = field(default_factory=list)
    additions: list[dict[str, Any]] = field(default_factory=list)
    removals: list[dict[str, Any]] = field(default_factory=list)
    contradictions: list[dict[str, Any]] = field(default_factory=list)


class DocumentComparator:
    """Multi-document structural comparison with citations and contradiction detection."""

    NUMBER_KV_RE = re.compile(r"([a-zA-Z][a-zA-Z0-9 _-]{2,32})[:=]\s*([$₹€]?\d+(?:[.,]\d+)?%?)")

    def compare(self, baseline: ParsedDocument, target: ParsedDocument) -> ComparisonResult:
        base_lines = [ln.strip() for ln in baseline.full_text.splitlines() if ln.strip()]
        targ_lines = [ln.strip() for ln in target.full_text.splitlines() if ln.strip()]

        matcher = difflib.SequenceMatcher(None, base_lines, targ_lines)
        similarity = round(matcher.ratio(), 4)

        base_set = set(base_lines)
        targ_set = set(targ_lines)

        common = [
            {"text": ln, "citations": [baseline.filename, target.filename]}
            for ln in base_lines
            if ln in targ_set
        ]
        removals = [
            {"text": ln, "source": baseline.filename}
            for ln in base_lines
            if ln not in targ_set
        ]
        additions = [
            {"text": ln, "source": target.filename}
            for ln in targ_lines
            if ln not in base_set
        ]

        # Numeric key-value contradiction check across documents
        base_kv = self._extract_numeric_claims(base_lines)
        targ_kv = self._extract_numeric_claims(targ_lines)
        contradictions: list[dict[str, Any]] = []
        for key, val_a in base_kv.items():
            if key in targ_kv and targ_kv[key] != val_a:
                contradictions.append(
                    {
                        "topic": key,
                        "baseline_value": val_a,
                        "target_value": targ_kv[key],
                        "citations": [baseline.filename, target.filename],
                    }
                )

        return ComparisonResult(
            baseline_name=baseline.filename,
            target_name=target.filename,
            similarity_ratio=similarity,
            common_statements=common[:50],
            additions=additions[:50],
            removals=removals[:50],
            contradictions=contradictions,
        )

    def _extract_numeric_claims(self, lines: list[str]) -> dict[str, str]:
        claims: dict[str, str] = {}
        for ln in lines:
            for match in self.NUMBER_KV_RE.finditer(ln):
                key = match.group(1).strip().lower()
                val = match.group(2).strip()
                claims[key] = val
        return claims


document_comparator = DocumentComparator()
