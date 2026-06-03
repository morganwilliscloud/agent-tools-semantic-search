"""
Deploy AgentCore Gateway with Lambda tools and semantic search.

Creates:
  1. IAM role for Lambda (DynamoDB access)
  2. IAM role for Gateway (Lambda invoke)
  3. Lambda function with all accounting + filler tools
  4. AgentCore Gateway with IAM auth + semantic search
  5. Lambda target attached to Gateway

Run: uv run python backend/deploy_gateway.py
Teardown: uv run python backend/teardown_gateway.py
"""

import boto3
import json
import time
import zipfile
import io
import os

REGION = "us-east-1"
ACCOUNT_ID = boto3.client("sts").get_caller_identity()["Account"]
GATEWAY_NAME = "agent-tools-demo-gateway"
LAMBDA_NAME = "agent-tools-demo-tools"
LAMBDA_ROLE_NAME = "agent-tools-demo-lambda-role"
GATEWAY_ROLE_NAME = "agent-tools-demo-gateway-role"

iam = boto3.client("iam")
lambda_client = boto3.client("lambda", region_name=REGION)
agentcore = boto3.client("bedrock-agentcore-control", region_name=REGION)


# --- Tool schemas for Gateway ---

TOOL_SCHEMAS = [
    # Accounting tools (the good ones)
    {
        "name": "get_latest_invoice_status",
        "description": "Get the status of a customer's most recent invoice. Returns customer info, invoice details, amount, dates, and payment status in one call.",
        "inputSchema": {
            "type": "object",
            "properties": {"email": {"type": "string", "description": "Customer email address"}},
            "required": ["email"],
        },
    },
    {
        "name": "find_overdue_invoices",
        "description": "Find all overdue invoices for a customer. Returns count, total amount owed, and list of overdue invoices with due dates.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "email": {"type": "string", "description": "Customer email address"},
                "limit": {"type": "integer", "description": "Maximum invoices to return (default 10)"},
            },
            "required": ["email"],
        },
    },
    {
        "name": "generate_invoice_report",
        "description": "Generate a summary report of invoices for a customer, optionally filtered by status (draft, sent, paid, overdue).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "email": {"type": "string", "description": "Customer email address"},
                "status": {"type": "string", "description": "Filter: all, draft, sent, paid, or overdue (default: all)"},
            },
            "required": ["email"],
        },
    },
    {
        "name": "track_payment",
        "description": "Track payment status for a specific invoice. Returns payment date, amount, and method if paid.",
        "inputSchema": {
            "type": "object",
            "properties": {"invoice_id": {"type": "string", "description": "Invoice ID (e.g. INV-ALICE-9999)"}},
            "required": ["invoice_id"],
        },
    },
    {
        "name": "search_invoices_by_amount",
        "description": "Search invoices by amount range for a customer, with optional status filter.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "email": {"type": "string", "description": "Customer email address"},
                "min_amount": {"type": "number", "description": "Minimum amount (default 0)"},
                "max_amount": {"type": "number", "description": "Maximum amount (default unlimited)"},
                "status": {"type": "string", "description": "Filter: all, draft, sent, paid, or overdue (default: all)"},
            },
            "required": ["email"],
        },
    },
    # Filler tools — other departments
    {
        "name": "list_employees",
        "description": "List all employees in the company directory with name, department, and role.",
        "inputSchema": {
            "type": "object",
            "properties": {"department": {"type": "string", "description": "Filter by department name"}},
        },
    },
    {
        "name": "get_employee_profile",
        "description": "Get detailed profile for an employee including contact info, manager, and start date.",
        "inputSchema": {
            "type": "object",
            "properties": {"employee_id": {"type": "string", "description": "Employee ID"}},
            "required": ["employee_id"],
        },
    },
    {
        "name": "submit_leave_request",
        "description": "Submit a vacation or sick leave request for an employee.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "employee_id": {"type": "string"},
                "start_date": {"type": "string"},
                "end_date": {"type": "string"},
                "leave_type": {"type": "string", "description": "vacation, sick, or personal"},
            },
            "required": ["employee_id", "start_date", "end_date", "leave_type"],
        },
    },
    {
        "name": "book_meeting_room",
        "description": "Book a meeting room in the office for a specific date and time.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "room_name": {"type": "string"},
                "date": {"type": "string"},
                "start_time": {"type": "string"},
                "duration_minutes": {"type": "integer"},
            },
            "required": ["room_name", "date", "start_time"],
        },
    },
    {
        "name": "get_office_capacity",
        "description": "Check current office occupancy and available desk capacity by floor.",
        "inputSchema": {
            "type": "object",
            "properties": {"floor": {"type": "integer", "description": "Floor number (optional)"}},
        },
    },
    {
        "name": "submit_it_ticket",
        "description": "Submit an IT support ticket for hardware, software, or network issues.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "description": {"type": "string"},
                "priority": {"type": "string", "description": "low, medium, high, critical"},
            },
            "required": ["title", "description"],
        },
    },
    {
        "name": "check_ticket_status",
        "description": "Check the status of an existing IT support ticket.",
        "inputSchema": {
            "type": "object",
            "properties": {"ticket_id": {"type": "string"}},
            "required": ["ticket_id"],
        },
    },
    {
        "name": "get_project_timeline",
        "description": "Get the timeline, milestones, and current status of a project.",
        "inputSchema": {
            "type": "object",
            "properties": {"project_id": {"type": "string"}},
            "required": ["project_id"],
        },
    },
    {
        "name": "list_active_projects",
        "description": "List all active projects with status, owner, and deadline.",
        "inputSchema": {
            "type": "object",
            "properties": {"department": {"type": "string", "description": "Filter by department"}},
        },
    },
    {
        "name": "get_budget_summary",
        "description": "Get budget summary for a department including allocated, spent, and remaining amounts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "department": {"type": "string"},
                "fiscal_year": {"type": "string"},
            },
            "required": ["department"],
        },
    },
]


