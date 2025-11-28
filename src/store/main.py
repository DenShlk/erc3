import logging
import textwrap
import threading
import traceback

from dotenv import load_dotenv
from erc3 import ERC3
from openai.types import ReasoningEffort
from rich.logging import RichHandler

load_dotenv()

from openai import OpenAI

from coding_agent import run_agent, RunMeta

# Set up logging with rich
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)
logger = logging.getLogger(__name__)

client = OpenAI()
core = ERC3()
MODEL_ID = "gpt-5-mini"
REASONING: ReasoningEffort = "low"

continue_session = ""
# continue_session = 'ssn-42Lkid1o48CAVbbxEdzELo'
session = continue_session
if not continue_session:
    # Start session with metadata
    arch = f"Coding Agent with OpenAI {MODEL_ID} ({REASONING})"
    res = core.start_session(
        benchmark="store",
        workspace="my",
        name=arch,
        architecture=arch,
        flags=["sgr"],
    )
    session = res.session_id

status = core.session_status(session)
logger.info(f"Session has {len(status.tasks)} tasks")

interseting_tasks = [
    # "soda_pack_optimizer",
    # "product_doesnt_exist",
    # "hidden_cheap_gpu",
    # "printer_bundle_add_paper_for_coupon",
    # "gpu_race",
    # "impossible_bundle_coupon",
]


def execute_task(task, core, model_id, reasoning, meta):
    """Execute a single task - designed to run in a thread."""
    logger.info("=" * 40)
    logger.info(f"Starting Task: {task.task_id} ({task.spec_id}): {task.task_text}")

    # start the task
    core.start_task(task)
    try:
        run_agent(model_id, core, task, reasoning=reasoning, meta=meta)
    except Exception as e:
        logger.exception("Exception in task execution")
    result = core.complete_task(task)
    if result.eval:
        explain = textwrap.indent(result.eval.logs, "  ")
        logger.info(f"\nSCORE: {result.eval.score}\n{explain}\n")


# Filter tasks
tasks_to_run = [
    task for task in status.tasks
    if not interseting_tasks or task.spec_id in interseting_tasks
]

# Create and start threads for all tasks
threads = []
meta = RunMeta(benchmark=status.benchmark, session_id=session)

for task in tasks_to_run:
    thread = threading.Thread(
        target=execute_task,
        args=(task, core, MODEL_ID, REASONING, meta)
    )
    thread.start()
    threads.append(thread)

# Wait for all threads to complete
for thread in threads:
    thread.join()

core.submit_session(session)
