"""凭证生成与金蝶 KIS Excel 输出。

输出字段对齐 KIS旗舰版.xlsx 模板（36 列）。
处理进项发票（企业作为购买方收到的发票），一张发票 = 一条凭证；分录：
  借：费用/资产科目（按 mapping_rules 规则匹配，如差旅费、招待费、办公费）
  借：应交税费——进项税额
  贷：应付账款
"""
import datetime as dt
import re
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from openpyxl import Workbook
from openpyxl.styles import Font

from .chart import ChartOfAccounts
from .config import ToolConfig
from .matcher import AccountMatcher
from .models import Invoice

# KIS旗舰版.xlsx 模板 36 列（顺序与模板一致）
COLUMNS = [
    "凭证日期", "会计年度", "会计期间", "凭证字", "凭证号", "科目代码", "科目名称",
    "币别代码", "币别名称", "原币金额", "借方", "贷方", "制单", "审核", "核准",
    "出纳", "经办", "结算方式", "结算号", "凭证摘要", "数量", "数量单位", "单价",
    "参考信息", "业务日期", "往来业务编号", "附件数", "序号", "系统模块", "业务描述",
    "汇率", "分录序号", "核算项目", "过账", "机制凭证", "现金流量",
]


class ValidationError(Exception):
    """凭证生成校验失败。"""


def _safe_filename(name: str) -> str:
    """购买方名称转安全文件名。"""
    name = re.sub(r'[\\/:*?"<>|\r\n]+', "_", name).strip()
    return name or "未知购买方"


def build_voucher_rows(inv: Invoice, voucher_no: int, chart: ChartOfAccounts,
                       cfg: ToolConfig) -> List[Dict]:
    """为一张进项发票生成三行分录数据（未写入 Excel 前的中间结构）。

    分录序号在单张发票内从 0 开始连续编号。凭证号由调用方统一分配，
    同一发票编号的多个文件应传入相同凭证号。
    借方费用科目由 mapping_rules 规则引擎按发票项目与销售方地域匹配。
    """
    date = inv.invoice_date or dt.date.today().isoformat()
    year, month = int(date[:4]), int(date[5:7])
    summary = inv.summary()
    ref = f"{inv.invoice_type} {inv.invoice_number}".strip() if inv.invoice_type else (inv.invoice_number or "")

    # 借方费用科目：按规则匹配，未命中用兜底科目
    matcher = AccountMatcher(cfg.mapping)
    expense_account = matcher.match(inv.items, inv.buyer_name, inv.seller_name)
    if not expense_account:
        raise ValidationError(
            f"未配置 mapping_rules 且无兜底科目，无法确定借方费用科目（来源文件: {inv.source_file}）"
        )

    accounts = [
        # (科目代码, 借方, 贷方, 摘要)
        (expense_account, inv.amount, 0, summary),      # 借：费用/资产（不含税金额）
        (cfg.accounts.tax, inv.tax, 0, summary),        # 借：进项税额
        (cfg.accounts.payable, 0, inv.total, summary),  # 贷：应付账款（价税合计）
    ]
    rows = []
    for idx, (code, debit, credit, summ) in enumerate(accounts):
        acct_name = chart.name_of(code)
        if acct_name is None:
            raise ValidationError(
                f"科目代码 {code} 在科目资料中不存在（来源文件: {inv.source_file}）"
            )
        rows.append({
            "凭证日期": date,
            "会计年度": year,
            "会计期间": month,
            "凭证字": cfg.voucher_word,
            "凭证号": voucher_no,
            "科目代码": code,
            "科目名称": acct_name,
            "币别代码": cfg.currency_code,
            "币别名称": cfg.currency_name,
            "原币金额": round((debit or 0) + (credit or 0), 2),
            "借方": round(debit or 0, 2),
            "贷方": round(credit or 0, 2),
            "制单": cfg.maker,
            "审核": "NONE",
            "核准": "NONE",
            "出纳": "NONE",
            "经办": "正常",
            "结算方式": cfg.settlement,
            "结算号": "",
            "凭证摘要": summ,
            "数量": 0,
            "数量单位": "*",
            "单价": 0,
            "参考信息": ref,
            "业务日期": date,
            "往来业务编号": "",
            "附件数": 0,
            "序号": "",
            "系统模块": "",
            "业务描述": "",
            "汇率": 1,
            "分录序号": idx,
            "核算项目": None,
            "过账": 0,
            "机制凭证": "",
            "现金流量": "",
        })
    return rows


