"""tesseract OCR 封装。"""
import shutil
import subprocess
import tempfile
from pathlib import Path

# OCR 语言：简体中文 + 英文数字
LANGS = "chi_sim+eng"


def _check_tesseract() -> str:
    exe = shutil.which("tesseract")
    if not exe:
        raise FileNotFoundError("tesseract")
    return exe


def ocr_image(img_path: str, lang: str = LANGS) -> str:
    """对图片文件做 OCR，返回文本。"""
    exe = _check_tesseract()
    with tempfile.TemporaryDirectory() as tmp:
        out_base = Path(tmp) / "out"
        cmd = [exe, img_path, str(out_base), "-l", lang, "--psm", "6"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"tesseract 失败: {proc.stderr.strip()[:200]}")
        out_file = Path(str(out_base) + ".txt")
        return out_file.read_text(encoding="utf-8", errors="replace") if out_file.exists() else ""


def ocr_file(img_path: str) -> str:
    """OCR 图片文件，自动处理常见图片格式。"""
    return ocr_image(img_path)


def ocr_bytes(img_bytes: bytes) -> str:
    """OCR 图片字节流（PNG/JPG）。"""
    exe = _check_tesseract()
    with tempfile.TemporaryDirectory() as tmp:
        img_path = Path(tmp) / "img.png"
        img_path.write_bytes(img_bytes)
        out_base = Path(tmp) / "out"
        cmd = [exe, str(img_path), str(out_base), "-l", LANGS, "--psm", "6"]
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        if proc.returncode != 0:
            raise RuntimeError(f"tesseract 失败: {proc.stderr.strip()[:200]}")
        out_file = Path(str(out_base) + ".txt")
        return out_file.read_text(encoding="utf-8", errors="replace") if out_file.exists() else ""


def ocr_text(img_bytes: bytes) -> str:
    return ocr_bytes(img_bytes)
