# Serverless Cloud with Event-Driven Data Pipeline for Smart Campus on AWS

## Project Objectives

Build a secure, observable, and cost-conscious serverless pipeline that ingests synthetic smart-campus telemetry, validates and normalises it, routes it through events, stores operational and analytical data, produces alerts, and supports analytics. The project must also produce evidence for correctness, performance, reliability, and cost evaluation.

## Expected AWS Architecture

The expected flow is Python simulator -> Amazon API Gateway -> ingestion AWS Lambda -> Amazon EventBridge custom bus -> validation/normalisation Lambda -> EventBridge routing -> Amazon S3, Amazon DynamoDB, and alerting Lambda -> Amazon SNS. AWS Glue Data Catalog and Amazon Athena expose S3 data to Amazon QuickSight. Amazon CloudWatch supplies observability, IAM supplies access control, and AWS SAM/CloudFormation defines infrastructure.

Keep components loosely coupled. Producers publish events without knowledge of downstream consumers. Consumers must be independently testable, retry-safe, observable, and idempotent where duplicate delivery could cause incorrect results.

## Approved AWS Services

Use only the following services unless a new service is first justified and documented:

- Amazon API Gateway
- AWS Lambda
- Amazon EventBridge
- Amazon S3
- Amazon DynamoDB
- Amazon SNS
- AWS Glue Data Catalog
- Amazon Athena
- Amazon QuickSight
- Amazon CloudWatch
- AWS IAM
- AWS CloudFormation and AWS SAM
- AWS Budgets

Prefer AWS-managed capabilities over additional infrastructure. Do not introduce a new AWS service merely for convenience.

## Python Coding Standards

- Target Python 3.12 unless the infrastructure documentation explicitly selects another supported version.
- Follow PEP 8 and use four spaces for indentation.
- Add type hints to public functions and important internal boundaries.
- Keep handlers thin; place validation and business logic in testable functions.
- Use the standard `logging` module and structured, contextual log fields.
- Use specific exceptions and do not silently swallow failures.
- Keep functions focused and avoid hidden global mutable state.
- Pin runtime and development dependencies in the implementation phase.
- Format and lint consistently using project-approved tools once configured.

## Naming Conventions

- Python files, functions, variables, and event fields: `snake_case`.
- Python classes and typed models: `PascalCase`.
- Constants and environment-variable names: `UPPER_SNAKE_CASE`.
- Tests: `test_<behaviour>.py` with test functions named `test_<expected_behaviour>`.
- AWS logical identifiers: descriptive `PascalCase` in SAM/CloudFormation.
- Deployed resource names: lowercase, hyphen-separated, and prefixed with the project and environment where supported.
- EventBridge sources: reverse-domain style, such as `edu.smartcampus.telemetry`.
- Event detail types: stable human-readable names, such as `Raw Sensor Reading` and `Normalised Sensor Reading`.
- S3 object prefixes: lowercase partition keys such as `event_date=YYYY-MM-DD/sensor_type=temperature/`.

Do not embed account IDs, Regions, user names, or generated physical resource names in source code.

## Event Schema Guidelines

- Every application event must include `schema_version`, `event_id`, `event_time`, `source`, and `event_type`.
- Use UUIDs for event IDs and UTC ISO 8601 timestamps ending in `Z`.
- Put sensor-specific data under a `data` object and processing metadata under `metadata`.
- Include fictitious `device_id` and `location_id` values, never personal data.
- Define required fields, allowed units, types, ranges, and null behaviour.
- Reject or quarantine unsupported schema versions; do not guess their meaning.
- Preserve the original event ID through the pipeline and add correlation IDs when needed.
- Make schema changes backward compatible within a version; increment `schema_version` for breaking changes.
- Keep EventBridge envelope fields separate from the application event detail.
- Document example valid and invalid events alongside the implemented schema.

### Supported Simulator Sources

The simulator and event schemas must initially support exactly these source categories:

| Source | Required supported data or event types |
| --- | --- |
| `environmental_sensor` | Temperature and humidity readings |
| `energy_meter` | Voltage, current, and power-consumption readings |
| `hvac_system` | Operating status, fan speed, and room-temperature readings |
| `access_control_system` | Door events and RFID card-access events |
| `room_booking_system` | Room-reservation and occupancy events |

Use explicit units and documented ranges for numeric measurements. Use documented allowlisted values for HVAC operating status, door-event action, access outcome, reservation status, and occupancy state. RFID card identifiers, booking identifiers, device identifiers, and room identifiers must be synthetic and must not be derived from real people, cards, bookings, or campus systems.

Do not add a source, measurement, or event type implicitly. First document its purpose, schema, privacy impact, validation rules, tests, and compatibility implications, then obtain review before implementation.

## Security Rules

- Apply least privilege to every IAM role and resource policy.
- Encrypt data in transit and at rest.
- Authenticate and throttle ingestion endpoints before public use.
- Do not put personal, confidential, or real campus data in fixtures or simulator output.
- Do not log secrets, authorization headers, raw credentials, or unnecessary payloads.
- Validate all external input and use allowlists for event types, units, and routing values.
- Review data-retention settings and remove temporary stacks after testing.
- Treat generated deployment output and test results as potentially sensitive before committing them.

## Credentials and Environment Variables

Hard-coded credentials are prohibited. Never commit AWS access keys, secret keys, session tokens, passwords, private keys, account IDs, or authenticated URLs.

Use AWS CLI profiles, IAM roles, or another approved short-lived credential mechanism outside the repository. Application configuration must be supplied through environment variables and declared in the infrastructure template. Required variables must be validated at startup. Tests should inject harmless values and must not require real credentials for unit tests.

Do not commit `.env` files. If an example environment file is added later, it may contain variable names and clearly fake placeholders only.

## Testing Requirements

- Add or update unit tests with every behaviour change.
- Test successful paths, validation failures, boundary values, malformed inputs, and retry/idempotency behaviour.
- Mock AWS boundaries in unit tests; use an isolated deployed stack for integration tests.
- Add event contract tests for every supported schema version.
- Keep tests deterministic and independent of execution order.
- Run the relevant test suite and static checks before presenting a feature as complete.
- For infrastructure changes, validate templates and review the planned change set.
- Record reproducible workload definitions and measurements for performance tests.
- Never run tests against production resources.

## Documentation Requirements

- Update `README.md` when architecture, prerequisites, deployment, or service usage changes.
- Update `docs/IMPLEMENTATION_CHECKLIST.md` only when there is evidence that an item is complete.
- Document environment variables, event schemas, commands, assumptions, and operational limitations.
- Explain important design decisions and trade-offs close to the affected feature.
- Store sanitised performance and cost results under `results/` with test conditions and dates.
- Do not claim that a service or feature is deployed unless it has been verified.

## Incremental Implementation Workflow

Implement only one feature at a time. Do not generate the full system in a single change.

For each feature:

1. State its purpose, scope, dependencies, and acceptance criteria.
2. Show the planned file changes before editing.
3. Implement only the agreed feature.
4. Explain the design and any security or cost implications.
5. Run and report relevant tests and validation.
6. Resolve failures or clearly identify blockers.
7. Update documentation and the checklist with verified facts.
8. Wait for review or approval before moving to another feature.

A feature is not complete merely because code was written. It must be explained, tested, and documented before work begins on the next feature.
