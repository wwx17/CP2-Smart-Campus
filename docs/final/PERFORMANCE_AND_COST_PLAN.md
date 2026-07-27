# Performance and Cost Evaluation Plan

## Performance

Run one warm-up and at least five measured verification runs against the same
stack, Region, client network, code tag, timeout, and polling interval. Ten
measured runs are preferred when budget permits.

Use `--evidence-report` on every confirmed verification command. Reports
contain the exact milestone tag and timings for normal/breach API responses,
first-observed S3 archive, DynamoDB state, alert success, and Athena query.
Polling-derived results must not claim precision below the polling interval.
Failures and timeouts remain in the evaluation narrative.

Aggregate successful reports with:

```bash
python3.12 -m evaluation.performance \
  results/generated/performance/verify-*.json \
  --output results/generated/performance-summary.json
```

Report count, minimum, median, maximum, p50, p90, p95, and p99 using linear
interpolation. Label client elapsed values `measured`, polling observations
`first-observed`, scenario projections `estimated`, and arithmetic results
`derived`.

## Cost

Workload counts reside in `evaluation/workload_scenarios.json`; prices do not.
Copy `evaluation/pricing.example.json` outside tracked source, enter current
numeric prices, and record the pricing date, approved Region, currency,
official AWS pricing links, billing dimensions, free-tier treatment, and
rounding assumptions.

Calculate:

```bash
python3.12 -m evaluation.cost \
  --scenarios evaluation/workload_scenarios.json \
  --pricing <reviewed-pricing-input.json> \
  --output results/generated/cost-summary.json
```

Evaluate low, medium, and high scenarios across API Gateway, Lambda,
EventBridge, S3, DynamoDB, SNS, Glue, Athena, and CloudWatch. Include
QuickSight only when enabled. Compare measured request/object/log sizes with
scenario assumptions, and explicitly list excluded taxes, data transfer,
free-tier credits, support plans, and price changes.
