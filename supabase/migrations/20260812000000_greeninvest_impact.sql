-- GreenInvest anonymous impact store. Apply once in the Supabase SQL editor.
create table if not exists public.greeninvest_impact_analyses (
    analysis_hash text primary key check (length(analysis_hash) = 64),
    session_hash text not null check (length(session_hash) = 64),
    completed_at timestamptz not null default now(),
    city text not null check (char_length(city) between 1 and 80),
    customer_segment text not null,
    journey text not null check (journey in ('recommend', 'quote')),
    verdict text not null check (verdict in ('INSTALL', 'CONDITIONAL', 'DO NOT INSTALL')),
    selected_solar_kw double precision not null check (selected_solar_kw >= 0),
    selected_battery_kwh double precision not null check (selected_battery_kwh >= 0),
    system_value_pkr double precision not null check (system_value_pkr >= 0),
    solar_sizes_evaluated integer not null check (solar_sizes_evaluated >= 0),
    battery_sizes_evaluated integer not null check (battery_sizes_evaluated >= 0),
    configurations_evaluated integer not null check (configurations_evaluated >= 0)
);
create index if not exists greeninvest_impact_analyses_session_idx on public.greeninvest_impact_analyses (session_hash);
create index if not exists greeninvest_impact_analyses_city_idx on public.greeninvest_impact_analyses (city);
create index if not exists greeninvest_impact_analyses_completed_idx on public.greeninvest_impact_analyses (completed_at desc);

create table if not exists public.greeninvest_impact_feedback (
    analysis_hash text primary key references public.greeninvest_impact_analyses (analysis_hash) on delete cascade,
    submitted_at timestamptz not null default now(),
    usefulness text not null check (usefulness in ('yes', 'partly', 'no')),
    considering_solar text not null check (considering_solar in ('yes', 'exploring', 'no')),
    improved_understanding text not null check (improved_understanding in ('yes', 'partly', 'no')),
    different_system_intent text not null check (different_system_intent in ('yes', 'maybe', 'no')),
    comments text not null default '' check (char_length(comments) <= 1500)
);
create index if not exists greeninvest_impact_feedback_submitted_idx on public.greeninvest_impact_feedback (submitted_at desc);

alter table public.greeninvest_impact_analyses enable row level security;
alter table public.greeninvest_impact_feedback enable row level security;
revoke all on table public.greeninvest_impact_analyses from anon, authenticated;
revoke all on table public.greeninvest_impact_feedback from anon, authenticated;
grant select, insert, update on table public.greeninvest_impact_analyses to service_role;
grant select, insert, update on table public.greeninvest_impact_feedback to service_role;

-- Keep future public tables and functions private until a reviewed migration
-- explicitly grants access. This is the database-level equivalent of disabling
-- "Automatically expose new tables" in the Data API settings.
alter default privileges in schema public revoke all on tables from anon, authenticated;
alter default privileges in schema public revoke all on sequences from anon, authenticated;
alter default privileges in schema public revoke execute on functions from public, anon, authenticated;

-- Ensure tables created later in the public schema start with RLS enabled even
-- when they are created outside the dashboard table editor.
create or replace function public.greeninvest_secure_new_public_tables()
returns event_trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    command record;
begin
    for command in
        select *
        from pg_catalog.pg_event_trigger_ddl_commands()
        where object_type in ('table', 'partitioned table')
    loop
        if command.schema_name = 'public' then
            execute pg_catalog.format(
                'alter table %s enable row level security',
                command.object_identity
            );
            execute pg_catalog.format(
                'revoke all on table %s from anon, authenticated',
                command.object_identity
            );
        end if;
    end loop;
end;
$$;

revoke all on function public.greeninvest_secure_new_public_tables() from public, anon, authenticated;
drop event trigger if exists greeninvest_secure_new_public_tables;
create event trigger greeninvest_secure_new_public_tables
on ddl_command_end
when tag in ('CREATE TABLE', 'CREATE TABLE AS', 'SELECT INTO')
execute function public.greeninvest_secure_new_public_tables();

