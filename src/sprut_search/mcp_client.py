"""One-shot stdio MCP client for agents that call tools through a terminal."""

import asyncio
import json
import os
import shlex
import shutil
import sys

from .brief import OPERATIONS, brief_report


def example_commands(program, tool):
    example = tool.inputSchema["examples"][0]
    argv = [program, tool.name, json.dumps(example, ensure_ascii=False)]
    return {"example_argv": argv, "example_command": shlex.join(argv), "command_shell": "POSIX"}


def validation_message(tool, payload):
    # The SDK's validation text can quote an entire caller-supplied value or unexpected key.
    # Only expose expected names, accepted values and formats from the server's schema.
    from jsonschema import Draft202012Validator

    schema = tool.inputSchema
    error = next(Draft202012Validator(schema).iter_errors(payload), None)
    if error is None:
        return "The MCP server could not complete the operation."
    missing = [key for key in schema.get("required", []) if key not in payload]
    if missing:
        return "Missing required fields: " + ", ".join(missing)
    key = next(iter(error.path), None)
    if key in schema["properties"]:
        return f"Invalid {key}. Expected: " + json.dumps(schema["properties"][key], ensure_ascii=False)
    return "Unexpected fields. Accepted fields: " + ", ".join(schema["properties"])


async def dispatch(session, instructions, argv, program):
    tools = {tool.name: tool for tool in (await session.list_tools()).tools}
    brief = argv[:1] == ["--brief"]
    if brief:
        argv = argv[1:]
        if not argv or argv[0] not in OPERATIONS:
            return 1, {"status": "invalid_input", "error": "Choose an operation for --brief.",
                       "available_operations": list(OPERATIONS)}
    help_request = argv[:1] in (["help"], ["describe"], ["--help"], ["-h"])
    if not argv or (help_request and len(argv) == 1):
        # Include the argument names in the first response: an agent need not guess how to get help.
        signatures = {}
        for name, tool in tools.items():
            schema = tool.inputSchema
            required = schema.get("required", [])
            signatures[name] = {"required": required, "optional": [k for k in schema["properties"] if k not in required]}
        return 0, {"instructions": instructions, "tools": signatures,
                   "usage": "Pass the operation and a single JSON object as two arguments.",
                   "brief": "Use --brief before research, verify_claim or read_table for cited findings and gaps.",
                   "help": shlex.join([program, "help", "catalog"]),
                   **example_commands(program, tools["catalog"])}

    name = argv[1] if help_request else argv[0]
    if name not in tools:
        return 1, {"status": "invalid_input", "error": "Unknown MCP operation.",
                   "available_operations": list(tools), "help": shlex.join([program, "help"])}
    tool = tools[name]
    hint = {"help": shlex.join([program, "help", name]), **example_commands(program, tool)}
    if len(argv) > 2:
        return 1, {"status": "invalid_input", "error": "Pass the JSON object as one argument.", **hint}
    if help_request:
        return 0, {"operation": name, "description": tool.description, "input_schema": tool.inputSchema,
                   **example_commands(program, tool)}
    try:
        payload = json.loads(argv[1]) if len(argv) == 2 else {}
    except json.JSONDecodeError as exc:
        return 1, {"status": "invalid_input", "error": f"Invalid JSON at column {exc.colno}: {exc.msg}", **hint}
    if not isinstance(payload, dict):
        return 1, {"status": "invalid_input", "error": "Expected a JSON object.", **hint}

    reply = await session.call_tool(name, payload)
    if reply.isError:
        return 1, {"status": "tool_error", "error": validation_message(tool, payload), **hint}
    result = reply.structuredContent
    if brief and not isinstance(result, dict):
        return 1, {"status": "tool_error", "error": "The MCP server did not return a structured report.", **hint}
    if result is None:
        result = [block.model_dump(mode="json") for block in reply.content]
    if isinstance(result, dict) and result.get("status") == "invalid_input":
        result = dict(result, **hint)
        if name == "catalog":
            from .catalog import entries

            source = result.get("source")
            arguments = {"source": source} if source in entries() else {}
            result["source_help_argv"] = [program, "sources_status", json.dumps(arguments)]
            result["source_help"] = shlex.join(result["source_help_argv"])
    elif brief:
        if result.get("operation") != name or not result.get("status"):
            return 1, {"status": "tool_error", "error": "The MCP report does not identify this operation.", **hint}
        result = brief_report(result)
    return 0, result


async def run(argv, program):
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    # stdio_client forwards a limited platform environment. Explicitly preserve this package's
    # owner settings (including the offline ceiling) and the quota cache across invocations.
    env = {k: v for k, v in os.environ.items() if k.startswith("SPRUT_") or k == "XDG_CACHE_HOME"}
    params = StdioServerParameters(command=sys.executable, args=["-I", "-m", "sprut_search", "mcp", "--stdio"],
                                   env=env)
    async with stdio_client(params) as (incoming, outgoing):
        async with ClientSession(incoming, outgoing) as session:
            init = await session.initialize()
            return await dispatch(session, init.instructions, argv, program)


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    program = sys.argv[0]
    if os.path.basename(program) == "mcp_client.py":
        program = shutil.which("sprut-search-call", path=os.path.dirname(sys.executable)) or "sprut-search-call"
    try:
        code, result = asyncio.run(asyncio.wait_for(run(args, program), timeout=100))
    except ModuleNotFoundError as exc:
        if exc.name != "mcp":
            raise
        code, result = 1, {"status": "client_error", "error": "Install sprut-search with the [mcp] extra."}
    except asyncio.TimeoutError:
        code, result = 1, {"status": "client_error", "error": "The local MCP service timed out."}
    except KeyboardInterrupt:
        return 130
    print(json.dumps(result, ensure_ascii=False, allow_nan=False))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
