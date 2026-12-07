import math

import pytest

from valve_sizing import ValveSize
from vendor_catalog import (
    ARCA_VENDOR_CATALOG,
    AZBIL_VENDOR_CATALOG,
    FISHER_VENDOR_CATALOG,
    FLOWSERVE_VENDOR_CATALOG,
    IMI_VENDOR_CATALOG,
    MASONEILAN_VENDOR_CATALOG,
    METSO_VENDOR_CATALOG,
    SAMSON_VENDOR_CATALOG,
    VENDOR_CATALOG,
    WUZHONG_VENDOR_CATALOG,
    find_catalog_matches,
    get_vendor_definition,
    get_vendor_options,
)

ALL_CATALOGS = {
    "fisher": FISHER_VENDOR_CATALOG,
    "metso": METSO_VENDOR_CATALOG,
    "samson": SAMSON_VENDOR_CATALOG,
    "arca": ARCA_VENDOR_CATALOG,
    "masoneilan": MASONEILAN_VENDOR_CATALOG,
    "flowserve": FLOWSERVE_VENDOR_CATALOG,
    "imi": IMI_VENDOR_CATALOG,
    "wuzhong": WUZHONG_VENDOR_CATALOG,
    "azbil": AZBIL_VENDOR_CATALOG,
}


def test_all_catalogs_have_entries():
    for name, cat in ALL_CATALOGS.items():
        assert len(cat) >= 2, f"{name} catalog has fewer than 2 entries"


def test_merged_catalog_equals_sum():
    total = sum(len(c) for c in ALL_CATALOGS.values())
    assert len(VENDOR_CATALOG) == total


def test_fisher_keys_preserved():
    assert len(FISHER_VENDOR_CATALOG) == 4
    assert "fisher_globe_eqpct" in FISHER_VENDOR_CATALOG
    assert "fisher_bfly_90" in FISHER_VENDOR_CATALOG


def test_metso_keys_present():
    assert len(METSO_VENDOR_CATALOG) >= 2
    assert "metso_globe_eqpct" in METSO_VENDOR_CATALOG


def test_samson_keys_present():
    assert len(SAMSON_VENDOR_CATALOG) >= 2
    assert "samson_globe_eqpct" in SAMSON_VENDOR_CATALOG


def test_arca_keys_present():
    assert len(ARCA_VENDOR_CATALOG) >= 2
    assert "arca_globe_eqpct" in ARCA_VENDOR_CATALOG


def test_get_vendor_options_returns_all():
    opts = get_vendor_options()
    assert len(opts) >= 10
    assert "fisher_globe_eqpct" in opts
    assert "metso_globe_eqpct" in opts
    assert "samson_globe_eqpct" in opts
    assert "arca_globe_eqpct" in opts
    assert "fisher_bfly_90" in opts


def test_get_vendor_definition_known():
    v = get_vendor_definition("fisher_globe_eqpct")
    assert v.vendor == "Emerson Fisher"
    assert v.style == "Cage-Guided Equal-Percentage"


def test_get_vendor_definition_metso():
    v = get_vendor_definition("metso_globe_eqpct")
    assert v.vendor == "Metso (Valmet)"
    assert v.fl == 0.85
    assert v.xt == 0.65


def test_get_vendor_definition_samson():
    v = get_vendor_definition("samson_globe_eqpct")
    assert v.vendor == "SAMSON"
    assert v.fl == 0.90
    assert v.xt == 0.70


def test_get_vendor_definition_arca():
    v = get_vendor_definition("arca_globe_eqpct")
    assert v.vendor == "ARCA"
    assert v.fl == 0.88
    assert v.xt == 0.68


def test_get_vendor_definition_unknown_raises():
    with pytest.raises(ValueError, match="Bilinmeyen vendor"):
        get_vendor_definition("nonexistent_vendor")


def test_all_vendors_have_valid_fl():
    for key, v in VENDOR_CATALOG.items():
        assert v.fl is None or 0.0 < v.fl <= 1.0, f"{key}: FL={v.fl} out of range"


def test_all_vendors_have_valid_xt():
    for key, v in VENDOR_CATALOG.items():
        assert v.xt is None or 0.0 < v.xt <= 1.0, f"{key}: xT={v.xt} out of range"


def test_all_vendors_have_valid_fd():
    for key, v in VENDOR_CATALOG.items():
        assert v.fd is None or 0.0 < v.fd <= 1.5, f"{key}: Fd={v.fd} out of range"


def test_all_vendor_sizes_are_monotonic():
    for key, v in VENDOR_CATALOG.items():
        cv_ratings = [s.cv_rated for s in v.sizes]
        assert cv_ratings == sorted(cv_ratings), f"{key}: Cv values not monotonic"


def test_all_vendors_have_at_least_3_sizes():
    for key, v in VENDOR_CATALOG.items():
        assert len(v.sizes) >= 3, f"{key}: only {len(v.sizes)} sizes"


def test_vendor_sizes_are_valvesize_instances():
    for v in VENDOR_CATALOG.values():
        for size in v.sizes:
            assert isinstance(size, ValveSize)


