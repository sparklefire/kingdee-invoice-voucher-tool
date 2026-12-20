"""发票数据模型。"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class Invoice:
    """一张发票的识别结果。"""
    source_file: str                      # 来源文件名
    buyer_name: Optional[str] = None      # 购买方名称
    seller_name: Optional[str] = None     # 销售方（开票方）名称
    invoice_date: Optional[str] = None    # 开票日期 YYYY-MM-DD
    invoice_number: Optional[str] = None  # 发票号码
    amount: Optional[float] = None        # 不含税金额（进项：计入费用/资产）
    tax: Optional[float] = None           # 税额（进项税额）
    total: Optional[float] = None         # 价税合计（贷：应付账款）
    items: List[str] = field(default_factory=list)  # 发票项目名称
    invoice_type: str = ""                # 发票类型描述（如：数电发票（增值税专用发票））
    parse_warnings: List[str] = field(default_factory=list)  # 解析告警
    # 票面数据来源是否结构化。XML/OFD 以及含文本层的 PDF 为 True（数据可直接采信）；
    # 图片与无文本层 PDF 经 OCR 识别为 False，金额类字段可能误读，默认不生成凭证。
    structured: bool = False

    @property
    def is_complete(self) -> bool:
        """判断发票关键信息是否齐全。"""
        return all([
            self.buyer_name,
            self.invoice_date,
            self.invoice_number,
            self.amount is not None,
            self.tax is not None,
            self.total is not None,
        ])

    def balance_ok(self) -> bool:
        """校验 价税合计 == 不含税金额 + 税额（允许 0.01 分位误差）。"""
        if None in (self.amount, self.tax, self.total):
            return False
        return abs(self.total - (self.amount + self.tax)) < 0.01

    def summary(self) -> str:
        """生成凭证摘要：发票号码、购买方名称、发票项目名称组合。"""
        item = self.items[0] if self.items else ""
        parts = [p for p in [self.invoice_number or "", self.buyer_name or "", item] if p]
        return "*".join(parts)

    def _completeness_score(self) -> int:
        """用于多候选解析择优：已识别字段越多分越高。"""
        score = 0
        if self.buyer_name:
            score += 3
        if self.invoice_number:
            score += 2
        if self.invoice_date:
            score += 1
        if self.amount is not None:
            score += 2
        if self.tax is not None:
            score += 1
        if self.total is not None:
            score += 2
        return score
