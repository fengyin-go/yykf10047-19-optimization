"""测试隔离：所有后端测试使用临时 SQLite，不污染运行期 runtime/workbench.sqlite3。"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

_TEST_DB = Path(tempfile.mkdtemp(prefix="lab-workbench-test-")) / "workbench.sqlite3"
os.environ.setdefault("WORKBENCH_DB", str(_TEST_DB))
