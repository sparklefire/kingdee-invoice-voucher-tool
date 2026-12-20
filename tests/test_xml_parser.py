"""XML 解析器测试。"""
from invoice2kingdee.parsers import xml_parser
from invoice2kingdee.models import Invoice


def _write(tmp_path, name, content):
    f = tmp_path / name
    f.write_text(content, encoding="utf-8")
    return f


def test_parse_name_value_structure(tmp_path):
    """测试 <Name>xxx</Name><Value>yyy</Value> 结构（数电发票常见布局）。"""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<EInvoice>
  <GeneralInput>
    <Item><Name>购买方名称</Name><Value>成都蛮又多信息科技有限公司</Value></Item>
    <Item><Name>发票号码</Name><Value>26422000004319828836</Value></Item>
    <Item><Name>开票日期</Name><Value>2026年12月02日</Value></Item>
    <Item><Name>合计金额</Name><Value>276906.38</Value></Item>
    <Item><Name>合计税额</Name><Value>8307.19</Value></Item>
    <Item><Name>价税合计</Name><Value>285213.57</Value></Item>
  </GeneralInput>
</EInvoice>
"""
    f = _write(tmp_path, "a.xml", xml_content)
    inv = xml_parser.parse(f)
    assert inv.buyer_name == "成都蛮又多信息科技有限公司"
    assert inv.invoice_number == "26422000004319828836"
    assert inv.invoice_date == "2026-12-02"
    assert inv.amount == 276906.38
    assert inv.tax == 8307.19
    assert inv.total == 285213.57
    assert inv.is_complete


def test_parse_direct_tag_structure(tmp_path):
    """测试 <BuyerName>xxx</BuyerName> 直接标签结构。"""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice>
  <BuyerName>武汉浙三爷文化创意有限公司</BuyerName>
  <InvoiceNo>12345678901234567890</InvoiceNo>
  <IssueDate>2026-12-15</IssueDate>
  <Amount>100000.00</Amount>
  <TaxTotal>6000.00</TaxTotal>
  <Tax-includedAmount>106000.00</Tax-includedAmount>
</Invoice>
"""
    f = _write(tmp_path, "b.xml", xml_content)
    inv = xml_parser.parse(f)
    assert inv.buyer_name == "武汉浙三爷文化创意有限公司"
    assert inv.invoice_number == "12345678901234567890"
    assert inv.invoice_date == "2026-12-15"
    assert inv.amount == 100000.00
    assert inv.tax == 6000.00
    assert inv.total == 106000.00
    assert inv.is_complete


def test_parse_total_derived_when_missing(tmp_path):
    """价税合计缺失时按 金额+税额 推算并告警。"""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice>
  <购买方名称>测试公司</购买方名称>
  <合计金额>50000.00</合计金额>
  <合计税额>3000.00</合计税额>
</Invoice>
"""
    f = _write(tmp_path, "c.xml", xml_content)
    inv = xml_parser.parse(f)
    assert inv.total == 53000.00
    assert any("推算" in w for w in inv.parse_warnings)


def test_parse_partial_fields_warn(tmp_path):
    """部分字段缺失时记录告警且不崩溃。"""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice><购买方名称>测试公司</购买方名称></Invoice>
"""
    f = _write(tmp_path, "d.xml", xml_content)
    inv = xml_parser.parse(f)
    assert inv.buyer_name == "测试公司"
    assert inv.invoice_number is None
    assert not inv.is_complete


def test_parse_malformed_xml(tmp_path):
    """畸形 XML 不崩溃，记录解析失败告警。"""
    f = _write(tmp_path, "bad.xml", "<?xml version=\"1.0\"?><Invoice><Broken>")
    inv = xml_parser.parse(f)
    assert isinstance(inv, Invoice)
    assert inv.source_file == "bad.xml"
    assert any("XML 解析失败" in w for w in inv.parse_warnings)


def test_parse_extracts_items(tmp_path):
    """提取发票项目名称。"""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<Invoice>
  <BuyerName>甲公司</BuyerName>
  <GoodsName>*无形资产*版权使用费</GoodsName>
</Invoice>
"""
    f = _write(tmp_path, "e.xml", xml_content)
    inv = xml_parser.parse(f)
    assert any("版权使用费" in it for it in inv.items)


def test_parse_nested_item_name_does_not_pollute_fields(tmp_path):
    """项目名称嵌套在 GoodsName 中时，不得被当作通用字段名。"""
    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<EInvoice>
  <InvoiceItemBase>
    <GoodsName><项目名称>*餐饮服务*餐费</项目名称></GoodsName>
  </InvoiceItemBase>
  <Item><Name>购买方名称</Name><Value>成都公司</Value></Item>
  <Item><Name>销售方名称</Name><Value>武汉公司</Value></Item>
</EInvoice>
"""
    inv = xml_parser.parse(_write(tmp_path, "nested.xml", xml_content))
    assert inv.buyer_name == "成都公司"
    assert inv.seller_name == "武汉公司"
    assert inv.items == ["*餐饮服务*餐费"]


def test_ofd_parse_sets_source_file(tmp_path):
    """OFD 解析成功时必须回填来源文件名，否则重复告警与校验报告无法定位来源。"""
    import zipfile
    from invoice2kingdee.parsers import ofd_parser

    inner = """<?xml version="1.0" encoding="UTF-8"?>
<EInvoice>
  <Item><Name>购买方名称</Name><Value>成都公司</Value></Item>
  <Item><Name>销售方名称</Name><Value>武汉公司</Value></Item>
  <Item><Name>发票号码</Name><Value>12345678</Value></Item>
</EInvoice>
"""
    ofd_path = tmp_path / "inv.ofd"
    with zipfile.ZipFile(str(ofd_path), "w") as zf:
        zf.writestr("Doc_0/attachment.xml", inner)

    inv = ofd_parser.parse(ofd_path)
    assert inv.source_file == "inv.ofd"
    assert inv.buyer_name == "成都公司"
