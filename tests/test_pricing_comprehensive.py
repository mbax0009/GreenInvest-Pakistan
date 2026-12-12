# Comprehensive Pricing Tests

import tempfile
from pathlib import Path

import pytest

from greeninvest.services.cost_catalogue_service import (
    CatalogueValidationError,
    find_price,
    load_cost_catalogue,
)


class TestLegacySolarPricesPreserved:
    """Tests 1-11: Legacy exact solar totals"""

    def test_1kw_preserved(self):
        """Test 1: 1 kW = PKR 150,000"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        evidence = find_price(
            catalogue,
            equipment_type="solar_system",
            requested_size=1.0,
            size_unit="kW",
            technology="standard",
        )
        assert evidence.total_price_pkr == 150_000
        assert evidence.pricing_method == "EXACT_REFERENCE"

    def test_2kw_preserved(self):
        """Test 2: 2 kW = PKR 250,000"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        evidence = find_price(
            catalogue,
            equipment_type="solar_system",
            requested_size=2.0,
            size_unit="kW",
            technology="standard",
        )
        assert evidence.total_price_pkr == 250_000

    def test_20kw_preserved(self):
        """Test 3: 20 kW = PKR 1,800,000"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        evidence = find_price(
            catalogue,
            equipment_type="solar_system",
            requested_size=20.0,
            size_unit="kW",
            technology="standard",
        )
        assert evidence.total_price_pkr == 1_800_000


class TestCSVValidation:
    """Tests 4-12: CSV validation"""

    def test_valid_csv_loads(self):
        """Test 4: Valid CSV loads successfully"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        assert catalogue.metadata.active_record_count > 0
        assert len(catalogue.metadata.warnings) == 0 or all(
            "older than" in w for w in catalogue.metadata.warnings
        )

    def test_missing_csv_fails(self):
        """Test 5: Missing CSV fails safely"""
        with pytest.raises(CatalogueValidationError) as exc:
            load_cost_catalogue(Path("nonexistent.csv"))
        assert "not found" in str(exc.value).lower()

    def test_duplicate_ids_rejected(self):
        """Test 7: Duplicate IDs are rejected"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            f.write(
                "record_id,equipment_type,pricing_mode,technology,size_exact,size_min,size_max,size_unit,fixed_cost_pkr,cost_per_unit_pkr,total_cost_pkr,architecture_premium_pkr,effective_date,source,confidence,active,region,notes\n"
            )
            f.write(
                "DUP-001,solar_system,exact,standard,5,,,kW,0,0,500000,0,2026-07-20,Test,High,Yes,Pakistan,Test\n"
            )
            f.write(
                "DUP-001,solar_system,exact,standard,10,,,kW,0,0,1000000,0,2026-07-20,Test,High,Yes,Pakistan,Test\n"
            )
            temp_path = f.name

        try:
            with pytest.raises(CatalogueValidationError) as exc:
                load_cost_catalogue(Path(temp_path))
            assert "duplicate" in str(exc.value).lower()
        finally:
            Path(temp_path).unlink()

    def test_negative_prices_rejected(self):
        """Test 10: Negative prices are rejected"""
        with tempfile.NamedTemporaryFile(mode="w", suffix=".csv", delete=False) as f:
            f.write(
                "record_id,equipment_type,pricing_mode,technology,size_exact,size_min,size_max,size_unit,fixed_cost_pkr,cost_per_unit_pkr,total_cost_pkr,architecture_premium_pkr,effective_date,source,confidence,active,region,notes\n"
            )
            f.write(
                "NEG-001,solar_system,exact,standard,5,,,kW,0,0,-500000,0,2026-07-20,Test,High,Yes,Pakistan,Test\n"
            )
            temp_path = f.name

        try:
            with pytest.raises(CatalogueValidationError) as exc:
                load_cost_catalogue(Path(temp_path))
            assert "negative" in str(exc.value).lower()
        finally:
            Path(temp_path).unlink()


class TestPricingPriority:
    """Tests 14-17: Pricing priority and interpolation"""

    def test_exact_pricing_first_priority(self):
        """Test 14: Exact pricing has first priority"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        evidence = find_price(
            catalogue,
            equipment_type="solar_system",
            requested_size=5.0,
            size_unit="kW",
            technology="standard",
        )
        assert evidence.pricing_method == "EXACT_REFERENCE"
        assert evidence.total_price_pkr == 550_000

    def test_interpolation_second_priority(self):
        """Test 15: Interpolation has second priority"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        evidence = find_price(
            catalogue,
            equipment_type="solar_system",
            requested_size=12.5,  # Between 10 and 15 kW
            size_unit="kW",
            technology="standard",
        )
        assert evidence.pricing_method == "INTERPOLATED_REFERENCE"
        # Should be between 1,200,000 and 1,400,000
        assert 1_200_000 < evidence.total_price_pkr < 1_400_000

    def test_range_third_priority(self):
        """Test 16: Range estimate has third priority"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        evidence = find_price(
            catalogue,
            equipment_type="solar_system",
            requested_size=25.0,  # In 21-40 kW range
            size_unit="kW",
            technology="commercial",
        )
        assert evidence.pricing_method == "COMMERCIAL_ESTIMATE"
        assert evidence.total_price_pkr is not None

    def test_no_extrapolation(self):
        """Test 17: No extrapolation occurs"""
        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))
        evidence = find_price(
            catalogue,
            equipment_type="solar_system",
            requested_size=4001.0,  # Beyond the published 4 MW range
            size_unit="kW",
            technology="commercial",
        )
        assert evidence.pricing_method == "UNPRICED"
        assert evidence.total_price_pkr is None


class TestQuotationHandling:
    """Tests 20-21: Quotation handling"""

    def test_alternatives_never_inherit_quotation(self):
        """Test 21: Alternatives never inherit the quotation"""
        # This is tested by verifying cost_service only applies quotations
        # when selected=True parameter is passed
        from greeninvest.core.models import PlanConfig
        from greeninvest.services.cost_service import estimate_solar_cost

        # Create config with quotation
        config = PlanConfig(
            solar_quote_pkr=999_999,  # Custom quote
            selected_system_size_kw=5.0,
        )

        catalogue = load_cost_catalogue(Path("data/default_costs.csv"))

        # With selected=False, should use catalogue not quotation
        # Arguments: config, size_kw, cost_catalogue, selected
        evidence = estimate_solar_cost(
            config,
            catalogue,  # Correct order: config, catalogue, size_kw, selected
            5.0,
            selected=False,
        )
        # Should be catalogue price, not quotation
        assert evidence.total_cost_pkr != 999_999
        assert evidence.total_cost_pkr == 550_000  # Catalogue price for 5 kW


class TestCacheInvalidation:
    """Tests 30-33: Cache invalidation"""

    def test_same_unchanged_file_has_a_stable_hash(self):
        """A deterministic hash is a prerequisite for real edit detection."""
        first = load_cost_catalogue(Path("data/default_costs.csv"))
        second = load_cost_catalogue(Path("data/default_costs.csv"))

        assert first.metadata.file_sha256 == second.metadata.file_sha256
        assert (
            first.metadata.active_records_sha256
            == second.metadata.active_records_sha256
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
