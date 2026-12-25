"""Unit & integration tests for T-16: Geometry AST, Calibration-6, and A4 Print Pack.

Covers:
- REQ-DOM-001/002/003/004: >= 20 valid AST cases and >= 20 invalid AST cases.
- Flat-fold (Kawasaki + Maekawa) vs 3D non-flat (developability + non-penetration)
  strict separation.
- Non-transitive lexicographic tie-breaker (<= 0.05 s single bucket from best).
- REQ-EXP-001: Calibration-6 catalog (6 planes, Sky King excluded).
- REQ-PRT-001/002: Frozen L2 -> L3 Print Pack DTO, SHA-256 tamper rejection,
  exact A4 (210 x 297 mm) ReportLab PDF with /ViewerPreferences /PrintScaling /None,
  exposed 4-4-4-1 ID labels, 100.0 mm X/Y scale bars, and inspection sheet.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from pypdf import PdfReader

from milcy.contracts.ids import format_label_id, validate_canonical_id
from milcy.geometry import (
    CALIBRATION_6_NAMES,
    CandidateScoreEntry,
    FoldStep,
    InteriorVertex,
    PanelStrainCheck,
    PaperPlaneAST,
    build_calibration_6,
    build_print_pack_dto,
    compile_crease_pattern,
    rank_tie_bucket,
    validate_ast,
    validate_print_pack_dto,
)
from milcy_tools import generate_print_pack_pdf


def _base_valid_ast(name: str = "valid_base") -> PaperPlaneAST:
    return PaperPlaneAST(
        name=name,
        split="generated",
        steps=(
            FoldStep(1, "valley", (105.0, 0.0), (105.0, 297.0), 180.0, True, "Center"),
            FoldStep(2, "valley", (105.0, 0.0), (0.0, 105.0), 180.0, True, "Nose"),
            FoldStep(3, "valley", (90.0, 0.0), (80.0, 297.0), 95.0, True, "Wing"),
        ),
        dihedral_deg=6.0,
        wing_span_mm=140.0,
        fuselage_length_mm=297.0,
        min_fold_width_mm=10.0,
        max_layers_main=6,
        max_layers_nose_15mm=8,
        cg_from_nose_mm=95.0,
        interior_vertices=(
            InteriorVertex("v_flat", (45.0, 45.0, 135.0, 135.0), 3, 1, True),
            InteriorVertex("v_3d", (90.0, 90.0, 90.0, 90.0), 2, 2, False),
        ),
    )


# ---------------------------------------------------------------------------
# 1. >= 20 VALID AST CASES (6 Calibration-6 + 16 parameterized variants = 22)
# ---------------------------------------------------------------------------


def _build_valid_cases() -> list[tuple[str, PaperPlaneAST]]:
    cases: list[tuple[str, PaperPlaneAST]] = []

    # 6 Calibration-6 fixed designs
    cal6 = build_calibration_6()
    for cname in CALIBRATION_6_NAMES:
        cases.append((f"cal6_{cname}", cal6[cname]))

    # 16 additional valid boundary & topology variants
    base = _base_valid_ast()
    cases.extend(
        [
            ("min_fold_width_exact_5mm", replace(base, min_fold_width_mm=5.0)),
            (
                "max_layers_main_exact_8",
                replace(base, max_layers_main=8, max_layers_nose_15mm=8),
            ),
            (
                "max_layers_nose_exact_12",
                replace(base, max_layers_main=8, max_layers_nose_15mm=12),
            ),
            ("single_step_min", replace(base, steps=(base.steps[0],))),
            (
                "twenty_steps_max",
                replace(
                    base,
                    steps=tuple(
                        FoldStep(
                            i,
                            "valley",
                            (10.0, float(10 * i)),
                            (95.0, float(10 * i)),
                            45.0,
                            True,
                            f"Step {i}",
                        )
                        for i in range(1, 21)
                    ),
                ),
            ),
            ("zero_dihedral", replace(base, dihedral_deg=0.0)),
            ("anhedral_negative", replace(base, dihedral_deg=-15.0)),
            ("max_dihedral_60", replace(base, dihedral_deg=60.0)),
            ("min_dihedral_neg60", replace(base, dihedral_deg=-60.0)),
            ("max_span_a4_210", replace(base, wing_span_mm=210.0)),
            ("min_span_10", replace(base, wing_span_mm=10.0)),
            (
                "short_fuselage_40",
                replace(base, fuselage_length_mm=40.0, cg_from_nose_mm=15.0),
            ),
            (
                "flat_vertex_degree_6",
                replace(
                    base,
                    interior_vertices=(
                        InteriorVertex(
                            "v_deg6",
                            (30.0, 60.0, 90.0, 60.0, 60.0, 60.0),
                            4,
                            2,
                            True,
                        ),
                    ),
                ),
            ),
            (
                "non_flat_3d_odd_degree_valid",
                replace(
                    base,
                    interior_vertices=(
                        InteriorVertex("v_3d_odd", (120.0, 120.0, 120.0), 2, 1, False),
                    ),
                ),
            ),
            (
                "strain_within_tolerance",
                replace(
                    base,
                    panel_check=PanelStrainCheck(
                        has_self_intersection=False,
                        has_layer_penetration=False,
                        max_edge_strain=5e-5,
                        max_area_strain=5e-5,
                    ),
                ),
            ),
            (
                "gusset_and_accordion_ops",
                replace(
                    base,
                    steps=(
                        FoldStep(1, "gusset", (50.0, 20.0), (50.0, 200.0), 90.0, True),
                        FoldStep(
                            2, "accordion", (20.0, 80.0), (90.0, 80.0), -90.0, True
                        ),
                        FoldStep(
                            3, "elevon", (20.0, 280.0), (80.0, 280.0), -15.0, True
                        ),
                    ),
                ),
            ),
        ]
    )
    return cases


VALID_AST_CASES = _build_valid_cases()


def test_valid_case_count_at_least_20() -> None:
    assert len(VALID_AST_CASES) >= 20


@pytest.mark.parametrize(
    "case_name,ast", VALID_AST_CASES, ids=[c[0] for c in VALID_AST_CASES]
)
def test_valid_ast_passes(case_name: str, ast: PaperPlaneAST) -> None:
    res = validate_ast(ast)
    assert res.valid, f"{case_name} unexpectedly failed: {res.errors}"
    did = ast.design_id()
    assert validate_canonical_id(did) == did


# ---------------------------------------------------------------------------
# 2. >= 20 INVALID AST CASES (24 distinct failure modes)
# ---------------------------------------------------------------------------


def _build_invalid_cases() -> list[tuple[str, PaperPlaneAST, str]]:
    base = _base_valid_ast()
    return [
        (
            "bad_schema_version",
            replace(base, ast_schema_version="2.0"),
            "UNSUPPORTED_AST_SCHEMA",
        ),
        ("empty_name", replace(base, name="   "), "EMPTY_DESIGN_NAME"),
        (
            "forbidden_natural_curl",
            replace(base, extra_fields={"natural_curl": 0.1}),
            "FORBIDDEN_AST_FIELD",
        ),
        (
            "forbidden_springback",
            replace(base, extra_fields={"springback_deg": 4.0}),
            "FORBIDDEN_AST_FIELD",
        ),
        (
            "forbidden_cut",
            replace(base, extra_fields={"cut": True}),
            "FORBIDDEN_AST_FIELD",
        ),
        (
            "forbidden_glue",
            replace(base, extra_fields={"glue": True}),
            "FORBIDDEN_AST_FIELD",
        ),
        (
            "forbidden_tape",
            replace(base, extra_fields={"tape": "1cm"}),
            "FORBIDDEN_AST_FIELD",
        ),
        (
            "forbidden_ballast",
            replace(base, extra_fields={"ballast_g": 0.5}),
            "FORBIDDEN_AST_FIELD",
        ),
        ("nan_dihedral", replace(base, dihedral_deg=float("nan")), "NON_FINITE_SCALAR"),
        (
            "wing_span_too_wide",
            replace(base, wing_span_mm=220.0),
            "WING_SPAN_OUT_OF_RANGE",
        ),
        (
            "fuselage_too_long",
            replace(base, fuselage_length_mm=310.0),
            "FUSELAGE_LENGTH_OUT_OF_RANGE",
        ),
        (
            "cg_outside_fuselage",
            replace(base, cg_from_nose_mm=300.0),
            "CG_OUT_OF_FUSELAGE",
        ),
        (
            "min_fold_width_lt_5mm",
            replace(base, min_fold_width_mm=4.9),
            "MIN_FOLD_WIDTH_LT_5MM",
        ),
        (
            "max_layers_main_gt_8",
            replace(base, max_layers_main=9, max_layers_nose_15mm=10),
            "MAX_LAYERS_MAIN_EXCEEDED",
        ),
        (
            "max_layers_nose_gt_12",
            replace(base, max_layers_nose_15mm=13),
            "MAX_LAYERS_NOSE_EXCEEDED",
        ),
        (
            "nose_layers_lt_main",
            replace(base, max_layers_main=8, max_layers_nose_15mm=6),
            "NOSE_LAYERS_LT_MAIN_LAYERS",
        ),
        ("zero_steps", replace(base, steps=()), "STEP_COUNT_OUT_OF_RANGE"),
        (
            "too_many_steps_21",
            replace(
                base,
                steps=tuple(
                    FoldStep(
                        i,
                        "valley",
                        (10.0, float(10 * i)),
                        (95.0, float(10 * i)),
                        45.0,
                        True,
                    )
                    for i in range(1, 22)
                ),
            ),
            "STEP_COUNT_OUT_OF_RANGE",
        ),
        (
            "fold_x_out_of_a4",
            replace(
                base,
                steps=(
                    FoldStep(1, "valley", (-5.0, 0.0), (105.0, 297.0), 180.0, False),
                ),
            ),
            "FOLD_X_OUT_OF_A4",
        ),
        (
            "zero_fold_angle",
            replace(
                base,
                steps=(
                    FoldStep(1, "valley", (105.0, 0.0), (105.0, 297.0), 0.0, False),
                ),
            ),
            "INVALID_FOLD_ANGLE",
        ),
        (
            "degenerate_segment",
            replace(
                base,
                steps=(FoldStep(1, "valley", (50.0, 50.0), (50.2, 50.2), 90.0, False),),
            ),
            "DEGENERATE_FOLD_SEGMENT",
        ),
        (
            "kawasaki_violation",
            replace(
                base,
                interior_vertices=(
                    InteriorVertex("v_bad_k", (60.0, 40.0, 140.0, 120.0), 3, 1, True),
                ),
            ),
            "KAWASAKI_VIOLATION",
        ),
        (
            "maekawa_violation",
            replace(
                base,
                interior_vertices=(
                    InteriorVertex("v_bad_m", (45.0, 45.0, 135.0, 135.0), 2, 2, True),
                ),
            ),
            "MAEKAWA_VIOLATION",
        ),
        (
            "non_developable_3d_vertex",
            replace(
                base,
                interior_vertices=(
                    InteriorVertex("v_bad_3d", (90.0, 90.0, 90.0, 85.0), 2, 2, False),
                ),
            ),
            "NON_DEVELOPABLE_VERTEX",
        ),
        (
            "panel_3d_self_intersection",
            replace(base, panel_check=PanelStrainCheck(has_self_intersection=True)),
            "PANEL_3D_SELF_INTERSECTION",
        ),
        (
            "panel_3d_layer_penetration",
            replace(base, panel_check=PanelStrainCheck(has_layer_penetration=True)),
            "PANEL_3D_LAYER_PENETRATION",
        ),
        (
            "non_developable_edge_strain",
            replace(base, panel_check=PanelStrainCheck(max_edge_strain=0.02)),
            "NON_DEVELOPABLE_EDGE_STRAIN",
        ),
    ]


INVALID_AST_CASES = _build_invalid_cases()


def test_invalid_case_count_at_least_20() -> None:
    assert len(INVALID_AST_CASES) >= 20


@pytest.mark.parametrize(
    "case_name,ast,expected_code",
    INVALID_AST_CASES,
    ids=[c[0] for c in INVALID_AST_CASES],
)
def test_invalid_ast_fails(
    case_name: str, ast: PaperPlaneAST, expected_code: str
) -> None:
    res = validate_ast(ast)
    assert not res.valid, f"{case_name} should have failed"
    assert any(expected_code in err for err in res.errors), (
        f"{case_name}: expected {expected_code}, got {res.errors}"
    )


# ---------------------------------------------------------------------------
# 3. Crease symmetry & centerline single-normalization
# ---------------------------------------------------------------------------


def test_centerline_single_normalized_and_offcenter_mirrored() -> None:
    ast = _base_valid_ast()
    compiled = compile_crease_pattern(ast)
    # Step 1 is centerline -> 1 line (not duplicated)
    # Step 2 & Step 3 are off-center symmetric -> 2 lines each
    assert len(compiled) == 5
    step1_lines = [line for line in compiled if line.step_index == 1]
    assert len(step1_lines) == 1
    assert step1_lines[0].x0_mm == 105.0 and step1_lines[0].x1_mm == 105.0


# ---------------------------------------------------------------------------
# 4. Non-transitive lexicographic tie-breaker (<= 0.05 s single bucket)
# ---------------------------------------------------------------------------


def test_tie_breaker_single_bucket_no_chaining() -> None:
    # A (10.00) and B (9.96) are within 0.05s of best (10.00).
    # C (9.92) is within 0.05s of B but > 0.05s from best -> MUST NOT chain!
    a = CandidateScoreEntry(
        "000000000000A", 10.00, step_count=8, max_layers_main=6, min_fold_width_mm=10.0
    )
    b = CandidateScoreEntry(
        "000000000000B", 9.96, step_count=6, max_layers_main=6, min_fold_width_mm=10.0
    )
    c = CandidateScoreEntry(
        "000000000000C", 9.92, step_count=3, max_layers_main=4, min_fold_width_mm=20.0
    )
    top, rest = rank_tie_bucket([a, b, c])
    assert [x.design_id for x in top] == ["000000000000B", "000000000000A"]
    assert [x.design_id for x in rest] == ["000000000000C"]


def test_tie_breaker_four_key_lexicographic_order() -> None:
    c1 = CandidateScoreEntry(
        "0000000000002", 5.00, step_count=5, max_layers_main=6, min_fold_width_mm=10.0
    )
    c2 = CandidateScoreEntry(
        "0000000000001", 4.98, step_count=5, max_layers_main=6, min_fold_width_mm=10.0
    )
    c3 = CandidateScoreEntry(
        "0000000000003", 4.97, step_count=5, max_layers_main=6, min_fold_width_mm=12.0
    )
    c4 = CandidateScoreEntry(
        "0000000000004", 4.96, step_count=5, max_layers_main=4, min_fold_width_mm=8.0
    )
    top, rest = rank_tie_bucket([c1, c2, c3, c4])
    assert rest == []
    # c4 wins on layers=4; c3 on fold_width=12; c2 beats c1 on design_id asc
    assert [x.design_id for x in top] == [
        "0000000000004",
        "0000000000003",
        "0000000000001",
        "0000000000002",
    ]


# ---------------------------------------------------------------------------
# 5. Calibration-6 catalog & Sky King isolation (REQ-EXP-001)
# ---------------------------------------------------------------------------


def test_calibration_6_catalog_and_sky_king_exclusion() -> None:
    cal6 = build_calibration_6()
    assert tuple(cal6.keys()) == CALIBRATION_6_NAMES
    assert len(cal6) == 6
    assert "sky_king" not in cal6
    design_ids = set()
    for ast in cal6.values():
        assert ast.split == "calibration"
        assert validate_ast(ast).valid
        design_ids.add(ast.design_id())
    assert len(design_ids) == 6


# ---------------------------------------------------------------------------
# 6. Frozen Print DTO tamper detection & real A4 100% PDF verification
# ---------------------------------------------------------------------------


def test_print_dto_tamper_rejected() -> None:
    cal6 = build_calibration_6()
    dto = build_print_pack_dto(cal6["basic_dart"], n_specimens=2)
    validate_print_pack_dto(dto)

    tampered = dict(dto)
    tampered["design_name"] = "tampered_name"
    with pytest.raises(ValueError, match="template_hash mismatch"):
        validate_print_pack_dto(tampered)


def test_calibration_6_a4_100pct_pdf_generation_and_pypdf_verification(
    tmp_path: Path,
) -> None:
    cal6 = build_calibration_6()
    expected_w_pt = 210.0 * 72.0 / 25.4  # 595.2756 pt
    expected_h_pt = 297.0 * 72.0 / 25.4  # 841.8898 pt

    for cname, ast in cal6.items():
        dto = build_print_pack_dto(ast, n_specimens=2)
        out_pdf = tmp_path / f"{cname}_print_pack.pdf"
        generate_print_pack_pdf(dto, out_pdf)
        assert out_pdf.exists() and out_pdf.stat().st_size > 2000

        reader = PdfReader(str(out_pdf))
        # 2 specimens x (front + back) + 1 inspection sheet = 5 pages
        assert len(reader.pages) == 5

        # Verify /ViewerPreferences << /PrintScaling /None >>
        root = reader.trailer["/Root"]
        vp = root["/ViewerPreferences"]
        assert str(vp["/PrintScaling"]) == "/None"

        # Verify exact A4 page dimensions on every page (within 0.05 pt)
        for page in reader.pages:
            box = page.mediabox
            assert abs(float(box.width) - expected_w_pt) < 0.05
            assert abs(float(box.height) - expected_h_pt) < 0.05

        # Verify exposed 4-4-4-1 ID labels and 100.0 mm scale text
        front_text = reader.pages[0].extract_text() or ""
        assert format_label_id(dto["design_id"]) in front_text
        assert format_label_id(dto["print_batch_id"]) in front_text
        assert format_label_id(dto["specimen_ids"][0]) in front_text
        assert "100.0 mm" in front_text
        assert "LONG-EDGE BINDING" in front_text

        inspection_text = reader.pages[-1].extract_text() or ""
        assert "Inspection Sheet" in inspection_text
        assert dto["template_hash"] in inspection_text
        assert "Flat-Plate L/R TE Height Diff" in inspection_text


# ---------------------------------------------------------------------------
# 7. Audit Must-Fix regression tests (edge cases, L3 defense, determinism, pagination)
# ---------------------------------------------------------------------------


def test_audit_additional_invalid_error_codes() -> None:
    base = _base_valid_ast()
    cases = [
        (
            "duplicate_fold_line_reversed_endpoints",
            replace(
                base,
                steps=(
                    FoldStep(1, "valley", (105.0, 0.0), (105.0, 297.0), 180.0, False),
                    FoldStep(2, "valley", (105.0, 297.0), (105.0, 0.0), 180.0, False),
                ),
            ),
            "DUPLICATE_FOLD_LINE",
        ),
        (
            "flat_fold_odd_degree",
            replace(
                base,
                interior_vertices=(
                    InteriorVertex("v_odd", (120.0, 120.0, 120.0), 2, 1, True),
                ),
            ),
            "FLAT_FOLD_ODD_DEGREE",
        ),
        (
            "maekawa_degree_mismatch",
            replace(
                base,
                interior_vertices=(
                    InteriorVertex("v_mm", (45.0, 45.0, 135.0, 135.0), 4, 2, True),
                ),
            ),
            "MAEKAWA_DEGREE_MISMATCH",
        ),
        (
            "non_developable_area_strain",
            replace(base, panel_check=PanelStrainCheck(max_area_strain=0.01)),
            "NON_DEVELOPABLE_AREA_STRAIN",
        ),
        (
            "negative_edge_strain",
            replace(base, panel_check=PanelStrainCheck(max_edge_strain=-1e-5)),
            "NON_DEVELOPABLE_EDGE_STRAIN",
        ),
        (
            "duplicate_step_index",
            replace(
                base,
                steps=(
                    FoldStep(1, "valley", (105.0, 0.0), (105.0, 297.0), 180.0, False),
                    FoldStep(1, "valley", (0.0, 100.0), (210.0, 100.0), 180.0, False),
                ),
            ),
            "DUPLICATE_STEP_INDEX",
        ),
        (
            "non_contiguous_step_indices",
            replace(
                base,
                steps=(
                    FoldStep(1, "valley", (105.0, 0.0), (105.0, 297.0), 180.0, False),
                    FoldStep(3, "valley", (0.0, 100.0), (210.0, 100.0), 180.0, False),
                ),
            ),
            "NON_CONTIGUOUS_STEP_INDICES",
        ),
        (
            "asymmetric_fold_forbidden",
            replace(
                base,
                steps=(
                    FoldStep(1, "valley", (20.0, 10.0), (80.0, 100.0), 90.0, False),
                ),
            ),
            "ASYMMETRIC_FOLD_FORBIDDEN",
        ),
        (
            "invalid_runtime_op",
            replace(
                base,
                steps=(
                    FoldStep(1, "cut", (105.0, 0.0), (105.0, 297.0), 180.0, False),  # type: ignore[arg-type]
                ),
            ),
            "INVALID_FOLD_OP",
        ),
        (
            "float_max_layers",
            replace(base, max_layers_main=6.5),  # type: ignore[arg-type]
            "MAX_LAYERS_MAIN_EXCEEDED",
        ),
        (
            "negative_mv_count",
            replace(
                base,
                interior_vertices=(
                    InteriorVertex("v_neg", (45.0, 45.0, 135.0, 135.0), -1, 5, True),
                ),
            ),
            "INVALID_MV_COUNT",
        ),
        (
            "unknown_extra_field_and_nested_forbidden",
            replace(base, extra_fields={"meta": {"custom_ballast": 1.0}}),
            "FORBIDDEN_AST_FIELD",
        ),
    ]
    for cname, ast, expected in cases:
        res = validate_ast(ast)
        assert not res.valid, f"{cname} should have failed"
        assert any(expected in e for e in res.errors), (
            f"{cname}: expected {expected}, got {res.errors}"
        )


def test_l3_dto_independent_validation_even_with_recomputed_hash() -> None:
    from milcy.geometry.print_dto import _compute_template_hash

    cal6 = build_calibration_6()
    dto = build_print_pack_dto(cal6["basic_dart"], n_specimens=1)
    bad = dict(dto)
    bad["design_name"] = "bad\nname"
    bad["template_hash"] = _compute_template_hash(bad)
    with pytest.raises(ValueError, match="control characters"):
        validate_print_pack_dto(bad)

    bad2 = dict(dto)
    bad2["fold_lines"] = []
    bad2["template_hash"] = _compute_template_hash(bad2)
    with pytest.raises(ValueError, match="non-empty list"):
        validate_print_pack_dto(bad2)


def test_pdf_byte_for_byte_determinism_and_large_batch_pagination(
    tmp_path: Path,
) -> None:
    base = _base_valid_ast()
    twenty_step_ast = replace(
        base,
        steps=tuple(
            FoldStep(
                i,
                "valley",
                (10.0, float(10 * i)),
                (95.0, float(10 * i)),
                45.0,
                True,
                f"Fold step {i}",
            )
            for i in range(1, 21)
        ),
    )
    dto = build_print_pack_dto(twenty_step_ast, n_specimens=36)
    pdf1 = tmp_path / "run1.pdf"
    pdf2 = tmp_path / "run2.pdf"
    generate_print_pack_pdf(dto, pdf1)
    generate_print_pack_pdf(dto, pdf2)

    # invariant=1 guarantees byte-for-byte identical PDF output
    assert pdf1.read_bytes() == pdf2.read_bytes()

    reader = PdfReader(str(pdf1))
    # 36 specimens * 2 = 72 template pages + >= 2 paginated inspection pages
    assert len(reader.pages) >= 74
    all_insp_text = "\n".join((pg.extract_text() or "") for pg in reader.pages[72:])
    assert "Step 20:" in all_insp_text
    assert "Flat-Plate L/R TE Height Diff" in all_insp_text
