"""Unit tests for SYNAPSE configuration validation and ASGI entrypoint."""

from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from backend.app.core.config import Settings


class TestSynapseConfigValidation(unittest.TestCase):
    """Tests for Settings security validation and CORS origin parsing."""

    def test_production_requires_non_placeholder_secrets(self) -> None:
        with self.assertRaises(ValueError):
            Settings(
                _env_file=None,
                synapse_env="production",
                jwt_secret_key="replace-with-strong-random-jwt-secret",
                fernet_encryption_key="replace-with-32-byte-url-safe-base64-fernet-key",
                local_agent_token="replace-with-shared-local-agent-token",
            )

    def test_development_generates_ephemeral_secrets_when_unset(self) -> None:
        clean_env = {
            k: v
            for k, v in os.environ.items()
            if k
            not in {
                "SYNAPSE_EPHEMERAL_JWT",
                "SYNAPSE_EPHEMERAL_FERNET",
                "SYNAPSE_EPHEMERAL_AGENT_TOKEN",
                "JWT_SECRET_KEY",
                "FERNET_ENCRYPTION_KEY",
                "LOCAL_AGENT_TOKEN",
            }
        }
        with patch.dict(os.environ, clean_env, clear=True):
            settings = Settings(
                _env_file=None,
                synapse_env="development",
                jwt_secret_key="",
                fernet_encryption_key="",
                local_agent_token="",
            )
            self.assertTrue(len(settings.jwt_secret_key) >= 32)
            self.assertTrue(len(settings.fernet_encryption_key) >= 32)
            self.assertTrue(len(settings.local_agent_token) >= 24)

    def test_cors_origins_parses_comma_separated_values(self) -> None:
        settings = Settings(
            _env_file=None,
            allowed_origins="http://localhost:5173, https://app.example.com ,",
        )
        self.assertEqual(
            settings.cors_origins,
            ["http://localhost:5173", "https://app.example.com"],
        )


if __name__ == "__main__":
    unittest.main()
