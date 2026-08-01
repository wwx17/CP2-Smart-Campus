# Deployment Readiness and End-to-End Verification

This guide prepares an operator for a separately approved development
deployment. None of these commands authorises deployment by itself. Local
tests are not cloud integration evidence.

## Prerequisites and charges

Use Python 3.12+, AWS CLI v2, AWS SAM CLI, an explicitly selected AWS profile
and Region, and a clean Git worktree. Configure credentials outside the
repository through an approved profile or role. Review the development
parameters and create an AWS Budget before deployment.

API Gateway, Lambda, EventBridge, S3, DynamoDB, SNS, Glue, Athena,
CloudWatch, and optional QuickSight usage can incur charges. QuickSight must
already be activated in the selected account and Region and may carry edition
charges.

## Local readiness

Install the optional local verification dependency:

```bash
python3.12 -m pip install -e '.[verification]'
```

Run the zero-AWS default readiness check:

```bash
python3.12 -m operations.check_readiness \
  --profile <approved-profile> \
  --region <approved-region> \
  --parameters infrastructure/environments/dev.example.json \
  --report results/readiness.json
```

The optional report contains overall status, ordered checks, exit code, UTC
timestamp, and detected tool versions. Do not commit reports until they have
been reviewed for operational context. `results/generated/` remains ignored.

The default command makes no AWS API request. To add one read-only identity
check after all local checks pass:

```bash
python3.12 -m operations.check_readiness \
  --profile <approved-profile> \
  --region <approved-region> \
  --parameters infrastructure/environments/dev.example.json \
  --check-identity
```

Use `--allow-dirty` only after manually reviewing and acknowledging every
worktree change. Readiness checks Python, AWS CLI, SAM CLI, the local profile,
explicit Region, template and parameters, unit tests, infrastructure tests,
Git state, and `sam validate --template-file template.yaml --lint`.

QuickSight is disabled in the tracked development example. Enabling it
requires an untracked, reviewed parameter file with `EnableQuickSight=true`
and approved namespace/principal values. Confirm activation, edition, service
role access, account, and Region before continuing.

## Safe deployment sequence

Manual approval checkpoints are required before building, reviewing a change
set, deploying, verifying, or deleting a stack:

1. Run readiness and review its human and optional JSON reports.
2. Confirm AWS identity, Region, profile, expected charges, and Budget.
3. Review `git diff`, the template, parameters, and IAM policies.
4. Run `sam build` only after approval.
5. Create and review a CloudFormation change set. Confirm it matches the
   existing 24-resource template and expected conditional resource states.
6. Deploy only to an isolated development stack after explicit approval.
7. Run the post-deployment verification below after a second approval.
8. Review retained verification data and CloudWatch logs.
9. Roll back or delete only after confirming stack-owned bucket contents and
   that no unrelated data will be removed.

This repository does not automate deployment or rollback. The generated-name
S3 buckets must be empty before stack deletion can complete. Development
lifecycle rules expire raw and Athena result objects after seven days, but
CloudWatch log retention is not configured by this project.

### Final candidate sequence

Verify Python 3.12, AWS CLI, and SAM CLI; activate a Python 3.12 environment;
install `.[analytics,verification]`; confirm the profile, account context, and
Region; and keep QuickSight disabled for the first deployment.

```bash
sam validate --template-file template.yaml --lint
sam build --template-file template.yaml
git tag v0.18-cp2-final-candidate
```

After explicit approval to upload artifacts and create a change set:

```bash
sam deploy \
  --stack-name <approved-stack-name> \
  --profile <approved-profile> \
  --region <approved-region> \
  --capabilities CAPABILITY_IAM \
  --resolve-s3 \
  --parameter-overrides \
      ProjectName=smart-campus \
      EnvironmentName=dev \
      EnableQuickSight=false \
      QuickSightNamespace= \
      QuickSightPrincipalName= \
      AlertEmailEndpoint= \
  --no-execute-changeset
```

Review every resource and IAM change. Execute the reviewed change set only
after separate deployment approval. Run integration verification only after
another approval. Commit sanitised evidence and the completed report, then
place `v0.18-cp2-final` on the final submission commit.

## Post-deployment verification

The verification command refuses all AWS and HTTP activity without the exact
confirmation flag:

```bash
python3.12 -m operations.verify_deployment \
  --confirm-aws-verification \
  --stack-name <approved-stack-name> \
  --profile <approved-profile> \
  --region <approved-region> \
  --project-version v0.16-quicksight-foundation \
  --evidence-report results/generated/performance/verify-run.json \
  --timeout-seconds 180 \
  --poll-interval-seconds 5
```

Omit `--project-version` to use the exact local Git tag when available, or the
short local commit. The success summary includes stack name, status,
CloudFormation timestamp, project version, QuickSight condition, verification
run ID, and Athena counts. Sensitive SDK responses and account identity are
not printed.

The optional evidence report contains the exact current local milestone tag,
stack metadata, measurement classifications, and observed API, S3, DynamoDB,
SNS-alert, and Athena timings. It adds no AWS operation.

Each run uses a collision-resistant `verify-` run ID. Synthetic device and
location identifiers also begin `verify-`; UUIDv5 event IDs are derived
deterministically from the run ID and event role. The tool submits one normal
and one controlled threshold-breach event. It never uses personal data.

The bounded workflow verifies:

- stack status, resources, parameters, and analytics outputs;
- conditional QuickSight resource presence;
- stable API rejection responses;
- two accepted environmental events;
- the two exact S3 archive objects;
- the newer DynamoDB state item;
- the alert Lambda success log written after SNS publication; and
- an allowlisted, date-filtered Athena count increase.

Resource names and the endpoint are discovered from the named stack. There
are no endpoint, SQL, bucket, table, topic, ARN, database, workgroup, or
result-location overrides. The tool does not directly call EventBridge,
Lambda Invoke, SNS Publish, S3 writes/deletes, DynamoDB writes/deletes, or
CloudFormation mutation APIs.

## Retained verification artifacts

The tool deliberately performs no cleanup:

- two `verify-`-identified event bodies remain in the existing S3 raw prefix;
- one `verify-` device state remains in DynamoDB;
- the SNS alert has no subscription added by this workflow;
- logs remain under the existing functions; and
- two Athena query results remain under the existing seven-day lifecycle.

This prevents accidental deletion of unrelated records. Cleanup requires a
separate review and explicit approval.

## Known limitations

- Readiness proves local structure and tests, not AWS service access.
- Post-deployment checks require externally granted operator permissions.
- CloudWatch logs are used as evidence that alert publication completed; no
  subscription delivery is tested.
- EventBridge target independence is inferred from independently observed S3,
  DynamoDB, and alert outcomes.
- Athena data visibility and CloudWatch logs are eventually consistent.
- Authentication, throttling, alarms, DLQs, production retention, and
  production deployment remain outside this milestone.

Final traceability, evidence, evaluation, demonstration, report, and
submission templates are under `docs/final/`. Files marked
`TEMPLATE-NOT-EVIDENCE` are not deployment proof.
