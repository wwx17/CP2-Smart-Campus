# Serverless Cloud with Event-Driven Data Pipeline for Smart Campus on AWS

## Project Overview

This university capstone project proposes a serverless, event-driven platform for collecting, validating, storing, alerting on, and analysing simulated smart-campus sensor data. The design prioritises loose coupling, scalability, observability, security, and measurable cost and performance.

The initial use cases include environmental readings, room occupancy, energy consumption, and equipment-status events. The repository is currently documentation and scaffolding only; implementation will proceed one tested feature at a time.

## Problem Statement

Campus systems commonly produce data in different formats and at uneven rates. A tightly coupled pipeline is difficult to scale, operate, and extend. This project investigates whether managed AWS services and event-driven routing can provide a practical pipeline that handles these variations while remaining suitable for a capstone budget.

## Objectives and Scope

- Generate realistic but synthetic smart-campus telemetry.
- Ingest events through a controlled serverless API.
- validate and normalise records into a versioned canonical schema.
- Route events without tightly coupling producers and consumers.
- Retain analytical history in Amazon S3 and current state in DynamoDB.
- Send alerts when configured conditions are met.
- Query historical data with Athena and visualise it with QuickSight.
- Evaluate correctness, latency, throughput, reliability, and estimated cost.

Real physical sensors, production workloads, and machine-learning models are outside the initial scope.

## Project Architecture Overview

The proposed logical flow is:

```text
Python simulator
      |
      v
Amazon API Gateway -> ingestion Lambda -> EventBridge custom event bus
                                              |
                                  validation/normalisation Lambda
                                              |
                                  normalised EventBridge events
                                    /         |          \
                                   v          v           v
                                  S3      DynamoDB   alerting Lambda
                                   |                      |
                              Glue/Athena                SNS
                                   |
                              QuickSight
```

CloudWatch provides logs, metrics, alarms, and operational visibility. IAM roles grant each component only the permissions it needs. Invalid events will be logged safely and directed to a defined failure-handling path during implementation.

## End-to-End Event Flow

1. The Python simulator creates synthetic sensor readings with no personal data.
2. API Gateway receives authenticated requests and invokes the ingestion Lambda.
3. The ingestion function adds trusted metadata and publishes a raw event to EventBridge.
4. A validation function checks required fields, types, ranges, timestamps, and schema versions, then creates a canonical event.
5. EventBridge rules route normalised events to storage and alerting consumers.
6. Historical records are written to partitioned S3 objects; the latest device state is maintained in DynamoDB.
7. Alert-worthy readings trigger notifications through an alerting Lambda and Amazon SNS.
8. AWS Glue Data Catalog and Athena expose historical data for QuickSight dashboards.

## System Requirements

- Python 3.12 or a later project-approved Python 3 release
- AWS CLI v2
- AWS SAM CLI for local validation, packaging, and deployment
- Git
- A POSIX-compatible terminal on macOS, Linux, or Windows Subsystem for Linux
- Internet access for AWS API calls and dependency installation

Exact dependency versions will be pinned when implementation begins.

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

The simulator implements all five documented sources individually and in deterministic mixed mode. Invalid-event generation and AWS delivery remain unimplemented.

## AWS Foundation

The AWS SAM template defines HTTP ingestion, one custom EventBridge bus, five
source-routing patterns, and independent environmental S3 archival, DynamoDB
current-state, SNS alert, and resource-only Glue/Athena analytics paths. These
resources are defined locally but have not been created or deployed.

Current foundation status:

- `POST /events` is wired to the ingestion Lambda in `template.yaml`.
- The function runtime is Python 3.12 with 128 MB memory and a five-second timeout.
- The function receives non-secret `LOG_LEVEL=INFO` and a reference-based
  `EVENT_BUS_NAME`.
- Its only downstream permission is `events:PutEvents` on the custom bus ARN.
- The environmental rule is enabled with independent archive, state, and alert
  Lambda targets.
