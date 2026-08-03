# Serverless Cloud with Event-Driven Data Pipeline for Smart Campus on AWS

## Project Overview

This completed university Capstone Project implements and documents a
serverless, event-driven platform for collecting, validating, routing,
storing, alerting on, and analysing simulated smart-campus data. The deployed
environmental monitoring path uses Amazon API Gateway, AWS Lambda, Amazon
EventBridge, Amazon S3, Amazon DynamoDB, Amazon SNS, AWS Glue, and Amazon
Athena. The design prioritises loose coupling, deterministic testing,
least-privilege access, encryption, observability, and cost control.

The repository also includes a deterministic local simulator for environmental
sensors, energy meters, HVAC systems, access-control systems, and room-booking
systems; AWS SAM infrastructure; automated tests; deployment-readiness and
post-deployment verification tooling; and final evaluation/report templates.

The deployed and evaluated prototype focuses on the environmental monitoring
pipeline. Although the repository includes deterministic local simulators for
energy meters, HVAC systems, access-control systems, and room-booking systems,
these components are provided as extensibility examples for future development
and were not part of the end-to-end cloud evaluation presented in this
Capstone Project.

## Problem Statement

Campus systems commonly produce data in different formats and at uneven rates.
A tightly coupled pipeline is difficult to scale, operate, and extend. This
project demonstrated how managed AWS services and event-driven routing can
provide a practical, independently testable pipeline while remaining suitable
for a capstone-scale budget.

## Objectives and Scope

- Generate realistic but synthetic smart-campus telemetry.
- Ingest events through a controlled serverless API.
- Validate and normalise records against versioned source schemas.
- Route events without tightly coupling producers and consumers.
- Retain analytical history in Amazon S3 and current state in DynamoDB.
- Send alerts when configured conditions are met.
- Catalog and query historical environmental data with AWS Glue and Athena.
- Define a conditional QuickSight foundation while recording the account
  eligibility limitation that prevented its deployment.
- Evaluate correctness, latency, throughput, reliability, and estimated cost.

Real physical sensors, production workloads, and machine-learning models are outside the initial scope.

## Project Architecture Overview

The implemented and deployed environmental flow is:

```text
Python simulator
      |
      v
Amazon API Gateway -> ingestion Lambda -> EventBridge custom event bus
                                              |
                                  EnvironmentalRoutingRule
                                    /         |          \
                                   v          v           v
                           archive Lambda  state Lambda  alert Lambda
                                   |          |           |
                                  S3      DynamoDB       SNS
                                   |
                            Glue Data Catalog
                                   |
                                Athena
```

The ingestion Lambda validates one of the five supported simulator schemas
before publishing the unchanged event to the custom bus. The environmental
rule has three independent consumers for archive, latest state, and alerts.
CloudWatch provides Lambda and service logs, while IAM grants each component
only its required operation. QuickSight remained in the conditional template
design but was not deployed because the AWS account used for the project was
not eligible to activate a QuickSight subscription.

## End-to-End Event Flow

1. The Python simulator creates synthetic sensor readings with no personal data.
2. API Gateway invokes the ingestion Lambda through `POST /events`.
3. The ingestion Lambda validates required fields, types, ranges, units,
   timestamps, schema version, source, and event type.
4. Successfully validated events are published unchanged to the custom
   EventBridge bus; malformed or invalid requests are rejected first.
5. The enabled environmental rule independently invokes the archive, state,
   and alert Lambdas.
6. The archive Lambda writes partitioned JSON to S3 and the state Lambda uses
   a conditional DynamoDB write to retain the latest device event.
7. Threshold breaches produce one aggregated, human-readable SNS alert.
8. AWS Glue catalogs the environmental S3 archive and Athena runs
   partition-filtered analytical queries through the enforced workgroup.

## System Requirements

- Python 3.12 or a later project-approved Python 3 release
- AWS CLI v2
- AWS SAM CLI for local validation, packaging, and deployment
- Git
- A POSIX-compatible terminal on macOS, Linux, or Windows Subsystem for Linux
- Internet access for AWS API calls and dependency installation

Runtime and optional operator dependencies are declared in `pyproject.toml`;
the AWS SDK dependency used by local analytics and verification tooling is
pinned.

## Local Simulator Foundation

The local simulator currently supports environmental sensors, energy meters, HVAC systems, access-control systems, and room-booking systems. It generates validated events as newline-delimited JSON (JSON Lines), has no runtime dependencies outside the Python standard library, and performs no network or AWS calls.

Run it from the project root with Python 3.12:

```bash
python3.12 -m simulator \
  --count 3 \
  --seed 42 \
  --start-time 2026-07-24T08:00:00Z \
  --interval-seconds 5 \
  --device-id env-sensor-001 \
  --location-id room-a101
```

Each output line is an independent JSON event. Informational logs are written to standard error, allowing standard output to be redirected safely:

```bash
python3.12 -m simulator --count 10 --seed 42 > events.jsonl
```

The supported arguments are:

| Argument | Default | Purpose |
| --- | --- | --- |
| `--source` | `environmental_sensor` | Select one source or `mixed` |
| `--source-weights` | Equal mixed weights | Configure weights when `--source mixed` is selected |
| `--count` | `1` | Number of events, from 1 to 10,000 |
| `--seed` | `0` | Seed for deterministic readings and UUIDs |
| `--start-time` | `2026-01-01T00:00:00Z` | Timezone-aware ISO 8601 timestamp for the first event |
| `--interval-seconds` | `1.0` | Non-negative interval between event timestamps |
| `--device-id` | Source-specific | Fictitious lowercase device identifier |
| `--location-id` | `room-a101` | Fictitious lowercase location identifier |
| `--log-level` | `INFO` | Python logging level |

Supplying the same complete configuration produces identical JSON output. Generated UUID version 4 identifiers are standards-compliant but are derived from the isolated seeded random generator rather than `uuid.uuid4()`.

