"""
Tear down DynamoDB tables for the presentation demos.
Run: uv run python backend/teardown_dynamodb.py
"""

import boto3

REGION = "us-east-1"
TABLE_PREFIX = "agent-tools-demo"

client = boto3.client("dynamodb", region_name=REGION)


def main():
    tables = [
        f"{TABLE_PREFIX}-customers",
        f"{TABLE_PREFIX}-invoices",
        f"{TABLE_PREFIX}-payments",
    ]
    print("\n=== Tearing down Demo Infrastructure ===\n")
    for name in tables:
        try:
            client.delete_table(TableName=name)
            print(f"  Deleting {name}...")
        except client.exceptions.ResourceNotFoundException:
            print(f"  {name} not found, skipping")
    print("\n=== Teardown complete! ===\n")


if __name__ == "__main__":
    main()
