"""Local-only acceptance server using synthetic in-memory data, no external providers.
Run from backend: python scripts/serve_avatar_test.py. Not a production entry point.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
for key, value in {
    "ENVIRONMENT": "development", "MONGODB_URI": "mongodb://127.0.0.1:27999",
    "MONGODB_DB_NAME": "jarvis_avatar_browser", "JWT_SECRET": "avatar-browser-isolated-secret-at-least-32",
    "LLM_API_KEY": "", "LLM_FALLBACK_API_KEYS": "", "OPENROUTER_API_KEY": "",
    "OPENAI_REALTIME_API_KEY": "", "ALLOWED_ORIGINS": "http://127.0.0.1:3013,http://127.0.0.1:3014",
}.items():
    os.environ[key] = value

import uvicorn
import asyncio
from mongomock_motor import AsyncMongoMockClient
import app.database as database
import app.main as main
from app.jarvis.tools.registry import get_tool

# Explicit synthetic latency fixture lets browser tests inspect active desk work.
# The real expense-summary handler and authorization still run on the isolated DB.
if os.environ.get("AVATAR_TEST_DELAY") == "1":
    tool = get_tool("expense.compare_monthly")
    original_handler = tool.handler
    async def delayed_summary(*args, **kwargs):
        await asyncio.sleep(3)
        return await original_handler(*args, **kwargs)
    tool.handler = delayed_summary

async def connect_isolated():
    database.client = AsyncMongoMockClient()
    database.db = database.client["jarvis_avatar_browser"]
    database.is_mock_db = True
    await database.create_indexes()

main.connect_to_mongodb = connect_isolated
if __name__ == "__main__":
    uvicorn.run(main.app, host="127.0.0.1", port=8013)
