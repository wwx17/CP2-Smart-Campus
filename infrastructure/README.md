# AWS Ingestion and Event Publication Infrastructure

The AWS SAM template defines this path:

```text
POST /events -> IngestionHttpApi -> IngestionFunction
             -> existing simulator schema validator
             -> IngestionEventBus
             -> EnvironmentalRoutingRule
                  |-> EnvironmentalArchiveFunction -> RawEventsBucket
                  |-> EnvironmentalStateFunction -> EnvironmentalStateTable
                  `-> EnvironmentalAlertFunction -> EnvironmentalAlertsTopic
```

The resources are defined locally but have not been built, deployed, created, or invoked in AWS.

## Defined Resources

`template.yaml` contains exactly twenty-four directly declared resources:

- `IngestionEventBus` — one `AWS::Events::EventBus`.
- `IngestionHttpApi` — `AWS::Serverless::HttpApi` with the `$default` stage.
- `IngestionFunction` — `AWS::Serverless::Function` using Python 3.12, 256 MB memory, and a 30-second timeout.
- Five `AWS::Events::Rule` source-routing contracts.
- `EnvironmentalArchiveFunction` — the environmental S3 consumer.
- `RawEventsBucket` — the private encrypted raw-event bucket.
- `EnvironmentalArchiveInvokePermission` — source-scoped EventBridge
  invocation permission.
- `EnvironmentalStateFunction` — the environmental latest-state consumer.
- `EnvironmentalStateTable` — one on-demand current-state table.
- `EnvironmentalStateInvokePermission` — source-scoped EventBridge
  invocation permission.
- `EnvironmentalAlertFunction` — the environmental threshold consumer.
- `EnvironmentalAlertsTopic` — one SNS notification topic.
- `EnvironmentalAlertEmailSubscription` — an optional email subscription
  created only when `AlertEmailEndpoint` is non-empty.
- `EnvironmentalAlertInvokePermission` — source-scoped EventBridge invocation
  permission.
- `EnvironmentalAnalyticsDatabase` — one environmental Glue database.
- `EnvironmentalEventsTable` — one projected external JSON table.
- `AthenaQueryResultsBucket` — private encrypted Athena output storage.
- `EnvironmentalAnalyticsWorkGroup` — enforced, cost-limited query settings.

The only route is `POST /events` using HTTP API payload format `2.0`. The
function receives non-secret `LOG_LEVEL=INFO` and `EVENT_BUS_NAME`, whose value
is a reference to `IngestionEventBus`.

The function has one downstream permission: `events:PutEvents` on the ARN of
`IngestionEventBus`. The policy has no wildcard action or resource. SAM also
synthesizes the Lambda invocation permission and basic logging permissions.

There are exactly three independent EventBridge targets, two S3 buckets, one
DynamoDB table, one SNS topic, one conditional SNS email subscription, one
Glue database, one Glue table, and one Athena workgroup. There are no Glue
crawlers or jobs, Athena query executors or scheduled queries, unconditional
QuickSight resources, VPC, file-system, dead-letter, or other downstream
resources. The empty `AlertEmailEndpoint` default creates no subscription.

## Publication Contract

One accepted HTTP request produces one EventBridge `PutEvents` entry:

- `Source`: `edu.smartcampus.ingestion`
- `DetailType`: `Validated Smart Campus Event`
- `EventBusName`: required `EVENT_BUS_NAME`
- `Detail`: the complete validated simulator event without field changes

The client is created lazily and cached for warm invocations. Invalid requests
never create the client or call EventBridge. Missing configuration, SDK
failures, malformed responses, partial failures, and rejected entries produce
a stable HTTP `503` response without exposing AWS details.

## Routing Contracts

Five `AWS::Events::Rule` resources define one exact event pattern for each
supported simulator source. Every rule references `IngestionEventBus` and
omits `RoleArn`:

| Rule | Name suffix | `detail.source` |
| --- | --- | --- |
| `EnvironmentalRoutingRule` | `route-environmental` | `environmental_sensor` |
| `EnergyMeterRoutingRule` | `route-energy-meter` | `energy_meter` |
| `HvacRoutingRule` | `route-hvac` | `hvac_system` |
| `AccessControlRoutingRule` | `route-access-control` | `access_control_system` |
| `RoomBookingRoutingRule` | `route-room-booking` | `room_booking_system` |

Names use
`${ProjectName}-${EnvironmentName}-<source-specific-suffix>`. Each pattern
requires exactly:

```json
{
  "source": ["edu.smartcampus.ingestion"],
  "detail-type": ["Validated Smart Campus Event"],
  "detail": {
    "source": ["<one allowlisted simulator source>"]
  }
}
```

Only `EnvironmentalRoutingRule` is enabled. It has exactly three targets:
`EnvironmentalArchiveFunction`, `EnvironmentalStateFunction`, and
`EnvironmentalAlertFunction`. Each has two EventBridge delivery retries
within one hour. EventBridge invokes the targets independently, so their
execution and failure paths are isolated. The other four rules remain
disabled and omit `Targets`.

Fixtures under `tests/fixtures/eventbridge/` represent EventBridge envelopes
after `Detail` has become the parsed object-valued `detail`. The local matcher
is a contract test for only the narrow exact-string-list pattern subset shown
above. It is not a general EventBridge emulator and does not claim
compatibility with other EventBridge operators or AWS runtime behaviour.

## Environmental S3 Archive

The archival Lambda requires the stable EventBridge source and detail type,
an object-valued detail with `source=environmental_sensor`, and a detail that
passes the existing environmental validator. It stores that unchanged detail
using:

```text
raw/source=environmental_sensor/event_date=YYYY-MM-DD/event_id=<UUID>.json
```

The S3 adapter uses deterministic compact JSON, UTF-8 bytes,
`ContentType=application/json`, and `ContentEncoding=utf-8`. Its boto3 client
is lazy and cached. `RAW_EVENTS_BUCKET` is required and refers to
`RawEventsBucket`.

The archival function's only application-data permission is `s3:PutObject` on
`${RawEventsBucket.Arn}/raw/*`. The invocation permission allows
`events.amazonaws.com` to invoke only this function and is scoped to
`EnvironmentalRoutingRule.Arn`. The ingestion policy remains only
`events:PutEvents` on the custom bus.

The bucket has no fixed physical name or public policy. All public access is
blocked, ownership is bucket-owner enforced, and default encryption is
SSE-S3/AES256. The development lifecycle expires `raw/` objects after seven
days. `DeletionPolicy` and `UpdateReplacePolicy` are `Delete`, but
CloudFormation requires the bucket to be empty at deletion time. Production
retention and deletion controls may differ after governance review.

Validation failures and storage failures use separate internal exception
types. They fail the invocation safely and do not log complete payloads.
Lambda asynchronous retries apply to execution failures. There is no DLQ, so
exhausted failures can be discarded; failure retention is future work.

## Environmental DynamoDB State

The state Lambda receives the same unchanged EventBridge envelope and reuses
the environmental validator. It creates one current-state item keyed only by
synthetic `device_id`. The item separately exposes `event_id`, `event_time`,
`source`, `event_type`, `schema_version`, and `location_id`, and stores the
complete unchanged event in deterministic compact `event_json`.

A fixed-width UTC timestamp plus canonical UUID forms `ordering_key`.
`PutItem` uses:

```text
attribute_not_exists(#device_id) OR #ordering_key < :incoming_ordering_key
```

Only a newer total-order value can replace current state. Conditional rejection
maps to an intentional `STALE` no-op and logs only device and event IDs. Other
SDK failures raise a storage error. The lazy adapter requires
`ENVIRONMENTAL_STATE_TABLE` and does not read, scan, delete, or update items.

The generated-name table uses `PAY_PER_REQUEST`, only a string HASH key named
`device_id`, AWS-owned encryption at rest, and no indexes or stream. PITR and
deletion protection are disabled for dev/test, and deletion attributes are
`Delete`. Production recovery and retention may differ.

The state function has only `dynamodb:PutItem` on
`EnvironmentalStateTable.Arn`. Its invocation permission is scoped to the
environmental rule. Ingestion remains limited to `events:PutEvents`, and the
archive function remains limited to `s3:PutObject`.

## Environmental SNS Alerts

The alert Lambda requires the same unchanged environmental EventBridge
envelope and existing schema. A pure evaluator returns an ordered breach list
without logging or AWS interaction. It checks strict low/high thresholds from:

```text
TEMPERATURE_LOW_CELSIUS=19.0
TEMPERATURE_HIGH_CELSIUS=28.0
HUMIDITY_LOW_PERCENT=35.0
HUMIDITY_HIGH_PERCENT=75.0
```

Equality is normal. Invalid, non-finite, out-of-schema-range, or unordered
configuration fails before publication. A normal event sends no message.
One or more breaches are aggregated into exactly one deterministic compact
JSON message with subject `Smart Campus Environmental Alert`.

The message contains a UUIDv5 `alert_id` derived from the event ID. The
initial severity model assigns `warning` to one breach and `critical` to two
or more. All breaches retain their deterministic evaluation order. These are
derived notification fields and do not modify the simulator event schema.

The SNS client is lazy and cached. `ENVIRONMENTAL_ALERTS_TOPIC` references
`EnvironmentalAlertsTopic`; the function's only application-data permission
is `sns:Publish` on that topic. Publication failures raise for retry and never
affect the independent archive or state invocations.

The optional `EnvironmentalAlertEmailSubscription` uses the existing topic
and is created only when `AlertEmailEndpoint` is non-empty. The tracked
default is empty and contains no address. An explicitly supplied email must
confirm the SNS subscription before receiving alerts and should be removed
when testing ends. There is no DLQ, cooldown, or cross-delivery deduplication
in this increment.

## Environmental Glue and Athena Foundation

The resource-only analytics foundation describes the existing archive without
changing its body or key:

```text
raw/source=environmental_sensor/event_date=YYYY-MM-DD/event_id=<UUID>.json
```

`EnvironmentalAnalyticsDatabase` uses the current account Data Catalog and
the Hive-compatible name `smart_campus_${EnvironmentName}_analytics`.
`EnvironmentalEventsTable` is an `EXTERNAL_TABLE` located only at:

```text
s3://${RawEventsBucket}/raw/source=environmental_sensor/
```

Its columns are the unchanged archive fields. Temperature and humidity are
nested `double` values with string units, and metadata contains only synthetic
device and location identifiers. `event_time` remains the canonical ISO 8601
string. The table uses `org.apache.hive.hcatalog.data.JsonSerDe` with text
input and Hive ignore-key text output formats.

The sole partition key is string `event_date`. Athena date partition
projection uses format `yyyy-MM-dd`, daily intervals, range
`2026-01-01,NOW`, and a location template ending in
`event_date=${event_date}/`. No crawler, `AWS::Glue::Partition`, or repair
query is needed. The `2026-01-01` start date is explicitly a development
assumption and must be updated before earlier archived data is introduced.
Every query should filter `event_date` to minimise scans and cost.

`AthenaQueryResultsBucket` has no fixed name or bucket policy. It uses SSE-S3,
bucket-owner-enforced ownership, all four public-access blocks, and a
seven-day lifecycle on `results/`. Development deletion and replacement
policies are `Delete`; the bucket must be empty for stack deletion.

`EnvironmentalAnalyticsWorkGroup` is enabled and enforces:

- Output only at `s3://${AthenaQueryResultsBucket}/results/`.
- `SSE_S3` result encryption.
- CloudWatch query metrics.
- A 100 MiB per-query scan cutoff.
- No requester-pays access.

The examples in `analytics/athena/environmental_queries.sql` are read-only and
each contains an `event_date` predicate plus cost guidance. This milestone
adds no query client or IAM permission. A future client would need separately
reviewed Athena execution, Glue read, environmental S3 read, and results
write/read permissions scoped to these resources. No Lambda executor,
scheduled query, crawler, job, view, or deployment is included.

## Environmental QuickSight Foundation

QuickSight remains disabled by default. The deployment parameters are:

```text
EnableQuickSight=false
QuickSightNamespace=
QuickSightPrincipalName=
```

The namespace accepts only 1-64 letters, numbers, periods, underscores, or
hyphens. The principal name accepts only 1-128 letters, numbers, and the
explicitly allowlisted safe punctuation. CloudFormation rules require both
values when `EnableQuickSight=true`.

The opt-in condition creates exactly one
`AWS::QuickSight::DataSource` and one `AWS::QuickSight::DataSet`. The data
source reuses the environmental Athena workgroup. The `DIRECT_QUERY` dataset
references the existing Glue database and table through its physical table
map. Both use the existing `Project` and `Environment` tags.

Activation is an operator prerequisite. Confirm the approved account and
Region, QuickSight edition, namespace, principal, and QuickSight service-role
access to Athena, Glue, the environmental raw prefix, and the enforced Athena
result location. The principal ARN uses validated parameters and
`AWS::Partition`, `AWS::Region`, and `AWS::AccountId`; it is not hard-coded.
An inactive Region, unknown principal, or insufficient service-role access
causes deployment failure and does not justify broader application IAM.
QuickSight activation and use may incur charges.

Analyses, dashboards, SPICE, refresh schedules, calculated fields, and
row-level security are intentionally deferred. No application IAM policy,
Lambda, route, EventBridge target, crawler, query executor, or deployment is
added. Structural tests require no credentials and are not cloud integration
tests.

### Deployment outputs and local query verification

The template exposes exactly three operational discovery outputs:

```text
EnvironmentalAnalyticsDatabaseName
EnvironmentalEventsTableName
EnvironmentalAnalyticsWorkGroupName
```

It does not expose `AthenaQueryResultsBucket`. The local CLI never supplies a
result configuration, so the workgroup's enforced encrypted location remains
authoritative and arbitrary output redirection is impossible through the
tool.

After a separately approved deployment, install the optional pinned analytics
dependency and explicitly confirm the profile and Region:

```bash
python3.12 -m pip install -e '.[analytics]'

python3.12 -m analytics.athena.query_environmental \
  --stack-name <approved-stack-name> \
  --profile <confirmed-profile> \
  --region <confirmed-region> \
  daily-average \
  --event-date 2026-07-24 \
  --limit 100
```

The four approved commands are held in an immutable mapping and produce only
partition-filtered, bounded `SELECT` statements. There is no free-form SQL,
identifier, workgroup, endpoint, or output-location argument. Dates are exact
ISO calendar dates within the development projection range; limits are
integers from 1 to 100.

The adapter describes only the named stack, starts the query in the discovered
database/workgroup, polls once per second for at most 60 seconds, and retrieves
one bounded result page. Timeout causes a best-effort cancellation. Metadata
defines deterministic column order; stdout contains one compact JSON result
and stderr contains concise failures.

The CLI imports no application or simulator module, and no SAM handler imports
the CLI. CloudFormation/Athena/Glue/S3 operator permissions remain external
and require separate least-privilege review. In particular, this milestone
adds no application IAM actions. These local mocked and structural tests are
not cloud integration tests. Running a deployed query may incur Athena and S3
charges, and no deployment or query is authorized here.

## Temporary Packaging Decision

`IngestionFunction` uses:

```text
CodeUri: .
```

This is intentional for this feature because `src.ingestion.handler` imports the existing validators from `simulator.schema`. It avoids copying schemas or introducing a Lambda layer prematurely.

The root package includes more files than a production artifact should. A later, separately reviewed packaging feature may extract a smaller shared validation package or layer. The simulator must remain independent from Lambda and AWS code.

## Configuration Boundary

The tracked environment example contains only:

```json
{
  "ProjectName": "smart-campus",
  "EnvironmentName": "dev"
}
```

It must never contain credentials, account IDs, profile names, passwords, private keys, authenticated URLs, notification destinations, or generated resource names.

Authentication and Region selection remain outside the repository through an approved AWS CLI profile, IAM role, or short-lived credentials. `samconfig.toml` and `.aws-sam/` are ignored by Git.

## Deployment readiness and cloud verification boundary

Local operator tooling is under `operations/` and is not imported by any
Lambda handler. The readiness command makes no AWS request unless
`--check-identity` is explicitly supplied. The post-deployment command
constructs its lazy AWS adapter only after
`--confirm-aws-verification`.

Both commands require explicit profile and Region values; neither contains
hard-coded resource identifiers. Cloud verification discovers physical names
from the approved stack, uses bounded polling, and accepts no arbitrary
endpoint, SQL, bucket, table, topic, ARN, database, workgroup, or result
location. All operator permissions remain external to this template.

See [`docs/DEPLOYMENT_AND_VERIFICATION.md`](../docs/DEPLOYMENT_AND_VERIFICATION.md)
for exact commands, JSON readiness reporting, manual approvals, QuickSight
opt-in, expected charges, rollback considerations, verification checks, and
retained `verify-` artifacts.

The final deployment workflow creates a non-executed SAM change set first and
keeps QuickSight disabled initially. Artifact upload/change-set creation,
execution, integration verification, and cleanup require separate approvals.
The final evidence package adds no template output, resource, application
permission, or AWS operation.

## Local Tests

Run the simulator regressions:

```bash
python3.12 -m unittest discover -s tests/unit -p "test_*.py"
```

Run the handler tests directly:

```bash
python3.12 -m unittest tests/unit/test_ingestion_handler.py
```

Run the isolated EventBridge adapter tests:

```bash
python3.12 -m unittest tests/unit/test_eventbridge_publisher.py
```

Run the environmental archive and S3 adapter tests:

```bash
python3.12 -m unittest tests/unit/test_environmental_archive.py
python3.12 -m unittest tests/unit/test_s3_archive.py
```

Run the environmental state and DynamoDB adapter tests:

```bash
python3.12 -m unittest tests/unit/test_environmental_state.py
python3.12 -m unittest tests/unit/test_dynamodb_state.py
```

Run the environmental alert and SNS adapter tests:

```bash
python3.12 -m unittest tests/unit/test_environmental_alert.py
python3.12 -m unittest tests/unit/test_sns_alert.py
```

The environmental analytics structural suite is included in the parsed
template command below. It also verifies every example SQL statement
encourages an `event_date` filter.

Run the credential-free operator tooling tests:

```bash
python3.12 -m unittest \
  tests/unit/test_athena_queries.py \
  tests/unit/test_athena_adapter.py \
  tests/unit/test_environmental_query_cli.py
```

Run parsed-template structural tests:

```bash
python3.12 -m unittest discover \
  -s tests/infrastructure \
  -p "test_*.py"
```

These tests inject or mock EventBridge, S3, DynamoDB, and SNS boundaries and
require neither AWS credentials nor network access.

## SAM Local Workflow

When AWS SAM CLI and Docker are installed:

```bash
sam validate --template-file template.yaml --lint
sam build --template-file template.yaml

sam local invoke IngestionFunction \
  --event tests/fixtures/sam/post-events-malformed-json.json

sam local invoke IngestionFunction \
  --event tests/fixtures/sam/post-events-invalid-schema.json

```

The fixtures are HTTP API version 2.0 events. Malformed and schema-invalid
fixtures stop before EventBridge and require no credentials. The valid fixture
now reaches the AWS SDK boundary, so its successful publication path is tested
with an injected mock rather than a cloud call in this increment.

## Security and Current Limitations

- The route has no authorizer and would be unauthenticated if deployed.
- Throttling, API access logs, CORS, and a custom domain are not configured.
- The handler accepts one JSON object, validates it, and publishes it to the
  custom bus.
- Client responses never contain raw validator exception messages.
- Request bodies and sensitive headers are not logged.
- Only environmental events have enabled raw S3, DynamoDB state, and SNS
  alert targets.
- The other four rules remain disabled and targetless.
- Only environmental events are evaluated for alerts, and only the
  environmental archive is cataloged for analytics; no query executor or
  dashboard exists.
- This feature is not production-ready.

## Future Deployment Boundary

No deployment is authorized by this feature. A future deployment requires:

1. A separately approved deployment objective.
2. A selected non-production account and Region outside the repository.
3. AWS authentication using short-lived credentials.
4. Passing simulator, handler, infrastructure, and SAM validation.
5. Review of the transformed template and CloudFormation change set.
6. Explicit approval before `sam deploy`.
7. Cloud integration tests and documented cleanup.

If a temporary stack is eventually approved, remove it with `sam delete` and verify that the stack and generated resources are gone.

## Troubleshooting

- **SAM CLI is missing:** install it using the official AWS instructions. Unit and structural tests remain available.
- **Docker is missing:** direct handler tests still work; SAM local execution requires a supported container runtime.
- **Import failure during SAM local invocation:** ensure the build uses root `CodeUri` so both `src` and `simulator` are packaged.
- **Credential or Region errors:** verify external CLI configuration; never store credentials in this repository.
- **Unexpected generated files:** confirm `.aws-sam/` and `samconfig.toml` remain ignored.
