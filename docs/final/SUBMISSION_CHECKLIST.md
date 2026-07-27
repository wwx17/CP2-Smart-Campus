# Final CP2 Submission Checklist

Unchecked items are incomplete. Do not mark deployment evidence complete from
local or structural tests.

## Testing

- [ ] Python 3.12 complete unit suite passes; record exact total and output.
- [ ] Python 3.12 complete infrastructure suite passes; record exact total.
- [ ] New evaluation tests pass.
- [ ] Test evidence is sanitised and indexed.

## Tooling and SAM

- [ ] Python 3.12 version recorded.
- [ ] AWS CLI version recorded.
- [ ] SAM CLI version recorded.
- [ ] Readiness report status is `ready`.
- [ ] `sam validate --template-file template.yaml --lint` passes.
- [ ] SAM build succeeds for the candidate tag.

## Deployment

- [ ] Approved profile, account context, and Region confirmed.
- [ ] First-deployment parameters keep QuickSight disabled.
- [ ] Change set reviewed with no unexpected IAM/resource changes.
- [ ] Deployment explicitly approved.
- [ ] Stack reaches a stable complete state.
- [ ] Post-deployment verification separately approved and passes.

## Evidence and screenshots

- [ ] API, EventBridge, S3, DynamoDB, SNS, Glue, Athena, CloudWatch evidence collected.
- [ ] QuickSight condition/status evidence collected appropriately.
- [ ] Architecture screenshots collected.
- [ ] All screenshots use the naming convention.
- [ ] Credentials, account IDs, subscriber data, and signed URLs are absent.
- [ ] Evidence manifest contains the current milestone tag and SHA-256 digests.

## Evaluation and report

- [ ] Warm-up and at least five measured runs completed.
- [ ] Performance report labels measurement classes correctly.
- [ ] Pricing date, Region, assumptions, and official sources recorded.
- [ ] Low, medium, and high cost reports completed.
- [ ] Traceability matrix completed.
- [ ] Final report contains every required section and evidence reference.
- [ ] Demonstration rehearsal lasts approximately 8–12 minutes.

## Repository and release

- [ ] Worktree reviewed and free of secrets/generated sensitive files.
- [ ] README and checklist match verified status.
- [ ] Candidate commit/tag identifies the deployed code.
- [ ] Sanitised evidence and final report committed.
- [ ] Final `v0.18-cp2-final` tag created on the submission commit.
- [ ] Final tag and commit IDs captured in evidence.
- [ ] Rollback/cleanup decision and remaining-charge risk documented.
