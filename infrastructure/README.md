# AWS Ingestion and Event Publication Infrastructure

The AWS SAM template defines this path:

```text
POST /events -> IngestionHttpApi -> IngestionFunction
             -> existing simulator schema validator
             -> IngestionEventBus -> JSON response
```

The resources are defined locally but have not been built, deployed, created, or invoked in AWS.

## Defined Resources

`template.yaml` contains exactly eight resources:

- `IngestionEventBus` — one `AWS::Events::EventBus`.
- `IngestionHttpApi` — `AWS::Serverless::HttpApi` with the `$default` stage.
- `IngestionFunction` — `AWS::Serverless::Function` using Python 3.12, 128 MB memory, and a five-second timeout.
- Five disabled `AWS::Events::Rule` source-routing contracts.

The only route is `POST /events` using HTTP API payload format `2.0`. The
function receives non-secret `LOG_LEVEL=INFO` and `EVENT_BUS_NAME`, whose value
is a reference to `IngestionEventBus`.

The function has one downstream permission: `events:PutEvents` on the ARN of
`IngestionEventBus`. The policy has no wildcard action or resource. SAM also
synthesizes the Lambda invocation permission and basic logging permissions.

There are no EventBridge targets and no S3, DynamoDB, SNS, Glue, Athena,
QuickSight, VPC, file-system, dead-letter, or asynchronous invocation
resources.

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

## Disabled Routing Contracts

Five `AWS::Events::Rule` resources define one exact event pattern for each
supported simulator source. Every rule references `IngestionEventBus`, omits
`Targets` and `RoleArn`, and is explicitly `DISABLED`:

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

Targetless rules are useful here only as infrastructure contracts. They remain
disabled so the template does not suggest that matched events are being
delivered or silently discard them without a consumer. A future feature must
add a real target, its least-privilege permission, delivery tests, and explicit
approval before enabling the affected rule.

Fixtures under `tests/fixtures/eventbridge/` represent EventBridge envelopes
after `Detail` has become the parsed object-valued `detail`. The local matcher
is a contract test for only the narrow exact-string-list pattern subset shown
above. It is not a general EventBridge emulator and does not claim
compatibility with other EventBridge operators or AWS runtime behaviour.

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

Run parsed-template structural tests:

```bash
python3.12 -m unittest discover \
  -s tests/infrastructure \
  -p "test_*.py"
```

These tests inject or mock the EventBridge boundary and require neither AWS
credentials nor network access.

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
- Five disabled rules define local source-routing contracts, but no target
  consumes published events.
- No event is stored, normalised, routed, or used for alerting or analytics.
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
