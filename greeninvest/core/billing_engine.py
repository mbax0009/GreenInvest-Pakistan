from __future__ import annotations

from greeninvest.config.tariffs import (
    ILLUSTRATIVE_TARIFF,
    supplied_schedule_energy_charge,
    supplied_schedule_fixed_charge,
    uses_pakistan_consumption_slabs,
)
from greeninvest.core.models import (
    BillingResult,
    ExportSettlementRule,
    MonthlyBillLedger,
    MonthlyEnergy,
    PlanConfig,
    TariffMode,
)


def _uses_consumption_slabs(config: PlanConfig) -> bool:
    return uses_pakistan_consumption_slabs(
        config.tariff_version,
        manual_override=config.tariff_manual_override,
    )


def _slab_rate_multiplier(config: PlanConfig) -> float:
    """Apply lifecycle escalation while preserving the supplied slab ratios."""

    anchor = max(ILLUSTRATIVE_TARIFF.import_tariff_pkr_kwh, 1e-9)
    return max(0.0, config.import_tariff_pkr_kwh) / anchor


def _energy_charge(
    kwh: float,
    config: PlanConfig,
    *,
    peak_share: float | None = None,
) -> float:
    energy = max(0.0, float(kwh))
    if _uses_consumption_slabs(config):
        effective_peak_share = min(
            1.0,
            max(
                0.0,
                config.tou_peak_energy_share_percent / 100
                if peak_share is None
                else peak_share,
            ),
        )
        return supplied_schedule_energy_charge(
            energy,
            customer_type=config.customer_type,
            connected_load_kw=config.connection_load_kw,
            peak_share=effective_peak_share,
            industrial_time_of_use=config.industrial_time_of_use_meter,
            multiplier=_slab_rate_multiplier(config),
        )
    if config.tariff_mode == TariffMode.TIERED and config.tariff_tiers:
        remaining = energy
        previous_limit = 0.0
        charge = 0.0
        ordered = sorted(config.tariff_tiers, key=lambda item: item[0])
        for limit, rate in ordered:
            band = max(0.0, min(remaining, float(limit) - previous_limit))
            charge += band * max(0.0, float(rate))
            remaining -= band
            previous_limit = float(limit)
            if remaining <= 0:
                return charge
        return charge + remaining * max(0.0, float(ordered[-1][1]))
    if config.tariff_mode == TariffMode.TIME_OF_USE:
        effective_peak_share = min(
            1.0,
            max(
                0.0,
                config.tou_peak_energy_share_percent / 100
                if peak_share is None
                else peak_share,
            ),
        )
        peak_rate = (
            config.tou_peak_rate_pkr_kwh
            if config.tou_peak_rate_pkr_kwh > 0
            else config.import_tariff_pkr_kwh
        )
        offpeak_rate = (
            config.tou_offpeak_rate_pkr_kwh
            if config.tou_offpeak_rate_pkr_kwh > 0
            else config.import_tariff_pkr_kwh
        )
        return energy * (
            effective_peak_share * peak_rate + (1 - effective_peak_share) * offpeak_rate
        )
    return energy * max(0.0, config.import_tariff_pkr_kwh)


def _fixed_grid_charge(kwh: float, config: PlanConfig) -> float:
    if _uses_consumption_slabs(config):
        return supplied_schedule_fixed_charge(
            customer_type=config.customer_type,
            connected_load_kw=config.connection_load_kw,
            residential_phase=config.residential_connection_phase,
        )
    return max(0.0, config.fixed_monthly_charge_pkr)


