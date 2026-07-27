# AWS Ingestion Infrastructure

The AWS SAM template defines the first validation-only path:

```text
POST /events -> IngestionHttpApi -> IngestionFunction
             -> existing simulator schema validator -> JSON response
```

The resources are defined locally but have not been built, deployed, created, or invoked in AWS.

## Defined Resources

`template.yaml` contains exactly:

- `IngestionHttpApi` — `AWS::Serverless::HttpApi` with the `$default` stage.
- `IngestionFunction` — `AWS::Serverless::Function` using Python 3.12, 128 MB memory, and a five-second timeout.

The only route is `POST /events` using HTTP API payload format `2.0`. The only environment variable is non-secret `LOG_LEVEL=INFO`.

The function has no EventBridge, S3, DynamoDB, SNS, Glue, Athena, QuickSight, VPC, file-system, dead-letter, or asynchronous invocation configuration.

SAM synthesizes the Lambda invocation permission and an execution role with the basic logging permission. No application data-service policy, custom role, or wildcard downstream permission is declared.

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

Run parsed-template structural tests:

```bash
python3.12 -m unittest discover \
  -s tests/infrastructure \
  -p "test_*.py"
```

These tests require neither AWS credentials nor network access.

## SAM Local Workflow

When AWS SAM CLI and Docker are installed:

```bash
sam validate --template-file template.yaml --lint
sam build --template-file template.yaml

sam local invoke IngestionFunction \
  --event tests/fixtures/sam/post-events-valid-environmental.json

sam local invoke IngestionFunction \
  --event tests/fixtures/sam/post-events-malformed-json.json

sam local invoke IngestionFunction \
  --event tests/fixtures/sam/post-events-invalid-schema.json

sam local start-api
```

The fixtures are HTTP API version 2.0 events. They cover successful validation, malformed JSON, and source-schema rejection.

No credentials should be necessary for local handler invocation because the function makes no AWS SDK calls.

## Security and Current Limitations

- The route has no authorizer and would be unauthenticated if deployed.
- Throttling, API access logs, CORS, and a custom domain are not configured.
- The handler accepts one JSON object and performs validation only.
- Client responses never contain raw validator exception messages.
- Request bodies and sensitive headers are not logged.
- No downstream event is published or stored.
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
