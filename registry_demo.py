import asyncio

from mcp_manager import (
    create_tool_registry,
    close_servers,
    run_tool
)


async def main():

    servers = [
        "mcp_servers/indian_stock_market_mcp.py",
        "mcp_servers/college_mcp.py"
    ]

    clients, tool_registry = (
        await create_tool_registry(
            servers
        )
    )

    try:

        print("\nAvailable Tools")
        print("----------------")

        for tool_name in tool_registry:
            print(tool_name)

        result = await run_tool(
            tool_registry,
            "get_company_info",
            {"symbol": "TCS"}
        )

        print("\nTool Result:")
        print(result)

        result = await run_tool(
            tool_registry,
            "fee_defaulters",
            {"min_outstanding": 200, "limit": 20}
        )
        print("\nTool Result:")
        print(result)

    finally:

        await close_servers(
            clients
        )


if __name__ == "__main__":
    asyncio.run(main())

