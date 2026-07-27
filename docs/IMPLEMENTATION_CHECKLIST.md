# Implementation Checklist

This checklist controls the incremental delivery of **Serverless Cloud with Event-Driven Data Pipeline for Smart Campus on AWS**. Complete one feature at a time. Explain, test, and document each feature before starting the next one. A checked item must represent verified work, not an intention.

## 1. AWS Environment Setup

- [ ] Select and document the development AWS Region.
- [ ] Configure local AWS CLI authentication outside the repository using an approved profile or role.
- [x] Confirm through resource-free structural tests that foundation configuration contains no credentials or account-specific secrets.
- [ ] Confirm access to the approved AWS services with least-privilege permissions.
- [ ] Configure an AWS Budget and cost notifications.
- [ ] Select and document the Python and AWS SAM CLI versions.
- [x] Create the initial SAM/CloudFormation template and define the validation-only HTTP ingestion resources.
- [x] Add safe `ProjectName` and `EnvironmentName` parameters and apply them as resource tags.
- [x] Validate the parsed template structure locally without AWS access and confirm only the approved API and function resources exist.
- [x] Document setup boundaries, local verification, future deployment, teardown, and troubleshooting steps.
- [ ] Validate a resource-bearing template with AWS SAM CLI after the first resource is separately approved.

**Foundation evidence:** dependency-free infrastructure tests, simulator regression tests, exact parsed API/function wiring, ignored SAM artifacts, and documented future workflow. AWS identity, Region, service access, Budget, SAM CLI validation, deployment, and cost controls remain unverified.

## 2. Simulated Data Generation

- [x] Define ranges, units, locations, sampling intervals, and a versioned raw-event example for environmental-sensor temperature and humidity readings.
- [x] Define ranges, units, locations, sampling intervals, deterministic calculation and rounding, validation tolerance, and a versioned raw-event example for energy-meter voltage, current, and power-consumption readings.
- [x] Define allowed statuses, strict integer fan-speed ranges and units, numeric room-temperature range and rounding, sampling intervals, deterministic selection order, and a versioned raw-event example for HVAC systems.
- [x] Define allowed door events, RFID outcomes, credential types, synthetic door identifiers, independent-event behavior, named event frequencies, cross-field rules, and a versioned raw-event example for access-control systems.
- [x] Define booking and occupancy-related statuses, strict integer duration and attendee rules, synthetic identifier-only rooms, independent-event behavior, event frequencies, cross-field rules, and a versioned raw-event example for room-booking systems.
- [ ] Use only fictitious device, location, room, booking, and RFID identifiers that cannot be linked to real people or systems.
- [x] Implement a configurable Python telemetry generator for all five local sources.
- [x] Allow each source to be generated independently and in deterministic mixed scenarios with validated canonical weights.
- [ ] Read endpoint, rate, duration, and scenario settings from arguments or environment variables.
- [x] Support deterministic environmental generation through an optional random seed, deterministic UUIDs, and an explicit start time.
- [x] Support deterministic HVAC generation using a fixed ordered status tuple, uniform selection, a fixed random-operation order, deterministic UUIDs, and an explicit start time.
- [x] Support deterministic access-control generation using named ordered weight tables, derived cumulative thresholds, a fixed random-operation order, deterministic UUIDs, and an explicit start time.
- [x] Support deterministic room-booking generation using named ordered weight tables, fixed attendee draws for every status, a locked sequence containing cancelled and no-show events, deterministic UUIDs, and an explicit start time.
- [x] Support deterministic mixed generation using canonical weights, a fixed selector operation order, fresh one-event configurations, derived seeds, unchanged source generators, and a locked 100-event output digest.
- [ ] Generate valid events and controlled invalid cases for every supported source.
- [ ] Add unit tests covering every supported measurement/event type, ranges, units, timestamps, identifiers, allowed values, and reproducibility.
- [x] Document environmental simulator usage and current limitations.
- [x] Document energy-meter simulator usage, source selection, calculation rules, and current limitations.
- [x] Document HVAC simulator usage, source selection, status and range rules, deterministic selection, and current limitations.
- [x] Document access-control usage, source selection, enum and cross-field rules, distributions, independent-event behavior, privacy safeguards, and current limitations.
- [x] Document room-booking usage, source selection, status and cross-field rules, distributions, identifier-only rooms, independent-event behavior, privacy safeguards, and current limitations.
- [x] Document mixed-mode weights, canonical ordering, validation, deterministic seed strategy, fresh generator invocation, output behavior, and lack of cross-source correlation.