create or replace function public.greeninvest_impact_summary(p_minimum_sample integer default 10)
returns jsonb language sql stable security invoker set search_path = ''
as $$
with totals as (
    select count(*)::bigint as completed_analyses,
        count(distinct session_hash)::bigint as anonymous_sessions,
        count(distinct city)::bigint as cities_represented,
        count(*) filter (where journey = 'quote')::bigint as quotation_analyses,
        coalesce(sum(system_value_pkr), 0)::double precision as system_value_pkr,
        coalesce(sum(solar_sizes_evaluated), 0)::bigint as solar_sizes_evaluated,
        coalesce(sum(battery_sizes_evaluated), 0)::bigint as battery_sizes_evaluated,
        coalesce(sum(configurations_evaluated), 0)::bigint as configurations_evaluated,
        coalesce(sum(selected_solar_kw), 0)::double precision as selected_solar_kw,
        coalesce(sum(selected_battery_kwh), 0)::double precision as selected_battery_kwh,
        count(*) filter (where selected_battery_kwh > 0)::bigint as battery_backed_plans,
        max(completed_at) as updated_at
    from public.greeninvest_impact_analyses
), feedback_totals as (
    select count(*)::bigint as feedback_responses,
        count(*) filter (where improved_understanding in ('yes', 'partly'))::bigint as improved_count
    from public.greeninvest_impact_feedback
)
select jsonb_build_object(
    'updated_at', totals.updated_at,
    'minimum_feedback_sample', greatest(3, p_minimum_sample),
    'totals', jsonb_build_object(
        'completed_analyses', totals.completed_analyses,
        'anonymous_sessions', totals.anonymous_sessions,
        'cities_represented', totals.cities_represented,
        'quotation_analyses', totals.quotation_analyses,
        'system_value_pkr', totals.system_value_pkr,
        'solar_sizes_evaluated', totals.solar_sizes_evaluated,
        'battery_sizes_evaluated', totals.battery_sizes_evaluated,
        'configurations_evaluated', totals.configurations_evaluated,
        'selected_solar_kw', totals.selected_solar_kw,
        'selected_battery_kwh', totals.selected_battery_kwh,
        'battery_backed_plans', totals.battery_backed_plans,
        'feedback_responses', feedback_totals.feedback_responses
    ),
    'distributions', jsonb_build_object(
        'cities', coalesce((select jsonb_agg(jsonb_build_object('label', city, 'value', value) order by value desc, city) from (select city, count(*)::bigint as value from public.greeninvest_impact_analyses group by city order by value desc, city limit 10) rows), '[]'::jsonb),
        'customer_segments', coalesce((select jsonb_agg(jsonb_build_object('label', customer_segment, 'value', value) order by value desc, customer_segment) from (select customer_segment, count(*)::bigint as value from public.greeninvest_impact_analyses group by customer_segment) rows), '[]'::jsonb),
        'verdicts', coalesce((select jsonb_agg(jsonb_build_object('label', verdict, 'value', value) order by value desc, verdict) from (select verdict, count(*)::bigint as value from public.greeninvest_impact_analyses group by verdict) rows), '[]'::jsonb),
        'solar_capacity_bands', jsonb_build_array(
            jsonb_build_object('label', 'No solar', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_solar_kw < 0.01)),
            jsonb_build_object('label', 'Under 5 kW', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_solar_kw >= 0.01 and selected_solar_kw < 5)),
            jsonb_build_object('label', '5-10 kW', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_solar_kw >= 5 and selected_solar_kw < 10.01)),
            jsonb_build_object('label', 'Above 10 kW', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_solar_kw >= 10.01))
        ),
        'battery_capacity_bands', jsonb_build_array(
            jsonb_build_object('label', 'No battery', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_battery_kwh < 0.01)),
            jsonb_build_object('label', 'Under 5 kWh', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_battery_kwh >= 0.01 and selected_battery_kwh < 5)),
            jsonb_build_object('label', '5-10 kWh', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_battery_kwh >= 5 and selected_battery_kwh < 10.01)),
            jsonb_build_object('label', 'Above 10 kWh', 'value', (select count(*) from public.greeninvest_impact_analyses where selected_battery_kwh >= 10.01))
        )
    ),
    'feedback', jsonb_build_object(
        'usefulness', coalesce((select jsonb_agg(jsonb_build_object('label', usefulness, 'value', value) order by value desc, usefulness) from (select usefulness, count(*)::bigint as value from public.greeninvest_impact_feedback group by usefulness) rows), '[]'::jsonb),
        'considering_solar', coalesce((select jsonb_agg(jsonb_build_object('label', considering_solar, 'value', value) order by value desc, considering_solar) from (select considering_solar, count(*)::bigint as value from public.greeninvest_impact_feedback group by considering_solar) rows), '[]'::jsonb),
        'improved_understanding', coalesce((select jsonb_agg(jsonb_build_object('label', improved_understanding, 'value', value) order by value desc, improved_understanding) from (select improved_understanding, count(*)::bigint as value from public.greeninvest_impact_feedback group by improved_understanding) rows), '[]'::jsonb),
        'different_system_intent', coalesce((select jsonb_agg(jsonb_build_object('label', different_system_intent, 'value', value) order by value desc, different_system_intent) from (select different_system_intent, count(*)::bigint as value from public.greeninvest_impact_feedback group by different_system_intent) rows), '[]'::jsonb)
    ),
    'impact_statement', case when feedback_totals.feedback_responses >= greatest(3, p_minimum_sample) then jsonb_build_object(
        'percent', round(feedback_totals.improved_count * 100.0 / feedback_totals.feedback_responses),
        'numerator', feedback_totals.improved_count,
        'denominator', feedback_totals.feedback_responses,
        'text', format('%s%% of consenting respondents reported that GreenInvest improved their understanding of solar options.', round(feedback_totals.improved_count * 100.0 / feedback_totals.feedback_responses))
    ) else null end
)
from totals cross join feedback_totals;
$$;

