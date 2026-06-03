"""
Tear down the AgentCore Gateway demo infrastructure.
Run: uv run python backend/teardown_gateway.py
"""

import boto3
import json
import time

REGION = "us-east-1"
GATEWAY_NAME = "agent-tools-demo-gateway"
LAMBDA_NAME = "agent-tools-demo-tools"
LAMBDA_ROLE_NAME = "agent-tools-demo-lambda-role"
GATEWAY_ROLE_NAME = "agent-tools-demo-gateway-role"

iam = boto3.client("iam")
lambda_client = boto3.client("lambda", region_name=REGION)
agentcore = boto3.client("bedrock-agentcore-control", region_name=REGION)


def delete_gateway():
    print("  Deleting Gateway and targets...")
    resp = agentcore.list_gateways()
    for gw in resp.get("items", []):
        if gw["name"] == GATEWAY_NAME:
            gw_id = gw["gatewayId"]
            # Delete targets first
            targets = agentcore.list_gateway_targets(gatewayIdentifier=gw_id)
            for t in targets.get("items", []):
                print(f"    Deleting target: {t['name']}")
                agentcore.delete_gateway_target(gatewayIdentifier=gw_id, targetId=t["targetId"])
            # Wait for targets to be deleted
            for _ in range(30):
                remaining = agentcore.list_gateway_targets(gatewayIdentifier=gw_id)
                if not remaining.get("items"):
                    break
                time.sleep(2)
            print(f"    Deleting gateway: {gw['name']}")
            agentcore.delete_gateway(gatewayIdentifier=gw_id)
            print("  Gateway deleted.")
            return
    print("  No gateway found.")


def delete_lambda():
    print("  Deleting Lambda function...")
    try:
        lambda_client.delete_function(FunctionName=LAMBDA_NAME)
        print("  Lambda deleted.")
    except lambda_client.exceptions.ResourceNotFoundException:
        print("  Lambda not found.")


def delete_role(role_name):
    print(f"  Deleting IAM role: {role_name}...")
    try:
        # Detach managed policies
        policies = iam.list_attached_role_policies(RoleName=role_name)
        for p in policies.get("AttachedPolicies", []):
            iam.detach_role_policy(RoleName=role_name, PolicyArn=p["PolicyArn"])
        # Delete inline policies
        inline = iam.list_role_policies(RoleName=role_name)
        for name in inline.get("PolicyNames", []):
            iam.delete_role_policy(RoleName=role_name, PolicyName=name)
        iam.delete_role(RoleName=role_name)
        print(f"  Role {role_name} deleted.")
    except iam.exceptions.NoSuchEntityException:
        print(f"  Role {role_name} not found.")


def main():
    print("\n=== Tearing Down AgentCore Gateway Demo ===\n")
    delete_gateway()
    delete_lambda()
    delete_role(LAMBDA_ROLE_NAME)
    delete_role(GATEWAY_ROLE_NAME)
    print("\n=== Teardown Complete ===\n")


if __name__ == "__main__":
    main()
