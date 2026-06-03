"""
Demo 3b: Agent using AgentCore Gateway WITHOUT semantic search.

Loads ALL tools from the Gateway via tools/list, then hands them
all to the agent. Compare with Demo 4 which uses semantic search
to discover only the relevant tools.

Run: uv run python -m demos.demo_3b_gateway.agent_gateway_no_search

Requires: Gateway deployed via `uv run python backend/deploy_gateway.py`
"""

import json
import os
import time

from rich.console import Console
from rich.panel import Panel

from strands import Agent
from strands.tools.mcp import MCPClient
from mcp_proxy_for_aws.client import aws_iam_streamablehttp_client

console = Console()

CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "demo_4_gateway", "config.json")


def load_config():
    if not os.path.exists(CONFIG_PATH):
        console.print("[red]Gateway not deployed. Run: uv run python backend/deploy_gateway.py[/red]")
        raise SystemExit(1)
    with open(CONFIG_PATH) as f:
        return json.load(f)


def short_name(name: str) -> str:
    return name.split("___", 1)[-1] if "___" in name else name


def main():
    config = load_config()
    gateway_url = config["gateway_url"]
    question = (
        "What is the status of the latest invoice for alice@example.com? "
        "Give me the full details including amount, dates, and payment status."
    )

    console.print()
    console.print(Panel(
        "[bold]DEMO 3b: AgentCore Gateway — ALL Tools (No Semantic Search)[/bold]\n\n"
        f"Gateway: {gateway_url[:60]}...\n"
        f"Auth: AWS IAM (SigV4)\n"
        f"Backend: Lambda → DynamoDB (same data as Demo 1 & 2)\n\n"
        "The agent receives EVERY tool from the Gateway.\n"
        "Compare with Demo 4 which uses semantic search to narrow down.",
        title="Gateway Without Search",
        border_style="blue",
    ))

    mcp_client = MCPClient(lambda: aws_iam_streamablehttp_client(
        endpoint=gateway_url,
        aws_region=config["region"],
        aws_service="bedrock-agentcore",
    ))

    with mcp_client:
        # Step 1: List ALL tools from the gateway
        console.print("\n[bold cyan]Step 1: Loading all tools from Gateway[/bold cyan]")
        start = time.time()
        all_tools = mcp_client.list_tools_sync()
        list_time = time.time() - start

        console.print(f"  Loaded {len(all_tools)} tools in {list_time:.1f}s:")
        for t in all_tools:
            console.print(f"    - {short_name(t.tool_name)}")

        # Step 2: Run agent with ALL tools (no filtering)
        console.print(f"\n[bold cyan]Step 2: Running agent with all {len(all_tools)} tools[/bold cyan]")

        agent = Agent(
            model="us.anthropic.claude-sonnet-4-20250514-v1:0",
            tools=list(all_tools),
            system_prompt="You are an accounting assistant. Use the available tools to answer questions.",
        )

        exec_start = time.time()
        result = agent(question)
        exec_time = time.time() - exec_start

    console.print(Panel(
        f"[green]{result.message['content'][0]['text']}[/green]",
        title="Agent Response (via Gateway, all tools)",
    ))
    console.print(f"\n  Tool list:   [cyan]{list_time:.2f}s[/cyan]")
    console.print(f"  Execution:   [cyan]{exec_time:.2f}s[/cyan]")
    console.print(f"  Total:       [blue]{list_time + exec_time:.2f}s[/blue]")

    # Token usage from the model
    usage = result.metrics.accumulated_usage
    console.print(Panel("[bold blue]MODEL TOKEN USAGE[/bold blue]", expand=False))
    console.print(f"  Input tokens:  [blue]{usage.get('inputTokens', 0):,}[/blue]")
    console.print(f"  Output tokens: [blue]{usage.get('outputTokens', 0):,}[/blue]")
    console.print(f"  Total tokens:  [blue]{usage.get('totalTokens', 0):,}[/blue]")
    if usage.get("cacheReadInputTokens"):
        console.print(f"  Cache read:    [yellow]{usage['cacheReadInputTokens']:,}[/yellow]")
    if usage.get("cacheWriteInputTokens"):
        console.print(f"  Cache write:   [yellow]{usage['cacheWriteInputTokens']:,}[/yellow]")
    console.print()


if __name__ == "__main__":
    main()
