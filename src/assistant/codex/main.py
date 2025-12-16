"""Main entry point for codex agent."""
import logging
import textwrap
from concurrent.futures import ThreadPoolExecutor, as_completed
from erc3 import ERC3, TaskInfo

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

# MODEL = "gpt-5-nano"
MODEL = "gpt-5.1-codex-mini"
REASONING_EFFORT = "medium"

core = ERC3()

# Start session with metadata
res = core.start_session(
    benchmark="erc3-prod",
    workspace="den",
    name=f"codex-agent-{MODEL}-{REASONING_EFFORT}",
    architecture=f"codex-agent-{MODEL}-{REASONING_EFFORT}",
    flags=["compete_accuracy"],
)

status = core.session_status(res.session_id)
logger.info(f"Session has {len(status.tasks)} tasks")

# Create agent
agent = CodexAgent(core, model=MODEL, reasoning_effort=REASONING_EFFORT)


def execute_task(task: TaskInfo, session_id: str) -> None:
    """Execute a single task - designed to run in a thread pool."""
    logger.info("=" * 40)
    logger.info(f"Processing task: {task.task_id} ({task.spec_id})")
    
    try:
        core.start_task(task)
        agent.run(task, session_id=session_id)
        result = core.complete_task(task)
        
        if result and result.eval:
            explain = textwrap.indent(result.eval.logs, "  ")
            logger.info(f"\nSCORE: {result.eval.score}\n{explain}\n")
    except Exception as e:
        logger.exception(f"Failed to process task {task.spec_id}: {e}")


# Process tasks in parallel with 10 workers
with ThreadPoolExecutor(max_workers=3) as executor:
    future_to_task = {
        executor.submit(execute_task, task, res.session_id): task 
        for task in status.tasks
    }
    
    for future in as_completed(future_to_task):
        task = future_to_task[future]
        try:
            future.result()
        except Exception as e:
            logger.exception(f"Task {task.spec_id} generated an exception: {e}")

core.submit_session(res.session_id)