If `--device-id` is omitted after source selection, the environmental source uses `env-sensor-001` and the energy source uses `energy-meter-001`. An explicitly supplied device ID is always preserved.

Timestamps must include timezone information. UTC timestamps ending in `Z` and ISO 8601 timestamps with an explicit offset are accepted; naive timestamps are rejected. Internally, timestamps are timezone-aware and every generated timestamp is serialised in UTC ending in `Z`.

### Environmental Event Schema

The initial schema version is `1.0`:

```json
{
  "schema_version": "1.0",
  "event_id": "46685257-bdd6-40fb-8667-1ad11c80317f",
  "event_time": "2026-07-24T08:00:00Z",
  "source": "environmental_sensor",
  "event_type": "environmental_reading",
  "data": {
    "temperature": {
      "value": 26.9,
      "unit": "celsius"
    },
    "humidity": {
      "value": 43.75,
      "unit": "percent"
    }
  },
  "metadata": {
    "device_id": "env-sensor-001",
    "location_id": "room-a101"
  }
}
```

Temperature is generated and validated from `18.0` through `30.0` degrees Celsius. Humidity is generated and validated from `30.0` through `80.0` percent. Numeric values must be finite and cannot be booleans. The schema requires exact envelope, data, and metadata fields; valid UUIDs; approved units; and non-empty lowercase synthetic identifiers containing only letters, digits, and hyphens.

### Energy Meter Event Schema

Select the energy source with `--source energy_meter`:

```bash
python3.12 -m simulator \
  --source energy_meter \
  --count 3 \
  --seed 42 \
  --start-time 2026-07-24T08:00:00Z \
  --interval-seconds 5 \
  --location-id building-a
```

Energy events use the same version `1.0` envelope:

```json
{
  "schema_version": "1.0",
  "event_id": "bdd640fb-0667-4ad1-9c80-317fa3b1799d",
  "event_time": "2026-07-24T08:00:00Z",
  "source": "energy_meter",
  "event_type": "energy_reading",
  "data": {
    "voltage": {
      "value": 220.5,
      "unit": "volt"
    },
    "current": {
      "value": 5.86,
      "unit": "ampere"
    },
    "power_consumption": {
      "value": 1040.22,
      "unit": "watt"
    }
  },
  "metadata": {
    "device_id": "energy-meter-001",
    "location_id": "building-a"
  }
}
```

The generator models a single-phase circuit using voltage from `220.0` through `240.0 volts`, current from `0.5` through `20.0 amperes`, and an internal power factor from `0.75` through `1.00`. Power is calculated from the unrounded voltage, current, and power factor:

```text
power_consumption = voltage × current × power_factor
```

Emitted voltage, current, and power consumption are each rounded to two decimal places. Power is validated from `80.0` through `4,800.0 watts`. Cross-field validation requires an implied power factor of at least `0.70` and prevents power from exceeding voltage multiplied by current. Both comparisons allow an explicit `1.50-watt` numerical tolerance so independently rounded measurements from a valid generated event are not rejected.

### HVAC Event Schema

Select the HVAC source with `--source hvac_system`:

```bash
python3.12 -m simulator \
  --source hvac_system \
  --count 3 \
  --seed 42 \
  --start-time 2026-07-24T08:00:00Z \
  --interval-seconds 5 \
  --location-id room-a101
```

HVAC events use the same version `1.0` envelope:

```json
{
  "schema_version": "1.0",
  "event_id": "bdd640fb-0667-4ad1-9c80-317fa3b1799d",
  "event_time": "2026-07-24T08:00:00Z",
  "source": "hvac_system",
  "event_type": "hvac_status",
  "data": {
    "operating_status": "cooling",
    "fan_speed": {
      "value": 820,
      "unit": "rpm"
    },
    "room_temperature": {
      "value": 19.95,
      "unit": "celsius"
    }
  },
  "metadata": {
    "device_id": "hvac-unit-001",
    "location_id": "room-a101"
  }
}
```

Operating status is selected uniformly from the fixed ordered tuple `("off", "cooling", "fan_only")`. Every event consumes random operations in the fixed order UUID, status index, fan-speed draw, then room-temperature draw. The fan-speed draw is consumed even when the selected status is `off`, keeping the random-operation order stable.

Status-specific fan-speed rules are:

| Operating status | Valid fan speed |
| --- | ---: |
| `off` | Exactly `0 rpm` |
| `cooling` | `600–1,500 rpm` |
| `fan_only` | `300–900 rpm` |

Fan speed must be a Python integer: booleans, fractional floats, and whole-number floats such as `600.0` are rejected. Room temperature is generated and validated from `18.0` through `32.0 celsius`. It is numerically rounded to at most two decimal places; JSON is not required to retain trailing zeros.

If `--device-id` is omitted after selecting HVAC, the source-specific default is `hvac-unit-001`. An explicitly supplied device ID is never overwritten.

### Access-Control Event Schema

Select the access-control source with the existing `--source` option:

```bash
python3.12 -m simulator \
  --source access_control_system \
  --count 5 \
  --seed 42 \
  --start-time 2026-07-24T08:00:00Z \
  --interval-seconds 5 \
  --location-id building-a
```

An RFID access event uses the version `1.0` envelope:

```json
{
  "schema_version": "1.0",
  "event_id": "bdd640fb-0667-4ad1-9c80-317fa3b1799d",
  "event_time": "2026-07-24T08:00:00Z",
  "source": "access_control_system",
  "event_type": "rfid_access",
  "data": {
    "access_result": "granted",
    "credential_type": "rfid_card",
    "door_id": "door-003"
  },
  "metadata": {
    "device_id": "access-controller-001",
    "location_id": "building-a"
  }
}
```

Allowed event types and combinations are:

