"""Page image -> text with Tesseract, on this machine. Port: frontend/local/ocr.js (same model file, same preparation)."""
import io
import math
import os
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

os.environ.setdefault("OMP_THREAD_LIMIT", "1")  # pages run in parallel instead
import numpy as np  # noqa: E402
import tesserocr  # noqa: E402
from PIL import Image, ImageFilter, ImageOps  # noqa: E402

TESSDATA = Path(__file__).resolve().parents[2] / "frontend" / "assets" / "ocr"  # tessdata_fast 4.1.0
MAX_EDGE = 2340   # A4 at 200 dpi: pages are drawn this large, larger pictures are scaled down
MAX_PIXELS = 60_000_000
MIN_CONF = 65     # mean word confidence below this: the page is left out (1 character in 10 wrong, or not text at all)
WARN_CONF = 80
PSM = 6           # one block of text: keeps every line; the automatic layouts drop lines of photos and tables


class OcrError(Exception):
    """Message is safe to show: never holds text of the document."""


def flatten(img: Image.Image) -> Image.Image:
    """Even lighting: every pixel relative to the paper around it (a phone photo is darker on one side)."""
    small = img.resize((math.ceil(img.width / 8), math.ceil(img.height / 8)), Image.BOX)
    bg = small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.BoxBlur(4)).resize(img.size, Image.BILINEAR)
    return Image.fromarray((np.asarray(img, np.float32) / np.maximum(np.asarray(bg, np.float32), 1) * 255).clip(0, 255).astype(np.uint8))


def skew(img: Image.Image) -> float:
    """Angle (degrees) that makes the lines horizontal: the one whose row profile is the sharpest."""
    k = min(1, 700 / max(img.size))
    a = np.asarray(img.resize((round(img.width * k), round(img.height * k)), Image.BOX), np.float32)
    ys, xs = np.nonzero(a < 170)
    if len(ys) < 50:
        return 0
    best = []
    for deg in np.arange(-10, 10.01, 0.5):
        rows = np.floor(ys - xs * math.tan(math.radians(deg)) + a.shape[1]).astype(int).clip(0)
        best.append((int((np.bincount(rows).astype(np.int64) ** 2).sum()), -abs(deg), deg))
    return float(max(best)[2])


DIGITS = str.maketrans("OoIl§", "00118")


def fix(text: str) -> str:
    """Undo the misreadings that hide a number or an email from the detectors."""
    def token(m):
        t = m.group()
        digits = sum(c.isdigit() for c in t)
        return t.translate(DIGITS) if digits >= 3 and digits >= 2 * sum(c in "OoIl§" for c in t) else t
    text = re.sub(r"(?<!\w)[0-9OoIl§]+(?:[.,/:+-][0-9OoIl§]+)*(?!\w)", token, text)
    text = re.sub(r"(?<![0-9])0(?: ?[0-9]){2} ?[0-3](?: ?[0-9]){8}(?! ?[0-9])", lambda m: m.group().replace(" ", ""), text)  # CCCD in pieces
    return re.sub(r"\(@", "@", text)


def prepare(img: Image.Image) -> Image.Image:
    img = img.convert("L")
    if (k := MAX_EDGE / max(img.size)) < 1:
        img = img.resize((round(img.width * k), round(img.height * k)), Image.BOX)
    return flatten(img)


def straight(img: Image.Image) -> Image.Image:
    deg = skew(img)
    return img.rotate(deg, resample=Image.BICUBIC, expand=True, fillcolor=255) if abs(deg) >= 2 else img  # Tesseract copes with less


def read(img: Image.Image) -> tuple[str, int]:
    """(text, confidence 0-100). Turned pages are tried the other ways round."""
    img = prepare(img)
    best = ("", 0)
    with tesserocr.PyTessBaseAPI(path=str(TESSDATA), lang="vie", psm=PSM, oem=1) as api:
        for turn in (0, 90, 270, 180):
            api.SetImage(straight(img.rotate(turn, expand=True) if turn else img))
            text = api.GetUTF8Text()
            conf = api.MeanTextConf() if text.strip() else 0
            if conf > best[1]:
                best = (text, conf)
            if conf >= 75:
                break
    return fix(best[0]), best[1]


def read_all(images: list[Image.Image]) -> list[tuple[str, int]]:
    try:
        with ThreadPoolExecutor(min(8, os.cpu_count() or 1)) as ex:
            return list(ex.map(read, images))
    except Exception as e:
        raise OcrError(f"Lỗi khi đọc chữ trong ảnh ({type(e).__name__})")


def open_image(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data), formats=["PNG", "JPEG", "WEBP"])
        if img.width * img.height > MAX_PIXELS:
            raise OcrError("Ảnh quá lớn")
        img = ImageOps.exif_transpose(img).convert("RGBA")
        return Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
    except OcrError:
        raise
    except Exception as e:
        raise OcrError(f"Không đọc được ảnh ({type(e).__name__})")


def notes(read: list[int], weak: list[int], lost: list[int]) -> list[str]:
    """What the user must know about pages read by OCR (page numbers from 1)."""
    out = []
    if read:
        out.append(f"Chữ ở trang {_list(read)} đọc từ ảnh (OCR), có thể sai vài ký tự: hãy so với bản gốc trước khi gửi")
    if weak:
        out.append(f"Ảnh trang {_list(weak)} mờ, dễ đọc sai: kiểm tra kỹ tên và số")
    if lost:
        out.append(f"Trang {_list(lost)} không đọc được nên không có trong bản gửi đi")
    return out


def _list(pages: list[int]) -> str:
    return ", ".join(map(str, pages[:20])) + ("…" if len(pages) > 20 else "")
