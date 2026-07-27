# AWS Ingestion and Event Publication Infrastructure

The AWS SAM template defines this path:

```text
POST /events -> IngestionHttpApi -> IngestionFunction
             -> existing simulator schema validator
             -> IngestionEventBus
             -> EnvironmentalRoutingRule
             -> EnvironmentalArchiveFunction
             -> RawEventsBucket
```

The resources are defined locally but have not been built, deployed, created, or invoked in AWS.

## Defined Resources

`template.yaml` contains exactly eleven directly declared resources:

- `IngestionEventBus` — one `AWS::Events::EventBus`.
- `IngestionHttpApi` — `AWS::Serverless::HttpApi` with the `$default` stage.
- `IngestionFunction` — `AWS::Serverless::Function` using Python 3.12, 128 MB memory, and a five-second timeout.
- Five `AWS::Events::Rule` source-routing contracts.
- `EnvironmentalArchiveFunction` — the environmental S3 consumer.
- `RawEventsBucket` — the private encrypted raw-event bucket.
- `EnvironmentalArchiveInvokePermission` — source-scoped EventBridge
  invocation permission.

The only route is `POST /events` using HTTP API payload format `2.0`. The
function receives non-secret `LOG_LEVEL=INFO` and `EVENT_BUS_NAME`, whose value
is a reference to `IngestionEventBus`.

The function has one downstream permission: `events:PutEvents` on the ARN of
`IngestionEventBus`. The policy has no wildcard action or resource. SAM also
synthesizes the Lambda invocation permission and basic logging permissions.

There is exactly one EventBridge target and one S3 bucket. There are no
DynamoDB, SNS, Glue, Athena, QuickSight, VPC, file-system, dead-letter, or
other downstream resources.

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

Only `EnvironmentalRoutingRule` is enabled. It has exactly one target,
`EnvironmentalArchiveFunction`, with two EventBridge delivery retries within
one hour. The other four rules remain disabled and omit `Targets`. A future
feature must add a real target, least-privilege permission, tests, and explicit
approval before enabling another rule.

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

Run parsed-template structural tests:

```bash
python3.12 -m unittest discover \
  -s tests/infrastructure \
  -p "test_*.py"
```

These tests inject or mock EventBridge and S3 boundaries and require neither
AWS credentials nor network access.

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
- Only environmental events have an enabled target and raw S3 archival path.
- The other four rules remain disabled and targetless.
- No event is written to DynamoDB or used for alerting or analytics.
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