- The other four exact source-routing rules remain disabled and targetless.
- The archival function has only `s3:PutObject` on the raw bucket's `raw/*`
  object ARN.
- The generated-name raw bucket blocks public access, uses SSE-S3 encryption,
  and expires development objects after seven days.
- The generated-name state table uses on-demand billing, AWS-owned encryption,
  and conditional latest-event writes.
- One Glue database and projected external table describe only the
  environmental raw archive.
- One enforced Athena workgroup writes encrypted results only to a generated,
  private results bucket with seven-day development retention.
- No CloudFormation stack has been created.
- No AWS API has been called.
- No deployment or local Lambda invocation has occurred.
- No AWS SDK dependency has been added.
- The simulator does not import or depend on AWS code.
- `samconfig.toml` and `.aws-sam/` are ignored by Git.

The tracked development parameter example remains:

```json
{
  "ProjectName": "smart-campus",
  "EnvironmentName": "dev"
}
```

It contains no credentials, account ID, Region, profile, endpoint, or generated resource name. Authentication and Region selection must remain outside the repository through an approved AWS CLI profile, IAM role, or short-lived credential mechanism.

Run the infrastructure structural checks with:

```bash
python3.12 -m unittest discover \
  -s tests/infrastructure \
  -p "test_*.py"
```

These tests parse the template and configuration as mappings, verify the API,
functions, bus, IAM, routing contracts, S3, DynamoDB, SNS, Glue, and Athena
settings, and local fixtures; reject forbidden downstream resources and
policies; and confirm that the simulator has no AWS dependency.

If SAM CLI is installed, the additional local check is:

```bash
sam validate --template-file template.yaml --lint
```

Future deployment work will follow this sequence:

1. Select one approved AWS feature and its acceptance criteria.
2. Confirm the intended non-production account and Region outside the repository.
3. Run simulator and infrastructure tests.
4. Validate and build the SAM template locally.
5. Review the generated template and change set.
6. Deploy only after separate approval.
7. Run isolated integration tests.
8. Delete the temporary stack with `sam delete` and verify cleanup.

None of the build, deployment, cloud integration, or teardown steps has been performed. Detailed guidance is in [the infrastructure README](infrastructure/README.md).

## HTTP Event Ingestion

The implemented ingestion contract is:

```text
POST /events -> API Gateway HTTP API -> ingestion Lambda
             -> existing source validator -> EventBridge custom bus
```

Only successfully validated events are published. Environmental events can
match the independent archive, current-state, and alert targets defined below.
No Glue, Athena, or QuickSight processing is configured.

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

For this feature only, the function uses `CodeUri: .` so SAM packages both `src.ingestion` and the shared `simulator` validators. This is a temporary packaging decision; a later feature may introduce a smaller shared package or layer after its trade-offs are reviewed.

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

The valid fixture reaches EventBridge and therefore is covered by mocked unit
tests rather than a credentialed SAM-local or cloud integration test in this
increment.

The route has no authorizer in this increment. If deployed, it would be unauthenticated and must not be considered production-ready. No deployment has been performed.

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
publishes nothing. One or more breaches produce exactly one SNS message with
the deterministic subject `Smart Campus Environmental Alert`.

The compact, sorted JSON message includes the original event identity,
timestamp, source, type, version, synthetic device and location identifiers,
and every ordered breach. It also includes a deterministic UUIDv5 `alert_id`
derived from the event ID. The initial severity model is `warning` for one
breach and `critical` for two or more breaches. This alert contract does not
change or add fields to the simulator event.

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

No query Lambda, scheduled query, crawler, ETL job, view, or query-client IAM
permission exists. A future query identity will require a separate
least-privilege design for the workgroup, catalog, environmental raw prefix,
and results prefix. No query has been executed and no analytics resource has
been deployed.

## Environmental QuickSight Foundation

