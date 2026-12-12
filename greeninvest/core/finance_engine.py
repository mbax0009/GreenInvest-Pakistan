from __future__ import annotations

import math
from collections.abc import Callable
from copy import copy
from dataclasses import dataclass

from greeninvest.core.billing import calculate_billing
from greeninvest.core.models import (
    AnnualCashflow,
    BillingResult,
    FinancingResult,
    MonthlyEnergy,
    PlanConfig,
    PurchaseMode,
)


@dataclass(frozen=True)
class FinancialCalculation:
    annual_cashflows: tuple[AnnualCashflow, ...]
    simple_payback_years: float
    discounted_payback_years: float
    cash_npv_pkr: float
    nominal_net_savings_pkr: float
    irr_percent: float | None
    replacement_total_pkr: float
    first_year_bill_before_pkr: float
    first_year_bill_after_pkr: float
    first_year_bill_savings_pkr: float
    first_year_net_energy_benefit_pkr: float
    first_year_billing: BillingResult
    financing: FinancingResult
    irr_is_ambiguous: bool = False
    irr_warning: str = ""


def _config_with_year_tariffs(
    config: PlanConfig,
    *,
    import_tariff_pkr_kwh: float,
    export_rate_pkr_kwh: float,
) -> PlanConfig:
    """Copy a frozen configuration while changing only annual tariff values.

    ``dataclasses.replace`` reconstructs every field in the large PlanConfig.
    The finance loop needs only two scalar changes and never mutates the copy
    again, so a shallow object copy preserves the same immutable public
    contract with far less allocation in candidate screening.
    """

    year_config = copy(config)
    object.__setattr__(
        year_config,
        "import_tariff_pkr_kwh",
        import_tariff_pkr_kwh,
    )
    object.__setattr__(year_config, "export_rate_pkr_kwh", export_rate_pkr_kwh)
    return year_config


def calculate_payback(
    values: list[float], initial_cost: float, discount_rate: float = 0
) -> float:
    cumulative = 0.0
    for year, value in enumerate(values, start=1):
        adjusted = value / ((1 + discount_rate) ** year)
        previous = cumulative
        cumulative += adjusted
        if cumulative >= initial_cost and adjusted > 0:
            return (year - 1) + (initial_cost - previous) / adjusted
    return math.inf


def calculate_irr(cashflows: list[float]) -> float | None:
    non_zero = [value for value in cashflows if abs(value) > 1e-9]
    sign_changes = sum(
        1
        for left, right in zip(non_zero, non_zero[1:], strict=False)
        if (left < 0 < right) or (left > 0 > right)
    )
    if sign_changes > 1:
        return None

    def npv(rate: float) -> float:
        return sum(
            cashflow / ((1 + rate) ** year) for year, cashflow in enumerate(cashflows)
        )

    lower, upper = -0.99, 5.0
    low_value, high_value = npv(lower), npv(upper)
    if low_value * high_value > 0:
        return None
    for _ in range(120):
        middle = (lower + upper) / 2
        middle_value = npv(middle)
        if abs(middle_value) < 1e-6:
            return middle
        if low_value * middle_value <= 0:
            upper = middle
        else:
            lower = middle
            low_value = middle_value
    return (lower + upper) / 2


def _monthly_payment(
    amount: float,
    annual_rate_percent: float,
    term_years: int,
    grace_months: int,
    balloon_payment: float,
) -> tuple[float, int]:
    total_months = max(1, term_years * 12)
    grace = max(0, min(grace_months, total_months - 1))
    payment_months = total_months - grace
    monthly_rate = annual_rate_percent / 100 / 12
    if monthly_rate == 0:
        payment = max(0, amount - balloon_payment) / payment_months
        return payment, payment_months
    balance_after_grace = amount * ((1 + monthly_rate) ** grace)
    balloon_present_value = balloon_payment / ((1 + monthly_rate) ** payment_months)
    amortised_balance = max(0, balance_after_grace - balloon_present_value)
    payment = (
        amortised_balance
        * monthly_rate
        * ((1 + monthly_rate) ** payment_months)
        / (((1 + monthly_rate) ** payment_months) - 1)
    )
    return payment, payment_months


