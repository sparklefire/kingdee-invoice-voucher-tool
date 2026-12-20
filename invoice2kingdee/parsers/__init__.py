"""发票文件解析器分发。"""
from pathlib import Path
from typing import List

from ..models import Invoice
from . import xml_parser, text_pdf_parser, ofd_parser, image_parser

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp"}
PDF_EXTS = {".pdf"}
OFD_EXTS = {".ofd"}
XML_EXTS = {".xml"}

SUPPORTED_EXTS = IMAGE_EXTS | PDF_EXTS | OFD_EXTS | XML_EXTS


def parse_file(path: str) -> Invoice:
    """按扩展名分发到对应解析器。"""
    p = Path(path)
    ext = p.suffix.lower()
    if ext in XML_EXTS:
        return xml_parser.parse(p)
    if ext in PDF_EXTS:
        return text_pdf_parser.parse(p)
    if ext in OFD_EXTS:
        return ofd_parser.parse(p)
    if ext in IMAGE_EXTS:
        return image_parser.parse(p)
    inv = Invoice(source_file=p.name)
    inv.parse_warnings.append(f"不支持的文件类型: {ext}")
    return inv


def parse_dir(dir_path: str) -> List[Invoice]:
    """解析目录下所有支持的发票文件。"""
    results = []
    for p in sorted(Path(dir_path).rglob("*")):
        if p.is_file() and p.suffix.lower() in SUPPORTED_EXTS:
            results.append(parse_file(str(p)))
    return results