def create_lambda_role():
    """Create IAM role for Lambda with DynamoDB access."""
    print("  Creating Lambda execution role...")

    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "lambda.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }],
    }

    try:
        resp = iam.create_role(
            RoleName=LAMBDA_ROLE_NAME,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="Lambda role for agent-tools-demo accounting tools",
        )
        role_arn = resp["Role"]["Arn"]
    except iam.exceptions.EntityAlreadyExistsException:
        role_arn = f"arn:aws:iam::{ACCOUNT_ID}:role/{LAMBDA_ROLE_NAME}"
        print(f"  Role already exists: {role_arn}")

    # Attach policies
    for policy_arn in [
        "arn:aws:iam::aws:policy/service-role/AWSLambdaBasicExecutionRole",
        "arn:aws:iam::aws:policy/AmazonDynamoDBReadOnlyAccess",
    ]:
        iam.attach_role_policy(RoleName=LAMBDA_ROLE_NAME, PolicyArn=policy_arn)

    print(f"  Lambda role: {role_arn}")
    return role_arn


def create_gateway_role():
    """Create IAM role for AgentCore Gateway."""
    print("  Creating Gateway service role...")

    trust_policy = {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Principal": {"Service": "bedrock-agentcore.amazonaws.com"},
            "Action": "sts:AssumeRole",
        }],
    }

    try:
        resp = iam.create_role(
            RoleName=GATEWAY_ROLE_NAME,
            AssumeRolePolicyDocument=json.dumps(trust_policy),
            Description="Gateway service role for agent-tools-demo",
        )
        role_arn = resp["Role"]["Arn"]
    except iam.exceptions.EntityAlreadyExistsException:
        role_arn = f"arn:aws:iam::{ACCOUNT_ID}:role/{GATEWAY_ROLE_NAME}"
        print(f"  Role already exists: {role_arn}")

    # Gateway needs to invoke our Lambda
    inline_policy = {
        "Version": "2012-10-17",
        "Statement": [{
            "Effect": "Allow",
            "Action": "lambda:InvokeFunction",
            "Resource": f"arn:aws:lambda:{REGION}:{ACCOUNT_ID}:function:{LAMBDA_NAME}",
        }],
    }
    iam.put_role_policy(
        RoleName=GATEWAY_ROLE_NAME,
        PolicyName="InvokeLambdaTools",
        PolicyDocument=json.dumps(inline_policy),
    )

    print(f"  Gateway role: {role_arn}")
    return role_arn


