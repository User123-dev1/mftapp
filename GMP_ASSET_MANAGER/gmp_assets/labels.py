"""Barcode labels laid out for real label stock and thermal-transfer printers.

The label is designed in printer dots (e.g. 2 x 1 in at 300 dpi = 600 x 300 dots) so that every
barcode module is a whole number of dots - nothing is rescaled by the browser or the printer driver,
which is what makes bars fuzzy and text unreadable on small labels. Two outputs:

* SVG with physical size (width="2in"), for on-screen preview and browser printing,
Two label styles: a QR code (readable by phone cameras; holds a link to the asset's live record) with the
number beside it, or a Code 128 barcode (handheld scanners) with the number underneath.

* PDF of exactly the label size (vector, built-in Helvetica), which prints at true size from any
  PC and can hold one page per label for batch printing.

No third-party dependencies.
"""

from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import escape

from .barcode import GS, code128_modules, code128_values

# Common label stock (width x height, inches). Brady/Zebra/Dymo all sell these sizes.
LABEL_SIZES: Dict[str, Tuple[float, float]] = {
    "2x1": (2.0, 1.0),
    "2.25x1.25": (2.25, 1.25),
    "3x1": (3.0, 1.0),
    "3x2": (3.0, 2.0),
    "4x2": (4.0, 2.0),
}
PRINTER_DPI = (203, 300, 600)
DEFAULT_SIZE, DEFAULT_DPI = "2x1", 300

# Helvetica advance widths (1/1000 em), regular and bold, for the characters labels use.
_W_REG = {" ": 278, "!": 278, '"': 355, "#": 556, "$": 556, "%": 889, "&": 667, "'": 191, "(": 333, ")": 333,
          "*": 389, "+": 584, ",": 278, "-": 333, ".": 278, "/": 278, ":": 278, ";": 278, "<": 584, "=": 584,
          ">": 584, "?": 556, "@": 1015, "[": 278, "\\": 278, "]": 278, "^": 469, "_": 556, "`": 333,
          "{": 334, "|": 260, "}": 334, "~": 584,
          "A": 667, "B": 667, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722, "I": 278, "J": 500,
          "K": 667, "L": 556, "M": 833, "N": 722, "O": 778, "P": 667, "Q": 778, "R": 722, "S": 667, "T": 611,
          "U": 722, "V": 667, "W": 944, "X": 667, "Y": 667, "Z": 611,
          "a": 556, "b": 556, "c": 500, "d": 556, "e": 556, "f": 278, "g": 556, "h": 556, "i": 222, "j": 222,
          "k": 500, "l": 222, "m": 833, "n": 556, "o": 556, "p": 556, "q": 556, "r": 333, "s": 500, "t": 278,
          "u": 556, "v": 500, "w": 722, "x": 500, "y": 500, "z": 500}
_W_REG.update({str(d): 556 for d in range(10)})
_W_BOLD = {**_W_REG, **{"A": 722, "B": 722, "C": 722, "D": 722, "E": 667, "F": 611, "G": 778, "H": 722,
                        "I": 278, "J": 556, "K": 722, "L": 611, "M": 833, "N": 722, "O": 778, "P": 667,
                        "Q": 778, "R": 722, "S": 667, "T": 611, "U": 722, "V": 667, "W": 944, "X": 667,
                        "Y": 667, "Z": 611, "a": 556, "b": 611, "c": 556, "d": 611, "e": 556, "f": 333,
                        "g": 611, "h": 611, "i": 278, "j": 278, "k": 556, "l": 278, "m": 889, "n": 611,
                        "o": 611, "p": 611, "q": 611, "r": 389, "s": 556, "t": 333, "u": 611, "v": 556,
                        "w": 778, "x": 556, "y": 556, "z": 500, "-": 333, ":": 333, "/": 278}}


def text_width(text: str, size: float, bold: bool = False) -> float:
    widths = _W_BOLD if bold else _W_REG
    return sum(widths.get(ch, 600) for ch in text) * size / 1000.0


