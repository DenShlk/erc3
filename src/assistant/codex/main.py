"""Main entry point for codex agent."""
import logging
import time
from erc3 import ERC3

from dotenv import load_dotenv
from rich.logging import RichHandler
from src.assistant.mcp.context import mcp_server

# Set up logging with rich
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)
logger = logging.getLogger(__name__)

load_dotenv()

core = ERC3()

# Start session with metadata
res = core.start_session(
    benchmark="erc3-dev",
    workspace="den",
    name="codex-agent",
    architecture="codex-agent",
    flags=[],
)

status = core.session_status(res.session_id)
print(f"Session has {len(status.tasks)} tasks")

# Get the first task
task = status.tasks[0]
core.start_task(task)
print(f"\nFirst task: {task.task_id} ({task.spec_id}): {task.task_text}")

# Start MCP server and wait for testing
print(f"\nStarting MCP server...")
with mcp_server(session_id=res.session_id, task_id=task.task_id) as server:
    print(f"MCP server running at {server.url}")
    print("Waiting 100 seconds for testing...")
    time.sleep(100)
    print("Shutting down MCP server...")

