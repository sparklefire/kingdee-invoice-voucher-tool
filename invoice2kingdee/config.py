"""配置加载：科目映射与默认输出参数。"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml


@dataclass
class AccountsConfig:
    receivable: str = "1122"   # 应收账款（借方）
    revenue: str = "6001"      # 主营业务收入（贷方）
    tax: str = "2221.17"       # 销项税额（贷方）


@dataclass
class ToolConfig:
    accounts: AccountsConfig = field(default_factory=AccountsConfig)
    voucher_word: str = "记"       # 凭证字
    currency_code: str = "RMB"     # 币别代码
    currency_name: str = "人民币"   # 币别名称
    maker: str = "Manager"         # 制单人
    settlement: str = "*"          # 结算方式
    start_voucher_no: int = 1      # 起始凭证号
    duplicate_policy: str = "warn" # 重复发票策略：warn/skip/error

    @staticmethod
    def load(path: Optional[str] = None) -> "ToolConfig":
        if path is None:
            return ToolConfig()
        p = Path(path)
        if not p.exists():
            raise FileNotFoundError(f"配置文件不存在: {path}")
        with open(p, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
        acc = data.get("accounts", {}) or {}
        defaults = data.get("defaults", {}) or {}
        return ToolConfig(
            accounts=AccountsConfig(
                receivable=str(acc.get("receivable", "1122")),
                revenue=str(acc.get("revenue", "6001")),
                tax=str(acc.get("tax", "2221.17")),
            ),
            voucher_word=str(defaults.get("voucher_word", "记")),
            currency_code=str(defaults.get("currency_code", "RMB")),
            currency_name=str(defaults.get("currency_name", "人民币")),
            maker=str(defaults.get("maker", "Manager")),
            settlement=str(defaults.get("settlement", "*")),
            start_voucher_no=int(defaults.get("start_voucher_no", 1)),
            duplicate_policy=str(defaults.get("duplicate_policy", "warn")).lower(),
        )
