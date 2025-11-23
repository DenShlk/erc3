import textwrap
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

for task in status.tasks:
    if interseting_tasks and task.spec_id not in interseting_tasks:
        continue

    print("=" * 40)
    print(f"Starting Task: {task.task_id} ({task.spec_id}): {task.task_text}")

    # start the task
    core.start_task(task)
    try:
        run_agent(MODEL_ID, core, task, reasoning=REASONING, meta=RunMeta(benchmark=status.benchmark, session_id=session))
    except Exception as e:
        traceback.print_exc()
    result = core.complete_task(task)
    if result.eval:
        explain = textwrap.indent(result.eval.logs, "  ")
        print(f"\nSCORE: {result.eval.score}\n{explain}\n")

core.submit_session(session)
