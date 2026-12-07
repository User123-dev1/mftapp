"""Barcode labels sized for real label stock (e.g. Brady i3300, 300 dpi, 2 x 1 in)."""
import re
import zlib

import pytest

from gmp_assets import labels as L
from gmp_assets.barcode import code128_modules, code128_values

PUMP = {"description": "Peristaltic pump, Watson-Marlow 520Du with 313D2 pumphead (Line 3 filling)",
        "category": "equipment", "gmp_impact": "none", "location_code": "WS-1"}


def test_layout_in_whole_printer_dots():
    lay = L.layout_label("ACME-000123", ["Pump", "Cal due: 2027-03-15"], size="2x1", dpi=300)
    assert (lay.width, lay.height) == (600, 300)
    assert lay.module_dots == 3                                  # 10 mil X-dimension
    assert all(float(x).is_integer() and float(w).is_integer() for x, w in lay.bars)
    widths = code128_modules(code128_values("ACME-000123"))
    assert sum(w for _, w in lay.bars) == sum(widths[0::2]) * 3  # bars only, exact modules
    assert lay.lines[0].text == "ACME-000123" and lay.lines[0].bold


def test_text_sizes_are_readable_and_fit():
    lay = L.layout_label("ACME-000123", [PUMP["description"], "Cal due: 2027-03-15", "Location: WS-1", "Acme - Accra"],
                         size="2x1", dpi=300)
    tag, *info = lay.lines
    assert round(tag.size * 72 / 300, 1) == 10.0                    # 10 pt
    assert all(round(t.size * 72 / 300, 1) == 6.5 for t in info)    # 6.5 pt
    assert len(info) == 3                                            # only what fits on a 1 in label
    assert info[0].fit_width and info[0].text.endswith("...")       # long text condensed, then shortened
    bottom = max(t.baseline for t in lay.lines)
    assert bottom < lay.height and lay.bar_top + lay.bar_height < tag.baseline - tag.size * 0.7


def test_svg_has_physical_size():
    svg = L.to_svg(L.layout_label("QC-LAB-02", ["LOCATION: QC lab"], size="2x1", dpi=300))
    assert 'width="2in" height="1in"' in svg and 'viewBox="0 0 600 300"' in svg and "crispEdges" in svg


def test_pdf_exact_page_size_and_pages():
    pdf = L.to_pdf([L.layout_label(t, ["x"], size="2x1", dpi=300) for t in ("ACME-000001", "ACME-000002")])
    assert pdf.startswith(b"%PDF-1.4") and pdf.rstrip().endswith(b"%%EOF")
    assert pdf.count(b"/MediaBox [0 0 144.00 72.00]") == 2          # 2 x 1 in, one page per label
    stream = re.search(rb"stream\n(.*?)\nendstream", pdf, re.S).group(1)
    content = zlib.decompress(stream)
    assert content.startswith(b"0.2400000000 0 0 0.2400000000 0 0 cm")   # drawn in printer dots
    assert re.search(rb"\n\d+ \d+ \d+ \d+ re", content)                 # integer bar coordinates


def test_sizes_and_resolutions_validated():
    with pytest.raises(ValueError):
        L.layout_label("A1", [], size="banana")
    with pytest.raises(ValueError):
        L.layout_label("A1", [], dpi=250)
    with pytest.raises(ValueError, match="too long"):
        L.layout_label("LONGPREFIX-123456", [], size="2x1", dpi=203)    # bars would be < 6.5 mil
    assert L.parse_size("2.5x1.5") == (2.5, 1.5)


def test_printed_barcode_decodes():
    zxing = pytest.importorskip("zxingcpp")
    Image = pytest.importorskip("PIL.Image")
    lay = L.layout_label("ACME-000123", ["Pump"], size="2x1", dpi=300)
    img = Image.new("1", (int(lay.width), int(lay.height)), 1)
    for x, w in lay.bars:                                   # rasterise exactly as a 300 dpi printer would
        for xx in range(int(x), int(x + w)):
            for yy in range(int(lay.bar_top), int(lay.bar_top + lay.bar_height)):
                img.putpixel((xx, yy), 0)
    assert [r.text for r in zxing.read_barcodes(img.convert("L"))] == ["ACME-000123"]


