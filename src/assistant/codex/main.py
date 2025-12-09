"""Main entry point for codex agent."""
import logging
import textwrap
from erc3 import ERC3

from dotenv import load_dotenv
from rich.logging import RichHandler
from src.assistant.codex.agent import CodexAgent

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
logger.info(f"Session has {len(status.tasks)} tasks")

# Create agent
agent = CodexAgent(core)

# Process tasks
for task in status.tasks:
    logger.info("=" * 40)
    logger.info(f"Processing task: {task.task_id} ({task.spec_id})")
    
    try:
        core.start_task(task)
        agent.run(task, session_id=res.session_id)
        result = core.complete_task(task)
        
        if result and result.eval:
            explain = textwrap.indent(result.eval.logs, "  ")
            logger.info(f"\nSCORE: {result.eval.score}\n{explain}\n")
    except Exception as e:
        logger.exception(f"Failed to process task {task.spec_id}: {e}")

core.submit_session(res.session_id)

