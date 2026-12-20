from invoice2kingdee.models import Invoice


def make_invoice(**kw):
    base = dict(
        source_file="test.xml",
        buyer_name="测试公司",
        invoice_date="2026-12-01",
        invoice_number="26422000004319828836",
        amount=276906.38,
        tax=8307.19,
        total=285213.57,
        items=["信息技术服务"],
    )
    base.update(kw)
    return Invoice(**base)


def test_is_complete():
    assert make_invoice().is_complete


def test_incomplete_missing_buyer():
    inv = make_invoice(buyer_name=None)
    assert not inv.is_complete


def test_balance_ok():
    assert make_invoice().balance_ok()


def test_balance_not_ok():
    inv = make_invoice(total=999.0)
    assert not inv.balance_ok()


def test_summary():
    inv = make_invoice()
    assert inv.summary() == "26422000004319828836*测试公司*信息技术服务"


def test_summary_without_items():
    inv = make_invoice(items=[])
    assert inv.summary() == "26422000004319828836*测试公司"