| Event type | Access result | Credential type |
| --- | --- | --- |
| `rfid_access` | `granted` or `denied` | `rfid_card` |
| `door_opened` | `not_applicable` | `none` |
| `door_closed` | `not_applicable` | `none` |
| `door_forced_open` | `not_applicable` | `none` |

The generator uses named ordered weight tables: RFID access `80%`, door opened `9%`, door closed `9%`, and forced open `2%`. Within RFID access events, the result is granted `92%` and denied `8%`. Cumulative selection thresholds are derived from these constants.

Every event consumes random operations in the fixed order UUID, event-type draw, RFID-outcome draw, then door-selection draw. The outcome draw is consumed even for door events, keeping the sequence stable. Synthetic door IDs are selected uniformly from `door-001`, `door-002`, and `door-003`; no RFID credential identifier or personal data is emitted.

Every generated access-control event is an independent sample. The simulator retains no implicit door state, does not require `door_opened` to follow `rfid_access`, does not pair opened and closed events, and does not infer a relationship between adjacent events. Stateful door behavior is outside this feature.

If `--device-id` is omitted after selecting access control, the source-specific default is `access-controller-001`. An explicitly supplied device ID is never overwritten.

### Room-Booking Event Schema

Select the room-booking source with the existing `--source` option:

```bash
python3.12 -m simulator \
  --source room_booking_system \
  --count 5 \
  --seed 42 \
  --start-time 2026-07-24T08:00:00Z \
  --interval-seconds 5 \
  --location-id campus-main
```

Room-booking events use the version `1.0` envelope:

```json
{
  "schema_version": "1.0",
  "event_id": "bdd640fb-0667-4ad1-9c80-317fa3b1799d",
  "event_time": "2026-07-24T08:00:00Z",
  "source": "room_booking_system",
  "event_type": "room_booking_event",
  "data": {
    "booking_status": "confirmed",
    "room_id": "room-a101",
    "booking_duration_minutes": 60,
    "attendee_count": 4
  },
  "metadata": {
    "device_id": "booking-system-001",
    "location_id": "campus-main"
  }
}
```

Allowed booking statuses are `confirmed`, `checked_in`, `completed`, `cancelled`, and `no_show`. Allowed durations are 30, 60, 90, 120, and 180 minutes. Duration and attendee count must be Python integers; booleans and all floats are rejected. Confirmed, checked-in, and completed events require 1–30 attendees, while cancelled and no-show events require zero.

Named status weights are 45% confirmed, 25% checked in, 18% completed, 8% cancelled, and 4% no show. Duration weights are 20% for 30 minutes, 45% for 60, 20% for 90, 10% for 120, and 5% for 180. Non-zero attendee counts select a weighted size band: 55% from 1–5, 35% from 6–15, and 10% from 16–30.

Every event consumes random operations in the fixed order UUID, status draw, duration draw, attendee-band draw, attendee-within-band draw, then room-selection draw. These draws are consumed for every status. Only after all draws are complete is the emitted attendee count overridden to zero for cancelled and no-show events.

Generated room IDs are limited to the purely synthetic identifiers `room-a101`, `room-a102`, `room-b201`, and `room-b202`. A `room_id` is an identifier only: it carries no availability, occupancy, capacity, reservation lifecycle, or scheduling-conflict state.

Every room-booking event is an independent sample. The simulator does not require checked-in events to follow confirmed events, completed events to follow checked-in events, or adjacent events to describe the same reservation. It generates no booking ID or personal attendee data.

If `--device-id` is omitted after selecting room booking, the source-specific default is `booking-system-001`. An explicitly supplied device ID is never overwritten.

### Deterministic Mixed-Source Generation

Mixed mode interleaves the five existing generators without changing their event schemas:

```bash
python3.12 -m simulator \
  --source mixed \
  --count 20 \
  --seed 42 \
  --start-time 2026-07-24T08:00:00Z \
  --interval-seconds 5
```

The default weights are equal at 20 for each source. Custom weights use one comma-separated specification containing every source exactly once:

```bash
python3.12 -m simulator \
  --source mixed \
  --count 20 \
  --seed 42 \
  --source-weights environmental_sensor=30,energy_meter=25,hvac_system=20,access_control_system=15,room_booking_system=10
```

Custom input order does not affect selection. Weights are normalized into this canonical order before cumulative thresholds are calculated:

```text
environmental_sensor
energy_meter
hvac_system
access_control_system
room_booking_system
```

Weights must be non-negative integers, every source must be present exactly once, and the total must be positive. Zero may disable a source. Unknown, missing, duplicate, negative, fractional, malformed, and all-zero specifications are rejected. Weight configuration is rejected in single-source mode.

Mixed generation uses an isolated selector RNG. For every output event it draws the source-selection value first and then a 128-bit derived event seed. It creates a fresh configuration with `count=1`, assigns the shared mixed timestamp, resolves the selected source's existing default device ID, and invokes that selected generator exactly once. Generator instances and random state are never reused between mixed events.

Each emitted event is checked with its existing source validator and retains its original source schema. The mixed timeline is `start_time + index × interval_seconds`, serialized by the selected generator in UTC ending in `Z`. JSON Lines remain on standard output and the `source=mixed` completion log remains on standard error.

Mixed mode rejects `--device-id` because one invocation may contain unrelated device types. Single-source device defaults and explicit overrides remain unchanged. The configured location is shared across the synthetic scenario.

Mixed events are independent and uncorrelated. The feature does not infer relationships among environmental readings, energy usage, HVAC operation, access events, or room bookings.

Run the local unit tests with:

```bash
python3.12 -m unittest discover -s tests/unit -p "test_*.py"
```

The simulator implements all five documented sources individually and in
deterministic mixed mode. It remains deliberately independent of AWS; approved
operator tooling submits controlled verification events to the deployed API.

## AWS Implementation

The AWS SAM template defines and was used to deploy the completed
environmental monitoring pipeline: one HTTP API route, four Python 3.12 Lambda
functions, one custom EventBridge bus, five narrow routing rules, raw S3
storage, DynamoDB latest state, SNS alerting, a Glue Data Catalog database and
external table, and an enforced Athena workgroup with a private results bucket.

