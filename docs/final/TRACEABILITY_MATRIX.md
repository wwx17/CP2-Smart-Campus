# CP2 Traceability Matrix

Status values must be `LOCAL`, `STRUCTURAL`, `SAM-VALIDATED`, `DEPLOYED`,
`MEASURED`, `ESTIMATED`, or `NOT-COLLECTED`.

| Requirement | Implementation | Tests | Required evidence | Final report section |
|---|---|---|---|---|
| Five synthetic sources | `simulator/` | Simulator schema/source/CLI unit tests | Test output and sample synthetic JSON | Implementation |
| HTTP ingestion | `src/ingestion/handler.py` | Handler and infrastructure tests | Valid response and malformed rejection | Implementation; Deployment |
| Event publication/routing | EventBridge adapter and five rules | Publisher and routing contract tests | Correlated publish log and consumer outcomes | Architecture; Testing |
| Environmental S3 archive | Archive Lambda and S3 adapter | Archive/S3/infrastructure tests | Exact key and unchanged JSON | Implementation; Deployment |
| Latest environmental state | State Lambda and DynamoDB adapter | State/adapter/infrastructure tests | `verify-` device state | Implementation; Deployment |
| Environmental alerts | Alert Lambda and SNS adapter | Alert/SNS/infrastructure tests | Alert success log and sanitised SNS metric | Security; Deployment |
| Glue/Athena analytics | Glue table, workgroup, approved CLI | Analytics structural and CLI tests | Table schema and date-filtered query | Analytics; Evaluation |
| QuickSight foundation | Conditional data source/dataset | QuickSight structural tests | Disabled condition or enabled resources | Analytics; Limitations |
| Least privilege/security | SAM policies and validation boundaries | Infrastructure policy tests | Change-set IAM review | Security |
| Deployment safety | `operations/check_readiness.py` | Readiness unit tests | Readiness report and SAM output | Deployment |
| End-to-end verification | `operations/verify_deployment.py` | Mocked verifier/adapter tests | Confirmed deployed run report | Testing; Deployment |
| Performance evaluation | `evaluation/performance.py` | Offline evaluation tests | Five or more measured run reports | Performance |
| Cost evaluation | `evaluation/cost.py` and scenarios | Offline cost tests | Dated Region-specific pricing input | Cost |
| Cleanup | Final runbook | Documentation review | Stack deletion and residual-resource checks | Limitations; Conclusion |