def _financing_result(
    config: PlanConfig,
    upfront_cost: float,
    annual_cashflows: tuple[AnnualCashflow, ...],
) -> FinancingResult:
    assumptions = config.financing
    if assumptions.purchase_mode == PurchaseMode.CASH:
        return FinancingResult(
            amount_financed_pkr=0,
            monthly_instalment_pkr=0,
            total_financing_cost_pkr=0,
            first_year_net_monthly_impact_pkr=annual_cashflows[
                0
            ].investment_cashflow_pkr
            / 12,
            debt_service_coverage=None,
            financed_npv_pkr=(
                sum(row.discounted_net_benefit_pkr for row in annual_cashflows)
                - upfront_cost
            ),
            first_year_total_cash_outflow_pkr=upfront_cost,
        )

    down_payment = min(max(0, assumptions.down_payment_pkr), upfront_cost)
    amount = max(0, upfront_cost - down_payment)
    monthly_payment, payment_months = _monthly_payment(
        amount,
        assumptions.annual_rate_percent,
        assumptions.term_years,
        assumptions.grace_period_months,
        assumptions.balloon_payment_pkr,
    )
    total_paid = (
        down_payment
        + assumptions.processing_fee_pkr
        + monthly_payment * payment_months
        + assumptions.balloon_payment_pkr
    )
    total_financing_cost = total_paid - upfront_cost
    first_year_payment_months = max(
        0,
        min(
            payment_months,
            12 - assumptions.grace_period_months,
        ),
    )
    annual_debt_service = monthly_payment * first_year_payment_months
    first_year_operating_benefit = annual_cashflows[0].investment_cashflow_pkr
    debt_service_coverage = (
        first_year_operating_benefit / annual_debt_service
        if annual_debt_service > 0
        else None
    )

    # Loan APR sets the payment. Economic present value uses the project's
    # selected discount rate, kept separate from the borrowing rate.
    project_monthly_discount = (1 + config.discount_rate_percent / 100) ** (1 / 12) - 1
    pv_payments = sum(
        monthly_payment / ((1 + project_monthly_discount) ** month)
        for month in range(
            assumptions.grace_period_months + 1,
            assumptions.grace_period_months + payment_months + 1,
        )
    )
    pv_balloon = assumptions.balloon_payment_pkr / (
        (1 + project_monthly_discount)
        ** (assumptions.grace_period_months + payment_months)
    )
    financed_npv = (
        sum(row.discounted_net_benefit_pkr for row in annual_cashflows)
        - down_payment
        - assumptions.processing_fee_pkr
        - pv_payments
        - pv_balloon
    )
    return FinancingResult(
        amount_financed_pkr=amount,
        monthly_instalment_pkr=monthly_payment,
        total_financing_cost_pkr=total_financing_cost,
        first_year_net_monthly_impact_pkr=(
            first_year_operating_benefit / 12 - annual_debt_service / 12
        ),
        debt_service_coverage=debt_service_coverage,
        financed_npv_pkr=financed_npv,
        immediate_down_payment_pkr=down_payment,
        processing_fee_pkr=assumptions.processing_fee_pkr,
        grace_period_interest_pkr=max(
            0.0,
            amount
            * (
                (1 + assumptions.annual_rate_percent / 100 / 12)
                ** assumptions.grace_period_months
                - 1
            ),
        ),
        balloon_payment_pkr=assumptions.balloon_payment_pkr,
        first_year_total_cash_outflow_pkr=(
            down_payment
            + assumptions.processing_fee_pkr
            + annual_debt_service
            + (
                assumptions.balloon_payment_pkr
                if assumptions.grace_period_months + payment_months <= 12
                else 0.0
            )
        ),
        ongoing_annual_outflow_pkr=monthly_payment * min(12, payment_months),
    )


