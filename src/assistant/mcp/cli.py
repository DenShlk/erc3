"""CLI entry point for MCP server."""
import asyncio
import logging
import os
import sys

from erc3 import ERC3
from rich.logging import RichHandler

from src.assistant.api.client import AssistantClient
from src.assistant.mcp.server import create_mcp_server

from dotenv import load_dotenv


def main():
    load_dotenv()
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
    )
    # Get session_id and task_id from environment variables
    session_id = os.getenv("ERC3_SESSION_ID")
    task_id = os.getenv("ERC3_TASK_ID")
    
    if not session_id:
        print("Error: ERC3_SESSION_ID environment variable is required", file=sys.stderr)
        sys.exit(1)
    
    if not task_id:
        print("Error: ERC3_TASK_ID environment variable is required", file=sys.stderr)
        sys.exit(1)
    
    # Create ERC3 core instance
    core = ERC3()
    
    # Get session status to find the task
    status = core.session_status(session_id)
    
    # Find the task by task_id
    task = None
    for t in status.tasks:
        if t.task_id == task_id:
            task = t
            break
    
    if task is None:
        print(f"Error: Task {task_id} not found in session {session_id}", file=sys.stderr)
        sys.exit(1)
    
    # Get the ERC3 client for this task
    erc3_client = core.get_erc_client(task)
    
    # Create AssistantClient wrapper
    assistant_client = AssistantClient(erc3_client)
    
    # Get host and port from environment variables
    host = os.getenv("MCP_HOST", "127.0.0.1")
    port = int(os.getenv("MCP_PORT", "8000"))
    
    # Create MCP server
    mcp = create_mcp_server(assistant_client)
    
    print(f"Starting MCP server on http://{host}:{port}", file=sys.stderr)
    
    # Run the server (this will block)
    mcp.run(transport="http", host=host, port=port)


if __name__ == "__main__":
    main()

