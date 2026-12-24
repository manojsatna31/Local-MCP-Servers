import asyncio

from mcp_manager import close_servers, create_tool_registry, run_tool


async def main():
    servers = [
        "mcp_servers/indian_stock_market_mcp.py",
        "mcp_servers/college_mcp.py",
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

        result = await run_tool(tool_registry, "get_company_info", {"symbol": "TCS"})

        print("\nTool Result:")
        print(result)

        result = await run_tool(
            tool_registry, "fee_defaulters", {"min_outstanding": 200, "limit": 20}
        )
        print("\nTool Result:")
        print(result)

    finally:
        await close_servers(clients)


if __name__ == "__main__":
    asyncio.run(main())