def test_all_vendors_have_distinct_keys():
    keys = list(VENDOR_CATALOG.keys())
    assert len(keys) == len(set(keys))


def test_vendors_have_pressure_and_leakage_class():
    for v in VENDOR_CATALOG.values():
        assert v.pressure_class.startswith("CL"), f"{v.key}: pressure_class={v.pressure_class}"
        assert v.leakage_class in {"II", "III", "IV", "V", "VI"}, f"{v.key}: leakage_class={v.leakage_class}"


def test_recommend_pressure_class_mapping():
    from valve_selection import recommend_pressure_class

    assert recommend_pressure_class(10.0) == "CL150"
    assert recommend_pressure_class(50.0) == "CL300"
    assert recommend_pressure_class(100.0) == "CL600"
    assert recommend_pressure_class(250.0) == "CL1500"
    assert recommend_pressure_class(500.0) == "CL2500"
    assert recommend_pressure_class(0.0) == "CL150"
    assert recommend_pressure_class(-5.0) == "CL150"


def test_recommend_fail_safe_branches():
    from valve_selection import recommend_fail_safe

    assert "fail-open" in recommend_fail_safe("liquid", "Cooling water")
    assert "fail-open" in recommend_fail_safe("liquid", "soğutma suyu")
    assert "fail-closed" in recommend_fail_safe("gas", "Fuel gas")
    assert "fail-closed" in recommend_fail_safe("gas", "yakıt hattı")
    assert "fail-closed" in recommend_fail_safe("steam")
    assert "fail-in-position" in recommend_fail_safe("liquid")


def test_recommend_leakage_class_by_service():
    from valve_selection import recommend_leakage_class

    assert recommend_leakage_class("gas") == "VI"
    assert recommend_leakage_class("steam") == "V"
    assert recommend_leakage_class("liquid") == "IV"
    assert recommend_leakage_class("liquid", is_choked=True) == "VI"


def test_build_valve_spec_contains_guidance():
    from valve_selection import build_valve_spec

    spec = build_valve_spec("liquid", 60.0, is_choked=True, regime="choked-cavitating")
    assert spec["pressure_class_recommended"] == "CL600"
    assert spec["leakage_class_recommended"] == "VI"
    assert "HAZOP" in spec["note"]


def test_fisher_handbook_coefficients_match_reference():
    eqpct = get_vendor_definition("fisher_globe_eqpct")
    linear = get_vendor_definition("fisher_globe_linear")
    vnotch = get_vendor_definition("fisher_vnotch_90")
    assert (eqpct.fl, eqpct.xt, eqpct.fd) == pytest.approx((0.85, 0.69, 0.31))
    assert (linear.fl, linear.xt, linear.fd) == pytest.approx((0.82, 0.64, 0.30))
    assert (vnotch.fl, vnotch.xt, vnotch.fd) == pytest.approx((0.74, 0.27, 0.99))


def test_veeball_cv_close_to_published_reference():
    v = get_vendor_definition("fisher_vnotch_90")
    by_dn = {s.dn_mm: s.cv_rated for s in v.sizes}
    published = {25: 33.1, 40: 70.8, 50: 122.0}
    for dn, cv in published.items():
        assert by_dn[dn] == pytest.approx(cv, rel=0.10), f"DN{dn} Cv off reference"


def test_vendor_source_urls_are_https():
    for v in VENDOR_CATALOG.values():
        assert v.source_url.startswith("https://"), f"{v.key}: non-HTTPS source"
        assert len(v.source_note) > 20, f"{v.key}: missing source note"


def test_asme_b1634_derating_wcb():
    from valve_selection import derated_mawp_bar

    mawp_amb = derated_mawp_bar("CL150", 20.0, "WCB")
    assert mawp_amb == pytest.approx(19.6, abs=0.1)

    mawp_200 = derated_mawp_bar("CL150", 200.0, "WCB")
    assert mawp_200 == pytest.approx(13.8, abs=0.1)

    mawp_350 = derated_mawp_bar("CL150", 350.0, "WCB")
    assert mawp_350 == pytest.approx((10.2 + 6.5) / 2.0, abs=0.1)

    mawp_high = derated_mawp_bar("CL300", 400.0, "WCB")
    assert mawp_high == pytest.approx(34.7, abs=0.1)


def test_asme_b1634_recommend_pressure_class():
    from valve_selection import recommend_pressure_class

    assert recommend_pressure_class(15.0, 20.0, "WCB") == "CL150"
    assert recommend_pressure_class(15.0, 300.0, "WCB") == "CL300"
    assert recommend_pressure_class(50.0, 400.0, "WCB") == "CL600"
    assert recommend_pressure_class(150.0, 300.0, "WCB") == "CL1500"


