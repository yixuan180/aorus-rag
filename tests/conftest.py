import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT))
CASES = ROOT / "tests" / "cases"


def load_jsonl(name):
    return [json.loads(x) for x in (CASES / name).read_text(encoding="utf-8").splitlines() if x.strip()]


@pytest.fixture(scope="session")
def guard():
    from aorus_rag.moderation.input_guard import InputGuard
    return InputGuard()


@pytest.fixture(scope="session")
def pipeline():
    from aorus_rag.llm import ExtractiveBackend
    from aorus_rag.pipeline import Pipeline
    return Pipeline(ExtractiveBackend(), audit_path=None)


class ScriptedLLM:
    """Fake LLM that streams a fixed script, token by token (for guard tests)."""
    name = "scripted"
    cfg: dict = {}

    def __init__(self, script: str):
        self.script = script
        self.last_messages = None

    def stream(self, messages, max_tokens=384, temperature=0.0):
        self.last_messages = messages
        for i in range(0, len(self.script), 3):
            yield self.script[i:i + 3]

    def count_tokens(self, text):
        return max(1, len(text) // 2)


@pytest.fixture
def scripted():
    return ScriptedLLM
