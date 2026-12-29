import asyncio

from mcp_manager import close_servers, create_tool_registry
from fastmcp.client.client import CallToolResult  # for type hint only

# registry_demo.py — add this helper near the top


def show_result(result) -> None:
    """Print a CallToolResult in a readable way.

    - If `is_error` is True, shows the error text (markdown).
    - Otherwise shows the markdown content, and a short note about the
      structured content so you can see it exists without dumping the
      whole dict.
    """

    # FastMCP client always provides .content — a list of TextContent
    text_blocks = [c.text for c in result.content if hasattr(c, "text")]
    if text_blocks:
        print("\n".join(text_blocks))

    if result.is_error:
        print("\n[result is an error]")
        return

    # Structured content is available via .data (FastMCP convenience)
    # or .structured_content (raw dict)
    data = getattr(result, "data", None) or getattr(result, "structured_content", None)
    if data:
        keys = (
            ", ".join(sorted(data.keys()))
            if isinstance(data, dict)
            else type(data).__name__
        )
        print(f"\n_structured_content keys: {keys}_")


async def main():
    servers = [
        "mcp_servers/indian_stock_market_mcp.py",
        "mcp_servers/college_mcp.py",
        "mcp_servers/india_pincode_directory_mcp.py",
    ]

    (
        clients,
        tool_registry,
        resource_registry,
        prompt_registry,
    ) = await create_tool_registry(servers)

    try:
        print("\nAvailable Tools")
        print("----------------")
        for name, entry in tool_registry.items():
            t = entry["tool"]
            print(f"[{entry['server_name']}] {t.name} — {t.description}")

        print("\nValidating Resources")
        print("----------------")
        for name, entry in resource_registry.items():
            r = entry["resources"]
            print(f"[{entry['server_name']}] {r.name} → {r.uri}")

        print("\nValidating Prompts")
        print("----------------")
        for name, entry in prompt_registry.items():
            p = entry["prompts"]
            args = ", ".join(a.name for a in (p.arguments or []))
            print(f"[{entry['server_name']}] {name}({args})")

        print("==" * 50)

        result = await run_tool(tool_registry, "get_company_info", {"symbol": "TCS"})

        print("\nTool Result — get_company_info:")
        show_result(result)
        print("==" * 50)

        result = await run_tool(
            tool_registry, "fee_defaulters", {"min_outstanding": 200, "limit": 20}
        )
        print("\nTool Result — fee_defaulters:")
        show_result(result)
        print("==" * 50)

        result = await run_tool(
            tool_registry, "search_pincode_directory", {"query": "Thane"}
        )
        print("\nTool Result — search_pincode_directory:")
        show_result(result)
        print("==" * 50)

    finally:
        await close_servers(clients)


if __name__ == "__main__":
    asyncio.run(main())