def test_allowable_leakage_rate():
    from valve_selection import allowable_leakage_rate

    rate_ii = allowable_leakage_rate(rated_cv=100.0, leakage_class="II", delta_p_bar=1.0)
    assert rate_ii["class"] == "II"
    assert rate_ii["rate_unit"] == "L/min"
    assert rate_ii["max_rate"] == pytest.approx(0.005 * 100.0 * math.sqrt(14.5038) * 3.785, rel=1e-3)

    rate_iv = allowable_leakage_rate(rated_cv=100.0, leakage_class="IV", delta_p_bar=1.0)
    assert rate_iv["class"] == "IV"
    assert rate_iv["max_rate"] == pytest.approx(0.0001 * 100.0 * math.sqrt(14.5038) * 3.785, rel=1e-3)

    rate_v = allowable_leakage_rate(rated_cv=100.0, leakage_class="V", port_diameter_mm=50.8, delta_p_bar=10.0)
    assert rate_v["class"] == "V"
    assert rate_v["rate_unit"] == "ml/min"
    expected_v = 0.0005 * 2.0 * (10.0 * 14.5038)
    assert rate_v["max_rate"] == pytest.approx(expected_v, rel=1e-3)

    rate_vi = allowable_leakage_rate(rated_cv=100.0, leakage_class="VI", port_diameter_mm=50.8)
    assert rate_vi["class"] == "VI"
    assert rate_vi["max_rate"] == pytest.approx(3 * 0.15, rel=1e-3)


def test_new_regional_catalogs_present():
    assert len(MASONEILAN_VENDOR_CATALOG) >= 2
    assert "masoneilan_camflex_eqpct" in MASONEILAN_VENDOR_CATALOG
    assert len(FLOWSERVE_VENDOR_CATALOG) >= 2
    assert "flowserve_valtek_mark_one" in FLOWSERVE_VENDOR_CATALOG
    assert len(IMI_VENDOR_CATALOG) >= 1
    assert "imi_cci_severe_globe" in IMI_VENDOR_CATALOG
    assert len(WUZHONG_VENDOR_CATALOG) >= 2
    assert "wuzhong_globe_300" in WUZHONG_VENDOR_CATALOG
    assert len(AZBIL_VENDOR_CATALOG) >= 1
    assert "azbil_globe_ag9000" in AZBIL_VENDOR_CATALOG


def test_find_catalog_matches_returns_ranked_candidates():
    matches = find_catalog_matches(required_cv=42.0, design_margin_pct=10.0)
    assert len(matches) > 0
    # Top match should be an ideal selection
    assert matches[0].status == "ideal"
    assert 20.0 <= matches[0].opening_pct <= 80.0
    # Multiple vendors should be represented
    vendors = {m.vendor_name for m in matches}
    assert len(vendors) >= 3


def test_find_catalog_matches_region_filtering():
    usa_matches = find_catalog_matches(required_cv=30.0, region_filter="USA")
    assert all("USA" in m.region for m in usa_matches)

    asia_matches = find_catalog_matches(required_cv=30.0, region_filter="Asia")
    assert all("Asia" in m.region for m in asia_matches)
    assert any("WuZhong" in m.vendor_name or "Azbil" in m.vendor_name for m in asia_matches)


def test_find_catalog_matches_empty_on_zero():
    assert find_catalog_matches(required_cv=0.0) == []
    assert find_catalog_matches(required_cv=-10.0) == []


def test_large_dn_extension_no_gaps_or_nonphysical_jumps():
    for key, v in VENDOR_CATALOG.items():
        by_dn = {s.dn_mm: s.cv_rated for s in v.sizes}
        assert 250 in by_dn and 300 in by_dn, f"{key}: missing DN250 or DN300"
        if 200 in by_dn:
            ratio = by_dn[250] / by_dn[200]
            assert 1.2 <= ratio <= 1.75, f"{key}: DN250/DN200 Cv jump {ratio:.2f}x out of geometric bounds"


def test_region_filter_includes_major_us_and_europe_vendors():
    usa_vendors = {m.vendor_name for m in find_catalog_matches(required_cv=50.0, region_filter="USA")}
    assert "Emerson Fisher" in usa_vendors
    eur_vendors = {m.vendor_name for m in find_catalog_matches(required_cv=50.0, region_filter="Europe")}
    assert {"SAMSON", "ARCA", "Metso (Valmet)"}.issubset(eur_vendors)


def test_verified_manufacturer_cv_rows():
    camflex = {s.dn_mm: s.cv_rated for s in get_vendor_definition("masoneilan_camflex_eqpct").sizes}
    assert camflex[25] == pytest.approx(14.0)
    assert camflex[200] == pytest.approx(850.0)

    samson = {s.dn_mm: s.cv_rated for s in get_vendor_definition("samson_globe_eqpct").sizes}
    assert samson[50] == pytest.approx(47.0)
    assert samson[100] == pytest.approx(120.0)

    r_series = {s.dn_mm: s.cv_rated for s in get_vendor_definition("metso_vport").sizes}
    assert r_series[50] == pytest.approx(163.0)

    mark_one = {s.dn_mm: s.cv_rated for s in get_vendor_definition("flowserve_valtek_mark_one").sizes}
    assert mark_one[100] == pytest.approx(380.0)