def validate_voucher(rows: List[Dict], inv: Invoice) -> List[str]:
    """校验一张凭证的分录：借贷平衡、科目方向、金额一致性。"""
    errors = []
    debit_total = round(sum(r["借方"] for r in rows), 2)
    credit_total = round(sum(r["贷方"] for r in rows), 2)
    if abs(debit_total - credit_total) >= 0.01:
        errors.append(
            f"{inv.source_file}: 借贷不平衡（借方 {debit_total}，贷方 {credit_total}）"
        )
    if not inv.balance_ok():
        errors.append(
            f"{inv.source_file}: 价税合计({inv.total}) != 金额({inv.amount}) + 税额({inv.tax})"
        )
    for r in rows:
        if r["借方"] and r["贷方"]:
            errors.append(f"{inv.source_file}: 同一行同时出现借贷方（科目 {r['科目代码']}）")
    return errors


def group_by_buyer(invoices: List[Invoice]) -> Dict[str, List[Invoice]]:
    """按购买方分组，保持发票处理顺序。"""
    groups: Dict[str, List[Invoice]] = {}
    for inv in invoices:
        key = (inv.buyer_name or "未知购买方").strip()
        groups.setdefault(key, []).append(inv)
    return groups


def assign_voucher_numbers(invoices: List[Invoice], start_voucher_no: int) -> Dict[str, int]:
    """按发票编号分配凭证号。

    同一购买方文件内，发票编号相同的分录共用一个凭证号；发票编号为空时，
    按来源文件单独编号，避免无法确认是否为同一发票的文件被错误合并。
    """
    voucher_by_number: Dict[str, int] = {}
    voucher_by_source: Dict[str, int] = {}
    next_voucher_no = start_voucher_no
    for inv in invoices:
        if inv.invoice_number:
            key = ("invoice", inv.invoice_number)
            table = voucher_by_number
        else:
            key = ("source", inv.source_file)
            table = voucher_by_source
        if key not in table:
            table[key] = next_voucher_no
            next_voucher_no += 1
    return {
        id(inv): voucher_by_number.get(("invoice", inv.invoice_number))
        if inv.invoice_number
        else voucher_by_source.get(("source", inv.source_file))
        for inv in invoices
    }


def deduplicate_invoices(invoices: List[Invoice], policy: str = "warn") -> Tuple[List[Invoice], List[str]]:
    """按购买方和发票号码检查重复。

    默认 policy=warn：凭证只使用首张重复发票，同时返回告警；policy=skip：
    凭证只使用首张重复发票且不返回错误；policy=error：凭证只使用首张重复发票，
    同时返回错误，由 CLI 以非零退出码提示人工处理。

    无论 warn 还是 error，校验报告仍保留全部原始输入文件，避免重复文件被静默忽略。
    """
    if policy not in {"warn", "skip", "error"}:
        raise ValueError(f"不支持的重复发票策略: {policy}")
    seen: Dict[Tuple[str, str], Invoice] = {}
    duplicates: List[str] = []
    result: List[Invoice] = []
    for inv in invoices:
        buyer = (inv.buyer_name or "未知购买方").strip()
        key = (buyer, inv.invoice_number or f"file:{inv.source_file}")
        if key in seen:
            message = (
                f"{inv.source_file}: 与 {seen[key].source_file} 重复"
                f"（购买方={buyer}，发票号码={inv.invoice_number or '未识别'}）"
            )
            duplicates.append(message)
            continue
        seen[key] = inv
        result.append(inv)
    return result, duplicates


