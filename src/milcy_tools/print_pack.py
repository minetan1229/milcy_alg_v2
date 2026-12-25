"""Exact-scale A4 100% Print Pack PDF & Inspection Sheet generator (REQ-PRT-001/002).

Layer boundary (ADR-1 / T-10 sec 3):
- L3 (``milcy_tools``) consumes ONLY the frozen L2 Print Pack JSON DTO.
- Validates the DTO fail-closed (including SHA-256 ``template_hash`` and
  independent geometry/text sanitization) before rendering any PDF bytes.
- Writes deterministic (``invariant=1``) exact ISO A4 (210.0 x 297.0 mm) vector
  PDF with:
  * ``/ViewerPreferences << /PrintScaling /None >>`` (100% no-scaling metadata)
  * 4.0 mm non-printable margin inner extension guide + Y_long_edge grain arrow
  * 100.0 mm X and Y calibration scale bars (+/- 0.5 mm)
  * 4-corner duplex registration crosshairs (+/- 1.0 mm) doubling as
    non-interfering 330.34 mm diagonal skew check (no lines crossing fold zone)
  * Color/dash-coded fold lines (valley/mountain/crease) with step tags
  * Exposed aft-wing post-fold 4-4-4-1 ID labels + Level-Q vector QR per specimen
  * Paginated step-by-step folding guide & dimensional/environmental inspection log
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Any

from reportlab.graphics import renderPDF
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Drawing
from reportlab.lib import colors
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

from milcy.contracts.ids import format_label_id
from milcy.geometry.print_dto import validate_print_pack_dto
from milcy.runtime.checkpoint import atomic_write_bytes

A4_W_MM = 210.0
A4_H_MM = 297.0
MARGIN_GUIDE_MM = 4.0
REG_INSET_MM = 12.0
CORNER_DIAG_MM = math.hypot(
    A4_W_MM - 2 * REG_INSET_MM, A4_H_MM - 2 * REG_INSET_MM
)  # 330.34 mm
EXPOSED_ID_Y_TOP_MM = 195.0  # Aft wing zone: exposed after nose folds


def _y_pdf(y_top_mm: float) -> float:
    """Convert top-left DTO Y coordinate (mm) to PDF bottom-left Y (pt)."""
    return (A4_H_MM - y_top_mm) * mm


def _draw_crosshair(c: canvas.Canvas, x_mm: float, y_top_mm: float) -> None:
    """Draw a precision +/- 1.0 mm duplex registration crosshair."""
    cx = x_mm * mm
    cy = _y_pdf(y_top_mm)
    r = 3.0 * mm
    c.saveState()
    c.setStrokeColor(colors.black)
    c.setLineWidth(0.4)
    c.line(cx - r, cy, cx + r, cy)
    c.line(cx, cy - r, cx, cy + r)
    c.circle(cx, cy, 1.5 * mm, stroke=1, fill=0)
    c.restoreState()


def _draw_qr(
    c: canvas.Canvas,
    payload: str,
    x_mm: float,
    y_top_mm: float,
    size_mm: float = 18.0,
) -> None:
    """Render a crisp Level-Q vector QR code at (x_mm, y_top_mm) top-left."""
    qr = QrCodeWidget(payload, barLevel="Q")
    bounds = qr.getBounds()
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    size_pt = size_mm * mm
    d = Drawing(size_pt, size_pt, transform=[size_pt / w, 0, 0, size_pt / h, 0, 0])
    d.add(qr)
    renderPDF.draw(d, c, x_mm * mm, _y_pdf(y_top_mm + size_mm))


def _draw_margin_and_registration(c: canvas.Canvas, side_label: str) -> None:
    """Draw 4 mm margin guide, 4 corner registration marks, and grain arrow."""
    c.saveState()
    c.setStrokeColor(colors.HexColor("#9CA3AF"))
    c.setLineWidth(0.35)
    c.setDash(2, 2)
    c.rect(
        MARGIN_GUIDE_MM * mm,
        MARGIN_GUIDE_MM * mm,
        (A4_W_MM - 2 * MARGIN_GUIDE_MM) * mm,
        (A4_H_MM - 2 * MARGIN_GUIDE_MM) * mm,
        stroke=1,
        fill=0,
    )
    c.restoreState()

    for rx in (REG_INSET_MM, A4_W_MM - REG_INSET_MM):
        for ry in (REG_INSET_MM, A4_H_MM - REG_INSET_MM):
            _draw_crosshair(c, rx, ry)

    c.saveState()
    c.setFont("Helvetica-Bold", 6.8)
    c.setFillColor(colors.HexColor("#374151"))
    c.drawCentredString(
        (A4_W_MM / 2.0) * mm,
        _y_pdf(8.5),
        f"ISO A4 100% ACTUAL SIZE (NO SCALING) | "
        f"DUPLEX: LONG-EDGE BINDING | {side_label}",
    )
    # Paper grain indicator along left margin (Y_long_edge)
    gx = 7.5 * mm
    c.setStrokeColor(colors.HexColor("#4B5563"))
    c.setLineWidth(0.5)
    c.line(gx, _y_pdf(125.0), gx, _y_pdf(155.0))
    c.line(gx, _y_pdf(125.0), gx - 1.2 * mm, _y_pdf(128.0))
    c.line(gx, _y_pdf(125.0), gx + 1.2 * mm, _y_pdf(128.0))
    c.saveState()
    c.translate(10.5 * mm, _y_pdf(140.0))
    c.rotate(90)
    c.setFont("Helvetica", 5.8)
    c.drawCentredString(0, 0, "GRAIN: Y_LONG_EDGE")
    c.restoreState()
    c.restoreState()


def _draw_calibration_bars(c: canvas.Canvas) -> None:
    """Draw 100.0 mm X/Y scale bars and corner-crosshair diagonal skew spec."""
    c.saveState()
    c.setStrokeColor(colors.black)
    c.setFillColor(colors.black)
    c.setLineWidth(0.6)
    c.setFont("Helvetica", 6.5)

    # X-axis 100.0 mm bar in bottom margin (y_top = 285 mm)
    x0, x1, yx = 22.0, 122.0, 285.0
    c.line(x0 * mm, _y_pdf(yx), x1 * mm, _y_pdf(yx))
    for tick in range(0, 101, 10):
        th = 2.0 if tick in (0, 50, 100) else 1.1
        c.line(
            (x0 + tick) * mm,
            _y_pdf(yx - th),
            (x0 + tick) * mm,
            _y_pdf(yx + th),
        )
    c.drawString(x0 * mm, _y_pdf(yx - 3.8), "X SCALE: 100.0 mm (+/- 0.5 mm)")

    # Diagonal skew check via 4-corner crosshairs (avoids crossing fold zone)
    c.drawString(
        128.0 * mm,
        _y_pdf(yx - 1.0),
        f"CORNER DIAG: {CORNER_DIAG_MM:.2f} mm (+/- 1.0)",
    )

    # Y-axis 100.0 mm bar near right margin (x = 197 mm, y_top = 175..275 mm)
    xy, y0, y1 = 197.0, 175.0, 275.0
    c.line(xy * mm, _y_pdf(y0), xy * mm, _y_pdf(y1))
    for tick in range(0, 101, 10):
        tw = 2.0 if tick in (0, 50, 100) else 1.1
        c.line(
            (xy - tw) * mm,
            _y_pdf(y0 + tick),
            (xy + tw) * mm,
            _y_pdf(y0 + tick),
        )
    c.saveState()
    c.translate(192.8 * mm, _y_pdf(225.0))
    c.rotate(90)
    c.drawCentredString(0, 0, "Y SCALE: 100.0 mm (+/- 0.5 mm)")
    c.restoreState()
    c.restoreState()


def _draw_fold_lines(c: canvas.Canvas, fold_lines: list[dict[str, Any]]) -> None:
    """Render compiled 2D crease lines with distinct valley/mountain/crease styles."""
    for line in fold_lines:
        ftype = line["fold_type"]
        x0, y0 = float(line["x0_mm"]), float(line["y0_mm"])
        x1, y1 = float(line["x1_mm"]), float(line["y1_mm"])
        step_idx = int(line["step_index"])

        c.saveState()
        if ftype == "valley":
            c.setStrokeColor(colors.HexColor("#1D4ED8"))
            c.setLineWidth(0.75)
            c.setDash()
        elif ftype == "mountain":
            c.setStrokeColor(colors.HexColor("#DC2626"))
            c.setLineWidth(0.75)
            c.setDash(5, 3)
        else:
            c.setStrokeColor(colors.HexColor("#4B5563"))
            c.setLineWidth(0.6)
            c.setDash(4, 2, 1, 2)

        c.line(x0 * mm, _y_pdf(y0), x1 * mm, _y_pdf(y1))

        mx = (x0 + x1) / 2.0
        my = (y0 + y1) / 2.0
        c.setFont("Helvetica-Bold", 6)
        c.setFillColor(colors.HexColor("#111827"))
        c.drawString((mx + 1.0) * mm, _y_pdf(my - 1.0), f"S{step_idx}")
        c.restoreState()


def _draw_exposed_id_block(
    c: canvas.Canvas,
    *,
    design_name: str,
    design_id: str,
    batch_id: str,
    specimen_id: str,
    template_hash: str,
    x_mm: float,
    y_top_mm: float,
) -> None:
    """Draw exposed aft-wing 4-4-4-1 human-readable ID block + Level-Q QR."""
    d_lbl = format_label_id(design_id)
    b_lbl = format_label_id(batch_id)
    s_lbl = format_label_id(specimen_id)
    qr_payload = f"{design_id}|{batch_id}|{specimen_id}|{template_hash[:16]}"

    c.saveState()
    c.setStrokeColor(colors.HexColor("#374151"))
    c.setFillColor(colors.white)
    c.setLineWidth(0.5)
    c.rect(x_mm * mm, _y_pdf(y_top_mm + 24.0), 72.0 * mm, 24.0 * mm, stroke=1, fill=1)
    c.setFillColor(colors.black)
    c.setFont("Helvetica-Bold", 7.5)
    c.drawString((x_mm + 2.0) * mm, _y_pdf(y_top_mm + 4.5), design_name)
    c.setFont("Courier-Bold", 6.5)
    c.drawString((x_mm + 2.0) * mm, _y_pdf(y_top_mm + 9.0), f"D: {d_lbl}")
    c.drawString((x_mm + 2.0) * mm, _y_pdf(y_top_mm + 13.0), f"B: {b_lbl}")
    c.drawString((x_mm + 2.0) * mm, _y_pdf(y_top_mm + 17.0), f"S: {s_lbl}")
    c.setFont("Courier", 5.8)
    c.drawString(
        (x_mm + 2.0) * mm,
        _y_pdf(y_top_mm + 21.2),
        f"H: {template_hash[:16]}",
    )
    c.restoreState()

    _draw_qr(c, qr_payload, x_mm + 52.0, y_top_mm + 3.0, size_mm=18.0)


def _chunk_specimen_lines(specimen_ids: list[str], per_line: int = 4) -> list[str]:
    labels = [format_label_id(s) for s in specimen_ids]
    lines: list[str] = []
    for i in range(0, len(labels), per_line):
        prefix = f"Specimens ({len(labels)}): " if i == 0 else "  "
        lines.append(prefix + ", ".join(labels[i : i + per_line]))
    return lines


def _draw_inspection_pages(c: canvas.Canvas, dto: dict[str, Any]) -> None:
    """Draw step-by-step folding guide & inspection sheet with safe pagination."""

    def _new_page(title: str) -> float:
        c.setFont("Helvetica-Bold", 13)
        c.drawString(16 * mm, _y_pdf(18.0), title)
        return 26.0

    y = _new_page("MILCY Print Pack & Inspection Sheet")

    c.setFont("Helvetica", 8.5)
    d_lbl = format_label_id(dto["design_id"])
    b_lbl = format_label_id(dto["print_batch_id"])
    ps = dto["paper_spec"]
    ni = dto["nominal_inspection"]
    meta_lines = [
        (
            f"Design: {dto['design_name']}  |  Split: {dto['split']}  |  "
            f"AST: {dto['ast_schema_version']}"
        ),
        f"Design ID: {d_lbl}  |  Print Batch ID: {b_lbl}",
        f"Template Hash (SHA-256): {dto['template_hash']}",
        (
            f"Paper: {ps['format']} ({ps['width_mm']:.0f}x{ps['height_mm']:.0f} mm), "
            f"{ps['gsm']:.0f} g/m^2, t={ps['thickness_mm']} mm, "
            f"grain={ps['grain_direction']}"
        ),
        "Print Rule: Set OS/driver scaling to 100% (Actual Size), Long-Edge Duplex.",
        *_chunk_specimen_lines(dto["specimen_ids"], per_line=4),
    ]
    for line in meta_lines:
        if y > 275.0:
            c.showPage()
            y = _new_page("MILCY Print Pack & Inspection Sheet (cont.)")
            c.setFont("Helvetica", 8.5)
        c.drawString(16 * mm, _y_pdf(y), line)
        y += 4.8

    # Folding steps section
    y += 4.0
    if y > 265.0:
        c.showPage()
        y = _new_page("MILCY Print Pack & Inspection Sheet (cont.)")
    c.setFont("Helvetica-Bold", 10)
    c.drawString(
        16 * mm,
        _y_pdf(y),
        "1. Folding Steps (Valley=Solid Blue, Mountain=Dashed Red)",
    )
    y += 5.8
    c.setFont("Helvetica", 8)
    for step in dto["steps"]:
        if y > 275.0:
            c.showPage()
            y = _new_page("MILCY Print Pack & Inspection Sheet (cont.)")
            c.setFont("Helvetica", 8)
        sym_txt = "L/R symmetric" if step["symmetric"] else "single"
        desc = step.get("description") or step["op"]
        row = (
            f"Step {step['step_index']:02d}: [{step['op']}] {desc} "
            f"(angle={step['fold_angle_deg']:.1f} deg, {sym_txt})"
        )
        c.drawString(18 * mm, _y_pdf(y), row)
        y += 4.6

    # Inspection table (paginate cleanly if remaining height < 100 mm)
    check_rows = [
        ("X Scale Bar (100.0 mm)", f"100.0 +/- {ni['scale_tol_mm']:.1f} mm"),
        ("Y Scale Bar (100.0 mm)", f"100.0 +/- {ni['scale_tol_mm']:.1f} mm"),
        (
            "Corner Crosshair Diagonal Skew",
            f"{CORNER_DIAG_MM:.2f} +/- 1.00 mm",
        ),
        ("Duplex Front/Back Registration", f"<= {ni['registration_tol_mm']:.1f} mm"),
        (
            "Pre-Fold Sheet Mass (0.01 g)",
            f"{ni['mass_nominal_g']:.2f} +/- {ni['mass_tol_g']:.2f} g",
        ),
        (
            "Post-Fold Plane Mass (0.01 g)",
            f"{ni['mass_nominal_g']:.2f} +/- {ni['mass_tol_g']:.2f} g",
        ),
        (
            "Measured CG from Nose (x=105 axis)",
            f"{ni['expected_cg_from_nose_mm']:.1f} +/- 1.0 mm",
        ),
        (
            "Flat-Plate L/R TE Height Diff",
            f"<= {ni['max_initial_te_diff_mm']:.1f} mm",
        ),
        ("24h Conditioning Start / End (ISO 8601)", "Start: ________  End: ________"),
        ("Ambient Temp / Relative Humidity", "____ C  /  ____ %RH"),
    ]
    needed_h = 18.0 + len(check_rows) * 7.8
    if y + needed_h > 282.0:
        c.showPage()
        y = _new_page("MILCY Print Pack & Inspection Sheet (Inspection Log)")
    else:
        y += 6.0

    c.setFont("Helvetica-Bold", 10)
    c.drawString(
        16 * mm,
        _y_pdf(y),
        "2. Print, Dimensional & Environmental Inspection Log",
    )
    y += 5.8

    c.setFont("Helvetica-Bold", 8)
    c.drawString(16 * mm, _y_pdf(y), "Check Item")
    c.drawString(92 * mm, _y_pdf(y), "Nominal / Spec")
    c.drawString(148 * mm, _y_pdf(y), "Measured / Pass")
    y += 2.4
    c.line(16 * mm, _y_pdf(y), 194 * mm, _y_pdf(y))
    y += 4.8

    c.setFont("Helvetica", 8)
    for item, spec in check_rows:
        c.drawString(16 * mm, _y_pdf(y), item)
        c.drawString(92 * mm, _y_pdf(y), spec)
        c.rect(148 * mm, _y_pdf(y + 1.5), 44 * mm, 5.2 * mm, stroke=1, fill=0)
        y += 7.6


def generate_print_pack_pdf(dto: dict[str, Any], output_path: Path) -> Path:
    """Validate frozen L2 Print DTO and atomically render deterministic A4 PDF."""
    validate_print_pack_dto(dto)

    buf = io.BytesIO()
    # invariant=1 ensures byte-for-byte deterministic PDF output for identical DTOs
    c = canvas.Canvas(buf, pagesize=(A4_W_MM * mm, A4_H_MM * mm), invariant=1)
    c.setTitle(f"MILCY Print Pack - {dto['design_name']}")
    c.setAuthor("milcy_alg_v2")
    c.setSubject(f"design_id={dto['design_id']} template_hash={dto['template_hash']}")
    # REQ-PRT-001: enforce no-scaling PDF viewer metadata (/PrintScaling /None)
    c.setViewerPreference("PrintScaling", "None")

    for specimen_id in dto["specimen_ids"]:
        # Front page (crease template + calibration bars + exposed aft-wing ID/QR)
        _draw_margin_and_registration(c, "FRONT")
        _draw_calibration_bars(c)
        _draw_fold_lines(c, dto["fold_lines"])
        _draw_exposed_id_block(
            c,
            design_name=dto["design_name"],
            design_id=dto["design_id"],
            batch_id=dto["print_batch_id"],
            specimen_id=specimen_id,
            template_hash=dto["template_hash"],
            x_mm=18.0,
            y_top_mm=EXPOSED_ID_Y_TOP_MM,
        )
        c.showPage()

        # Back page (duplex registration crosshairs + mirrored aft-wing ID/QR)
        _draw_margin_and_registration(c, "BACK")
        _draw_exposed_id_block(
            c,
            design_name=dto["design_name"],
            design_id=dto["design_id"],
            batch_id=dto["print_batch_id"],
            specimen_id=specimen_id,
            template_hash=dto["template_hash"],
            x_mm=A4_W_MM - 18.0 - 72.0,
            y_top_mm=EXPOSED_ID_Y_TOP_MM,
        )
        c.showPage()

    # Final page(s): folding instructions & inspection sheet
    _draw_inspection_pages(c, dto)
    c.showPage()
    c.save()

    atomic_write_bytes(output_path, buf.getvalue())
    return output_path
