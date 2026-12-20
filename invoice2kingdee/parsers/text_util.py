"""从发票文本中提取公共字段（PDF/OFD/OCR 共用）。"""
import re
from typing import List, Optional

from ..models import Invoice

DATE_RE = re.compile(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})\s*日?")
MONEY_RE = re.compile(r"[¥￥]?\s*(\d{1,3}(?:,\d{3})*(?:\.\d{1,2})|\d+(?:\.\d{1,2}))")


def parse_amount(s: str) -> Optional[float]:
    s = re.sub(r"[,，\s¥￥]", "", s or "")
    if not s:
        return None
    try:
        return round(float(s), 2)
    except ValueError:
        return None


def normalize_date(s: str) -> Optional[str]:
    m = DATE_RE.search(s or "")
    if m:
        return f"{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}"
    return None


def extract_buyer(lines: List[str]) -> Optional[str]:
    """从文本行中提取购买方名称。"""
    seller_label = r"销\s*售\s*方名称|销\s*货单位名称|销\s*售\s*方|销货单位|SellerName"
    buyer_label = r"购\s*买\s*方名称|购\s*买\s*方|BuyerName"
    for line in lines:
        line = line.strip()
        if re.search(seller_label, line):
            continue
        # 常见形式："购买方名称：xxx" / "名称：xxx" / "购 买 方 xxx"
        m = re.search(rf"(?:{buyer_label}|名\s*称)\s*[:：]\s*(\S.+)", line)
        if m:
            name = m.group(1).strip()
            # 去掉行尾的纳税人识别号等粘连内容
            name = re.split(r"\s{2,}|统一发票代码|纳税人识别号|统一社会信用代码", name)[0].strip()
            if name:
                return name
    # OCR 分行场景：找到购买方标签后取下一非空行，避免落入销售方名称。
    for i, line in enumerate(lines):
        line = line.strip()
        if (re.search(buyer_label, line)
                and not re.search(seller_label, line)
                and not re.search(r"[:：]", line)):
            for j in range(i + 1, min(i + 4, len(lines))):
                nxt = lines[j].strip()
                if nxt and not re.search(
                    r"名称\s*[:：]|销售方|销货单位|纳税人识别号", nxt
                ):
                    return nxt
    return None


def extract_seller(lines: List[str]) -> Optional[str]:
    """从文本行中提取销售方（开票方）名称。

    常见形式："销售方名称：xxx" / "销货单位名称：xxx" / "销售方 xxx"。
    与购买方对称，兼容 OCR 标签与值分行的场景。
    """
    seller_label = r"销\s*售\s*方名称|销\s*货单位名称|销\s*售\s*方|销货单位|SellerName"
    for line in lines:
        line = line.strip()
        m = re.search(rf"(?:{seller_label})\s*[:：]\s*(\S.+)", line)
        if m:
            name = m.group(1).strip()
            name = re.split(r"\s{2,}|统一发票代码|纳税人识别号|统一社会信用代码", name)[0].strip()
            if name:
                return name
    # OCR 分行场景：找到销售方标签后取下一非空行，避免落入购买方名称。
    for i, line in enumerate(lines):
        line = line.strip()
        if (re.search(rf"销\s*售\s*方|销货单位", line)
                and not re.search(r"购\s*买\s*方|购买方", line)
                and not re.search(r"[:：]", line)):
            for j in range(i + 1, min(i + 4, len(lines))):
                nxt = lines[j].strip()
                if nxt and not re.search(
                    r"名称\s*[:：]|购买方|购\s*买\s*方|纳税人识别号", nxt
                ):
                    return nxt
    return None


def extract_invoice_number(lines: List[str]) -> Optional[str]:
    """提取发票号码：20 位数电发票号或 8 位传统发票号。"""
    text = "\n".join(lines)
    # 数电发票 20 位号码
    m = re.search(r"发票号码\s*[:：]?\s*(\d{20})", text)
    if m:
        return m.group(1)
    # OCR 场景：号码中混入空格
    m = re.search(r"发票号码\s*[:：]?\s*([\d][\d\s]{18,40})", text)
    if m:
        digits = re.sub(r"\D", "", m.group(1))
        if len(digits) == 20:
            return digits
    # OCR 场景：号码行被截断或混入符号，收集标签后所有数字
    m = re.search(r"发票号码\s*[:：]?\s*([^\n]+)", text)
    if m:
        digits = re.sub(r"\D", "", m.group(1))
        if len(digits) >= 15:
            return digits
    m = re.search(r"(?<!\d)(\d{20})(?!\d)", text)
    if m:
        return m.group(1)
    # 传统发票 8 位号码
    m = re.search(r"发票号码\s*[:：]?\s*(\d{8,10})", text)
    if m:
        return m.group(1)
    return None


