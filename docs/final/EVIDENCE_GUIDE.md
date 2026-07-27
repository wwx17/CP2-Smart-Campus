# Final Evidence Guide

No template in this directory is deployment evidence. An item becomes evidence
only after an approved command or console observation, sanitisation review,
manifest entry, and SHA-256 digest.

## Evidence levels

1. **Local mocked tests** exercise Python logic using fakes and make no AWS
   claim.
2. **Structural infrastructure tests** inspect the parsed template but do not
   prove CloudFormation acceptance or deployment.
3. **SAM validation** proves the installed SAM/lint tooling accepted the local
   template version.
4. **Deployed integration verification** observes an approved isolated stack
   using the explicitly confirmed verifier.
5. **Measured performance evaluation** aggregates multiple successful deployed
   runs and labels polling-based timings as first-observed.

These levels must never be presented as interchangeable.

## Naming and manifest

Use:

```text
results/evidence/<YYYYMMDD>-<verify-run-id>/
YYYYMMDD-HHMMSSZ_<milestone>_<category>_<sequence>_<description>.<ext>
```

Categories are `01-local`, `02-tests`, `03-sam-cfn`, `04-api`,
`05-eventbridge`, `06-s3`, `07-dynamodb`, `08-sns`, `09-analytics`,
`10-quicksight`, `11-cloudwatch`, `12-performance`, `13-cost`,
`14-architecture`, and `15-git`.

Every manifest must include the exact current milestone tag, UTC capture time,
requirement, command or console source, `verify-` run ID where relevant,
sanitisation status, collector, notes, and SHA-256 digest.

Create a tag-bound empty draft locally:

```bash
python3.12 -m evaluation.evidence \
  --output results/generated/evidence-manifest.json
```

The generator requires an exact local Git tag and labels the empty output
`DRAFT-NOT-EVIDENCE`.

## Required evidence

- Tool versions, readiness JSON, complete test output, and SAM validation.
- Reviewed CloudFormation change set and successful stack status.
- Valid API response and malformed request rejection.
- Correlated ingestion/EventBridge and three consumer outcomes.
- Unchanged S3 event, latest DynamoDB state, and successful alert publish log.
- Glue table schema, partition projection, Athena query/result statistics.
- QuickSight condition/resource status only when applicable.
- Sanitised CloudWatch logs and architecture views.
- Candidate commit, final evidence commit, and final milestone tag.

Never capture credentials, account IDs, authorization headers, signed URLs,
subscriber addresses, phone numbers, complete environment variables, or
unrelated resources. Store raw sensitive captures outside Git; commit only
reviewed and sanitised evidence.