Implementation highlights:

- `POST /events` invokes `IngestionFunction`, configured with 256 MB memory and
  a 30-second timeout.
- Ingestion uses `LOG_LEVEL=INFO`, a reference-derived `EVENT_BUS_NAME`, and
  only `events:PutEvents` on the custom bus ARN.
- `EnvironmentalRoutingRule` is enabled with three independent Lambda targets;
  the other four source rules remain disabled and targetless.
- The archive function has only `s3:PutObject` on the raw prefix.
- The raw and Athena-results buckets have generated names, SSE-S3 encryption,
  blocked public access, and seven-day development lifecycle rules.
- The state function has only conditional `dynamodb:PutItem` on the generated
  on-demand table.
- The alert function has only `sns:Publish` on the existing environmental
  topic. An email subscription is optional through `AlertEmailEndpoint` and
  requires recipient confirmation.
- The Glue table uses date partition projection over the environmental prefix;
  Athena uses an enforced workgroup, encrypted output, and a scan cutoff.
- QuickSight resources remain conditional and were not created in the deployed
  stack because subscription activation was unavailable for the project AWS
  account.
- The simulator still has no AWS runtime dependency; `.aws-sam/` and
  `samconfig.toml` remain ignored by Git.

The tracked development parameters contain only safe defaults and no account,
Region, profile, generated resource name, credential, or personal email:

```json
{
  "ProjectName": "smart-campus",
  "EnvironmentName": "dev",
  "EnableQuickSight": "false",
  "QuickSightNamespace": "",
  "QuickSightPrincipalName": "",
  "AlertEmailEndpoint": ""
}
```

Run the structural infrastructure checks with:

```bash
python3.12 -m unittest discover \
  -s tests/infrastructure \
  -p "test_*.py"
```

These tests parse the template and configuration, verify exact resource and
IAM contracts, and require no AWS credentials. SAM validation remains a
separate local validation layer:

```bash
sam validate --template-file template.yaml --lint
```

The deployment used an explicitly selected development account and Region,
reviewed parameters and change sets, and post-deployment verification. The
repeatable deployment, verification, rollback, and cleanup procedures are in
[the infrastructure README](infrastructure/README.md) and
[the deployment guide](docs/DEPLOYMENT_AND_VERIFICATION.md).

## HTTP Event Ingestion

The implemented ingestion contract is:

```text
POST /events -> API Gateway HTTP API -> ingestion Lambda
             -> existing source validator -> EventBridge custom bus
```

Only successfully validated events are published. Environmental events can
match the independent archive, current-state, and alert targets defined below.
Archived environmental events are cataloged by Glue and queryable through
Athena. QuickSight was not deployed because the project AWS account was not
eligible for subscription activation.

The request body must contain exactly one simulator event object. All five individual event sources are supported; `mixed` is a CLI orchestration mode and is not an event schema.

Successful validation returns `200`:

```json
{
  "accepted": true,
  "message": "Event validated and published.",
  "pipeline_stage": "eventbridge",
  "schema_version": "1.0",
  "event_id": "12345678-1234-4234-8234-123456789abc",
  "source": "environmental_sensor",
  "event_type": "environmental_reading"
}
```

Error behavior is stable:

| Status | Conditions |
| --- | --- |
| `400` | Missing body, invalid body type, malformed JSON, non-object JSON, invalid Base64, or invalid UTF-8 |
| `422` | Missing/unsupported source or source-schema validation failure |
| `500` | Unexpected non-publication internal failure with a generic client message |
| `503` | Missing EventBridge configuration, SDK failure, malformed service response, partial failure, or rejected entry |

Raw validator and AWS SDK exception messages are never returned to clients.
Detailed reasons may be logged internally, but request bodies and sensitive
headers are not logged. Invalid events return before the publisher is called.

The handler uses a fixed mapping from each source name to its existing validator. Simulator schemas are unchanged, and the simulator has no dependency on AWS code.

Each accepted request sends exactly one `PutEvents` entry:

```json
{
  "EventBusName": "<EVENT_BUS_NAME>",
  "Source": "edu.smartcampus.ingestion",
  "DetailType": "Validated Smart Campus Event",
  "Detail": "<the complete validated simulator event as JSON>"
}
```

The original validated event is serialised with deterministic key ordering but
is otherwise unchanged: no fields are inserted, removed, renamed, or
transformed. Publication succeeds only when `FailedEntryCount` is integer zero,
`Entries` contains exactly one object, the object has a non-empty `EventId`,
and it contains neither `ErrorCode` nor `ErrorMessage`.

The function uses `CodeUri: .` so SAM packages both `src.ingestion` and the
shared `simulator` validators. This was retained as a pragmatic capstone
packaging decision; a smaller shared package or Lambda layer is future work.

The function configuration is:

```text
LOG_LEVEL=INFO
EVENT_BUS_NAME=<Ref to IngestionEventBus>
```

`EVENT_BUS_NAME` is required and has no hard-coded application fallback. The
EventBridge SDK client is created lazily on the first valid publication and
cached for warm Lambda invocations. Importing the handler does not create a
client, inspect credentials, or make a network request. Unit tests inject the
publication boundary and require no AWS credentials or network access.

Run handler tests without AWS credentials:

```bash
python3.12 -m unittest tests/unit/test_ingestion_handler.py
```

With SAM CLI and Docker installed, the template and request rejection paths can
be exercised locally:

```bash
sam build --template-file template.yaml

sam local invoke IngestionFunction \
  --event tests/fixtures/sam/post-events-malformed-json.json

sam local invoke IngestionFunction \
  --event tests/fixtures/sam/post-events-invalid-schema.json

```

The valid fixture reaches EventBridge and is covered locally by mocked unit
tests. The deployed integration workflow separately verified accepted and
malformed requests against the development stack.

