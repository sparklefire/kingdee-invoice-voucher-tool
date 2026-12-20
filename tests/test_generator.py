import os
from invoice2kingdee.chart import ChartOfAccounts
from invoice2kingdee.config import ToolConfig, AccountsConfig
from invoice2kingdee.matcher import MappingConfig, MappingRule
from invoice2kingdee.generator import (
    build_voucher_rows, validate_voucher, group_by_buyer,
    write_buyer_workbook, generate, write_validation_report, deduplicate_invoices, COLUMNS,
    assign_voucher_numbers, build_manual_entry_rows, write_manual_entry_workbook,
    MANUAL_ENTRY_COLUMNS,
)
from invoice2kingdee.models import Invoice


def make_invoice(buyer="测试公司A", no="001", amount=100.0, tax=6.0, total=106.0,
                 date="2026-12-01", src="a.xml", seller="测试供应商B",
                 items=None):
    return Invoice(
        source_file=src, buyer_name=buyer, seller_name=seller, invoice_date=date,
        invoice_number=no, amount=amount, tax=tax, total=total,
        items=items or ["服务费"],
    )


def make_cfg():
    # 进项票科目：借 费用(6602.01差旅) + 借 进项税额(2221)，贷 应付账款(2202)
    cfg = ToolConfig(
        accounts=AccountsConfig(payable="2202", expense="6602.08", tax="2221"),
    )
    cfg.mapping = MappingConfig(
        rules=[
            MappingRule(id="default", item_keywords=[], target_account="6602.01"),
        ],
        default_account="6602.01",
    )
    return cfg


def test_build_voucher_rows_direction():
    chart = ChartOfAccounts.load("科目.xls")
    rows = build_voucher_rows(make_invoice(), 1, chart, make_cfg())
    assert len(rows) == 3
    # 借方费用科目（不含税金额）
    assert rows[0]["科目代码"] == "6602.01"
    assert rows[0]["借方"] == 100.0 and rows[0]["贷方"] == 0
    # 借方进项税额
    assert rows[1]["科目代码"] == "2221"
    assert rows[1]["借方"] == 6.0 and rows[1]["贷方"] == 0
    # 贷方应付账款（价税合计）
    assert rows[2]["科目代码"] == "2202"
    assert rows[2]["借方"] == 0 and rows[2]["贷方"] == 106.0
    # 列与模板一致
    assert list(rows[0].keys()) == COLUMNS


def test_validate_voucher_balanced():
    chart = ChartOfAccounts.load("科目.xls")
    inv = make_invoice()
    rows = build_voucher_rows(inv, 1, chart, make_cfg())
    assert validate_voucher(rows, inv) == []


def test_validate_voucher_unbalanced():
    chart = ChartOfAccounts.load("科目.xls")
    inv = make_invoice(total=999.0)  # 合计与金额+税额不符
    rows = build_voucher_rows(inv, 1, chart, make_cfg())
    errors = validate_voucher(rows, inv)
    assert any("不平衡" in e for e in errors)


def test_unknown_account_raises():
    from invoice2kingdee.generator import ValidationError
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    cfg.accounts.tax = "9999"
    try:
        build_voucher_rows(make_invoice(), 1, chart, cfg)
        assert False, "should raise"
    except ValidationError:
        pass


def test_group_by_buyer():
    invs = [make_invoice(buyer="A公司", src="1"), make_invoice(buyer="B公司", src="2"),
            make_invoice(buyer="A公司", src="3")]
    groups = group_by_buyer(invs)
    assert list(groups.keys()) == ["A公司", "B公司"]
    assert len(groups["A公司"]) == 2


def test_generate_end_to_end(tmp_path):
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    invs = [
        make_invoice(buyer="甲公司", src="1.xml", no="N1", amount=100.0, tax=6.0, total=106.0),
        make_invoice(buyer="甲公司", src="2.xml", no="N2", amount=200.0, tax=12.0, total=212.0),
        make_invoice(buyer="乙公司", src="3.xml", no="N3", amount=50.0, tax=3.0, total=53.0),
    ]
    out_dir = str(tmp_path / "out")
    outputs, errors, duplicate_warnings, manual_entry = generate(invs, chart, cfg, out_dir)
    assert errors == []
    assert duplicate_warnings == []
    assert manual_entry == []
    assert len(outputs) == 2
    names = sorted(os.path.basename(p) for p in outputs)
    assert names == sorted(["甲公司.xlsx", "乙公司.xlsx"])

    # 甲公司文件应有 2 张凭证 6 行分录，凭证号递增
    import openpyxl
    wb = openpyxl.load_workbook(outputs[0] if "甲" in outputs[0] else outputs[1])
    ws = wb.active
    data_rows = list(ws.iter_rows(min_row=2, values_only=True))
    assert len(data_rows) == 6
    voucher_nos = {r[4] for r in data_rows}
    assert voucher_nos == {1, 2}
    # 借贷平衡
    debit = sum(r[10] for r in data_rows)
    credit = sum(r[11] for r in data_rows)
    assert abs(debit - credit) < 0.01


