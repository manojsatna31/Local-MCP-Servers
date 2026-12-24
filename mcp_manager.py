from mcp_client import (
    connect,
    disconnect,
    discover_prompts,
    discover_resources,
    discover_tools,
    execute_tool,
)


async def create_tool_registry(servers):

    clients = []

    tool_registry = {}
    resource_registry = {}
    prompt_registry = {}

    for server in servers:
        client, server_name = await connect(server)

        clients.append(client)

        tools = await discover_tools(client)

        for tool in tools:
            tool_registry[tool.name] = {
                "server_name": server_name,
                "client": client,
                "tool": tool,
            }

        resources = await discover_resources(client)
        for resource in resources:
            resource_registry[resource.name] = {
                "server_name": server_name,
                "client": client,
                "resources": resource,
            }

        prompts = await discover_prompts(client)
        for prompt in prompts:
            prompt_registry[prompt.name] = {
                "server_name": server_name,
                "client": client,
                "prompts": prompt,
            }

    return clients, tool_registry, resource_registry, prompt_registry


async def close_servers(clients):

    for client in clients:
        await disconnect(client)


async def run_tool(tool_registry, tool_name, arguments):

    entry = tool_registry.get(tool_name)

    if entry is None:
        raise ValueError(f"Unknown tool: {tool_name}")

    return await execute_tool(entry["client"], tool_name, arguments)
