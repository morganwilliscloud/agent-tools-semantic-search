"""
Demo 4: Agent using AgentCore Gateway with semantic tool discovery.

Flow:
  1. Connect to Gateway via MCP
  2. Call x_amz_bedrock_agentcore_search to discover relevant tools
  3. Build agent with ONLY those tools (never calls tools/list)
  4. Run the query

Run: uv run python -m demos.demo_4_gateway.agent_gateway

Requires: Gateway deployed via `uv run python backend/deploy_gateway.py`
"""

import json
import os
import time

from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich import box

from strands import Agent
from strands.tools.mcp import MCPClient
from strands.tools.mcp.mcp_agent_tool import MCPAgentTool
from mcp.types import Tool as MCPTool
from mcp_proxy_for_aws.client import aws_iam_streamablehttp_client

console = Console()

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "config.json")


def load_config():
    if not os.path.exists(CONFIG_PATH):
        console.print("[red]Gateway not deployed. Run: uv run python backend/deploy_gateway.py[/red]")
        raise SystemExit(1)
    with open(CONFIG_PATH) as f:
        return json.load(f)


def discover_tools(mcp_client, query: str, top_n: int = 5) -> list[MCPAgentTool]:
    """Call semantic search and return MCPAgentTool wrappers for discovered tools."""
    result = mcp_client.call_tool_sync(
        tool_use_id="search",
        name="x_amz_bedrock_agentcore_search",
        arguments={"query": query},
    )

    # structuredContent.tools has the full schemas
    tool_schemas = result.get("structuredContent", {}).get("tools", [])

    tools = []
    for tool_schema in tool_schemas[:top_n]:
        mcp_tool = MCPTool(
            name=tool_schema["name"],
            description=tool_schema.get("description", ""),
            inputSchema=tool_schema.get("inputSchema", {"type": "object", "properties": {}}),
        )
        tools.append(MCPAgentTool(mcp_tool, mcp_client))
    return tools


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
        "[bold]DEMO 4: AgentCore Gateway + Semantic Tool Search[/bold]\n\n"
        f"Gateway: {gateway_url[:60]}...\n"
        f"Auth: AWS IAM (SigV4)\n"
        f"Backend: Lambda → DynamoDB (same data as Demo 1 & 2)",
        title="AgentCore Gateway Demo",
        border_style="magenta",
    ))

    mcp_client = MCPClient(lambda: aws_iam_streamablehttp_client(
        endpoint=gateway_url,
        aws_region=config["region"],
        aws_service="bedrock-agentcore",
    ))

    with mcp_client:
        # Step 1: Discover tools via semantic search
        console.print("\n[bold cyan]Step 1: Semantic tool discovery[/bold cyan]")
        start = time.time()
        tools = discover_tools(mcp_client, question)
        search_time = time.time() - start

        if not tools:
            console.print("[red]No tools discovered. Check Gateway deployment.[/red]")
            return

        console.print(f"  Found {len(tools)} tools in {search_time:.1f}s:")
        for t in tools:
            console.print(f"    - {short_name(t.tool_name)}")

        # Step 2: Run agent with only discovered tools
        console.print(f"\n[bold cyan]Step 2: Running agent with {len(tools)} tools[/bold cyan]")

        agent = Agent(
            model="us.anthropic.claude-sonnet-4-20250514-v1:0",
            tools=tools,
            system_prompt="You are an accounting assistant. Use the available tools to answer questions.",
        )

        exec_start = time.time()
        result = agent(question)
        exec_time = time.time() - exec_start

    console.print(Panel(
        f"[green]{result.message['content'][0]['text']}[/green]",
        title="Agent Response (via Gateway)",
    ))
    console.print(f"\n  Discovery:   [cyan]{search_time:.2f}s[/cyan]")
    console.print(f"  Execution:   [cyan]{exec_time:.2f}s[/cyan]")
    console.print(f"  Total:       [magenta]{search_time + exec_time:.2f}s[/magenta]")

    # Token usage from the model
    usage = result.metrics.accumulated_usage
    console.print(Panel("[bold magenta]MODEL TOKEN USAGE[/bold magenta]", expand=False))
    console.print(f"  Input tokens:  [magenta]{usage.get('inputTokens', 0):,}[/magenta]")
    console.print(f"  Output tokens: [magenta]{usage.get('outputTokens', 0):,}[/magenta]")
    console.print(f"  Total tokens:  [magenta]{usage.get('totalTokens', 0):,}[/magenta]")
    if usage.get("cacheReadInputTokens"):
        console.print(f"  Cache read:    [yellow]{usage['cacheReadInputTokens']:,}[/yellow]")
    if usage.get("cacheWriteInputTokens"):
        console.print(f"  Cache write:   [yellow]{usage['cacheWriteInputTokens']:,}[/yellow]")
    console.print()


if __name__ == "__main__":
    main()
