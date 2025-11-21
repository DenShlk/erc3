import textwrap
from dotenv import load_dotenv
from erc3 import ERC3

load_dotenv()

from openai import OpenAI
from store_agent import run_agent


client = OpenAI()
core = ERC3()
MODEL_ID = "gpt-4o"

# Start session with metadata
res = core.start_session(
    benchmark="store",
    workspace="my",
    name="Simple SGR Agent",
    architecture=f"NextStep SGR Agent with OpenAI {MODEL_ID}",
    flags=["sgr"],
)

status = core.session_status(res.session_id)
print(f"Session has {len(status.tasks)} tasks")

for task in status.tasks:
    if task.spec_id != 'printer_bundle_add_paper_for_coupon':
        continue

    print("="*40)
    print(f"Starting Task: {task.task_id} ({task.spec_id}): {task.task_text}")

    # start the task
    core.start_task(task)
    try:
        run_agent(MODEL_ID, core, task)
    except Exception as e:
        print(e)
    result = core.complete_task(task)
    if result.eval:
        explain = textwrap.indent(result.eval.logs, "  ")
        print(f"\nSCORE: {result.eval.score}\n{explain}\n")

core.submit_session(res.session_id)