def write_buyer_workbook(buyer: str, invoices: List[Invoice], chart: ChartOfAccounts,
                         cfg: ToolConfig, out_dir: str) -> Tuple[str, List[str]]:
    """为一个购买方生成 XLSX，返回 (文件路径, 错误列表)。"""
    errors: List[str] = []
    wb = Workbook()
    ws = wb.active
    ws.title = "KIS旗舰版"
    ws.append(COLUMNS)

    voucher_by_invoice = assign_voucher_numbers(invoices, cfg.start_voucher_no)
    for inv in invoices:
        voucher_no = voucher_by_invoice[id(inv)]
        try:
            rows = build_voucher_rows(inv, voucher_no, chart, cfg)
        except ValidationError as e:
            errors.append(str(e))
            continue
        errors.extend(validate_voucher(rows, inv))
        for row in rows:
            ws.append([row[c] for c in COLUMNS])

    out_path = Path(out_dir) / f"{_safe_filename(buyer)}.xlsx"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(out_path))
    return str(out_path), errors


def generate(invoices: List[Invoice], chart: ChartOfAccounts, cfg: ToolConfig,
             out_dir: str) -> Tuple[List[str], List[str], List[str]]:
    """主生成流程：分组 -> 逐购买方输出 XLSX。

    返回 (输出文件列表, 校验错误列表, 重复告警列表)。

    `warn` 策略的重复信息只进入重复告警；`error` 策略同时进入校验错误，
    由 CLI 返回非零退出码。两种策略都只将首张重复发票写入凭证。
    """
    invoices, duplicate_messages = deduplicate_invoices(invoices, cfg.duplicate_policy)
    groups = group_by_buyer(invoices)
    outputs, errors = [], []
    for buyer, invs in groups.items():
        path, errs = write_buyer_workbook(buyer, invs, chart, cfg, out_dir)
        outputs.append(path)
        errors.extend(errs)
    if cfg.duplicate_policy == "error":
        errors.extend(duplicate_messages)
    return outputs, errors, duplicate_messages


def write_validation_report(invoices: List[Invoice], outputs: List[str], errors: List[str],
                            out_dir: str,
                            duplicate_warnings: Optional[List[str]] = None) -> str:
    """写入校验报告 Excel，便于财务留存和人工复核。"""
    duplicate_warnings = duplicate_warnings or []
    wb = Workbook()
    ws = wb.active
    ws.title = "校验报告"
    ws.append([
        "来源文件", "购买方", "发票号码", "开票日期", "金额", "税额", "价税合计",
        "信息完整", "借贷平衡", "解析告警", "校验问题", "重复告警"
    ])
    for cell in ws[1]:
        cell.font = Font(bold=True)

    error_by_file: Dict[str, List[str]] = {}
    for err in errors:
        file_part = err.split(":", 1)[0].strip()
        error_by_file.setdefault(file_part, []).append(err)

    for inv in invoices:
        ws.append([
            inv.source_file,
            inv.buyer_name or "",
            inv.invoice_number or "",
            inv.invoice_date or "",
            inv.amount,
            inv.tax,
            inv.total,
            "是" if inv.is_complete else "否",
            "是" if inv.balance_ok() else "否",
            "; ".join(inv.parse_warnings),
            "; ".join(error_by_file.get(inv.source_file, [])),
            "; ".join(
                message for message in duplicate_warnings
                if inv.source_file and inv.source_file in message
            ),
        ])

    ws2 = wb.create_sheet("输出文件")
    ws2.append(["输出文件"])
    ws2["A1"].font = Font(bold=True)
    for path in outputs:
        ws2.append([path])

    ws3 = wb.create_sheet("全部校验问题")
    ws3.append(["校验问题"])
    ws3["A1"].font = Font(bold=True)
    for err in errors:
        ws3.append([err])

    ws4 = wb.create_sheet("重复告警")
    ws4.append(["重复告警"])
    ws4["A1"].font = Font(bold=True)
    for message in duplicate_warnings:
        ws4.append([message])

    report_path = Path(out_dir) / "校验报告.xlsx"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(str(report_path))
    return str(report_path)