def test_deduplicate_same_invoice_number(tmp_path):
    invs = [
        make_invoice(buyer="甲公司", src="1.xml", no="SAME"),
        make_invoice(buyer="甲公司", src="1.pdf", no="SAME"),
        make_invoice(buyer="甲公司", src="2.xml", no="DIFF"),
    ]
    kept, dups = deduplicate_invoices(invs, policy="warn")
    assert len(kept) == 2
    assert len(dups) == 1
    assert "重复" in dups[0]
    assert kept[0].source_file == "1.xml"
    assert kept[1].source_file == "2.xml"

    kept, dups = deduplicate_invoices(invs, policy="skip")
    assert len(kept) == 2
    assert len(dups) == 1

    kept, dups = deduplicate_invoices(invs, policy="error")
    assert len(kept) == 2
    assert len(dups) == 1


def test_deduplicate_missing_number_keeps_by_file():
    invs = [
        make_invoice(buyer="甲公司", src="1.xml", no=""),
        make_invoice(buyer="甲公司", src="2.xml", no=""),
    ]
    kept, dups = deduplicate_invoices(invs, policy="warn")
    assert len(kept) == 2
    assert dups == []


def test_write_validation_report(tmp_path):
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    inv = make_invoice(buyer="甲公司", src="1.xml", no="N1")
    inv.parse_warnings.append("测试告警")
    out_dir = str(tmp_path / "out")
    outputs, errors, duplicate_warnings, manual_entry = generate([inv], chart, cfg, out_dir)
    assert manual_entry == []
    report = write_validation_report(
        [inv], outputs, errors, out_dir, duplicate_warnings
    )
    assert report.endswith("校验报告.xlsx")

    import openpyxl
    wb = openpyxl.load_workbook(report)
    assert wb["校验报告"].max_row == 2
    assert wb["输出文件"].max_row == 2


def test_assign_voucher_numbers_same_invoice_number():
    # 发票编号相同 → 共用同一凭证号
    invs = [
        make_invoice(buyer="甲公司", src="1.xml", no="SAME"),
        make_invoice(buyer="甲公司", src="1.pdf", no="SAME"),
        make_invoice(buyer="甲公司", src="2.xml", no="DIFF"),
    ]
    mapping = assign_voucher_numbers(invs, start_voucher_no=100)
    assert mapping[id(invs[0])] == 100
    assert mapping[id(invs[1])] == 100  # 同号发票共用
    assert mapping[id(invs[2])] == 101  # 不同号递增


def test_assign_voucher_numbers_missing_number_by_source():
    # 发票编号为空 → 按来源文件分别编号，互不合并
    invs = [
        make_invoice(buyer="甲公司", src="1.xml", no=""),
        make_invoice(buyer="甲公司", src="2.xml", no=""),
    ]
    mapping = assign_voucher_numbers(invs, start_voucher_no=1)
    assert mapping[id(invs[0])] == 1
    assert mapping[id(invs[1])] == 2


def test_voucher_and_entry_sequence_in_output(tmp_path):
    # 端到端：重复文件只生成首张凭证，分录序号保持 0/1/2，不重复写入。
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    cfg.duplicate_policy = "warn"
    invs = [
        make_invoice(buyer="甲公司", src="1.xml", no="SAME", amount=100.0, tax=6.0, total=106.0),
        make_invoice(buyer="甲公司", src="1.pdf", no="SAME", amount=100.0, tax=6.0, total=106.0),
        make_invoice(buyer="甲公司", src="2.xml", no="OTHER", amount=50.0, tax=3.0, total=53.0),
    ]
    out_dir = str(tmp_path / "out")
    outputs, errors, duplicate_warnings, manual_entry = generate(invs, chart, cfg, out_dir)
    assert manual_entry == []
    # warn 策略下重复只告警，不阻断生成
    assert errors == []
    assert duplicate_warnings
    assert all("重复" in message for message in duplicate_warnings)

    import openpyxl
    wb = openpyxl.load_workbook(outputs[0])
    ws = wb.active
    data_rows = list(ws.iter_rows(min_row=2, values_only=True))
    # 前 3 行属于 SAME，后 3 行属于 OTHER；SAME 的重复文件只保留一条凭证。
    voucher_col = 4   # 凭证号
    seq_col = 31      # 分录序号
    same_rows = [r for r in data_rows if r[19] and "SAME" in str(r[19])]
    assert len(same_rows) == 3
    assert [r[seq_col] for r in same_rows] == [0, 1, 2]
    same_vouchers = {r[voucher_col] for r in same_rows}
    assert len(same_vouchers) == 1
    assert duplicate_warnings
    assert all("重复" in message for message in duplicate_warnings)