The deployed route has no authorizer and is therefore a controlled
development/capstone endpoint, not a production-ready public API.

## Environmental Raw-Event Archival

Only the environmental routing path has consumers:

```text
IngestionEventBus
  -> EnvironmentalRoutingRule
       |-> EnvironmentalArchiveFunction -> RawEventsBucket
       |-> EnvironmentalStateFunction   -> EnvironmentalStateTable
       `-> EnvironmentalAlertFunction   -> EnvironmentalAlertsTopic
```

`EnvironmentalRoutingRule` retains the exact source, detail-type, and
`detail.source=environmental_sensor` pattern. It is enabled with exactly three
independent Lambda targets. The energy, HVAC, access-control, and room-booking
rules remain disabled and targetless.

The archival Lambda defensively checks the EventBridge envelope and reuses the
existing environmental validator. It writes the unchanged `event.detail`
object as deterministic UTF-8 JSON using `sort_keys=True` and compact
separators. One invocation produces one `PutObject` request with:

```text
ContentType=application/json
ContentEncoding=utf-8
```

Objects use:

```text
raw/source=environmental_sensor/event_date=YYYY-MM-DD/event_id=<UUID>.json
```

The date is the validated event time converted to UTC. Repeated delivery of
the same event produces the same key, so a successful retry overwrites rather
than duplicates that event.

`RawEventsBucket` has no fixed physical name or bucket policy. All four public
access blocks are enabled, object ownership is bucket-owner enforced, and
default SSE-S3 encryption uses AES256. For development, `raw/` objects expire
after seven days and the bucket has delete-on-stack-removal attributes.
CloudFormation can delete only an empty bucket, so an approved teardown may
need to wait for expiration or explicitly empty the synthetic development
bucket. Production retention, versioning, Object Lock, and deletion policy
require a separate decision.

The archival function receives `RAW_EVENTS_BUCKET` by reference and has only
`s3:PutObject` on that bucket's `raw/*` objects. EventBridge receives one
source-scoped Lambda invocation permission. Validation and storage failures
use distinct internal exception types and fail the Lambda invocation without
logging complete payloads.

EventBridge delivery uses two retries within one hour. Lambda asynchronous
function errors use the service retry behavior. No DLQ is included in this
increment, so events can be discarded after retries are exhausted; adding
failure retention requires separate approval.

Run the credential-free archival tests with:

```bash
python3.12 -m unittest tests/unit/test_environmental_archive.py
python3.12 -m unittest tests/unit/test_s3_archive.py
```

## Environmental Current State

`EnvironmentalStateFunction` defensively validates the unchanged EventBridge
envelope and existing environmental schema, then performs one conditional
DynamoDB `PutItem`. The S3 and state functions are separate EventBridge
targets: a failure in one does not call, roll back, or directly affect the
other.

`EnvironmentalStateTable` stores one item per synthetic `device_id` with no
sort key. Each item exposes:

```text
device_id
ordering_key
event_id
event_time
source
event_type
schema_version
location_id
event_json
```

`event_json` is the complete unchanged validated detail serialized with sorted
keys and compact separators. Parsing it yields the original event object. The
other attributes provide direct operational access without changing the
simulator schema.

The ordering key is:

```text
<UTC timestamp with six fractional digits>#<canonical event UUID>
```

The adapter writes only when:

```text
attribute_not_exists(device_id) OR stored ordering_key < incoming ordering_key
```

An older event, duplicate, or deterministically lower equal-time event causes
DynamoDB conditional rejection. The adapter maps only that rejection to
`STALE`; the Lambda logs concise `device_id` and `event_id` context and
completes as an intentional no-op. It never logs the complete event. Other
DynamoDB failures fail the invocation for retry.

The table has a CloudFormation-generated name, `PAY_PER_REQUEST` billing,
AWS-owned encrypted-at-rest storage, no secondary indexes, and no stream.
PITR and deletion protection are explicitly disabled for synthetic dev/test
state, with delete-on-stack-removal attributes. Production recovery,
encryption-key, and retention decisions require separate review.

The function receives `ENVIRONMENTAL_STATE_TABLE` by reference and has only
`dynamodb:PutItem` on that table ARN. Its EventBridge invocation permission is
scoped to `EnvironmentalRoutingRule`.

Run its credential-free tests with:

```bash
python3.12 -m unittest tests/unit/test_environmental_state.py
python3.12 -m unittest tests/unit/test_dynamodb_state.py
```

## Environmental Threshold Alerts

`EnvironmentalAlertFunction` independently validates the unchanged
EventBridge envelope and reuses the existing environmental validator. Its
threshold evaluation is a pure function: it performs no logging or AWS calls
and returns breaches in this fixed order: temperature below minimum,
temperature above maximum, humidity below minimum, then humidity above
maximum.

The development defaults are:

| Variable | Default | Breach comparison |
| --- | ---: | --- |
| `TEMPERATURE_LOW_CELSIUS` | `19.0` | temperature `<` threshold |
| `TEMPERATURE_HIGH_CELSIUS` | `28.0` | temperature `>` threshold |
| `HUMIDITY_LOW_PERCENT` | `35.0` | humidity `<` threshold |
| `HUMIDITY_HIGH_PERCENT` | `75.0` | humidity `>` threshold |

Equality is normal. Configuration must be finite, ordered low below high, and
within the corresponding existing simulator schema range. A normal event
publishes nothing. One or more breaches produce exactly one SNS message. Its
human-readable subject includes severity, for example
`🚨 Smart Campus Environmental Alert [CRITICAL]`.

Internally, the compact, sorted JSON alert object retains the original event
identity, timestamp, source, type, version, synthetic device and location
identifiers, every ordered breach, and a deterministic UUIDv5 `alert_id`.
Before publication, that unchanged internal object is rendered as a readable
plain-text notification containing the sensor, measurements, threshold
direction, event context, and recommended action. The severity model is
`warning` for one breach and `critical` for two or more breaches. This alert
contract does not change the simulator event.

The lazy SNS adapter requires `ENVIRONMENTAL_ALERTS_TOPIC` and performs only
one `Publish`. The alert Lambda has only `sns:Publish` on the topic ARN.
Configuration and publication failures fail the invocation for EventBridge
retry; normal events complete without creating an SNS client. Logs contain
event and device IDs plus breach count, never the complete payload.

`EnvironmentalAlertEmailSubscription` is conditional. With the default empty
`AlertEmailEndpoint`, no subscription is created. An explicitly supplied
address creates one email subscription to the existing topic and still
requires recipient confirmation. Personal addresses and phone numbers must
not be committed. EventBridge attempts delivery up to two more times within
one hour; there is no DLQ or alert deduplication/cooldown in this increment.

Run the credential-free alert tests with:

```bash
python3.12 -m unittest tests/unit/test_environmental_alert.py
python3.12 -m unittest tests/unit/test_sns_alert.py
```

## Environmental Glue and Athena Foundation

The resource-only analytics path catalogs the unchanged environmental archive:

```text
RawEventsBucket
  -> raw/source=environmental_sensor/event_date=YYYY-MM-DD/
       -> EnvironmentalEventsTable
            -> EnvironmentalAnalyticsDatabase
                 -> EnvironmentalAnalyticsWorkGroup
                      -> AthenaQueryResultsBucket/results/
```

`EnvironmentalEventsTable` is an external JSON table with columns for
`schema_version`, `event_id`, `event_time`, `source`, `event_type`, nested
temperature and humidity `data`, and nested synthetic device/location
`metadata`. `event_date` is a string partition column. The table uses the Hive
JSON SerDe because each archived object remains one compact single-line JSON
document. The S3 archive body and key format are unchanged.

Partition projection removes the need for a crawler or registered Glue
partitions:

```text
projection.enabled=true
projection.event_date.type=date
projection.event_date.format=yyyy-MM-dd
projection.event_date.range=2026-01-01,NOW
storage.location.template=.../event_date=${event_date}/
```

The `2026-01-01` projection start is a development assumption for this
capstone. It must be moved earlier before introducing archived data with an
earlier `event_date`; otherwise that data remains in S3 but is outside the
projected query range. Queries should always constrain `event_date` to reduce
empty partition checks, scanned bytes, and Athena cost.

`AthenaQueryResultsBucket` has a CloudFormation-generated name, SSE-S3
encryption, bucket-owner-enforced ownership, all public access blocked, and a
seven-day `results/` expiration for dev/test. Its deletion and replacement
policies are `Delete`; an approved teardown must empty remaining results.

`EnvironmentalAnalyticsWorkGroup` enforces its own configuration, stores
SSE-S3-encrypted output only under that bucket's `results/` prefix, publishes
query metrics, and limits each query to 100 MiB scanned. Local, read-only SQL
examples are in
[`analytics/athena/environmental_queries.sql`](analytics/athena/environmental_queries.sql);
every example includes an `event_date` predicate and scan-cost guidance.

No query Lambda, scheduled query, crawler, ETL job, or Athena view was needed.
The deployed Glue database/table and Athena workgroup were validated with
partition-filtered queries through the local operator CLI. Query permissions
remain external to the application Lambdas and are supplied through an
approved operator identity.

## Environmental QuickSight Foundation

Amazon QuickSight was part of the proposed architecture, and the SAM template
contains a disabled-by-default conditional foundation for one Athena data
source and one `DIRECT_QUERY` environmental dataset. These resources reuse the
implemented Athena workgroup and Glue table and require explicit namespace and
principal parameters.

QuickSight could not be deployed because the AWS account used for this project
was not eligible for QuickSight subscription activation. Consequently, no
QuickSight data source, dataset, analysis, dashboard, SPICE ingestion,
calculated field, refresh schedule, or row-level security resource was created.
This limitation did not block the analytics objective: the environmental S3
archive was successfully cataloged with AWS Glue and queried and validated
with Amazon Athena.

The conditional QuickSight definitions remain as documented future work for
an eligible AWS account. They add no application IAM policy and contain no
hard-coded account, Region, principal, or personal identifier.

### Local Athena verification CLI

The optional local operator CLI verifies environmental analytics only after a
separately approved stack deployment. Install its pinned SDK dependency with:

```bash
python3.12 -m pip install -e '.[analytics]'
```

Before use, confirm the intended AWS profile, account context, Region, stack,
and query date. Deployment and Athena queries can incur AWS charges.

```bash
python3.12 -m analytics.athena.query_environmental \
  --stack-name <approved-stack-name> \
  --profile <confirmed-profile> \
  --region <confirmed-region> \
  count-by-date \
  --event-date 2026-07-24 \
  --limit 100
```

Approved commands are limited to:

- `count-by-date`
- `daily-average`
- `location-summary`
- `threshold-breaches`

Every command requires an exact `YYYY-MM-DD` `--event-date` on or after the
development projection start and accepts a row limit from 1 through 100. The
query definitions live in an immutable internal mapping. The CLI accepts no
arbitrary SQL, database/table/workgroup override, endpoint override, or S3
output location.

CloudFormation exposes exactly the deployed database, table, and workgroup
names. The CLI describes only the named stack, validates those outputs, and
starts Athena with the discovered database and workgroup. It deliberately
omits `ResultConfiguration`, so the existing workgroup-enforced encrypted
output location remains authoritative. The results-bucket name is not exposed
as a stack output because the operator does not need it.

Polling occurs once per second for up to 60 seconds. A timeout triggers a
best-effort cancellation. Successful retrieval uses one bounded result page;
columns retain Athena metadata order and output is deterministic compact JSON.
Failures use stable exit codes and print concise diagnostics to stderr.

The CLI is local operator tooling under `analytics/`. It imports no Lambda,
application handler, simulator, or template module, and no deployed function
depends on it. Its required CloudFormation, Athena, Glue, and S3 operator
permissions must be supplied through a separately reviewed external identity;
this repository adds no application IAM permission.

The unit and structural tests use mocks and require no credentials, network,
Docker, or deployed stack. Deployed Athena verification was performed
separately with an explicitly approved AWS profile and Region.

## Prerequisites

- An AWS account intended for development or education
- An AWS IAM identity with only the permissions required for the current phase
- AWS CLI authentication configured outside this repository
- A selected AWS Region with the required services available
- An approved, confirmed SNS email subscription when email delivery is tested
- QuickSight subscription eligibility in the chosen Region before enabling the
  optional QuickSight resources
- Local Python virtual environment
- AWS Budgets or equivalent cost notifications configured before deployment or
  redeployment

No real AWS access keys, secret keys, session tokens, account numbers, or passwords belong in this repository.

## AWS Services Used

| Service | Implemented responsibility and status |
| --- | --- |
| Amazon API Gateway | Deployed `POST /events` telemetry ingestion endpoint |
| AWS Lambda | Deployed ingestion, S3 archive, DynamoDB state, and SNS alert processing |
| Amazon EventBridge | Deployed custom bus and exact-match source routing rules |
| Amazon S3 | Deployed partitioned environmental archive and Athena results storage |
| Amazon DynamoDB | Deployed latest environmental device state table |
| Amazon SNS | Deployed environmental alert topic with an optional email subscription |
| AWS Glue Data Catalog | Deployed database and external environmental event table |
| Amazon Athena | Deployed workgroup and validated SQL analytics over the S3 archive |
| Amazon QuickSight | Proposed conditional foundation; not deployed because the project account was ineligible for subscription activation |
| Amazon CloudWatch | Operational logs and service telemetry for the deployed pipeline |
| AWS IAM | Deployed least-privilege execution permissions |
| AWS CloudFormation / SAM | Repeatable definition and deployment of the stack |
| AWS Budgets | Recommended account-level cost monitoring outside the application stack |

## Supported Simulated Event Sources

The simulator supports the following five source categories. Source identifiers use `snake_case`; measurements and event details belong in the event's `data` object.

| Simulated source | Source identifier | Supported measurements or events |
| --- | --- | --- |
| Environmental Sensor | `environmental_sensor` | Temperature and humidity readings |
| Energy Meter | `energy_meter` | Voltage, current, and power-consumption readings |
| HVAC System | `hvac_system` | Operating status, fan speed, and room-temperature readings |
| Access Control System | `access_control_system` | Door events and RFID card-access events |
| Room Booking System | `room_booking_system` | Room-reservation and occupancy events |

These sources enable environmental monitoring, energy analysis, HVAC operational monitoring, access-flow evaluation, and comparisons between room reservations and actual occupancy. All generated data must use fictitious device, room, location, booking, and RFID identifiers. Simulated RFID values must not represent or be linkable to real people or cards.

Adding another source category or measurement requires a documented and
reviewed schema change.

## Project Milestones

The project was delivered through ten phases with explicit completion criteria
recorded in [the implementation checklist](docs/IMPLEMENTATION_CHECKLIST.md):

1. AWS environment setup
2. Simulated data generation
3. Ingestion
4. Validation and normalisation
5. EventBridge routing
6. S3 and DynamoDB storage
7. Alerting
8. Glue and Athena analytics, with a conditional QuickSight foundation
9. Automated testing
10. Performance and cost evaluation

Features were implemented, explained, and tested incrementally. QuickSight
activation was the documented exception: the account was not eligible, so the
deployed analytics validation used Glue and Athena.

## Deployment Workflow

The project used, and retains for future changes, this deployment workflow:

1. Select one checklist feature and define its acceptance criteria.
2. Implement locally using environment variables for configuration.
3. Run formatting, static checks, and automated tests.
4. Validate the SAM/CloudFormation template locally.
5. Review the generated infrastructure change set.
6. Deploy to an isolated development stack.
7. Run smoke and integration tests, inspect CloudWatch telemetry, and record results.
8. Remove temporary resources when the evaluation is complete.

The verified stack was a controlled capstone development deployment rather
than a production campus system.

### Deployment readiness and verification

The local readiness command checks tools, Python 3.12, the selected local AWS
profile and Region, parameters, template parsing, tests, SAM validation, and
Git state. It makes zero AWS calls by default. A read-only identity check is
available only through `--check-identity`, and an optional JSON report records
overall status, checks, exit code, timestamp, and detected tool versions.

Post-deployment verification is a separate, explicitly confirmed command. It
uses only stack-discovered resources, bounded polling, synthetic `verify-`
identifiers, allowlisted Athena SQL, and safe reads after submitting the
approved verification events. It adds no subscription and deletes no data.

Exact commands, approval checkpoints, expected charges, QuickSight opt-in,
rollback considerations, retained artifacts, and limitations are documented
in [Deployment Readiness and End-to-End Verification](docs/DEPLOYMENT_AND_VERIFICATION.md).
The repository tooling itself never deploys without explicit operator
confirmation. The completed project deployment and cloud verification were
performed separately using the approved development account and Region.

The final CP2 package is under [`docs/final/`](docs/final/) and contains the
report template, requirements traceability matrix, evidence guide,
performance/cost plan, demonstration runbook, and submission checklist.
Offline evaluators under `evaluation/` summarise measured verification runs
and calculate low/medium/high estimates from externally supplied, dated,
Region-specific prices. Prices are never embedded in source, and generated
evaluation reports include the exact current milestone tag.

## Testing Strategy

- **Unit tests:** Validate pure business logic, schemas, transformations, and error handling without AWS access.
- **Contract tests:** Check raw and canonical events against versioned schema expectations.
- **SAM validation:** Parse and validate the serverless template before a change set is reviewed.
- **Deployed integration verification:** Exercise approved AWS service boundaries in the isolated development stack.
- **End-to-end verification:** Submit identifiable synthetic data and verify routing, storage, alerts, and Athena queries with bounded polling.
- **Performance evaluation:** Measure API and downstream latency over defined, repeatable runs, keeping measured and estimated values distinct.
- **Cost evaluation:** Estimate per-service usage under dated, Region-specific low, medium, and high workload scenarios.
- **Security checks:** Scan for credentials, overly broad IAM permissions, unsafe logs, and unencrypted storage.

Tests must be deterministic where possible and must not depend on real campus or personal data.

## Security and Credential Handling

- Never commit credentials or other secrets.
- Use AWS CLI profiles, IAM roles, or short-lived credentials configured outside the repository.
- Read configuration such as table names, bucket names, event-bus names, and alert topics from environment variables.
- Apply least-privilege IAM policies and avoid wildcard permissions unless documented and justified.
- Encrypt data in transit and at rest using AWS-managed encryption initially.
- Avoid logging secrets, authentication headers, or sensitive event payloads.
- Keep `.env` and local AWS configuration files out of version control.

## Performance and Cost Evaluation

The final package provides reproducible workload definitions and offline
evaluation tooling. Performance reports distinguish measured API and
downstream timings from estimates and summarise minimum, median, maximum, and
percentiles where the sample size supports them. Cost reports use measured
request/storage quantities, documented monthly scenarios, and operator-supplied
AWS prices with pricing date, Region, assumptions, and source references.
Sanitised templates and results belong under `results/`; credentials and
sensitive identifiers do not.

## Folder Structure

```text
.
├── AGENTS.md                         # Engineering and agent contribution rules
├── README.md                         # Completed project and operating guide
├── analytics/
│   ├── athena/                       # Allowlisted Athena queries and operator CLI
│   └── quicksight/                   # Conditional foundation documentation
├── docs/
│   ├── final/                        # Evidence, report, evaluation, and submission guides
│   ├── DEPLOYMENT_AND_VERIFICATION.md
│   └── IMPLEMENTATION_CHECKLIST.md   # Phase-by-phase delivery record
├── evaluation/                       # Offline performance and cost evaluators
├── infrastructure/
│   ├── README.md                     # Infrastructure boundaries and workflow
│   └── environments/
│       └── dev.example.json          # Safe non-secret parameter example
├── results/                          # Sanitised evaluation outputs
├── operations/                       # Readiness and approved cloud-verification CLIs
├── simulator/                        # Synthetic telemetry generator
├── src/
│   ├── alerting/                     # Alert evaluation and notification
│   ├── ingestion/                    # API ingestion handler
│   ├── shared/                       # Shared application package boundary
│   ├── storage/                      # Environmental S3 and DynamoDB consumers
│   └── validation/                   # Validation and normalisation
├── template.yaml                     # Pipeline and environmental analytics resources
└── tests/
    ├── fixtures/eventbridge/         # Parsed EventBridge routing envelopes
    ├── fixtures/sam/                 # HTTP API v2 local invocation events
    ├── infrastructure/               # Parsed SAM and routing-contract tests
    ├── integration/                  # Reserved deployed integration tests
    ├── performance/                  # Reserved measured performance tests
    └── unit/
```

## Future Enhancements

- Connect controlled physical IoT devices through AWS IoT Core.
- Add replay and dead-letter recovery workflows.
- Introduce schema discovery or a formal schema registry.
- Add anomaly detection and forecasting after a reliable baseline is established.
- Support multi-campus tenancy and fine-grained data access.
- Add automated CI/CD with security and infrastructure policy checks.
- Evaluate alternative storage formats such as Parquet and compaction strategies.
- Deploy the conditional QuickSight data source and dataset in an eligible
  account, then separately design analyses and dashboards.
- Add authenticated ingestion, throttling, dead-letter handling, and production
  alarms before any public or production use.
- Add consumers for the four non-environmental EventBridge routes; their rules
  currently remain disabled and targetless.

## Implementation Status

### Implemented

- A deterministic Python 3.12 simulator for all five individual sources and
  weighted mixed-source JSON Lines generation.
- A deployed `POST /events` path through API Gateway and the ingestion Lambda,
  with schema validation and publication to the custom EventBridge bus.
- An enabled environmental rule with three independent consumers: encrypted
  S3 archival, conditional DynamoDB latest-state storage, and aggregated SNS
  threshold alerts. The other four exact-match rules are intentionally disabled
  and targetless.
- A deployed Glue database and external projected-partition table plus an
  encrypted, enforced Athena workgroup and bounded operator query CLI.
- SAM infrastructure, least-privilege IAM, readiness and post-deployment
  verification tooling, and final evidence/evaluation templates.

### Tested

- Deterministic simulator, validation, handler, adapter, storage, state, alert,
  analytics CLI, readiness, and evaluation behaviour through mocked unit tests.
- Resource contracts, encryption, public-access blocking, routing targets, and
  least-privilege IAM through parsed-template structural tests and SAM
  validation.
- The development deployment through controlled integration verification,
  including valid and malformed API requests, EventBridge processing, S3
  archival, DynamoDB state, SNS alert publication, and Glue/Athena analytics.

These layers remain distinct: local mocked tests and structural tests do not
by themselves prove deployed AWS behaviour, while deployed verification and
measured performance runs require explicit approval and may incur charges.

### Future work

- Enable and implement downstream consumers for energy, HVAC, access-control,
  and room-booking events.
- Add production authentication, throttling, dead-letter recovery, monitoring,
  retention review, and automated delivery controls.
- Expand repeatable performance measurements and cost comparisons under larger
  workload profiles.
- Activate and deploy the conditional QuickSight foundation only in an eligible
  AWS account. The project account could not activate a QuickSight subscription;
  environmental analytics were instead successfully validated with Glue and
  Athena.