**Completion evidence:** passing unit tests and sample synthetic output for all five supported sources, containing no real campus or personal data.

## 3. Ingestion

- [x] Define the validation-only ingestion request, success response, stable error response, and HTTP status contracts.
- [x] Add one API Gateway HTTP API `POST /events` route and one ingestion Lambda to the SAM template.
- [ ] Configure authentication, throttling, request-size limits, and structured access logs.
- [x] Parse API Gateway bodies safely and validate one object using the fixed mapping of five existing source validators.
- [ ] Add trusted correlation metadata without overwriting the producer event ID.
- [x] Publish one unchanged validated event per accepted request to the EventBridge custom bus using a stable source and detail type.
- [x] Return stable `400`, `422`, `500`, and publication-specific `503` JSON errors without exposing raw validator or AWS SDK messages or request bodies.
- [x] Add credential-free handler unit tests, infrastructure tests, and SAM-local HTTP API fixtures.
- [x] Document EventBridge configuration, envelope, failure behavior, lazy SDK boundary, temporary root `CodeUri`, local SAM usage, and unauthenticated development limitations.

**Current evidence:** local tests cover all five schemas, parsing failures,
stable validation and publication errors, zero publication for invalid input,
the exact one-entry EventBridge request, defensive result handling, fixtures,
and bus-scoped `events:PutEvents` template structure. Authentication,
throttling, access logging, cloud integration, and deployment remain
incomplete.

## 4. Validation and Normalisation

- [ ] Define and document the canonical event schema and supported versions.
- [ ] Define canonical validation and normalisation rules for every measurement/event produced by the five supported simulator sources.
- [ ] Implement required-field, type, timestamp, range, enum, and unit validation.
- [ ] Normalise units, timestamps, identifiers, and field names consistently.
- [ ] Preserve event and correlation identifiers.
- [ ] Define safe handling for invalid or unsupported events.
- [ ] Publish valid canonical events for downstream routing.
- [ ] Add contract and unit tests for valid, invalid, boundary, and version cases.
- [ ] Record validation metrics without logging sensitive payloads.

**Completion evidence:** passing schema tests, documented examples, and verified valid/invalid processing paths.

## 5. EventBridge Routing

- [x] Define the ingestion event source and detail type for validated raw events.
- [x] Declare five rules with exact source-specific event patterns on the custom bus.
- [x] Enable only the environmental rule with independent archival, latest-state, and alert Lambda targets while keeping its event pattern unchanged.
- [ ] Add rules for storage and alerting consumers.
- [ ] Ensure rule patterns are narrow and version-aware.
- [x] Configure bounded EventBridge delivery retries for the environmental target and document the no-DLQ limitation.
- [x] Grant only the source-scoped Lambda invocation permission required by the environmental rule.
- [x] Contract-test exact matching, mutual exclusivity, malformed envelopes, and unrelated envelopes using parsed local fixtures.
- [ ] Add metrics and alarms for failed delivery.
- [ ] Document how to add a new consumer safely.

**Current evidence:** parsed-template tests verify one enabled environmental
rule with three independent targets and four disabled targetless rules. Narrow
local contract tests still verify exact source matching. These tests do not
emulate all EventBridge operators or prove AWS runtime delivery. Targets for
other sources, version-aware consumer routing, a DLQ, metrics, alarms, and
cloud integration remain incomplete.

**Completion evidence:** integration tests proving expected routes, rejected non-matches, retries, and failure visibility.

## 6. S3 and DynamoDB Storage