def test_duplicate_error_policy_returns_errors(tmp_path):
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    cfg.duplicate_policy = "error"
    invs = [
        make_invoice(buyer="甲公司", src="1.xml", no="SAME"),
        make_invoice(buyer="甲公司", src="1.pdf", no="SAME"),
    ]
    out_dir = str(tmp_path / "out")
    outputs, errors, duplicate_warnings, manual_entry = generate(invs, chart, cfg, out_dir)
    assert manual_entry == []
    assert duplicate_warnings
    assert errors == duplicate_warnings
    assert all("重复" in message for message in errors)


def test_require_structured_splits_ocr_invoices(tmp_path):
    """--require-structured=True 时，OCR 来源发票进入待人工录入清单。"""
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    structured_inv = make_invoice(buyer="甲公司", src="a.xml", no="S1",
                                   amount=100.0, tax=6.0, total=106.0)
    structured_inv.structured = True
    ocr_inv = make_invoice(buyer="乙公司", src="b.png", no="O1",
                            amount=200.0, tax=12.0, total=212.0)
    ocr_inv.structured = False
    out_dir = str(tmp_path / "out")
    outputs, errors, dup_warnings, manual_entry = generate(
        [structured_inv, ocr_inv], chart, cfg, out_dir, require_structured=True
    )
    # 结构化发票正常生成凭证，OCR 发票进入待录入清单
    assert len(outputs) == 1
    assert len(manual_entry) == 1
    assert manual_entry[0].source_file == "b.png"
    assert not manual_entry[0].structured


def test_require_structured_false_keeps_all(tmp_path):
    """默认行为：structured=False 的发票仍生成凭证（向后兼容）。"""
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    inv1 = make_invoice(buyer="甲公司", src="a.xml", no="N1")
    inv1.structured = True
    inv2 = make_invoice(buyer="乙公司", src="b.png", no="N2")
    inv2.structured = False
    out_dir = str(tmp_path / "out")
    outputs, errors, dup_warnings, manual_entry = generate(
        [inv1, inv2], chart, cfg, out_dir, require_structured=False
    )
    # 两张发票均生成凭证
    assert len(outputs) == 2
    assert manual_entry == []


def test_build_manual_entry_rows_basic(tmp_path):
    """待人工录入清单行包含发票信息与科目建议。"""
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    inv = make_invoice(buyer="甲公司", seller="餐饮公司乙", src="scan.png", no="N1",
                        amount=100.0, tax=6.0, total=106.0, items=["餐饮服务"])
    inv.structured = False
    rows = build_manual_entry_rows([inv], cfg.mapping, chart)
    assert len(rows) == 1
    assert rows[0]["购买方"] == "甲公司"
    assert rows[0]["销售方"] == "餐饮公司乙"
    assert rows[0]["来源文件"] == "scan.png"
    # 建议科目来自规则匹配（餐饮+seller含"餐饮"→命中 local_dining→6602.04 或兜底）
    assert rows[0]["建议借方科目"]  # 非空


def test_build_manual_entry_rows_balance_check(tmp_path):
    """核对要点在借贷不平时非空。"""
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    inv = make_invoice(buyer="甲公司", src="x.png", no="N1",
                        amount=100.0, tax=6.0, total=999.0)  # total != amount+tax
    inv.structured = False
    rows = build_manual_entry_rows([inv], cfg.mapping, chart)
    assert rows[0]["核对要点"]  # 非空，提示价税合计不一致


def test_write_manual_entry_workbook(tmp_path):
    """待人工录入 XLSX 工作表存在且包含列定义。"""
    chart = ChartOfAccounts.load("科目.xls")
    cfg = make_cfg()
    inv = make_invoice(buyer="甲公司", src="y.png", no="N1")
    inv.structured = False
    out_dir = str(tmp_path / "out")
    path = write_manual_entry_workbook([inv], chart, cfg, out_dir)
    assert path.endswith("待人工录入清单.xlsx")
    import openpyxl
    wb = openpyxl.load_workbook(path)
    ws = wb["待人工录入"]
    # 列名与常量一致
    header = [cell.value for cell in ws[1]]
    assert header == MANUAL_ENTRY_COLUMNS
    # 有 1 行数据（表头+1）
    assert ws.max_row == 2