def create_lambda_zip():
    """Package the Lambda function into a zip."""
    zip_buffer = io.BytesIO()
    with zipfile.ZipFile(zip_buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        lambda_path = os.path.join(os.path.dirname(__file__), "lambda_function.py")
        zf.write(lambda_path, "lambda_function.py")
    zip_buffer.seek(0)
    return zip_buffer.read()


def deploy_lambda(role_arn):
    """Deploy or update the Lambda function."""
    print("  Deploying Lambda function...")
    zip_bytes = create_lambda_zip()

    try:
        resp = lambda_client.create_function(
            FunctionName=LAMBDA_NAME,
            Runtime="python3.12",
            Role=role_arn,
            Handler="lambda_function.lambda_handler",
            Code={"ZipFile": zip_bytes},
            Timeout=30,
            MemorySize=256,
            Environment={"Variables": {"DEMO_REGION": REGION}},
        )
        print(f"  Lambda created: {resp['FunctionArn']}")
        return resp["FunctionArn"]
    except lambda_client.exceptions.ResourceConflictException:
        # Update existing
        lambda_client.update_function_code(
            FunctionName=LAMBDA_NAME,
            ZipFile=zip_bytes,
        )
        resp = lambda_client.get_function(FunctionName=LAMBDA_NAME)
        arn = resp["Configuration"]["FunctionArn"]
        print(f"  Lambda updated: {arn}")
        return arn


def find_existing_gateway():
    """Check if our gateway already exists."""
    resp = agentcore.list_gateways()
    for gw in resp.get("items", []):
        if gw["name"] == GATEWAY_NAME:
            return gw["gatewayId"]
    return None


def create_gateway(role_arn):
    """Create AgentCore Gateway with IAM auth and semantic search."""
    print("  Creating AgentCore Gateway...")

    existing = find_existing_gateway()
    if existing:
        gw = agentcore.get_gateway(gatewayIdentifier=existing)
        print(f"  Gateway already exists: {existing}")
        print(f"  URL: {gw['gatewayUrl']}")
        return existing, gw["gatewayUrl"]

    resp = agentcore.create_gateway(
        name=GATEWAY_NAME,
        description="Demo: Accounting tools + filler tools for semantic search demo",
        roleArn=role_arn,
        protocolType="MCP",
        authorizerType="AWS_IAM",
        protocolConfiguration={
            "mcp": {
                "searchType": "SEMANTIC",
                "supportedVersions": ["2025-03-26"],
            }
        },
    )

    gateway_id = resp["gatewayId"]
    gateway_url = resp.get("gatewayUrl", "")
    print(f"  Gateway created: {gateway_id}")
    print(f"  URL: {gateway_url}")

    # Wait for READY
    print("  Waiting for gateway to be READY...")
    for _ in range(60):
        gw = agentcore.get_gateway(gatewayIdentifier=gateway_id)
        status = gw["status"]
        if status == "READY":
            gateway_url = gw["gatewayUrl"]
            print(f"  Gateway READY: {gateway_url}")
            return gateway_id, gateway_url
        if status in ("FAILED", "DELETE_FAILED"):
            raise RuntimeError(f"Gateway failed: {status}")
        time.sleep(5)

    raise TimeoutError("Gateway did not become READY in 5 minutes")


def attach_lambda_target(gateway_id, lambda_arn):
    """Attach Lambda function as a target with all tool schemas."""
    print("  Attaching Lambda target with tool schemas...")

    target_name = "accounting-and-company-tools"

    # Check if target exists
    try:
        existing = agentcore.list_gateway_targets(gatewayIdentifier=gateway_id)
        for t in existing.get("items", []):
            if t["name"] == target_name:
                print(f"  Target already exists: {t['targetId']}")
                return t["targetId"]
    except Exception:
        pass

    target_config = {
        "mcp": {
            "lambda": {
                "lambdaArn": lambda_arn,
                "toolSchema": {
                    "inlinePayload": TOOL_SCHEMAS,
                },
            },
        },
    }

    resp = agentcore.create_gateway_target(
        gatewayIdentifier=gateway_id,
        name=target_name,
        description="Accounting, HR, IT, and facilities tools backed by Lambda",
        targetConfiguration=target_config,
        credentialProviderConfigurations=[
            {"credentialProviderType": "GATEWAY_IAM_ROLE"}
        ],
    )

    target_id = resp["targetId"]
    print(f"  Target created: {target_id}")

    # Wait for target to be READY
    print("  Waiting for target to be READY...")
    for _ in range(60):
        t = agentcore.get_gateway_target(
            gatewayIdentifier=gateway_id,
            targetId=target_id,
        )
        status = t["status"]
        if status == "READY":
            print("  Target READY")
            return target_id
        if status == "FAILED":
            raise RuntimeError(f"Target failed: {t}")
        time.sleep(5)

    raise TimeoutError("Target did not become READY in 5 minutes")


def save_config(gateway_id, gateway_url, lambda_arn):
    """Save deployment config for the demo scripts."""
    config = {
        "gateway_id": gateway_id,
        "gateway_url": gateway_url,
        "lambda_arn": lambda_arn,
        "region": REGION,
        "account_id": ACCOUNT_ID,
    }
    config_path = os.path.join(os.path.dirname(__file__), "..", "demos", "demo_4_gateway", "config.json")
    os.makedirs(os.path.dirname(config_path), exist_ok=True)
    with open(config_path, "w") as f:
        json.dump(config, f, indent=2)
    print(f"  Config saved to {config_path}")


def main():
    print("\n=== Deploying AgentCore Gateway Demo ===\n")

    print("[1/5] Creating IAM roles...")
    lambda_role_arn = create_lambda_role()
    gateway_role_arn = create_gateway_role()
    # IAM roles need a moment to propagate
    print("  Waiting for IAM propagation...")
    time.sleep(10)

    print("\n[2/5] Deploying Lambda function...")
    lambda_arn = deploy_lambda(lambda_role_arn)

    print("\n[3/5] Creating AgentCore Gateway...")
    gateway_id, gateway_url = create_gateway(gateway_role_arn)

    print("\n[4/5] Attaching Lambda target...")
    attach_lambda_target(gateway_id, lambda_arn)

    print("\n[5/5] Saving config...")
    save_config(gateway_id, gateway_url, lambda_arn)

    print("\n=== Deployment Complete! ===\n")
    print(f"Gateway URL: {gateway_url}")
    print(f"Tools: {len(TOOL_SCHEMAS)} ({5} accounting + {len(TOOL_SCHEMAS) - 5} filler)")
    print(f"Auth: AWS IAM (SigV4)")
    print(f"Semantic search: ENABLED")
    print(f"\nTo test:")
    print(f"  uv run python -m demos.demo_4_gateway.agent_gateway")
    print(f"\nTo tear down:")
    print(f"  uv run python backend/teardown_gateway.py")


if __name__ == "__main__":
    main()