def _base_ledger_row(
    config: PlanConfig,
    energy: MonthlyEnergy,
    fixed_charge: float,
) -> tuple[MonthlyBillLedger, float]:
    baseline_peak_share = (
        energy.evening_load_kwh / energy.load_kwh if energy.load_kwh > 0 else None
    )
    grid_peak_share = (
        energy.evening_grid_import_kwh / energy.grid_import_kwh
        if energy.grid_import_kwh > 0
        else None
    )
    baseline_energy = _energy_charge(
        energy.load_kwh,
        config,
        peak_share=baseline_peak_share,
    )
    grid_energy = _energy_charge(
        energy.grid_import_kwh,
        config,
        peak_share=grid_peak_share,
    )
    avoided = max(0.0, baseline_energy - grid_energy)
    fixed_before = fixed_after = fixed_charge
    demand_before = max(0.0, config.demand_charge_pkr_kw_month) * max(
        0.0,
        config.baseline_peak_demand_kw,
    )
    demand_after = max(0.0, config.demand_charge_pkr_kw_month) * max(
        0.0,
        config.post_solar_peak_demand_kw,
    )
    # Fixed recurring charges remain; unit-linked adjustments fall with imports.
    surcharge_before = max(0.0, config.monthly_surcharge_pkr) + energy.load_kwh * max(
        0.0, config.additional_charge_pkr_kwh
    )
    surcharge_after = max(
        0.0, config.monthly_surcharge_pkr
    ) + energy.grid_import_kwh * max(0.0, config.additional_charge_pkr_kwh)
    tax_before = (
        (baseline_energy + fixed_before + demand_before + surcharge_before)
        * max(0.0, config.tax_percent)
        / 100
    )
    tax_after = (
        (grid_energy + fixed_after + demand_after + surcharge_after)
        * max(0.0, config.tax_percent)
        / 100
    )
    before_subtotal = (
        baseline_energy + fixed_before + demand_before + surcharge_before + tax_before
    )
    after_subtotal = (
        grid_energy + fixed_after + demand_after + surcharge_after + tax_after
    )
    generated = (
        0.0
        if config.export_settlement_rule == ExportSettlementRule.ZERO_EXPORT
        else max(0.0, energy.export_kwh) * max(0.0, config.export_rate_pkr_kwh)
    )
    bill_before = max(config.minimum_monthly_bill_pkr, before_subtotal)
    return (
        MonthlyBillLedger(
            month=energy.month,
            load_kwh=energy.load_kwh,
            grid_import_kwh=energy.grid_import_kwh,
            exported_kwh=energy.export_kwh,
            baseline_energy_charge_pkr=baseline_energy,
            grid_import_energy_charge_pkr=grid_energy,
            avoided_grid_purchase_pkr=avoided,
            fixed_charge_before_pkr=fixed_before,
            fixed_charge_after_pkr=fixed_after,
            demand_charge_before_pkr=demand_before,
            demand_charge_after_pkr=demand_after,
            tax_before_pkr=tax_before,
            tax_after_pkr=tax_after,
            surcharge_before_pkr=surcharge_before,
            surcharge_after_pkr=surcharge_after,
            eligible_export_credit_pkr=0.0,
            curtailed_export_credit_pkr=0.0,
            bill_before_solar_pkr=bill_before,
            bill_after_solar_pkr=max(
                config.minimum_monthly_bill_pkr,
                after_subtotal,
            ),
            gross_bill_reduction_pkr=0.0,
            generated_export_credit_pkr=generated,
        ),
        after_subtotal,
    )


def _credit_limit(
    config: PlanConfig,
    row: MonthlyBillLedger,
    after_subtotal: float,
) -> float:
    if config.export_settlement_rule == ExportSettlementRule.ZERO_EXPORT:
        eligible_charge = 0.0
    elif config.export_settlement_rule == ExportSettlementRule.ENERGY_CHARGES_ONLY:
        eligible_charge = row.grid_import_energy_charge_pkr
    elif config.export_settlement_rule == ExportSettlementRule.ALL_BILL_COMPONENTS:
        eligible_charge = after_subtotal
    else:
        eligible = {
            component.strip().casefold()
            for component in config.export_credit_eligible_components
        }
        eligible_charge = 0.0
        if "energy" in eligible:
            eligible_charge += row.grid_import_energy_charge_pkr
        if "fixed" in eligible:
            eligible_charge += row.fixed_charge_after_pkr
        if "demand" in eligible:
            eligible_charge += row.demand_charge_after_pkr
        if "tax" in eligible:
            eligible_charge += row.tax_after_pkr
        if "surcharge" in eligible:
            eligible_charge += row.surcharge_after_pkr
    reducible_bill = max(0.0, after_subtotal - config.minimum_monthly_bill_pkr)
    limit = min(eligible_charge, reducible_bill)
    if config.monthly_export_credit_cap_pkr > 0:
        limit = min(limit, config.monthly_export_credit_cap_pkr)
    return max(0.0, limit)


