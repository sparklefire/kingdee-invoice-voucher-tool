"""电子发票 XML 解析（数电发票 XML / 增值税发票 XML）。

数电发票 XML 根节点为 <EInvoice>，字段位于 <GeneralInput>/<SellerInput> 等节点；
传统增值税电子发票 XML 结构不同，做兼容处理。解析失败时记录告警，不抛异常。
"""
import re
from pathlib import Path
from typing import Optional

from lxml import etree

from ..models import Invoice

# 数电发票 XML 常见字段名 -> 语义
FIELD_MAP = {
    "购买方名称": "buyer_name",
    "买方名称": "buyer_name",
    "BuyerName": "buyer_name",
    "BuyerNameRegister": "buyer_name",
    "销售方名称": "seller_name",
    "销货单位名称": "seller_name",
    "卖方名称": "seller_name",
    "SellerName": "seller_name",
    "开票日期": "invoice_date",
    "IssueDate": "invoice_date",
    "发票号码": "invoice_number",
    "InvoiceNumber": "invoice_number",
    "InvoiceNo": "invoice_number",
    "合计金额": "amount",
    "TotalAmount": "amount",
    "不含税金额": "amount",
    "Amount": "amount",
    "合计税额": "tax",
    "TotalTax": "tax",
    "TaxTotal": "tax",
    "税额": "tax",
    "价税合计": "total",
    "TotalTax-includedAmount": "total",
    "Tax-includedAmount": "total",
    "TotalAmountWithTax": "total",
    "价税合计（大写）": "total_upper",
    "票据信息": "invoice_type",
    "发票类型": "invoice_type",
}


def _text(el) -> str:
    return (el.text or "").strip() if el is not None and el.text else ""


def _find_by_localname(root, name: str):
    """按 local-name 全文搜索第一个匹配节点。"""
    return root.xpath(f"//*[local-name()='{name}']")


def _parse_amount(s: str) -> Optional[float]:
    s = re.sub(r"[,，\s¥￥]", "", s or "")
    if not s:
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def _parse_date(s: str) -> Optional[str]:
    s = (s or "").strip()
    m = re.search(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})", s)
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    m = re.fullmatch(r"(\d{4})(\d{2})(\d{2})", s)
    if m:
        return f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
    return None


def _score_root(root) -> Invoice:
    """从已解析的 XML root 提取发票字段（供 XML 与 OFD 复用）。"""
    inv = Invoice(source_file="")

    # 数电发票：<EInvoice><GeneralInput>...<Item>...
    # 字段常以 <InvoiceItemBase><Name>购买方名称</Name><Value>xxx</Value> 形式出现
    for item in root.iter():
        tag = etree.QName(item).localname if isinstance(item.tag, str) else ""
        if tag in ("Name", "name"):
            name_val = _text(item)
            if not name_val:
                continue
            value_el = item.getnext()
            value = ""
            if value_el is not None and isinstance(value_el.tag, str):
                vtag = etree.QName(value_el).localname
                if vtag in ("Value", "value", "Content"):
                    value = _text(value_el)
            if not value:
                continue
            key = FIELD_MAP.get(name_val)
            if key == "buyer_name" and not inv.buyer_name:
                inv.buyer_name = value
            elif key == "seller_name" and not inv.seller_name:
                inv.seller_name = value
            elif key == "invoice_date" and not inv.invoice_date:
                inv.invoice_date = _parse_date(value)
            elif key == "invoice_number" and not inv.invoice_number:
                inv.invoice_number = value
            elif key == "amount" and inv.amount is None:
                inv.amount = _parse_amount(value)
            elif key == "tax" and inv.tax is None:
                inv.tax = _parse_amount(value)
            elif key == "total" and inv.total is None:
                inv.total = _parse_amount(value)
            elif key == "invoice_type" and not inv.invoice_type:
                inv.invoice_type = value

    # 兼容传统增值税 XML / 数电票导出 XML：字段直接位于标签中，如 <BuyerName>xxx</BuyerName>
    for el in root.iter():
        if not isinstance(el.tag, str):
            continue
        local = etree.QName(el).localname
        text = _text(el)
        if not text:
            continue
        key = FIELD_MAP.get(local)
        if key == "buyer_name" and not inv.buyer_name:
            inv.buyer_name = text
        elif key == "seller_name" and not inv.seller_name:
            inv.seller_name = text
        elif key == "invoice_date" and not inv.invoice_date:
            inv.invoice_date = _parse_date(text)
        elif key == "invoice_number" and not inv.invoice_number:
            inv.invoice_number = text
        elif key == "amount" and inv.amount is None:
            inv.amount = _parse_amount(text)
        elif key == "tax" and inv.tax is None:
            inv.tax = _parse_amount(text)
        elif key == "total" and inv.total is None:
            inv.total = _parse_amount(text)
        elif key == "invoice_type" and not inv.invoice_type:
            inv.invoice_type = text

    # 发票项目
    for el in root.iter():
        if isinstance(el.tag, str) and etree.QName(el).localname in ("项目名称", "HostName", "GoodsName"):
            t = _text(el)
            if t and t not in inv.items:
                inv.items.append(t)

    if not inv.buyer_name:
        inv.parse_warnings.append("XML 中未找到购买方名称")
    if not inv.seller_name:
        inv.parse_warnings.append("XML 中未找到销售方名称")
    if inv.total is None and inv.amount is not None and inv.tax is not None:
        inv.total = round(inv.amount + inv.tax, 2)
        inv.parse_warnings.append("价税合计缺失，按 金额+税额 推算")
    # XML 为结构化票面数据，金额字段可直接采信
    inv.structured = True
    return inv


def parse(path: Path) -> Invoice:
    inv = Invoice(source_file=path.name)
    try:
        tree = etree.parse(str(path))
    except etree.XMLSyntaxError as e:
        inv.parse_warnings.append(f"XML 解析失败: {e}")
        return inv
    result = _score_root(tree.getroot())
    result.source_file = path.name
    return result
