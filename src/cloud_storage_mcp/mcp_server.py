import json
from mcp.server import Server
from mcp.server.stdio import stdio_server
from mcp import types
from .tools import as_mcp_tools
from .registry import get_provider

app = Server("cloud-storage-mcp")

_REQUIRED = {
    "storage_info":          ["provider"],
    "storage_list":          ["provider"],
    "storage_search":        ["provider", "query"],
    "storage_upload":        ["provider", "local_path"],
    "storage_download":      ["provider", "file_name"],
    "storage_create_folder": ["provider", "folder_name"],
    "storage_delete":        ["provider", "file_name"],
}

_DISPATCH = {
    "storage_info":          lambda p, a: p.get_storage_info(),
    "storage_list":          lambda p, a: p.list_files(a.get("folder_path")),
    "storage_search":        lambda p, a: p.search_files(a["query"]),
    "storage_upload":        lambda p, a: p.upload_file(a["local_path"], a.get("remote_folder")),
    "storage_download":      lambda p, a: p.download_file(a["file_name"], a.get("local_dest", ".")),
    "storage_create_folder": lambda p, a: p.create_folder(a["folder_name"], a.get("parent_folder")),
    # No interactive confirm — MCP is non-interactive; delete safety via Claude's UI confirmation.
    "storage_delete":        lambda p, a: p.delete_node(a["file_name"]),
}


@app.list_tools()
async def list_tools() -> list[types.Tool]:
    return as_mcp_tools()


@app.call_tool()
async def call_tool(name: str, arguments: dict) -> list[types.TextContent]:
    try:
        if name not in _DISPATCH:
            raise ValueError(f"Unknown tool: {name}")
        missing = [k for k in _REQUIRED.get(name, []) if k not in arguments]
        if missing:
            raise ValueError(f"Missing required arguments: {missing}")
        provider = get_provider(arguments["provider"])
        result = _DISPATCH[name](provider, arguments)
    except Exception as e:
        result = {"error": str(e)}
    return [types.TextContent(type="text", text=json.dumps(result, indent=2))]


async def main():
    async with stdio_server() as (read_stream, write_stream):
        await app.run(read_stream, write_stream, app.create_initialization_options())


def main_sync():
    import asyncio
    asyncio.run(main())


if __name__ == "__main__":
    main_sync()
