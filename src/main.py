import textwrap
import threading
import traceback

from dotenv import load_dotenv
from erc3 import ERC3
from openai.types import ReasoningEffort

load_dotenv()

from openai import OpenAI

from store_agent import run_agent, RunMeta

client = OpenAI()
core = ERC3()
MODEL_ID = "gpt-5-mini"
REASONING: ReasoningEffort = "low"

# continue_session = 'ssn-42JoB2cetrcanxs5mbjBeH'
continue_session = ""
session = continue_session
if not continue_session:
    # Start session with metadata
    res = core.start_session(
        benchmark="store",
        workspace="my",
        name="Simple SGR Agent",
        architecture=f"NextStep SGR Agent with OpenAI {MODEL_ID} ({REASONING})",
        flags=["sgr"],
    )
    session = res.session_id

status = core.session_status(session)
print(f"Session has {len(status.tasks)} tasks")

interseting_tasks = [
    # "soda_pack_optimizer",
    # "product_doesnt_exist",
    # "hidden_cheap_gpu",
]


def execute_task(task, core, model_id, reasoning, meta):
    """Execute a single task - designed to run in a thread."""
    print("=" * 40)
    print(f"Starting Task: {task.task_id} ({task.spec_id}): {task.task_text}")

    # start the task
    core.start_task(task)
    try:
        run_agent(model_id, core, task, reasoning=reasoning, meta=meta)
    except Exception as e:
        traceback.print_exc()
    result = core.complete_task(task)
    if result.eval:
        explain = textwrap.indent(result.eval.logs, "  ")
        print(f"\nSCORE: {result.eval.score}\n{explain}\n")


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
