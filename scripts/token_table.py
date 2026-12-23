"""Tokens with and without Meko: what a model reads to explain the same decision (`payee_sentinel/tokens.py`).

    python scripts/token_table.py --groq       # gpt-oss-120b on Groq: one real explanation per decision and condition
    python scripts/token_table.py              # Claude: token counts only (Anthropic's token-counting endpoint)
    python scripts/token_table.py --run        # Claude: plus one real explanation per decision, with Meko and without

--groq needs GROQ_API_KEY (a free key) and Claude needs ANTHROPIC_API_KEY, in .env or in the environment; each stops
without its key. Writes docs/TOKENS.md.
"""
from __future__ import annotations

from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from payee_sentinel.tokens import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