def parse_size(size: Optional[str]) -> Tuple[float, float]:
    """'2x1' or a custom 'WxH' in inches (0.75 - 8)."""
    size = (size or DEFAULT_SIZE).lower().replace(" ", "").replace("in", "").replace('"', "")
    if size in LABEL_SIZES:
        return LABEL_SIZES[size]
    try:
        w, h = (float(v) for v in size.split("x"))
    except ValueError:
        raise ValueError(f"Label size must look like 2x1 (inches); known sizes: {', '.join(LABEL_SIZES)}")
    if not (0.75 <= w <= 8 and 0.5 <= h <= 8):
        raise ValueError("Label size out of range (0.75-8 in wide, 0.5-8 in high)")
    return w, h


@dataclass
class TextLine:
    text: str
    x: float              # centre, dots
    baseline: float       # dots from the top
    size: float           # font size, dots
    bold: bool
    fit_width: Optional[float] = None   # condense the text to exactly this width (dots) when set


@dataclass
class LabelLayout:
    width_in: float
    height_in: float
    dpi: int
    bars: List[Tuple[float, float]] = field(default_factory=list)   # (x, width) in dots
    bar_top: float = 0
    bar_height: float = 0
    module_dots: int = 0
    lines: List[TextLine] = field(default_factory=list)
    rects: List[Tuple[float, float, float, float]] = field(default_factory=list)   # (x, y, w, h) in dots: QR modules
    qr_version: Optional[int] = None

    @property
    def width(self) -> float:
        return self.width_in * self.dpi

    @property
    def height(self) -> float:
        return self.height_in * self.dpi