- [x] Define and locally test the environmental raw-event JSON body and deterministic `raw/source=environmental_sensor/event_date=YYYY-MM-DD/event_id=<UUID>.json` key.
- [x] Add one generated-name development bucket with SSE-S3 encryption, full public-access blocking, bucket-owner-enforced ownership, and seven-day raw-object expiration.
- [x] Implement an environmental archival Lambda and lazy S3 adapter that preserve the validated EventBridge detail.
- [x] Grant only `s3:PutObject` on the raw bucket's `raw/*` object ARN.
- [x] Unit-test one write per valid environmental event, unchanged JSON, stable keys, invalid-envelope rejection, and SDK failures without credentials.
- [x] Define the environmental current-state access pattern using synthetic `device_id` as the sole partition key.
- [x] Add one generated-name, on-demand, AWS-owned encrypted development table with explicit recovery and deletion settings.
- [x] Implement an environmental state Lambda and lazy DynamoDB adapter using only conditional `PutItem`.
- [x] Store deterministic unchanged `event_json` with separately exposed identity, timestamp, source, type, version, and location attributes.
- [x] Prevent stale replacement using a normalized timestamp-and-event-ID ordering key; treat conditional rejection as an intentional `STALE` no-op.
- [x] Grant only `dynamodb:PutItem` on the environmental state table ARN.
- [x] Unit-test newer replacement, stale and duplicate no-ops, invalid-envelope rejection, exact item construction, and SDK failures without credentials.
- [ ] Define the historical S3 object format and partition strategy.
- [ ] Define DynamoDB key models and access patterns for the remaining supported sources.
- [ ] Configure encryption, public-access blocking, retention, and lifecycle policies.
- [ ] Implement idempotent S3 and DynamoDB storage consumers.
- [ ] Preserve schema version and event lineage.
- [ ] Configure on-demand or justified provisioned DynamoDB capacity.
- [ ] Add unit and integration tests for writes, duplicates, failures, and current-state updates.
- [ ] Document data layout, access patterns, retention, and estimated storage cost.

**Completion evidence:** verified records in both stores, duplicate-handling tests, and security/configuration review.

## 7. Alerting

- [x] Define strict environmental temperature and humidity thresholds, boundary behaviour, and the initial count-based warning/critical severity model.
- [x] Add an independently invoked environmental alert Lambda and one SNS topic without embedded subscriptions.
- [x] Produce one deterministic aggregated SNS JSON message with a UUIDv5 alert ID when one or more thresholds are breached.
- [x] Isolate the lazy SNS adapter and grant only `sns:Publish` on the environmental topic ARN.
- [x] Unit-test normal, boundary, individual breach, multiple breach, invalid input, configuration failure, and SNS failure paths without credentials.
- [ ] Define cooldown and cross-delivery deduplication behaviour.
- [ ] Verify notification destinations without committing addresses or credentials.
- [ ] Prevent duplicate or excessive notifications across EventBridge retries.
- [ ] Include useful context without exposing sensitive data.
- [x] Include concise synthetic device, location, event, breach, and severity context without complete source payloads in logs.
- [ ] Add unit tests for future suppression logic.
- [ ] Add an integration test using a controlled alert event.
- [ ] Document subscription confirmation, testing, and disabling alerts.

**Completion evidence:** one controlled end-to-end alert, passing boundary tests, and verified suppression behaviour.

## 8. Athena and QuickSight Analytics

- [x] Document direct JSON querying as the initial environmental analytics format while preserving the raw archive.
- [x] Define one environmental Glue database and external table with exact nested columns and date partition projection.
- [x] Configure a private encrypted results bucket and enforced, encrypted, 100 MiB-limited Athena workgroup.
- [x] Add structurally tested, read-only environmental SQL examples with `event_date` filters and scan-cost guidance.
- [x] Document the `2026-01-01` projection start as a development assumption that must change before earlier archives are introduced.
- [x] Expose only the Glue database, Glue table, and Athena workgroup names through CloudFormation outputs for safe local discovery.
- [x] Add a credential-free-tested local operator CLI with an immutable four-query allowlist, exact ISO dates, strict row limits, bounded polling, and deterministic results.
- [x] Ensure local query execution uses the deployed workgroup without accepting or sending a client-side results location.
- [ ] Measure scanned data and query duration.
- [x] Define an opt-in, parameter-validated QuickSight Athena data source and Direct Query environmental dataset with resource-level principal permissions and existing project/environment tags.
- [x] Keep QuickSight disabled by default and document activation, edition, Region, namespace, identity, service-role access, failure, and cost prerequisites.
- [x] Structurally verify reuse of the existing Athena workgroup and Glue table without adding application IAM or changing the existing 21 resources.
- [ ] Build dashboards for environmental, occupancy, energy, and alert trends.
- [ ] Document refresh behaviour, dashboard definitions, and screenshots using synthetic data.

