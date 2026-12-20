from invoice2kingdee.parsers import text_util
from invoice2kingdee.models import Invoice

SAMPLE_LINES = [
    "电子发票（增值税专用发票）",
    "发票号码：26422000004319828836",
    "开票日期：2026年12月02日",
    "购买方名称：成都蛮又多信息科技有限公司",
    "销售方名称：武汉浙三爷文化创意有限公司",
    "货物或应税劳务、服务名称 规格型号 单位 数量 单价 金额 税率/征收率 税额",
    "*无形资产*版权使用费 套 1 276906.38 6% 8307.19",
    "合 计 ¥276906.38 ¥8307.19",
    "价税合计（大写）贰拾捌万伍仟贰佰壹拾叁元伍角柒分 （小写）¥285213.57",
    "开票人：张三",
]


def test_extract_buyer():
    assert text_util.extract_buyer(SAMPLE_LINES) == "成都蛮又多信息科技有限公司"


def test_extract_buyer_does_not_match_seller_name():
    lines = [
        "销售方名称：武汉甲服务有限公司",
        "购买方名称：成都乙公司",
    ]
    assert text_util.extract_buyer(lines) == "成都乙公司"
    assert text_util.extract_seller(lines) == "武汉甲服务有限公司"


def test_extract_seller_before_buyer_does_not_pollute_fields():
    lines = [
        "销售方",
        "武汉甲服务有限公司",
        "购买方",
        "成都乙公司",
    ]
    inv = Invoice(source_file="ocr-like.txt")
    text_util.fill_invoice(inv, lines)
    assert inv.buyer_name == "成都乙公司"
    assert inv.seller_name == "武汉甲服务有限公司"


def test_extract_invoice_number():
    assert text_util.extract_invoice_number(SAMPLE_LINES) == "26422000004319828836"


def test_extract_date():
    assert text_util.extract_date(SAMPLE_LINES) == "2026-12-02"


def test_extract_amounts():
    r = text_util.extract_amounts(SAMPLE_LINES)
    assert r["amount"] == 276906.38
    assert r["tax"] == 8307.19
    assert r["total"] == 285213.57


def test_fill_invoice():
    inv = text_util.fill_invoice.__wrapped__(None, SAMPLE_LINES) if hasattr(text_util.fill_invoice, '__wrapped__') else None
    from invoice2kingdee.models import Invoice
    inv = Invoice(source_file="sample.pdf")
    text_util.fill_invoice(inv, SAMPLE_LINES)
    assert inv.is_complete
    assert inv.balance_ok()
    assert not inv.parse_warnings


def test_missing_fields_warnings():
    inv = Invoice(source_file="bad.txt")
    text_util.fill_invoice(inv, [" some random text "])
    assert not inv.is_complete
    assert len(inv.parse_warnings) >= 3


def test_extract_invoice_number_with_spaces_and_noise():
    lines = ["发票号码 :2 642 200000431982:", "开票日期:2026年12月02日"]
    assert text_util.extract_invoice_number(lines) == "2642200000431982"


def test_extract_amounts_ocr_spaced_decimal():
    lines = ["合计 ¥276906. 38 ¥8307.19", "价税合计(小写)¥285213.57"]
    result = text_util.extract_amounts(lines)
    assert result["amount"] == 276906.38
    assert result["tax"] == 8307.19
    assert result["total"] == 285213.57


def test_fill_invoice_ocr_like_fields():
    lines = [
        "发票号码 :2 642 200000431982:",
        "开票日期:2026年12月02 日",
        "购买方名称 : 成都蛮又多信息科技有限公司",
        "合计 ¥276906. 38   ¥8307.",
        "价税合计(小写)Y285213.57",
    ]
    inv = Invoice(source_file="ocr.png")
    text_util.fill_invoice(inv, lines)
    assert inv.buyer_name == "成都蛮又多信息科技有限公司"
    assert inv.invoice_number == "2642200000431982"
    assert inv.invoice_date == "2026-12-02"
    assert inv.total == 285213.57
    assert inv.amount is not None
    assert inv.tax is not None
