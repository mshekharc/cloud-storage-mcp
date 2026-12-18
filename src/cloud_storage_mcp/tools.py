_PROVIDER_ENUM = ["mega", "box", "onedrive", "gdrive"]
PQ_UPLOAD = "Encrypt before upload (overrides CLOUD_STORAGE_PQ)"
PQ_DOWNLOAD = "Decrypt .age downloads (overrides CLOUD_STORAGE_PQ)"

TOOL_SPECS = [
    {
        "name": "storage_info",
        "description": "Get storage usage and quota for a cloud provider",
        "schema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": _PROVIDER_ENUM, "description": "Storage provider"},
            },
            "required": ["provider"],
        },
    },
    {
        "name": "storage_list",
        "description": "List files and folders in a cloud storage provider",
        "schema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": _PROVIDER_ENUM},
                "folder_path": {"type": "string", "description": "Folder to list (omit for root)"},
            },
            "required": ["provider"],
        },
    },
    {
        "name": "storage_search",
        "description": "Search for files or folders by name",
        "schema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": _PROVIDER_ENUM},
                "query": {"type": "string", "description": "Search term"},
            },
            "required": ["provider", "query"],
        },
    },
    {
        "name": "storage_upload",
        "description": "Upload a local file to a cloud storage provider",
        "schema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": _PROVIDER_ENUM},
                "local_path": {"type": "string", "description": "Absolute path to the local file"},
                "remote_folder": {"type": "string", "description": "Destination folder (omit for root)"},
                "encrypt": {"type": "boolean", "description": PQ_UPLOAD},
            },
            "required": ["provider", "local_path"],
        },
    },
    {
        "name": "storage_download",
        "description": "Download a file from a cloud storage provider",
        "schema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": _PROVIDER_ENUM},
                "file_name": {"type": "string", "description": "Name of the file to download"},
                "local_dest": {"type": "string", "description": "Local directory to save to (default: current dir)"},
                "encrypt": {"type": "boolean", "description": PQ_DOWNLOAD},
            },
            "required": ["provider", "file_name"],
        },
    },
    {
        "name": "storage_create_folder",
        "description": "Create a new folder in a cloud storage provider",
        "schema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": _PROVIDER_ENUM},
                "folder_name": {"type": "string", "description": "Name of the new folder"},
                "parent_folder": {"type": "string", "description": "Parent folder name (omit for root)"},
            },
            "required": ["provider", "folder_name"],
        },
    },
    {
        "name": "storage_delete",
        "description": "Delete a file or folder from a cloud storage provider",
        "schema": {
            "type": "object",
            "properties": {
                "provider": {"type": "string", "enum": _PROVIDER_ENUM},
                "file_name": {"type": "string", "description": "Name of the file or folder to delete"},
            },
            "required": ["provider", "file_name"],
        },
    },
]


def as_anthropic_tools() -> list[dict]:
    return [
        {"name": t["name"], "description": t["description"], "input_schema": t["schema"]}
        for t in TOOL_SPECS
    ]


def as_mcp_tools():
    from mcp import types
    return [
        types.Tool(name=t["name"], description=t["description"], inputSchema=t["schema"])
        for t in TOOL_SPECS
    ]
