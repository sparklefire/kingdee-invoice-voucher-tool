"""配置加载：科目映射与默认输出参数。"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

import yaml

from .matcher import AccountMatcher, MappingConfig, MappingRule


@dataclass
class AccountsConfig:
    payable: str = "2202"      # 应付账款（贷方，进项票）
    expense: str = "6602.08"   # 兜底费用科目（借方，未命中规则时）
    tax: str = "2221"          # 进项税额（借方）


@dataclass
class ToolConfig:
    accounts: AccountsConfig = field(default_factory=AccountsConfig)
    mapping: MappingConfig = field(default_factory=MappingConfig)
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
        mapping_data = data.get("mapping_rules", {}) or {}
        account_default = str(acc.get("expense", "6602.08")).strip()
        mapping_default = str(mapping_data.get("default_account", "")).strip()
        if mapping_default and account_default and mapping_default != account_default:
            raise ValueError(
                "配置冲突：accounts.expense 与 mapping_rules.default_account "
                f"不一致（{account_default} != {mapping_default}），请统一兜底费用科目"
            )
        rules = [
            MappingRule(
                id=str(r.get("id", "")),
                description=str(r.get("description", "")),
                item_keywords=[str(k) for k in (r.get("item_keywords") or [])],
                seller_keywords=[str(k) for k in (r.get("seller_keywords") or [])],
                location=str(r.get("location", "anywhere")).lower(),
                target_account=str(r.get("target_account", "")),
            )
            for r in (mapping_data.get("rules") or [])
        ]
        mapping = MappingConfig(
            rules=rules,
            default_account=mapping_default or account_default,
        )
        return ToolConfig(
            accounts=AccountsConfig(
                payable=str(acc.get("payable", "2202")),
                expense=account_default,
                tax=str(acc.get("tax", "2221")),
            ),
            mapping=mapping,
            voucher_word=str(defaults.get("voucher_word", "记")),
            currency_code=str(defaults.get("currency_code", "RMB")),
            currency_name=str(defaults.get("currency_name", "人民币")),
            maker=str(defaults.get("maker", "Manager")),
            settlement=str(defaults.get("settlement", "*")),
            start_voucher_no=int(defaults.get("start_voucher_no", 1)),
            duplicate_policy=str(defaults.get("duplicate_policy", "warn")).lower(),
        )
