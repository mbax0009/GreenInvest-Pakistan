from __future__ import annotations

from greeninvest.core.models import FutureLoadStrategy, PlanConfig, PlanResult


def _discounted_later_cost(
    config: PlanConfig,
    amount_pkr: float,
    start_year: int,
) -> float:
    years_until_purchase = max(0, start_year - 1)
    escalated = (
        max(0.0, amount_pkr)
        * (1 + config.replacements.replacement_escalation_percent / 100)
        ** years_until_purchase
    )
    return escalated / (
        (1 + config.discount_rate_percent / 100) ** years_until_purchase
    )


def _discounted_benefit_delta(
    larger: PlanResult,
    smaller: PlanResult,
    start_year: int,
) -> float:
    return sum(
        larger_row.discounted_net_benefit_pkr - smaller_row.discounted_net_benefit_pkr
        for larger_row, smaller_row in zip(
            larger.annual_cashflows,
            smaller.annual_cashflows,
            strict=True,
        )
        if larger_row.year >= start_year
    )


def _foregone_before_start(plan: PlanResult, start_year: int) -> float:
    return sum(
        max(0.0, row.discounted_net_benefit_pkr)
        for row in plan.annual_cashflows
        if row.year < start_year
    )


def _power_satisfied(config: PlanConfig, plan: PlanResult) -> bool:
    continuous = max(
        plan.pv_inverter_rating_kw,
        plan.battery_inverter_continuous_kw,
    )
    surge = max(plan.inverter_surge_rating_kw, plan.battery_inverter_surge_kw)
    future_critical_total = config.critical_load_kw + config.future_critical_load_kw
    future_critical_surge_total = (
        config.critical_surge_load_kw + config.future_critical_surge_load_kw
    )
    return (
        continuous + 1e-9 >= config.future_maximum_simultaneous_kw
        and surge + 1e-9 >= config.future_maximum_surge_kw
        and (
            config.future_critical_load_kw <= 0
            or plan.battery_inverter_continuous_kw + 1e-9
            >= future_critical_total * 1.25
        )
        and (
            config.future_critical_surge_load_kw <= 0
            or plan.battery_inverter_surge_kw + 1e-9
            >= future_critical_surge_total * 1.1
        )
    )


def build_future_load_strategies(
    config: PlanConfig,
    *,
    current_plan: PlanResult,
    future_ready_plan: PlanResult | None,
    intermediate_plan: PlanResult | None,
) -> tuple[FutureLoadStrategy, ...]:
    if future_ready_plan is None or not any(config.future_monthly_consumption_kwh):
        return ()
    start_year = max(1, config.future_load_start_year)
    incremental = max(
        0.0,
        future_ready_plan.upfront_cost_pkr - current_plan.upfront_cost_pkr,
    )
    later_incremental = _discounted_later_cost(config, incremental, start_year)
    expansion_value = _discounted_benefit_delta(
        future_ready_plan,
        current_plan,
        start_year,
    )
    strategies = [
        FutureLoadStrategy(
            strategy_code="current_then_expand",
            label="Install for current use, expand later",
            plan=current_plan,
            start_year=start_year,
            incremental_upfront_cost_pkr=0.0,
            foregone_value_before_start_pkr=0.0,
            discounted_later_expansion_cost_pkr=later_incremental,
            npv_pkr=current_plan.cash_npv_pkr + expansion_value - later_incremental,
            satisfies_future_power=_power_satisfied(config, future_ready_plan),
            explanation=(
                "Install the current-use plan now, then switch to the future-ready "
                f"equipment model in year {start_year}."
            ),
        ),
        FutureLoadStrategy(
            strategy_code="future_ready_now",
            label="Install future-ready capacity now",
            plan=future_ready_plan,
            start_year=start_year,
            incremental_upfront_cost_pkr=incremental,
            foregone_value_before_start_pkr=0.0,
            discounted_later_expansion_cost_pkr=0.0,
            npv_pkr=future_ready_plan.cash_npv_pkr,
            satisfies_future_power=_power_satisfied(config, future_ready_plan),
            explanation=(
                "Pay for the future energy and inverter headroom now; the future "
                f"demand still enters dispatch only in year {start_year}."
            ),
        ),
    ]
    if (
        intermediate_plan is not None
        and intermediate_plan.system_size_kw >= current_plan.system_size_kw - 1e-9
        and intermediate_plan.system_size_kw <= future_ready_plan.system_size_kw + 1e-9
    ):
        later_balance = _discounted_later_cost(
            config,
            max(
                0.0,
                future_ready_plan.upfront_cost_pkr - intermediate_plan.upfront_cost_pkr,
            ),
            start_year,
        )
        strategies.append(
            FutureLoadStrategy(
                strategy_code="intermediate_expandable",
                label="Install an intermediate expandable system",
                plan=intermediate_plan,
                start_year=start_year,
                incremental_upfront_cost_pkr=max(
                    0.0,
                    intermediate_plan.upfront_cost_pkr - current_plan.upfront_cost_pkr,
                ),
                foregone_value_before_start_pkr=0.0,
                discounted_later_expansion_cost_pkr=later_balance,
                npv_pkr=(
                    intermediate_plan.cash_npv_pkr
                    + _discounted_benefit_delta(
                        future_ready_plan,
                        intermediate_plan,
                        start_year,
                    )
                    - later_balance
                ),
                satisfies_future_power=_power_satisfied(config, intermediate_plan),
                explanation=(
                    "Install a midpoint array with explicitly screened inverter "
                    f"headroom, then add the remaining capacity in year {start_year}."
                ),
            )
        )
    wait_cost = _discounted_later_cost(
        config,
        future_ready_plan.upfront_cost_pkr,
        start_year,
    )
    wait_benefits = sum(
        row.discounted_net_benefit_pkr
        for row in future_ready_plan.annual_cashflows
        if row.year >= start_year
    )
    strategies.append(
        FutureLoadStrategy(
            strategy_code="wait_for_future_load",
            label="Wait until the future demand begins",
            plan=future_ready_plan,
            start_year=start_year,
            incremental_upfront_cost_pkr=0.0,
            foregone_value_before_start_pkr=_foregone_before_start(
                current_plan,
                start_year,
            ),
            discounted_later_expansion_cost_pkr=wait_cost,
            npv_pkr=wait_benefits - wait_cost,
            satisfies_future_power=_power_satisfied(config, future_ready_plan),
            explanation=(
                f"Make no solar investment until year {start_year}; this forfeits "
                "the discounted pre-start solar value."
            ),
        )
    )
    return tuple(strategies)


__all__ = ["build_future_load_strategies"]
