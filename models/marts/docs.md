{% docs __overview__ %}
# Space Launch Atlas: metric definitions

This dbt project is the home of the model and metric definitions. Source behaviour and
provenance are described in `docs/data_sources.md`.

Rules for every metric:

- Marts store additive numerators and denominators. Compute a ratio from their sums after
  filtering. Never average percentages.
- Show the classified denominator, the sample size and the unresolved count next to a rate.
  An empty denominator has no value; it is never 0%.
- A top-N list is not a total.
- A launch can belong to several vehicle families, so family counts must not be added
  together.
- Launches, stage flights, landings and schedule observations have different grains. Joins
  must never multiply launch counts.
- Launch outcomes, landing outcomes, schedule movement and data coverage are never combined
  into one score.
- All dates are UTC. Compare an incomplete year with the same elapsed dates of earlier years.
- The available history starts in 1957; the main comparisons start in 2000.
- A completed source query does not prove worldwide completeness.

No payload count or payload mass metric exists. An empty payload list or a mission
description cannot establish a real total, so `payload_completeness` stays `unknown`.
{% enddocs %}

{% docs orbital_attempt %}
**Orbital attempt**: one distinct `launch_id` that meets all of these conditions.

- The source status shows that the launch happened: 3 (success), 4 (failure), 7 (partial
  failure), 6 (in flight) or 9 (payload deployed).
- NET, the source's launch time, is present and is not later than the time the record was
  observed.
- The mission orbit name is present, is not `unknown` or `n/a`, and does not contain
  `suborbital`.

A record with a missing or unknown orbit has unknown scope. It stays in the current records,
is left out of attempts and is counted in `unknown_scope_records`. This can undercount real
attempts. Orbital status is never guessed from names or source counters.

History, recent and upcoming queries ask Launch Library 2 for
`include_suborbital=false`. Correction queries use `include_suborbital=true`, so that a
reclassification is not hidden. The rule above reads the orbit name only; it does not check
which query returned a record. The `scope_basis` column holds the same fixed label,
`source_orbital_filter_and_non_suborbital_mission_orbit`, on every record, including records
from correction queries.

NET is not an independently measured liftoff time.
{% enddocs %}

{% docs launch_success_share %}
**Launch success share** = `SUM(success_count) / SUM(classified_outcome_count)`.

The classified denominator is success + failure + partial failure. A partial failure is not
a success and is shown separately. Unresolved attempts (in flight or payload deployed) stay
in `attempt_count` and are left out of the denominator.
{% enddocs %}

{% docs provider_attempt_share %}
**Provider attempt share** = a provider's `SUM(attempt_count)` divided by
`SUM(attempt_count)` for all providers, with the same filters. No column stores it. The total
includes attempts with an unknown provider. It measures attempts, not revenue or market
value.
{% enddocs %}

{% docs landing_success_share %}
**Landing success share** =
`SUM(successful_landing_count) / SUM(known_landing_outcome_count)`.

The grain is one `landing_id`, so repeated stage associations count once. Only landings of
qualifying orbital attempts are included. A landing counts as attempted when
`landing_attempt` is true and its source associations agree. Unknown outcomes are counted
separately. Conflicting associations count zero and are visible through
`source_fields_consistent`.
{% enddocs %}

{% docs booster_reuse_share %}
**Booster reuse share** = `SUM(reused_flight_count) / SUM(reuse_known_count)`.

The grain is one identifiable booster on one qualifying orbital launch. Identifiable means a
booster ID is present and the hardware is not a placeholder. Repeated stage associations are
collapsed first. Reuse is known only when the associations agree, the source supplies a
reuse flag, and any flight number agrees with it (reused means flight number above 1).
Anything else is left out of the denominator.

This is a share of booster flights, not of launches. Source hardware history is sparse, so
show it with the coverage counts in `mart_data_coverage`.
{% enddocs %}

{% docs booster_turnaround %}
**Turnaround** = days between two consecutive flights of the same booster. It is filled only
when all of these conditions hold:

- both flights have source flight numbers and the second is exactly one higher;
- both launch times have second or minute precision, and time increases;
- the source associations of both flights agree;
- the source's previous-flight time, when supplied, matches the earlier flight.

Otherwise `turnaround_days` is null and `turnaround_basis` is
`insufficient_or_conflicting_history`. The previous observed flight is never assumed to be
the previous real flight. The source's duration text is kept in
`mart_stage_flight.source_turnaround` and is not parsed.
{% enddocs %}

{% docs site_cadence_gap %}
**Observed gap** = days since the previous observed orbital attempt at the same `site_id`.

It is filled only when the site is known and both launch times have second, minute or hour
precision. A gap describes observed records. When `history_complete` is false, a gap does
not show that a site was inactive. Sites and pads are separate grains, and site geography is
the source's current value, not a historical attribute.
{% enddocs %}

{% docs upcoming_manifest %}
**Upcoming manifest**: one row per launch in the snapshot's frozen 90-day horizon,
`[horizon_start_utc, horizon_end_exclusive_utc)`.

A launch is included when its source status is not yet launched (1, 2, 5 or 8), its NET
precision is supported, and its interval
`[schedule_earliest_utc, schedule_latest_exclusive_utc)` overlaps the horizon. Month,
quarter, half-year and year windows can therefore appear. The interval expresses
uncertainty; it is not a launch appointment.

Supported precisions are second, minute, hour, day, month, quarter, half year and year. The
precision ID and name must agree, and NET must fall inside the period. Records with
unsupported precision are left out and counted in
`unsupported_upcoming_precision_records`. That count covers every not-yet-launched record,
because its overlap with the horizon is unknown.

The manifest does not filter on orbital scope. Check `scope_classification`.
{% enddocs %}

{% docs schedule_movement %}
**Schedule movement** = seconds between the schedule starts of two consecutive observations
of a launch. Positive means later and negative means earlier.

It is filled only when `comparison_basis` is `comparable`: both observations have the same
supported precision, at second, minute, hour or day level. The other values,
`first_observation`, `unsupported_precision`, `precision_changed` and `coarse_precision`,
leave it null. A change of precision is not a delay. No schedule is reconstructed from
before the project's first observation. Movement says nothing about the launch outcome.
{% enddocs %}

{% docs freshness %}
Freshness fields describe different events and are kept separate:

- `last_complete_refresh_utc`: the frozen time of the last complete source refresh;
- `latest_source_update_utc`: the newest update time reported by the source;
- `latest_observation_utc`: the newest time this project observed a record.

The published reporting views add `release_id`, `reporting_analysis_as_of_utc`,
`reporting_published_at_utc` and `reporting_activated_at_utc`.
{% enddocs %}