def calculate_billing(
    config: PlanConfig,
    monthly_energy: tuple[MonthlyEnergy, ...],
    *,
    opening_credit_bank_pkr: float = 0.0,
) -> BillingResult:
    # The supplied and manual monthly fixed charges depend on the connection only.
    fixed_charge = _fixed_grid_charge(0.0, config)
    rows: list[MonthlyBillLedger] = []
    annual = config.export_settlement_rule == ExportSettlementRule.ANNUAL_SETTLEMENT
    bank = max(0.0, opening_credit_bank_pkr)

    for index, energy in enumerate(monthly_energy):
        row, after_subtotal = _base_ledger_row(config, energy, fixed_charge)
        carried = bank
        # Credits enter the bank only when that month's exports occur. This
        # prevents later-month generation from reducing an earlier bill.
        bank += row.generated_export_credit_pkr
        requested = bank
        applied = min(requested, _credit_limit(config, row, after_subtotal))
        bank = max(0.0, bank - applied)
        expired = 0.0
        if not annual and not config.export_credit_carry_forward:
            expired = bank
            bank = 0.0
        if (
            index == len(monthly_energy) - 1
            and annual
            and not config.export_credit_carry_forward
        ):
            expired = bank
            bank = 0.0
        bill_after = max(
            config.minimum_monthly_bill_pkr,
            after_subtotal - applied,
        )
        actual_applied = max(0.0, after_subtotal - bill_after)
        # The minimum-bill floor is authoritative. Reported applied credit is
        # exactly the actual bill reduction attributable to settlement.
        if actual_applied < applied:
            bank += applied - actual_applied
            applied = actual_applied
        minimum_bill_adjustment = max(
            0.0,
            bill_after - (after_subtotal - applied),
        )
        # Constructing the final row directly avoids dataclasses.replace copying
        # the full frozen ledger thousands of times during candidate screening.
        # Every field is preserved explicitly, so settlement semantics are
        # unchanged while the hot path allocates substantially less work.
        rows.append(
            MonthlyBillLedger(
                month=row.month,
                load_kwh=row.load_kwh,
                grid_import_kwh=row.grid_import_kwh,
                exported_kwh=row.exported_kwh,
                baseline_energy_charge_pkr=row.baseline_energy_charge_pkr,
                grid_import_energy_charge_pkr=row.grid_import_energy_charge_pkr,
                avoided_grid_purchase_pkr=row.avoided_grid_purchase_pkr,
                fixed_charge_before_pkr=row.fixed_charge_before_pkr,
                fixed_charge_after_pkr=row.fixed_charge_after_pkr,
                demand_charge_before_pkr=row.demand_charge_before_pkr,
                demand_charge_after_pkr=row.demand_charge_after_pkr,
                tax_before_pkr=row.tax_before_pkr,
                tax_after_pkr=row.tax_after_pkr,
                surcharge_before_pkr=row.surcharge_before_pkr,
                surcharge_after_pkr=row.surcharge_after_pkr,
                eligible_export_credit_pkr=applied,
                curtailed_export_credit_pkr=0.0,
                bill_before_solar_pkr=row.bill_before_solar_pkr,
                bill_after_solar_pkr=bill_after,
                gross_bill_reduction_pkr=row.bill_before_solar_pkr - bill_after,
                generated_export_credit_pkr=row.generated_export_credit_pkr,
                available_carried_credit_pkr=carried,
                applied_export_credit_pkr=applied,
                expired_export_credit_pkr=expired,
                remaining_credit_bank_pkr=bank,
                minimum_bill_adjustment_pkr=minimum_bill_adjustment,
            )
        )

    monthly = tuple(rows)
    return BillingResult(
        monthly=monthly,
        grid_import_cost_pkr=sum(row.grid_import_energy_charge_pkr for row in monthly),
        avoided_grid_purchase_pkr=sum(row.avoided_grid_purchase_pkr for row in monthly),
        export_credit_pkr=sum(row.applied_export_credit_pkr for row in monthly),
        bill_before_solar_pkr=sum(row.bill_before_solar_pkr for row in monthly),
        bill_after_solar_pkr=sum(row.bill_after_solar_pkr for row in monthly),
        gross_bill_reduction_pkr=sum(row.gross_bill_reduction_pkr for row in monthly),
        fixed_charges_before_pkr=sum(row.fixed_charge_before_pkr for row in monthly),
        fixed_charges_after_pkr=sum(row.fixed_charge_after_pkr for row in monthly),
        demand_charges_before_pkr=sum(row.demand_charge_before_pkr for row in monthly),
        demand_charges_after_pkr=sum(row.demand_charge_after_pkr for row in monthly),
        taxes_before_pkr=sum(row.tax_before_pkr for row in monthly),
        taxes_after_pkr=sum(row.tax_after_pkr for row in monthly),
        surcharges_before_pkr=sum(row.surcharge_before_pkr for row in monthly),
        surcharges_after_pkr=sum(row.surcharge_after_pkr for row in monthly),
        tariff_version=config.tariff_version,
        settlement_rule=config.export_settlement_rule.value,
        generated_export_credit_pkr=sum(
            row.generated_export_credit_pkr for row in monthly
        ),
        applied_export_credit_pkr=sum(row.applied_export_credit_pkr for row in monthly),
        expired_export_credit_pkr=sum(row.expired_export_credit_pkr for row in monthly),
        remaining_credit_bank_pkr=bank,
    )


def billing_balance_error(result: BillingResult) -> float:
    errors: list[float] = []
    for row in result.monthly:
        after_subtotal = (
            row.grid_import_energy_charge_pkr
            + row.fixed_charge_after_pkr
            + row.demand_charge_after_pkr
            + row.tax_after_pkr
            + row.surcharge_after_pkr
        )
        reconciled = (
            after_subtotal
            - row.applied_export_credit_pkr
            + row.minimum_bill_adjustment_pkr
        )
        errors.append(abs(row.bill_after_solar_pkr - reconciled))
        errors.append(
            abs(
                row.gross_bill_reduction_pkr
                - (row.bill_before_solar_pkr - row.bill_after_solar_pkr)
            )
        )
        errors.append(
            abs(row.eligible_export_credit_pkr - row.applied_export_credit_pkr)
        )
    return max(errors, default=0.0)