create or replace function public.greeninvest_owner_feedback(
    p_city text default null, p_verdict text default null,
    p_usefulness text default null, p_limit integer default 100,
    p_offset integer default 0
)
returns table (
    filtered_count bigint, submitted_at timestamptz, city text,
    customer_segment text, journey text, verdict text,
    selected_solar_kw double precision, selected_battery_kwh double precision,
    system_value_pkr double precision, usefulness text, considering_solar text,
    improved_understanding text, different_system_intent text, comments text
)
language sql stable security invoker set search_path = ''
as $$
select count(*) over (), feedback.submitted_at, analyses.city,
    analyses.customer_segment, analyses.journey, analyses.verdict,
    analyses.selected_solar_kw, analyses.selected_battery_kwh,
    analyses.system_value_pkr, feedback.usefulness, feedback.considering_solar,
    feedback.improved_understanding, feedback.different_system_intent,
    feedback.comments
from public.greeninvest_impact_feedback feedback
join public.greeninvest_impact_analyses analyses using (analysis_hash)
where (p_city is null or analyses.city = p_city)
  and (p_verdict is null or analyses.verdict = p_verdict)
  and (p_usefulness is null or feedback.usefulness = p_usefulness)
order by feedback.submitted_at desc
limit least(5000, greatest(1, p_limit)) offset greatest(0, p_offset);
$$;

revoke all on function public.greeninvest_impact_summary(integer) from public, anon, authenticated;
revoke all on function public.greeninvest_owner_feedback(text, text, text, integer, integer) from public, anon, authenticated;
grant execute on function public.greeninvest_impact_summary(integer) to service_role;
grant execute on function public.greeninvest_owner_feedback(text, text, text, integer, integer) to service_role;
