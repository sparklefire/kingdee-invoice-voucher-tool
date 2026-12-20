"""tesseract OCR 封装。"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# OCR 语言：简体中文 + 英文数字
LANGS = "chi_sim+eng"


_TESSDATA_CANDIDATES = [
    os.environ.get("TESSDATA_PREFIX"),
    "/opt/homebrew/share/tessdata_fixed",
    "/opt/homebrew/share/tessdata",
    "/usr/share/tesseract-ocr/5/tessdata",
    "/usr/share/tessdata",
]


def _find_tessdata() -> str:
    """寻找可用的 tessdata 目录（需同时包含 chi_sim 与 eng）。"""
    for candidate in _TESSDATA_CANDIDATES:
        if not candidate:
            continue
        p = Path(candidate)
        if (p / "chi_sim.traineddata").exists() and (p / "eng.traineddata").exists():
            return str(p)
    return ""


def _check_tesseract() -> str:
    exe = shutil.which("tesseract")
    if not exe:
        raise FileNotFoundError("tesseract")
    return exe


def ocr_image(img_path: str, lang: str = LANGS) -> str:
    """对图片文件做 OCR，返回文本。"""
    exe = _check_tesseract()
    tessdata = _find_tessdata()
    img_dir = str(Path(img_path).resolve().parent)
    with tempfile.TemporaryDirectory() as tmp:
        out_base = Path(tmp) / "out"
        cmd = [exe, str(Path(img_path).resolve()), str(out_base), "-l", lang, "--psm", "6"]
        if tessdata:
            cmd.extend(["--tessdata-dir", tessdata])
        proc = subprocess.run(cmd, capture_output=True, timeout=120, cwd=img_dir)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()[:200]
            raise RuntimeError(f"tesseract 失败: {err}")
        return _read_out(out_base)


def ocr_file(img_path: str) -> str:
    """OCR 图片文件，自动处理常见图片格式。"""
    return ocr_image(img_path)


def ocr_bytes(img_bytes: bytes) -> str:
    """OCR 图片字节流（PNG/JPG）。"""
    exe = _check_tesseract()
    tessdata = _find_tessdata()
    with tempfile.TemporaryDirectory() as tmp:
        img_path = Path(tmp) / "img.png"
        img_path.write_bytes(img_bytes)
        out_base = Path(tmp) / "out"
        cmd = [exe, str(img_path), str(out_base), "-l", LANGS, "--psm", "6"]
        if tessdata:
            cmd.extend(["--tessdata-dir", tessdata])
        proc = subprocess.run(cmd, capture_output=True, timeout=120, cwd=tmp)
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", errors="replace").strip()[:200]
            raise RuntimeError(f"tesseract 失败: {err}")
        return _read_out(out_base)


def _read_out(out_base: Path) -> str:
    """读取 tesseract 输出文件，容错处理编码。"""
    out_file = Path(str(out_base) + ".txt")
    if not out_file.exists():
        return ""
    data = out_file.read_bytes()
    for enc in ("utf-8", "gb18030", "latin-1"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def ocr_text(img_bytes: bytes) -> str:
    return ocr_bytes(img_bytes)