def extract_date(lines: List[str]) -> Optional[str]:
    text = "\n".join(lines)
    m = re.search(r"开票日期\s*[:：]?\s*(\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2})", text)
    if m:
        return normalize_date(m.group(1))
    # OCR 场景：日期数字之间混入空格，如 "2 0 2 6 年1 2 月0 2 日"
    m = re.search(r"开票日期\s*[:：]?\s*([\d\s]{8,20}年[\d\s]{1,4}月[\d\s]{1,4}日)", text)
    if m:
        nums = re.sub(r"\D", "", m.group(1))
        m2 = re.fullmatch(r"(\d{4})(\d{1,2})(\d{1,2})", nums)
        if m2:
            return f"{m2.group(1)}-{int(m2.group(2)):02d}-{int(m2.group(3)):02d}"
    return normalize_date(text)


def extract_amounts(lines: List[str]) -> dict:
    """提取 金额/税额/价税合计。

    数电票面常见布局：
      合计  ¥金额   ¥税额
      价税合计（大写） xxx （小写）¥total
    """
    result = {"amount": None, "tax": None, "total": None}
    text = "\n".join(lines)

    # 价税合计小写
    m = re.search(r"价税合计[^¥￥Y\d]*(?:[¥￥Y]\s*)?(\d{1,3}(?:,\d{3})*(?:\.\s*\d{1,2})|\d+(?:\.\s*\d{1,2})?)", text)
    if m:
        result["total"] = parse_amount(re.sub(r"\.\s+", ".", m.group(1)))

    # OCR 场景：金额小数点前后混入空格，如 "¥276906. 38" 或 "¥ 8307.19"
    m = re.search(
        r"合\s*计\s*(?:[¥￥Y]\s*)?(\d[\d,]*)(?:\.\s*(\d{1,2}))?\s*(?:[¥￥Y]\s*)?(\d[\d,]*)(?:\.\s*(\d{1,2}))?",
        text,
    )
    if m:
        amount_part = m.group(1) + ("." + m.group(2) if m.group(2) else "")
        tax_part = m.group(3) + ("." + m.group(4) if m.group(4) else "")
        result["amount"] = parse_amount(amount_part)
        result["tax"] = parse_amount(tax_part)

    # 普通合计行：合计 ¥amount ¥tax
    if result["amount"] is None or result["tax"] is None:
        m = re.search(r"合\s*计\s*[¥￥]?\s*([\d,\.]+)\s*[¥￥]?\s*([\d,\.]+)", text)
        if m:
            result["amount"] = parse_amount(m.group(1))
            result["tax"] = parse_amount(m.group(2))

    # 兼容："金额合计" / "不含税金额" / "税率" 等分列形式
    if result["amount"] is None:
        m = re.search(r"(?:金额合计|不含税金额|合\s计\s金\s额)\s*[:：]?\s*[¥￥]?\s*([\d,\.]+)", text)
        if m:
            result["amount"] = parse_amount(m.group(1))
    if result["tax"] is None:
        m = re.search(r"(?:税额合计|税\s额)\s*[:：]?\s*[¥￥]?\s*([\d,\.]+)", text)
        if m:
            result["tax"] = parse_amount(m.group(1))

    # 兜底：若有价税合计与金额，可推算税额；若有金额与税额，可推算价税合计
    if result["total"] is None and result["amount"] is not None and result["tax"] is not None:
        result["total"] = round(result["amount"] + result["tax"], 2)
    elif result["amount"] is None and result["total"] is not None and result["tax"] is not None:
        result["amount"] = round(result["total"] - result["tax"], 2)
    elif result["tax"] is None and result["total"] is not None and result["amount"] is not None:
        result["tax"] = round(result["total"] - result["amount"], 2)
    return result


def extract_items(lines: List[str]) -> List[str]:
    """提取发票项目名称（货物或应税劳务、服务名称列）。"""
    items = []
    capture = False
    for line in lines:
        s = line.strip()
        if re.search(r"货物或应税劳务|项目名称|商品名称", s):
            capture = True
            continue
        if capture:
            if re.search(r"合\s*计|价税合计|开票人|备注|收款人|复核", s):
                break
            # 项目行通常以 *分类*名称 形式出现，或普通文本
            if s and not re.search(r"^[\d¥￥\.\,\s%]+$", s):
                items.append(s)
    return items[:5]


def fill_invoice(inv: Invoice, lines: List[str]) -> Invoice:
    """把文本行填入 Invoice，并做完整性检查。"""
    inv.buyer_name = extract_buyer(lines)
    inv.seller_name = extract_seller(lines)
    inv.invoice_number = extract_invoice_number(lines)
    inv.invoice_date = extract_date(lines)
    amounts = extract_amounts(lines)
    inv.amount = amounts["amount"]
    inv.tax = amounts["tax"]
    inv.total = amounts["total"]
    inv.items = extract_items(lines)

    if not inv.buyer_name:
        inv.parse_warnings.append("未识别到购买方名称")
    if not inv.seller_name:
        inv.parse_warnings.append("未识别到销售方名称")
    if not inv.invoice_number:
        inv.parse_warnings.append("未识别到发票号码")
    if not inv.invoice_date:
        inv.parse_warnings.append("未识别到开票日期")
    missing = [k for k in ("amount", "tax", "total") if amounts[k] is None]
    if missing:
        inv.parse_warnings.append("未识别到金额信息: " + ",".join(missing))
    return inv
