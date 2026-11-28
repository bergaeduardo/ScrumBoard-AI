from prometheus_client import Counter

mcp_tool_calls_total = Counter(
    "mcp_tool_calls_total",
    "Total MCP tool calls by tool name",
    ["tool_name"],
)
