"""
Pytest configuration and isolated development-only environment bootstrap.
Ensures clean CI checkouts without a local .env file can collect and run
unit/integration suites using offline mock/test defaults without modifying
production config validation in app/config.py.
"""
import os

os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("MONGODB_URI", "mongodb://127.0.0.1:27017")
os.environ.setdefault("MONGODB_DB_NAME", "financial_advisor_test")
os.environ.setdefault("JWT_SECRET", "pytest-ci-test-jwt-secret-key-min-32-chars")
os.environ.setdefault("LLM_API_KEY", "")
os.environ.setdefault("LLM_FALLBACK_API_KEYS", "")
os.environ.setdefault("LMSTUDIO_FALLBACK_URL", "")
os.environ.setdefault("OPENROUTER_API_KEY", "")
