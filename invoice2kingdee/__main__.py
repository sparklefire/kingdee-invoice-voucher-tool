"""CLI 入口：python -m invoice2kingdee 发票目录/ -o 输出目录/"""
import argparse
import sys
from pathlib import Path

from . import __version__
from .chart import ChartOfAccounts
from .config import ToolConfig
from .generator import (
    generate, write_manual_entry_workbook, write_validation_report,
)
from .parsers import parse_dir, SUPPORTED_EXTS


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="invoice2kingdee",
        description="发票识别并生成金蝶凭证导入 Excel 文件",
    )
    p.add_argument("input", help="发票文件目录（支持 图片/PDF/OFD/XML）")
    p.add_argument("-o", "--output", default="output", help="输出目录（默认 output/）")
    p.add_argument("--config", default=None, help="配置文件路径（默认自动查找 config.yaml）")
    p.add_argument("--accounts", default="科目.xls", help="科目资料文件（xls/xlsx/csv）")
    p.add_argument("--voucher-word", default=None, help="凭证字（覆盖配置）")
    p.add_argument("--maker", default=None, help="制单人（覆盖配置）")
    p.add_argument(
        "--require-structured",
        action="store_true",
        help="图片与扫描件 PDF（OCR 来源）不生成凭证，改为输出待人工录入清单",
    )
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)

    in_dir = Path(args.input)
    if not in_dir.is_dir():
        print(f"错误: 输入目录不存在: {in_dir}", file=sys.stderr)
        return 2

    # 配置
    try:
        cfg_path = args.config
        if cfg_path is None:
            # 未显式指定时，优先使用工作目录下的 config.yaml
            default_cfg = Path("config.yaml")
            if default_cfg.exists():
                cfg_path = str(default_cfg)
        cfg = ToolConfig.load(cfg_path)
    except (FileNotFoundError, ValueError) as e:
        print(f"错误: {e}", file=sys.stderr)
        return 2
    if args.voucher_word:
        cfg.voucher_word = args.voucher_word
    if args.maker:
        cfg.maker = args.maker

    # 科目资料
    try:
        chart = ChartOfAccounts.load(args.accounts)
    except (FileNotFoundError, ValueError) as e:
        print(f"错误: {e}", file=sys.stderr)
        return 2

    # 科目映射校验（进项票：应付账款、进项税额、规则目标科目、最终兜底科目）
    acct_codes = {
        "应付账款": cfg.accounts.payable,
        "进项税额": cfg.accounts.tax,
    }
    # 映射规则中引用的目标科目也需存在
    for rule in cfg.mapping.rules:
        if rule.target_account:
            acct_codes[f"规则[{rule.id}]目标科目"] = rule.target_account
    acct_codes["兜底费用科目"] = (
        cfg.mapping.default_account or cfg.accounts.expense
    )
    acct_errors = chart.validate_accounts(acct_codes)
    if acct_errors:
        for e in acct_errors:
            print(f"错误: {e}", file=sys.stderr)
        print("请在 config.yaml 或 --accounts 指定的科目资料中确认科目代码。", file=sys.stderr)
        return 2

    # 解析发票
    invoices = parse_dir(str(in_dir))
    if not invoices:
        print(f"错误: 目录中没有可识别的发票文件（支持: {', '.join(sorted(SUPPORTED_EXTS))}）",
              file=sys.stderr)
        return 2

    print(f"共识别 {len(invoices)} 个发票文件")

    # 分组生成
    outputs, errors, duplicate_warnings, manual_entry = generate(
        invoices, chart, cfg, args.output, require_structured=args.require_structured
    )
    report_path = write_validation_report(
        invoices, outputs, errors, args.output, duplicate_warnings
    )

    manual_path = None
    if manual_entry:
        manual_path = write_manual_entry_workbook(
            manual_entry, chart, cfg, args.output
        )

    # 报告
    print(f"\n输出文件（{len(outputs)} 个）:")
    for path in outputs:
        print(f"  {path}")
    print(f"  {report_path}")
    if manual_path:
        print(f"  {manual_path}")

    if manual_entry:
        print(f"\n待人工录入发票（{len(manual_entry)} 张，未生成凭证，请按原始发票核对后录入）:")
        for inv in manual_entry:
            print(f"  {inv.source_file}: 购买方={inv.buyer_name or '未识别'}, "
                  f"金额={inv.amount}, 税额={inv.tax}, 合计={inv.total}")

    if errors:
        print(f"\n校验问题（{len(errors)} 条）:")
        for e in errors:
            print(f"  - {e}")
    if duplicate_warnings:
        print(f"\n重复发票告警（{len(duplicate_warnings)} 条）:")
        for message in duplicate_warnings:
            print(f"  - {message}")

    # 解析告警
    warn_files = [inv for inv in invoices if inv.parse_warnings]
    if warn_files:
        print(f"\n解析告警（{len(warn_files)} 个文件）:")
        for inv in warn_files:
            print(f"  {inv.source_file}: {'; '.join(inv.parse_warnings)}")

    incomplete = [inv for inv in invoices if not inv.is_complete]
    if incomplete:
        pending = [
            inv for inv in incomplete
            if args.require_structured and not inv.structured
        ]
        print(f"\n关键信息不全的发票（{len(incomplete)} 张，请人工复核）:")
        for inv in incomplete:
            print(f"  {inv.source_file}: 购买方={inv.buyer_name}, 号码={inv.invoice_number}, "
                  f"日期={inv.invoice_date}, 金额={inv.amount}, 税额={inv.tax}, 合计={inv.total}")
        if pending:
            print(f"  其中 {len(pending)} 张为 OCR 来源，未生成凭证，见待人工录入清单")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