def layout_label(code: str, info_lines: Sequence[str] = (), *, size: Optional[str] = None,
                 dpi: int = DEFAULT_DPI, gs1: bool = False, human_readable: Optional[str] = None) -> LabelLayout:
    """Code 128 barcode, the code in bold underneath, then as many info lines as fit (in order)."""
    if dpi not in PRINTER_DPI:
        raise ValueError(f"Printer resolution must be one of {PRINTER_DPI} dpi")
    w_in, h_in = parse_size(size)
    lay = LabelLayout(w_in, h_in, dpi)
    W, H, D = lay.width, lay.height, dpi
    scale = max(1.0, min(h_in, w_in / 2.0))            # bigger labels get bigger text
    margin_x, margin_y = 0.06 * D, 0.055 * D
    avail_w = W - 2 * margin_x

    # Barcode: whole-dot modules, ~10-20 mil X-dimension, 10-module quiet zones.
    widths = code128_modules(code128_values(code, gs1=gs1))
    total_modules = sum(widths) + 20
    max_module = max(1, round(0.02 * D * scale))
    lay.module_dots = max(1, min(int(avail_w // total_modules), max_module))
    min_dots = max(2, -(-int(0.0065 * D * 1000) // 1000))   # >= ~6.5 mil and >= 2 dots, or scanners struggle
    if lay.module_dots < min_dots:
        raise ValueError(f"'{code}' is too long for a {w_in:g} x {h_in:g} in label at {dpi} dpi: the bars would be "
                         f"{lay.module_dots / D * 1000:.1f} mil wide. Use a wider label or a higher-resolution printer.")
    bar_w = sum(widths) * lay.module_dots
    x = float(int((W - bar_w) // 2))                    # start on a whole dot so every bar edge does too
    for i, wmod in enumerate(widths):
        if i % 2 == 0:
            lay.bars.append((x, wmod * lay.module_dots))
        x += wmod * lay.module_dots

    tag_size = 10 / 72 * D * scale
    info_size = 6.5 / 72 * D * scale
    tag_lh, info_lh = tag_size * 1.08, info_size * 1.2
    text_budget = H - 2 * margin_y - tag_lh
    n_info = 0
    while n_info < len(info_lines) and text_budget - (n_info + 1) * info_lh >= 0.38 * H:
        n_info += 1
    lay.bar_top = float(round(margin_y))
    lay.bar_height = float(int(H - 2 * margin_y - tag_lh - n_info * info_lh - 0.02 * D))

    def add(text: str, baseline: float, size: float, bold: bool):
        text = " ".join((text or "").replace(GS, "").split())
        if not text:
            return
        natural = text_width(text, size, bold)
        fit = avail_w if natural > avail_w else None
        if fit and natural > avail_w * 1.35:           # too long even condensed: shorten with an ellipsis
            while text and text_width(text + "...", size, bold) > avail_w * 1.35:
                text = text[:-1]
            text = text.rstrip() + "..."
        lay.lines.append(TextLine(text, W / 2, baseline, size, bold, fit))

    y = lay.bar_top + lay.bar_height + 0.02 * D + tag_size * 0.92
    add(human_readable if human_readable is not None else code, y, tag_size, True)
    for line in list(info_lines)[:n_info]:
        y += info_lh
        add(line, y, info_size, False)
    return lay


def _fit_text(lay: LabelLayout, text: str, cx: float, baseline: float, max_pt: float, min_pt: float,
              avail_w: float, bold: bool = True) -> float:
    """Largest font size (max_pt..min_pt) at which the text fits; condensed below min_pt. Returns size in dots."""
    D = lay.dpi
    size = max_pt / 72 * D
    while size > min_pt / 72 * D and text_width(text, size, bold) > avail_w:
        size -= 0.25 / 72 * D
    natural = text_width(text, size, bold)
    lay.lines.append(TextLine(text, cx, baseline, size, bold, avail_w if natural > avail_w else None))
    return size


def layout_qr_label(payload: str, text: str, *, size: Optional[str] = None, dpi: int = DEFAULT_DPI) -> LabelLayout:
    """QR code (whole-dot modules, 4-module quiet zone) with `text` in large bold type beside or under it."""
    import segno   # pure-Python QR encoder (ISO/IEC 18004)
    if dpi not in PRINTER_DPI:
        raise ValueError(f"Printer resolution must be one of {PRINTER_DPI} dpi")
    w_in, h_in = parse_size(size)
    lay = LabelLayout(w_in, h_in, dpi)
    W, H, D = lay.width, lay.height, dpi
    qr = segno.make(payload, error="m", boost_error=True, micro=False)
    n = len(qr.matrix)
    lay.qr_version = qr.version
    side_by_side = w_in >= 1.3 * h_in
    margin = round(0.05 * D)
    box = (H - 2 * margin) if side_by_side else min(W - 2 * margin, 0.62 * H)
    # Quiet zone: 4 modules, part of which may be the label's own blank margin.
    module = int((box + 2 * margin) // (n + 8))
    module = min(module, round(0.04 * D * max(1.0, min(h_in, w_in / 2))))      # don't go absurdly large
    min_dots = max(2, -(-int(0.0095 * D * 1000) // 1000))                       # ~10 mil for phone cameras
    if module < min_dots:
        raise ValueError(f"The QR code doesn't fit a {w_in:g} x {h_in:g} in label at {dpi} dpi "
                         f"(squares would be {module / D * 1000:.1f} mil). Use a larger label.")
    lay.module_dots = module
    size_dots = n * module
    if side_by_side:
        x0 = max(4 * module - margin, 0) + margin
        y0 = int((H - size_dots) // 2)
    else:
        x0 = int((W - size_dots) // 2)
        y0 = max(4 * module - margin, 0) + margin
    for row_i, row in enumerate(qr.matrix):
        col = 0
        while col < n:
            if row[col]:
                start = col
                while col < n and row[col]:
                    col += 1
                lay.rects.append((x0 + start * module, y0 + row_i * module, (col - start) * module, module))
            else:
                col += 1
    scale = max(1.0, min(h_in, w_in / 2.0))
    if side_by_side:
        left = x0 + size_dots + 4 * module
        avail = W - margin - left
        size_ = 18 * scale
        cx = left + avail / 2
        fs = _fit_text(lay, text, cx, 0, size_, 8 * scale, avail)
        lay.lines[-1].baseline = H / 2 + fs * 0.36          # vertically centred (cap height ~0.72 em)
    else:
        top = y0 + size_dots + 3 * module
        fs = _fit_text(lay, text, W / 2, 0, 16 * scale, 8 * scale, W - 2 * margin)
        lay.lines[-1].baseline = min(H - margin, top + (H - margin - top) / 2 + fs * 0.36)
    return lay


# ---------------------------------------------------------------------------- SVG

def to_svg(lay: LabelLayout) -> str:
    bars = "".join(f'<rect x="{x:.0f}" y="{lay.bar_top:.0f}" width="{w:.0f}" height="{lay.bar_height:.0f}"/>'
                   for x, w in lay.bars)
    bars += "".join(f'<rect x="{x:.0f}" y="{y:.0f}" width="{w:.0f}" height="{h:.0f}"/>' for x, y, w, h in lay.rects)
    texts = []
    for t in lay.lines:
        fit = f' textLength="{t.fit_width:.0f}" lengthAdjust="spacingAndGlyphs"' if t.fit_width else ""
        weight = ' font-weight="bold"' if t.bold else ""
        texts.append(f'<text x="{t.x:.1f}" y="{t.baseline:.1f}" text-anchor="middle" font-size="{t.size:.1f}"'
                     f'{weight}{fit}>{escape(t.text)}</text>')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{lay.width_in:g}in" height="{lay.height_in:g}in" '
            f'viewBox="0 0 {lay.width:.0f} {lay.height:.0f}" data-dpi="{lay.dpi}">'
            f'<rect width="100%" height="100%" fill="#fff"/>'
            f'<g fill="#000" shape-rendering="crispEdges">{bars}</g>'
            f'<g fill="#000" font-family="Helvetica, Arial, Liberation Sans, sans-serif" '
            f'text-rendering="geometricPrecision">{"".join(texts)}</g></svg>')


# ---------------------------------------------------------------------------- PDF

def _pdf_text(s: str) -> bytes:
    raw = s.encode("cp1252", "replace")
    return raw.replace(b"\\", b"\\\\").replace(b"(", b"\\(").replace(b")", b"\\)")


def _page_content(lay: LabelLayout) -> bytes:
    """Drawn in printer dots (a 72/dpi scale), so bar edges land exactly on dot boundaries -
    coordinates rounded in points would shift edges by a dot at resolutions like 203 dpi."""
    k = 72.0 / lay.dpi
    H = lay.height
    out = [b"%.10f 0 0 %.10f 0 0 cm" % (k, k), b"0 g"]
    for x, w in lay.bars:
        out.append(b"%d %d %d %d re" % (round(x), round(H - lay.bar_top - lay.bar_height), round(w), round(lay.bar_height)))
    for x, y, w, h in lay.rects:
        out.append(b"%d %d %d %d re" % (round(x), round(H - y - h), round(w), round(h)))
    out.append(b"f")
    for t in lay.lines:
        natural = text_width(t.text, t.size, t.bold)
        target = t.fit_width if t.fit_width else natural
        hscale = 100.0 * target / natural if natural else 100.0
        x = t.x - target / 2
        out.append(b"BT /%s %.2f Tf %.1f Tz 1 0 0 1 %.2f %.2f Tm (%s) Tj ET" % (
            b"F1" if t.bold else b"F2", t.size, hscale, x, H - t.baseline, _pdf_text(t.text)))
    return b"\n".join(out)


def to_pdf(layouts: Sequence[LabelLayout], title: str = "Labels") -> bytes:
    """One page per label, each exactly the label size."""
    if not layouts:
        raise ValueError("No labels to print")
    objs: List[bytes] = []

    def add(body: bytes) -> int:
        objs.append(body)
        return len(objs)

    catalog = add(b"")                  # filled in below
    pages = add(b"")
    f1 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>")
    f2 = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>")
    kids = []
    for lay in layouts:
        content = zlib.compress(_page_content(lay))
        c = add(b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(content) + content + b"\nendstream")
        w, h = lay.width_in * 72, lay.height_in * 72
        kids.append(add(b"<< /Type /Page /Parent %d 0 R /MediaBox [0 0 %.2f %.2f] /Contents %d 0 R "
                        b"/Resources << /Font << /F1 %d 0 R /F2 %d 0 R >> >> >>" % (pages, w, h, c, f1, f2)))
    objs[catalog - 1] = (b"<< /Type /Catalog /Pages %d 0 R /ViewerPreferences << /PrintScaling /None >> >>" % pages)
    objs[pages - 1] = b"<< /Type /Pages /Count %d /Kids [%s] >>" % (len(kids), b" ".join(b"%d 0 R" % k for k in kids))
    info = add(b"<< /Title (%s) /Producer (GMP Asset Manager) >>" % _pdf_text(title))

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = []
    for i, body in enumerate(objs, start=1):
        offsets.append(len(out))
        out += b"%d 0 obj\n" % i + body + b"\nendobj\n"
    xref = len(out)
    out += b"xref\n0 %d\n0000000000 65535 f \n" % (len(objs) + 1)
    out += b"".join(b"%010d 00000 n \n" % o for o in offsets)
    out += b"trailer\n<< /Size %d /Root %d 0 R /Info %d 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, catalog, info, xref)
    return bytes(out)