def test_label_api(api):
    api.ok("admin", "post", "/api/locations", status=201, json={"code": "WS-1", "name": "Workshop"})
    a = api.ok("tech1", "post", "/api/assets", status=201, json=PUMP)["asset_tag"]
    b = api.ok("tech1", "post", "/api/assets", status=201, json=PUMP | {"description": "Balance"})["asset_tag"]

    svg = api.ok("tech1", "get", f"/api/assets/{a}/label.svg")
    assert 'width="2in" height="1in"' in svg and a in svg            # default: 2 x 1 in at 300 dpi
    assert 'width="4in" height="2in"' in api.ok("tech1", "get", f"/api/assets/{a}/label.svg?size=4x2&dpi=203")

    r = api.call("tech1", "get", f"/api/assets/{a}/label.pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content.startswith(b"%PDF")

    r = api.call("tech1", "get", f"/api/assets/labels.pdf?tags={a},{b}&size=2x1")
    assert r.status_code == 200 and r.content.count(b"/Type /Page ") == 2

    r = api.call("tech1", "get", "/api/assets/labels.csv")
    rows = r.content.decode("utf-8-sig").splitlines()
    assert rows[0].startswith("asset_tag,description,location_code") and len(rows) == 3
    assert any(a in row and "Workshop" in row for row in rows)

    assert api.call("tech1", "get", f"/api/assets/{a}/label.svg?size=banana").status_code == 422
    loc = api.call("tech1", "get", "/api/locations/WS-1/label.pdf?size=3x1")
    assert loc.status_code == 200 and b"/MediaBox [0 0 216.00 72.00]" in loc.content
    opts = api.ok("tech1", "get", "/api/labels/options")
    assert opts["default_size"] == "2x1" and opts["default_dpi"] == 300 and 300 in opts["dpi"]


# ---- QR labels: phone cameras; number only on the label, details in the linked record ----------

def test_qr_label_layout_and_decode():
    url = "HTTPS://ASSETS-ABELZETACO.MSAPPPROXY.NET/A/ABZ-000001"
    lay = L.layout_qr_label(url, "ABZ-000001", size="2x1", dpi=300)
    assert [t.text for t in lay.lines] == ["ABZ-000001"]              # only the asset number is printed
    assert lay.module_dots >= 8 and all(float(v).is_integer() for r in lay.rects for v in r)
    xs = [x for x, _, _, _ in lay.rects]
    assert min(xs) >= 4 * lay.module_dots - 15 and lay.lines[0].x > max(x + w for x, _, w, _ in lay.rects)
    zxing = pytest.importorskip("zxingcpp")
    Image = pytest.importorskip("PIL.Image")
    img = Image.new("L", (int(lay.width), int(lay.height)), 255)
    for x, y, w, h in lay.rects:
        img.paste(0, (int(x), int(y), int(x + w), int(y + h)))
    assert [r.text for r in zxing.read_barcodes(img)] == [url]


def test_qr_too_small_is_refused():
    with pytest.raises(ValueError, match="doesn't fit"):
        L.layout_qr_label("x" * 1500, "A1", size="2x1", dpi=203)


def test_label_styles_and_asset_link(api, app):
    api.ok("admin", "post", "/api/locations", status=201, json={"code": "WS-1", "name": "Workshop"})
    tag = api.ok("tech1", "post", "/api/assets", status=201, json=PUMP)["asset_tag"]

    qr_svg = api.ok("tech1", "get", f"/api/assets/{tag}/label.svg")          # default style: QR
    assert tag in qr_svg and "Workshop" not in qr_svg and "pump" not in qr_svg.lower()
    bar_svg = api.ok("tech1", "get", f"/api/assets/{tag}/label.svg?style=code128")
    assert tag in bar_svg and qr_svg != bar_svg and "Workshop" not in bar_svg
    assert api.call("tech1", "get", f"/api/assets/{tag}/label.svg?style=braille").status_code == 422
    opts = api.ok("tech1", "get", "/api/labels/options")
    assert opts["styles"] == ["qr", "code128"] and opts["default_style"] == "qr"

    # The QR's link opens the app on the asset; it is just a redirect (sign-in happens in the app).
    for path in (f"/A/{tag}", f"/a/{tag.lower()}"):
        r = api.client.get(path, follow_redirects=False)
        assert r.status_code == 302 and r.headers["location"] == f"/#asset={tag}"
    assert api.client.get("/A/..%2Fetc", follow_redirects=False).status_code == 404

    # Scanning the QR inside the app finds the asset too
    link = app.state.service.asset_link(tag) if hasattr(app.state, "service") else f"HTTPS://X/A/{tag}"
    scan = api.ok("tech1", "post", "/api/scan", json={"data": link})
    assert scan["match_type"] == "asset" and scan["asset"]["asset_tag"] == tag

    loc = api.ok("tech1", "get", "/api/locations/WS-1/label.svg")            # location QR holds the code
    assert "WS-1" in loc
