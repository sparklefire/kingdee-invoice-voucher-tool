"""OFD 电子发票解析。

OFD 本质是 ZIP 包，发票数据在 Doc_0/.../.xml 中（常见 Attachs/ 或版式文件 XML）。
解析策略：遍历包内所有 XML，找到包含发票字段的 XML 后复用 XML 解析逻辑。
"""
import io
import zipfile
from pathlib import Path

from lxml import etree

from ..models import Invoice
from . import xml_parser


def _candidate_xmls(zf: zipfile.ZipFile):
    """返回包内可能是发票数据的 XML 内容列表。"""
    candidates = []
    for name in zf.namelist():
        if not name.lower().endswith(".xml"):
            continue
        try:
            data = zf.read(name)
        except KeyError:
            continue
        if len(data) > 5 * 1024 * 1024:
            continue
        candidates.append((name, data))
    return candidates


def parse(path: Path) -> Invoice:
    inv = Invoice(source_file=path.name)
    try:
        with zipfile.ZipFile(str(path)) as zf:
            candidates = _candidate_xmls(zf)
    except zipfile.BadZipFile:
        inv.parse_warnings.append("OFD 文件损坏或不是合法 ZIP 包")
        return inv

    if not candidates:
        inv.parse_warnings.append("OFD 包内未找到 XML 文件")
        return inv

    best: Invoice = None
    best_score = 0
    for name, data in candidates:
        try:
            root = etree.parse(io.BytesIO(data)).getroot()
        except etree.XMLSyntaxError:
            continue
        # 复用 XML 解析逻辑：把 root 包装成临时文件再解析太绕，直接内联评分
        inv_try = xml_parser._score_root(root)  # type: ignore[attr-defined]
        score = inv_try._completeness_score()
        if score > best_score:
            best_score = score
            best = inv_try

    if best is None:
        inv.parse_warnings.append("OFD 内未找到可解析的发票 XML")
        return best_or_empty(path, inv)
    # _score_root 不感知来源文件，需回填文件名，否则重复告警与校验报告无法定位 OFD 来源
    return best_or_empty(path, best)


def best_or_empty(path: Path, inv: Invoice) -> Invoice:
    inv.source_file = path.name
    return inv
