"""文本型 PDF 发票解析。

优先用 pdfplumber 提取文本层；若无文本层（扫描件 PDF），
用 PyMuPDF 渲染为图片后走 OCR。
"""
from pathlib import Path
from typing import List

from ..models import Invoice
from . import text_util


def _extract_text(path: Path) -> str:
    import pdfplumber

    parts = []
    with pdfplumber.open(str(path)) as pdf:
        for page in pdf.pages:
            t = page.extract_text() or ""
            parts.append(t)
    return "\n".join(parts)


def _ocr_pdf(path: Path) -> str:
    """扫描件 PDF：渲染页面后 OCR。"""
    import fitz  # PyMuPDF
    from .. import ocr

    texts = []
    doc = fitz.open(str(path))
    try:
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            img_bytes = pix.tobytes("png")
            texts.append(ocr.ocr_text(img_bytes))
    finally:
        doc.close()
    return "\n".join(texts)


def parse(path: Path) -> Invoice:
    inv = Invoice(source_file=path.name)
    structured = True
    try:
        text = _extract_text(path)
    except Exception as e:  # noqa: BLE001
        inv.parse_warnings.append(f"PDF 文本提取失败: {e}")
        text = ""

    if len(text.strip()) < 20:
        # 无文本层或文本过少，视为扫描件
        inv.parse_warnings.append("PDF 无文本层，使用 OCR 识别")
        structured = False
        try:
            text = _ocr_pdf(path)
        except Exception as e:  # noqa: BLE001
            inv.parse_warnings.append(f"PDF OCR 失败: {e}")

    lines: List[str] = [l for l in text.splitlines() if l.strip()]
    if not lines:
        inv.parse_warnings.append("PDF 未提取到任何文本")
        return inv

    # 数电票 PDF 常把标签和值放在同一行不同位置，合并部分行提升识别率
    inv = text_util.fill_invoice(inv, lines)
    inv.structured = structured
    return inv
