"""Pytest configuration for Coach Copilot."""

import os

# Keep tests deterministic and offline-friendly.
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("LLM_PROVIDER", "ollama")
