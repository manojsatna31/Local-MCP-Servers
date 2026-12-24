import sys

from fastmcp import Client
from fastmcp.client.transports import StdioTransport


async def connect(server):
    transport = StdioTransport(command=sys.executable, args=[str(server)])
    client = Client(transport)

    await client.__aenter__()

    info = client.server_info  # Implementation | None
    if info is None:
        # Shouldn't happen after __aenter__ for a FastMCP server,
        # but guard anyway so we get a useful message instead of AttributeError.
        await client.__aexit__(None, None, None)
        raise RuntimeError(
            f"Connected to {server} but server_info was not populated. "
            "Check the server's initialize/discover response."
        )

    print(f"Connected to: {server}  ({info.name} v{info.version})")
    return client, info.name


async def disconnect(client):
    await client.__aexit__(None, None, None)


async def discover_tools(client):
    return await client.list_tools()


async def discover_resources(client):
    return await client.list_resources()


async def discover_prompts(client):
    return await client.list_prompts()


async def execute_tool(client, tool_name, arguments=None):
    if arguments is None:
        arguments = {}
    return await client.call_tool(tool_name, arguments)
