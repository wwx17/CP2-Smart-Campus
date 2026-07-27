# AWS Infrastructure Foundation

This directory documents the AWS SAM and CloudFormation boundary for the Smart Campus project. The current foundation is intentionally resource-free: `template.yaml` contains an empty `Resources` mapping, no stack has been deployed, and no AWS API is called by this repository.

## Layout

```text
template.yaml
    Root SAM/CloudFormation entry point.

infrastructure/
├── README.md
└── environments/
    └── dev.example.json
        Non-secret development parameter example.
```

Future features may add `policies/` for reviewed least-privilege policy fragments and `events/` for local SAM event fixtures, but those directories must not be created until a feature needs them.

## Configuration Boundary

The tracked environment example contains only `ProjectName` and `EnvironmentName`. It must never contain credentials, account IDs, profile names, passwords, private keys, authenticated URLs, notification destinations, or AWS-generated physical resource names.

Authentication and Region selection belong outside the repository. Use an AWS CLI profile, IAM role, or another approved short-lived credential mechanism. Relevant local settings may include `AWS_PROFILE`, `AWS_REGION`, and `AWS_DEFAULT_REGION`; do not commit their values.

Local SAM deployment settings may eventually be generated in `samconfig.toml`. Both `samconfig.toml` and `.aws-sam/` are ignored by Git.

## Local Validation

Run the dependency-free structural tests:

```bash
python3.12 -m unittest discover \
  -s tests/infrastructure \
  -p "test_*.py"
```

The template is written using JSON syntax, which is valid YAML and accepted as a CloudFormation template representation. This lets the tests parse the document with Python's standard library and validate mappings rather than whitespace or a particular spelling of an empty mapping.

If AWS SAM CLI is installed, also run:

```bash
sam validate --template-file template.yaml --lint
```

Some SAM or CloudFormation validation paths may reject a template containing zero resources. If that occurs, record the result. Do not add a placeholder Lambda function, IAM role, API, or other resource merely to satisfy tooling.

The simulator regression suite remains independent:

```bash
python3.12 -m unittest discover -s tests/unit -p "test_*.py"
```

## Future Build and Deployment Workflow

The following workflow is documentation for a future, separately approved resource feature. It has not been executed for this foundation:

1. Confirm the intended non-production AWS account and Region outside the repository.
2. Authenticate with short-lived credentials.
3. Run simulator and infrastructure tests.
4. Run `sam validate --template-file template.yaml --lint`.
5. Run `sam build --template-file template.yaml`.
6. Review the generated template and CloudFormation change set.
7. Run `sam deploy --guided` only after explicit approval.
8. Run isolated integration tests.
9. Remove the temporary stack with `sam delete`.
10. Verify that the stack and temporary artifacts are gone.

No build, deployment, stack creation, integration test, or deletion is applicable while `Resources` remains empty.

## Troubleshooting

- **SAM CLI is missing:** install it using the official AWS instructions before a resource-bearing feature requires validation. Structural tests do not require it.
- **Zero-resource validation fails:** retain the empty template and report the validator result. Placeholder resources are prohibited.
- **Credential errors:** verify the selected profile or role outside the repository. Never place credentials in parameter files.
- **Region errors:** select the intended development Region outside the repository; do not hard-code it in source files.
- **Unexpected generated files:** confirm `.aws-sam/` and `samconfig.toml` remain ignored before committing.
