"""Unified cloud storage MCP server (stdio), built on the mcp 2.x ``MCPServer`` API.

Tool names, parameters and result format are unchanged from 0.1.x: every tool
returns its result as indented JSON text, and a failure inside a tool is
returned as ``{"error": "..."}`` rather than raised.
"""

import json
from typing import Annotated, Any, Callable, Literal

from mcp.server.mcpserver import MCPServer
from pydantic import Field

from .providers.base import StorageProvider, download, upload
from .registry import get_provider
from .tools import PQ_DOWNLOAD, PQ_UPLOAD

mcp = MCPServer("cloud-storage-mcp")
app = mcp  # backwards-compatible name used by 0.1.x

Provider = Literal["mega", "box", "onedrive", "gdrive"]


def _run(provider: str, fn: Callable[[StorageProvider], Any]) -> str:
    try:
        result = fn(get_provider(provider))
    except Exception as e:
        result = {"error": str(e)}
    return json.dumps(result, indent=2)


@mcp.tool(name="storage_info", description="Get storage usage and quota for a cloud provider",
          structured_output=False)
def storage_info(
    provider: Annotated[Provider, Field(description="Storage provider")],
) -> str:
    return _run(provider, lambda p: p.get_storage_info())


@mcp.tool(name="storage_list", description="List files and folders in a cloud storage provider",
          structured_output=False)
def storage_list(
    provider: Provider,
    folder_path: Annotated[str | None, Field(description="Folder to list (omit for root)")] = None,
) -> str:
    return _run(provider, lambda p: p.list_files(folder_path))


@mcp.tool(name="storage_search", description="Search for files or folders by name",
          structured_output=False)
def storage_search(
    provider: Provider,
    query: Annotated[str, Field(description="Search term")],
) -> str:
    return _run(provider, lambda p: p.search_files(query))


@mcp.tool(name="storage_upload", description="Upload a local file to a cloud storage provider",
          structured_output=False)
def storage_upload(
    provider: Provider,
    local_path: Annotated[str, Field(description="Absolute path to the local file")],
    remote_folder: Annotated[str | None, Field(description="Destination folder (omit for root)")] = None,
    encrypt: Annotated[bool | None, Field(description=PQ_UPLOAD)] = None,
) -> str:
    return _run(provider, lambda p: upload(p, local_path, remote_folder, encrypt))


@mcp.tool(name="storage_download", description="Download a file from a cloud storage provider",
          structured_output=False)
def storage_download(
    provider: Provider,
    file_name: Annotated[str, Field(description="Name of the file to download")],
    local_dest: Annotated[str, Field(description="Local directory to save to (default: current dir)")] = ".",
    encrypt: Annotated[bool | None, Field(description=PQ_DOWNLOAD)] = None,
) -> str:
    return _run(provider, lambda p: download(p, file_name, local_dest, encrypt))


@mcp.tool(name="storage_create_folder", description="Create a new folder in a cloud storage provider",
          structured_output=False)
def storage_create_folder(
    provider: Provider,
    folder_name: Annotated[str, Field(description="Name of the new folder")],
    parent_folder: Annotated[str | None, Field(description="Parent folder name (omit for root)")] = None,
) -> str:
    return _run(provider, lambda p: p.create_folder(folder_name, parent_folder))


@mcp.tool(name="storage_delete", description="Delete a file or folder from a cloud storage provider",
          structured_output=False)
def storage_delete(
    provider: Provider,
    file_name: Annotated[str, Field(description="Name of the file or folder to delete")],
) -> str:
    # No interactive confirm - MCP is non-interactive; delete safety via Claude's UI confirmation.
    return _run(provider, lambda p: p.delete_node(file_name))


async def main():
    await mcp.run_stdio_async()


def main_sync():
    import asyncio
    asyncio.run(main())


if __name__ == "__main__":
    main_sync()
