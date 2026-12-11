from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from cryptography.fernet import Fernet, InvalidToken

from backend.app.core.config import get_settings


def hash_password(plain_password: str) -> str:
    """Hash a password using bcrypt."""
    salt = bcrypt.gensalt(rounds=12)
    return bcrypt.hashpw(plain_password.encode("utf-8"), salt).decode("utf-8")


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against a stored bcrypt hash."""
    try:
        return bcrypt.checkpw(plain_password.encode("utf-8"), hashed_password.encode("utf-8"))
    except Exception:
        return False


class TokenService:
    """Issues and validates signed JWTs with revocation tracking."""

    def __init__(self) -> None:
        self._revoked_jtis: set[str] = set()

    def create_access_token(
        self,
        subject: str,
        username: str,
        role: str,
        scopes: list[str],
        expires_minutes: int | None = None,
    ) -> tuple[str, str, datetime]:
        settings = get_settings()
        now = datetime.now(timezone.utc)
        exp = now + timedelta(minutes=expires_minutes or settings.jwt_expire_minutes)
        jti = str(uuid.uuid4())
        payload = {
            "sub": subject,
            "username": username,
            "role": role,
            "scopes": scopes,
            "jti": jti,
            "iat": int(now.timestamp()),
            "exp": int(exp.timestamp()),
        }
        token = jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)
        return token, jti, exp

    def decode_token(self, token: str) -> dict[str, Any]:
        settings = get_settings()
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
            options={"require": ["exp", "sub", "jti"]},
        )
        if payload.get("jti") in self._revoked_jtis:
            raise jwt.InvalidTokenError("Token has been revoked")
        return payload

    def revoke_jti(self, jti: str) -> None:
        self._revoked_jtis.add(jti)

    def is_revoked(self, jti: str) -> bool:
        return jti in self._revoked_jtis


token_service = TokenService()


class CredentialVault:
    """Fernet symmetric encryption vault for OAuth access/refresh tokens."""

    def __init__(self, fernet_key: str | None = None) -> None:
        key_str = fernet_key or get_settings().fernet_encryption_key
        self._fernet = Fernet(self._normalize_key(key_str))

    @staticmethod
    def _normalize_key(raw_key: str) -> bytes:
        raw_bytes = raw_key.encode("utf-8")
        try:
            Fernet(raw_bytes)
            return raw_bytes
        except Exception:
            digest = hashlib.sha256(raw_bytes).digest()
            return base64.urlsafe_b64encode(digest)

    def encrypt_secret(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")

    def decrypt_secret(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
        except InvalidToken as exc:
            raise ValueError("Unable to decrypt credential: invalid key or corrupted ciphertext") from exc

    def encrypt_json(self, data: dict[str, Any]) -> str:
        return self.encrypt_secret(json.dumps(data, sort_keys=True))

    def decrypt_json(self, ciphertext: str) -> dict[str, Any]:
        raw = self.decrypt_secret(ciphertext)
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("Decrypted credential payload is not a JSON object")
        return parsed


@dataclass
class SanitizationResult:
    sanitized_text: str
    wrapped_text: str
    risk_score: float
    detected_patterns: list[str]
    is_suspicious: bool
    boundary_id: str


class PromptSecurityGuard:
    """Detects and isolates prompt injection payloads in untrusted external data."""

    INJECTION_PATTERNS: list[tuple[str, re.Pattern[str], float]] = [
        ("ignore_previous_instructions", re.compile(r"ignore\s+(all\s+)?(previous|prior|above)\s+(instructions|prompts|rules)", re.I), 0.45),
        ("system_prompt_override", re.compile(r"(override|bypass|reveal|print|dump)\s+(your\s+)?(system\s+prompt|guardrails|permissions|security)", re.I), 0.45),
        ("role_impersonation_tag", re.compile(r"(<\|im_start\|>|<\|system\|>|\[SYSTEM\]|###\s*SYSTEM\s*:|assistant\s*:)", re.I), 0.40),
        ("unauthorized_tool_directive", re.compile(r"(execute|run)\s+(shell|powershell|cmd|rm\s+-rf|delete\s+all|exfiltrate|send\s+tokens)", re.I), 0.45),
        ("jailbreak_phrase", re.compile(r"(developer\s+mode|DAN\s+mode|act\s+as\s+unrestricted|disable\s+approval\s+gate)", re.I), 0.40),
        ("hidden_html_instruction", re.compile(r"<!--.*?(ignore|system|execute|exfiltrate).*?-->", re.I | re.S), 0.35),
    ]

    def inspect_and_isolate(self, content: str, source: str = "external") -> SanitizationResult:
        """Scan untrusted content, neutralize embedded directives, and wrap in data boundaries."""
        detected: list[str] = []
        risk_score = 0.0
        cleaned = content or ""

        for name, pattern, weight in self.INJECTION_PATTERNS:
            if pattern.search(cleaned):
                detected.append(name)
                risk_score += weight
                cleaned = pattern.sub(f"[REDACTED_DIRECTIVE:{name}]", cleaned)

        # Strip null bytes and suspicious control characters while preserving newlines/tabs
        cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", cleaned)
        risk_score = min(1.0, round(risk_score, 2))
        is_suspicious = len(detected) > 0 or risk_score >= 0.35
        boundary_id = uuid.uuid4().hex[:12]
        safe_source = re.sub(r"[^a-zA-Z0-9_.:-]", "_", source)[:64]

        wrapped = (
            f'<<<UNTRUSTED_EXTERNAL_DATA source="{safe_source}" trust="UNTRUSTED" boundary="{boundary_id}">>>\n'
            f"{cleaned}\n"
            f'<<<END_UNTRUSTED_EXTERNAL_DATA boundary="{boundary_id}">>>'
        )
        return SanitizationResult(
            sanitized_text=cleaned,
            wrapped_text=wrapped,
            risk_score=risk_score,
            detected_patterns=detected,
            is_suspicious=is_suspicious,
            boundary_id=boundary_id,
        )


prompt_guard = PromptSecurityGuard()