**Current evidence:** parsed-template tests verify exactly one environmental
database, external table, projected date partition, private encrypted results
bucket, and enforced workgroup. Local SQL examples are partition-filtered.
Mocked CLI tests verify safe output discovery, allowlisted SELECT generation,
terminal states, timeouts, and bounded metadata-ordered results. Opt-in
QuickSight structural tests verify exactly one conditional Athena data source
and one conditional Direct Query environmental dataset. These are not cloud
integration tests. No query was executed and no resource was deployed.
Analyses, dashboards, SPICE, refresh schedules, calculated fields, row-level
security, crawlers, ETL, views, query executors, and application query IAM
permissions remain absent.

**Completion evidence:** reproducible queries, recorded scan metrics, and a working dashboard backed by synthetic data.

## 9. Automated Testing

- [ ] Maintain unit tests for all business logic and handlers.
- [ ] Maintain contract tests for each supported event schema.
- [ ] Maintain isolated integration tests for AWS service boundaries.
- [ ] Add an end-to-end test from simulator input to storage and alert outcomes.
- [ ] Add formatting, linting, type, template, and credential checks.
- [ ] Make test fixtures deterministic and free of real data.
- [ ] Document test commands, required environment variables, and cleanup.
- [ ] Record coverage and known testing limitations.
- [x] Add a deterministic deployment-readiness command with optional machine-readable reporting and zero AWS operations by default.
- [x] Add an explicitly confirmed, bounded post-deployment verification workflow using only stack-discovered resources and synthetic `verify-` identifiers.
- [x] Credential-free test the readiness, confirmation gate, lazy AWS boundary, allowlisted Athena query, polling limits, and unchanged infrastructure contract.

**Deployment-verification evidence:** local mocked tests and structural
digests only. No stack was deployed, invoked, queried, or otherwise verified
in AWS. The documented end-to-end checklist remains pending until an operator
approves and runs it against an isolated development stack.

**Completion evidence:** repeatable automated test report with failures resolved or explicitly documented.

## 10. Performance and Cost Evaluation

- [ ] Define low, expected, and peak workload profiles with event rates and durations.
- [ ] Define latency, throughput, reliability, and cost success criteria.
- [ ] Run repeatable load tests against an isolated stack.
- [ ] Record p50, p95, and p99 latency where feasible.
- [ ] Record throughput, errors, throttles, retries, concurrency, and data volume.
- [ ] Estimate or obtain per-service cost for every workload profile.
- [ ] Compare results with the project criteria and discuss limitations.
- [ ] Identify practical performance and cost optimisations.
- [ ] Store sanitised results and methodology under `results/`.
- [ ] Tear down temporary resources and verify cleanup.
- [x] Add offline performance summarisation with minimum, median, maximum, p50, p90, p95, and p99.
- [x] Add low, medium, and high workload assumptions plus external dated and Regional pricing inputs without hard-coded prices.
- [x] Add final report, traceability, evidence, demonstration, and submission templates without fabricating deployment results.

**Completion evidence:** dated, reproducible measurements; cost calculations with assumptions; conclusions; and confirmed resource cleanup.

**Current final-package evidence:** local mocked and structural tests only.
SAM validation, deployment, integration verification, measured performance,
populated pricing, real cost totals, screenshots, cleanup, and final
submission evidence remain incomplete until separately approved and run.
