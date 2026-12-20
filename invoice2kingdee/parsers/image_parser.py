"""图片发票解析：tesseract OCR（chi_sim+eng）。"""
from pathlib import Path

from .. import ocr
from ..models import Invoice
from . import text_util


def parse(path: Path) -> Invoice:
    inv = Invoice(source_file=path.name)
    try:
        text = ocr.ocr_file(str(path))
    except FileNotFoundError:
        inv.parse_warnings.append("未安装 tesseract，无法识别图片发票")
        return inv
    except Exception as e:  # noqa: BLE001
        inv.parse_warnings.append(f"图片 OCR 失败: {e}")
        return inv

    lines = [l for l in text.splitlines() if l.strip()]
    if not lines:
        inv.parse_warnings.append("图片未识别到文本")
        return inv
    inv = text_util.fill_invoice(inv, lines)
    # 图片票面完全依赖 OCR，金额字段可能误读，标记为非结构化来源
    inv.structured = False
    return inv