def calculate_financials(
    config: PlanConfig,
    monthly_energy: tuple[MonthlyEnergy, ...],
    solar_cost_pkr: float,
    battery_cost_pkr: float,
    *,
    year_energy_factory: Callable[[int], tuple[MonthlyEnergy, ...]] | None = None,
    year_billing_cache: dict[int, BillingResult] | None = None,
) -> FinancialCalculation:
    initial_cost = solar_cost_pkr + battery_cost_pkr
    cashflows: list[AnnualCashflow] = []
    replacement_total = 0.0
    replacements = config.replacements
    discount_rate = config.discount_rate_percent / 100
    first_billing: BillingResult | None = None
    credit_bank = 0.0

    for year in range(1, config.analysis_years + 1):
        year_energy = (
            year_energy_factory(year)
            if year_energy_factory is not None
            else monthly_energy
        )
        tariff = config.import_tariff_pkr_kwh * (
            (1 + config.tariff_escalation_percent / 100) ** (year - 1)
        )
        export_rate = config.export_rate_pkr_kwh * (
            (1 + config.export_rate_escalation_percent / 100) ** (year - 1)
        )
        year_config = _config_with_year_tariffs(
            config,
            import_tariff_pkr_kwh=tariff,
            export_rate_pkr_kwh=export_rate,
        )
        billing = (
            year_billing_cache[year]
            if year_billing_cache is not None and year in year_billing_cache
            else calculate_billing(
                year_config,
                year_energy,
                opening_credit_bank_pkr=credit_bank,
            )
        )
        if year_billing_cache is not None:
            year_billing_cache[year] = billing
        credit_bank = billing.remaining_credit_bank_pkr
        if first_billing is None:
            first_billing = billing

        generation = sum(row.generation_kwh for row in year_energy)
        consumption = sum(row.consumption_kwh for row in year_energy)
        direct = sum(row.direct_self_use_kwh for row in year_energy)
        solar_to_battery = sum(row.solar_to_battery_kwh for row in year_energy)
        battery_to_load = sum(row.battery_to_load_kwh for row in year_energy)
        battery_losses = sum(row.battery_losses_kwh for row in year_energy)
        export = sum(row.export_kwh for row in year_energy)
        grid_import = sum(row.grid_import_kwh for row in year_energy)
        curtailed = sum(row.curtailed_solar_kwh for row in year_energy)
        maintenance = (
            solar_cost_pkr
            * config.maintenance_percent
            / 100
            * ((1 + config.maintenance_escalation_percent / 100) ** (year - 1))
        )
        replacement = 0.0
        residual = (
            replacements.residual_value_pkr if year == config.analysis_years else 0.0
        )
        escalation = (1 + replacements.replacement_escalation_percent / 100) ** (
            year - 1
        )
        if (
            year == replacements.inverter_replacement_year
            and replacements.inverter_replacement_cost_pkr > 0
        ):
            replacement += replacements.inverter_replacement_cost_pkr * escalation
        if (
            battery_cost_pkr > 0
            and year == replacements.battery_replacement_year
            and (
                replacements.battery_replacement_cost_pkr
                + replacements.battery_replacement_installation_cost_pkr
                + replacements.battery_replacement_disposal_cost_pkr
                > 0
            )
        ):
            replacement += (
                replacements.battery_replacement_cost_pkr
                + replacements.battery_replacement_installation_cost_pkr
                + replacements.battery_replacement_disposal_cost_pkr
            ) * escalation
        if (
            year == replacements.major_maintenance_year
            and replacements.major_maintenance_cost_pkr > 0
        ):
            replacement += replacements.major_maintenance_cost_pkr * escalation
        replacement_total += replacement

        insurance = config.insurance_annual_pkr * (
            (1 + config.maintenance_escalation_percent / 100) ** (year - 1)
        )
        other_operating = config.other_operating_cost_annual_pkr * (
            (1 + config.maintenance_escalation_percent / 100) ** (year - 1)
        )
        self_savings = billing.avoided_grid_purchase_pkr
        export_credit = billing.export_credit_pkr
        gross_benefit = billing.gross_bill_reduction_pkr
        net_benefit = (
            gross_benefit
            - maintenance
            - insurance
            - other_operating
            - replacement
            + residual
        )
        discounted = net_benefit / ((1 + discount_rate) ** year)
        cashflows.append(
            AnnualCashflow(
                year=year,
                generation_kwh=generation,
                direct_self_use_kwh=direct,
                battery_to_load_kwh=battery_to_load,
                battery_losses_kwh=battery_losses,
                export_kwh=export,
                grid_import_kwh=grid_import,
                self_consumption_savings_pkr=self_savings,
                export_credit_pkr=export_credit,
                maintenance_pkr=maintenance,
                replacement_pkr=replacement,
                gross_benefit_pkr=gross_benefit,
                net_benefit_pkr=net_benefit,
                discounted_net_benefit_pkr=discounted,
                bill_before_solar_pkr=billing.bill_before_solar_pkr,
                bill_after_solar_pkr=billing.bill_after_solar_pkr,
                grid_import_cost_pkr=billing.grid_import_cost_pkr,
                avoided_grid_purchase_pkr=billing.avoided_grid_purchase_pkr,
                fixed_demand_tax_surcharge_pkr=(
                    billing.fixed_charges_after_pkr
                    + billing.demand_charges_after_pkr
                    + billing.taxes_after_pkr
                    + billing.surcharges_after_pkr
                ),
                insurance_pkr=insurance,
                other_operating_cost_pkr=other_operating,
                residual_value_pkr=residual,
                investment_cashflow_pkr=net_benefit,
                consumption_kwh=consumption,
                solar_to_battery_kwh=solar_to_battery,
                curtailed_solar_kwh=curtailed,
                conversion_losses_kwh=battery_losses,
            )
        )

    annual = tuple(cashflows)
    values = [row.net_benefit_pkr for row in annual]
    simple_payback = calculate_payback(values, initial_cost)
    discounted_payback = calculate_payback(values, initial_cost, discount_rate)
    cash_npv = sum(row.discounted_net_benefit_pkr for row in annual) - initial_cost
    nominal_net_savings = sum(values) - initial_cost
    investment_cashflows = [-initial_cost, *values]
    non_zero = [value for value in investment_cashflows if abs(value) > 1e-9]
    sign_changes = sum(
        1
        for left, right in zip(non_zero, non_zero[1:], strict=False)
        if (left < 0 < right) or (left > 0 > right)
    )
    irr_ambiguous = sign_changes > 1
    irr_value = calculate_irr(investment_cashflows)
    irr_percent = irr_value * 100 if irr_value is not None else None

    if first_billing is None:
        raise ValueError("At least one analysis year is required.")
    first = annual[0]
    bill_before = first_billing.bill_before_solar_pkr
    bill_after = first_billing.bill_after_solar_pkr
    bill_savings = first_billing.gross_bill_reduction_pkr
    financing = _financing_result(config, initial_cost, annual)

    return FinancialCalculation(
        annual_cashflows=annual,
        simple_payback_years=simple_payback,
        discounted_payback_years=discounted_payback,
        cash_npv_pkr=cash_npv,
        nominal_net_savings_pkr=nominal_net_savings,
        irr_percent=irr_percent,
        replacement_total_pkr=replacement_total,
        first_year_bill_before_pkr=bill_before,
        first_year_bill_after_pkr=bill_after,
        first_year_bill_savings_pkr=bill_savings,
        first_year_net_energy_benefit_pkr=first.net_benefit_pkr,
        first_year_billing=first_billing,
        financing=financing,
        irr_is_ambiguous=irr_ambiguous,
        irr_warning=(
            "IRR is ambiguous for this cash-flow pattern; use NPV as the primary metric."
            if irr_ambiguous
            else ""
        ),
    )
