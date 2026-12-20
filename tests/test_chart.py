import pytest
from invoice2kingdee.chart import ChartOfAccounts


def test_load_real_kj_file():
    chart = ChartOfAccounts.load("科目.xls")
    assert len(chart) == 113
    assert chart.name_of("1122") == "应收账款"
    assert chart.name_of("6001") == "主营业务收入"
    assert chart.name_of("2221.17") is None  # 科目.xls 中暂无销项税额明细


def test_validate_accounts_missing():
    chart = ChartOfAccounts.load("科目.xls")
    errors = chart.validate_accounts({
        "应收账款": "1122",
        "主营业务收入": "6001",
        "销项税额": "2221.17",
    })
    assert len(errors) == 1
    assert "2221.17" in errors[0]


def test_load_missing_file():
    with pytest.raises(FileNotFoundError):
        ChartOfAccounts.load("不存在.xls")