The template defines an opt-in QuickSight foundation for environmental
analytics. It is disabled by default with `EnableQuickSight=false`, so the
existing stack can still be created where QuickSight is not activated. When
explicitly enabled, it creates exactly one Athena data source reusing
`EnvironmentalAnalyticsWorkGroup` and one `DIRECT_QUERY` dataset over the
existing environmental Glue database and table. Both resources use the
existing project/environment tags and naming convention.

Before enabling it, an operator must confirm QuickSight activation and
edition in the approved AWS account and Region, plus the intended namespace
and identity. `QuickSightNamespace` and `QuickSightPrincipalName` are
strictly validated parameters. The principal ARN is constructed from them and
CloudFormation pseudo parameters; account IDs, Regions, user ARNs, email
addresses, and personal identifiers are not committed.

The QuickSight service role must already be authorised to use Athena and
access the environmental source and query-results buckets. This milestone
adds no application IAM policy. Deployment can fail if QuickSight is inactive
in the Region, the principal is absent, or service-role access is inadequate.

Analyses, dashboards, SPICE and refresh schedules, calculated fields, and
row-level security are intentionally deferred to future milestones. Direct
Query has no refresh schedule and can incur Athena and QuickSight charges
when used. No deployment was performed; local structural tests do not verify
account activation or cloud integration.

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

The unit and structural tests use mocks and are not cloud integration tests.
They require no credentials, network, Docker, stack, or AWS resources. No
deployment or query was performed while implementing this tooling.

## Prerequisites

- An AWS account intended for development or education
- An AWS IAM identity with only the permissions required for the current phase
- AWS CLI authentication configured outside this repository
- A selected AWS Region with the required services available
- A verified SNS destination before any future deployed alert test
- QuickSight enabled in the chosen Region before dashboard work
- Local Python virtual environment
- AWS Budgets or equivalent cost notifications configured before deployment

No real AWS access keys, secret keys, session tokens, account numbers, or passwords belong in this repository.

## AWS Services Used

| Service | Planned responsibility |
| --- | --- |
| Amazon API Gateway | Managed telemetry ingestion endpoint |
| AWS Lambda | Ingestion, validation, normalisation, storage, and alert processing |
| Amazon EventBridge | Custom event bus and content-based routing |
| Amazon S3 | Durable, partitioned historical data lake |
| Amazon DynamoDB | Low-latency current device state and operational records |
| Amazon SNS | Alert notification delivery |
| AWS Glue Data Catalog | Table metadata for stored analytical data |
| Amazon Athena | Serverless SQL queries over S3 data |
| Amazon QuickSight | Dashboards and visual analytics |
| Amazon CloudWatch | Logs, metrics, dashboards, and alarms |
| AWS IAM | Least-privilege identities and resource access |
| AWS CloudFormation / SAM | Repeatable infrastructure deployment |
| AWS Budgets | Cost monitoring and notifications |

## Supported Simulated Event Sources

The simulator is limited initially to the following five source categories. Source identifiers use `snake_case`; measurements and event details belong in the event's `data` object.

| Simulated source | Source identifier | Supported measurements or events |
| --- | --- | --- |
| Environmental Sensor | `environmental_sensor` | Temperature and humidity readings |
| Energy Meter | `energy_meter` | Voltage, current, and power-consumption readings |
| HVAC System | `hvac_system` | Operating status, fan speed, and room-temperature readings |
| Access Control System | `access_control_system` | Door events and RFID card-access events |
| Room Booking System | `room_booking_system` | Room-reservation and occupancy events |

These sources enable environmental monitoring, energy analysis, HVAC operational monitoring, access-flow evaluation, and comparisons between room reservations and actual occupancy. All generated data must use fictitious device, room, location, booking, and RFID identifiers. Simulated RFID values must not represent or be linkable to real people or cards.

Adding another source category or measurement is a documented schema change and is outside the initial implementation scope unless reviewed and approved first.

## Project Milestones

The implementation follows ten phases, each with explicit completion criteria in [the implementation checklist](docs/IMPLEMENTATION_CHECKLIST.md):

