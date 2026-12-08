"""把已登记的音频素材补进音频台账（S5·AST-10）。

可重复执行：已有台账条目的素材直接跳过，只补缺条目的那些，并在最后打印结果。

    uv run python scripts/backfill_audio_ledger.py
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from app.domains.audio import ledger_sync  # noqa: E402
from app.infrastructure.db import session_scope  # noqa: E402


def main() -> int:
    with session_scope() as db:
        result = ledger_sync.backfill(db)
    print(f"已补录音频台账条目 {result['created']} 条")
    for code in result["codes"]:
        print(f"  - {code}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
