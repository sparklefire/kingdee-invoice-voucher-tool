"""科目资料加载与校验。

支持格式：.xls（xlrd）、.xlsx/.xlsm（openpyxl）、.csv。
至少需要「科目代码」「科目名称」两列；可选列用于辅助校验。
"""
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd


class ChartOfAccounts:
    """金蝶科目表。"""

    def __init__(self, rows: List[Dict]):
        self._by_code: Dict[str, Dict] = {}
        for row in rows:
            code = str(row.get("科目代码", "")).strip()
            if code:
                self._by_code[code] = row

    @staticmethod
    def load(path: str) -> "ChartOfAccounts":
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"科目资料文件不存在: {path}")
        suffix = p.suffix.lower()
        if suffix == ".xls":
            df = pd.read_excel(p, sheet_name=0, engine="xlrd", dtype=str)
        elif suffix in (".xlsx", ".xlsm"):
            df = pd.read_excel(p, sheet_name=0, engine="openpyxl", dtype=str)
        elif suffix == ".csv":
            df = pd.read_csv(p, dtype=str)
        else:
            raise ValueError(f"不支持的科目资料格式: {suffix}（支持 .xls/.xlsx/.csv）")

        df.columns = [str(c).strip() for c in df.columns]
        if "科目代码" not in df.columns or "科目名称" not in df.columns:
            raise ValueError(
                "科目资料必须包含「科目代码」「科目名称」两列，"
                "当前列: " + ", ".join(df.columns)
            )
        rows = df.where(pd.notna(df), None).to_dict("records")
        return ChartOfAccounts(rows)

    def get(self, code: str) -> Optional[Dict]:
        return self._by_code.get(str(code).strip())

    def name_of(self, code: str) -> Optional[str]:
        row = self.get(code)
        return row.get("科目名称") if row else None

    def validate_accounts(self, codes: Dict[str, str]) -> List[str]:
        """校验科目代码均存在于科目资料中，返回错误列表。"""
        errors = []
        for usage, code in codes.items():
            if not self.get(code):
                errors.append(f"{usage} 科目代码 {code} 在科目资料中不存在")
        return errors

    def __len__(self):
        return len(self._by_code)
