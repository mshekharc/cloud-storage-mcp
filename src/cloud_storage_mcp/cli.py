import json
import sys
import click
import anthropic
from .tools import as_anthropic_tools
from .registry import get_provider
from .config import get_anthropic_key, PROVIDERS
from .pq import generate_keys
from .providers.base import download, upload

SYSTEM = (
    "You are a helpful assistant for managing cloud storage across multiple providers "
    "(Mega.nz, Box, OneDrive, Google Drive). Use the provided tools to list, search, upload, download, "
    "create folders, and delete files. Always ask which provider the user means if unclear. "
    "Always confirm before deleting anything."
)

_DISPATCH = {
    "storage_info":          lambda p, a: p.get_storage_info(),
    "storage_list":          lambda p, a: p.list_files(a.get("folder_path")),
    "storage_search":        lambda p, a: p.search_files(a["query"]),
    "storage_upload":        lambda p, a: upload(p, a["local_path"], a.get("remote_folder"), a.get("encrypt")),
    "storage_download":      lambda p, a: download(p, a["file_name"], a.get("local_dest", "."),
                                                   a.get("encrypt"), interactive=sys.stdin.isatty()),
    "storage_create_folder": lambda p, a: p.create_folder(a["folder_name"], a.get("parent_folder")),
    "storage_delete":        lambda p, a: _confirmed_delete(p, a["file_name"]),
}


def _confirmed_delete(provider, file_name: str):
    if not click.confirm(f"Delete '{file_name}'? This cannot be undone"):
        return {"cancelled": True}
    return provider.delete_node(file_name)


def _run_tool(name: str, args: dict):
    try:
        provider = get_provider(args["provider"])
        return _DISPATCH[name](provider, args)
    except Exception as e:
        return {"error": str(e)}


@click.group(invoke_without_command=True)
@click.option("--model", default="claude-sonnet-4-6", show_default=True,
              envvar="CLOUD_STORAGE_MODEL", help="Anthropic model to use")
@click.option("--provider", type=click.Choice(PROVIDERS), default=None,
              help="Pre-select a provider (can also specify per request)")
@click.pass_context
def chat(ctx, model: str, provider: str | None):
    """Claude-powered CLI for Mega, Box, OneDrive, and Google Drive."""
    if ctx.invoked_subcommand:
        return
    api_key = get_anthropic_key()
    client = anthropic.Anthropic(api_key=api_key)
    tools = as_anthropic_tools()
    messages = []

    provider_hint = f" [{provider}]" if provider else " [mega/box/onedrive/gdrive]"
    click.echo(f"Cloud Storage MCP — type 'exit' to quit{provider_hint}\n")

    while True:
        user_input = click.prompt("You").strip()
        if user_input.lower() in ("exit", "quit"):
            break

        if provider and not any(n in user_input.lower() for n in (*PROVIDERS, "google drive")):
            user_input = f"[Using provider: {provider}] {user_input}"

        messages.append({"role": "user", "content": user_input})

        while True:
            with client.messages.stream(
                model=model,
                max_tokens=4096,
                system=SYSTEM,
                tools=tools,
                messages=messages,
            ) as stream:
                for event in stream:
                    if hasattr(event, "type"):
                        if event.type == "content_block_delta" and hasattr(event.delta, "text"):
                            print(event.delta.text, end="", flush=True)
                final = stream.get_final_message()

            print()
            messages.append({"role": "assistant", "content": final.content})

            if final.stop_reason == "tool_use":
                tool_results = []
                for block in final.content:
                    if block.type == "tool_use":
                        click.echo(f"  [tool:{block.input.get('provider','?')}] {block.name}({json.dumps({k:v for k,v in block.input.items() if k != 'provider'})})")
                        result = _run_tool(block.name, block.input)
                        tool_results.append({
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": json.dumps(result),
                        })
                messages.append({"role": "user", "content": tool_results})
            else:
                break


@chat.command()
@click.option("--passphrase", is_flag=True, help="Protect the identity with a terminal passphrase.")
def keygen(passphrase: bool):
    """Generate a local post-quantum age key pair."""
    try:
        directory = generate_keys(passphrase)
    except (OSError, RuntimeError, ValueError) as exc:
        raise click.ClickException(str(exc)) from None
    click.echo(f"PQ keys saved in {directory}. Back up the identity before uploading files.")


if __name__ == "__main__":
    chat()