1. AWS environment setup
2. Simulated data generation
3. Ingestion
4. Validation and normalisation
5. EventBridge routing
6. S3 and DynamoDB storage
7. Alerting
8. Athena and QuickSight analytics
9. Automated testing
10. Performance and cost evaluation

Only one feature should be implemented at a time. Each feature must be explained and tested before work moves to the next feature.

## Deployment Workflow

The intended workflow for each deployable increment is:

1. Select one checklist feature and define its acceptance criteria.
2. Implement locally using environment variables for configuration.
3. Run formatting, static checks, and automated tests.
4. Validate the SAM/CloudFormation template locally.
5. Review the generated infrastructure change set.
6. Deploy to an isolated development stack.
7. Run smoke and integration tests, inspect CloudWatch telemetry, and record results.
8. Remove temporary resources when the evaluation is complete.

Production deployment is not part of the initial capstone scope.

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
No deployment or cloud verification is performed during implementation.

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
- **Integration tests:** Exercise deployed AWS service boundaries in a dedicated test stack.
- **End-to-end tests:** Send simulated data and verify routing, storage, alerts, and queries.
- **Performance tests:** Measure throughput, end-to-end latency, failure rate, retry behaviour, and concurrency.
- **Cost evaluation:** Estimate and record per-service usage under defined workload scenarios.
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

Evaluation will use reproducible workload profiles with defined event rates and durations. Results will capture p50/p95/p99 latency where feasible, successful and failed events, throttling, retry behaviour, Lambda duration and concurrency, storage/query volume, and estimated AWS charges. Assumptions and raw results will be stored under `results/` without credentials or sensitive identifiers.

## Folder Structure

```text
.
├── AGENTS.md                         # Engineering and agent contribution rules
├── README.md                         # Project proposal and operating guide
├── analytics/
│   ├── athena/                       # Athena definitions and queries
│   └── quicksight/                   # Dashboard documentation and assets
├── docs/
│   └── IMPLEMENTATION_CHECKLIST.md   # Phase-by-phase delivery checklist
├── infrastructure/
│   ├── README.md                     # Infrastructure boundaries and workflow
│   └── environments/
│       └── dev.example.json          # Safe non-secret parameter example
├── results/                          # Sanitised evaluation outputs
├── simulator/                        # Synthetic telemetry generator
├── src/
│   ├── alerting/                     # Alert evaluation and notification
│   ├── ingestion/                    # API ingestion handler
│   ├── shared/                       # Shared schemas and utilities
│   ├── storage/                      # Environmental S3 and DynamoDB consumers
│   └── validation/                   # Validation and normalisation
├── template.yaml                     # Pipeline and environmental analytics resources
└── tests/
    ├── fixtures/eventbridge/         # Parsed EventBridge routing envelopes
    ├── fixtures/sam/                 # HTTP API v2 local invocation events
    ├── infrastructure/               # Parsed SAM and routing-contract tests
    ├── integration/
    ├── performance/
    └── unit/
```

Empty directories contain `.gitkeep` placeholders until their feature phase begins.

## Future Enhancements

- Connect controlled physical IoT devices through AWS IoT Core.
- Add replay and dead-letter recovery workflows.
- Introduce schema discovery or a formal schema registry.
- Add anomaly detection and forecasting after a reliable baseline is established.
- Support multi-campus tenancy and fine-grained data access.
- Add automated CI/CD with security and infrastructure policy checks.
- Evaluate alternative storage formats such as Parquet and compaction strategies.

## Current Status

All five local simulator sources and deterministic weighted mixed mode are
implemented. The `POST /events` Lambda validates individual events and has a
locally unit-tested adapter for publishing accepted events to one custom
EventBridge bus. The SAM definition includes that bus and a bus-scoped
`events:PutEvents` permission. The environmental rule is enabled with two
independent, locally tested targets: raw S3 archival and conditional DynamoDB
current state. The other four rules remain disabled and targetless. No AWS
resources have been created, deployed, or invoked. Alerting, analytics, and
the other source consumers remain future separately reviewed features.
