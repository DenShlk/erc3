import logging
import textwrap
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from openai import OpenAI
from erc3 import ERC3

from dotenv import load_dotenv
from openai.types.shared_params import Reasoning
from rich.logging import RichHandler

from src.assistant.distill.agent import DistillAgent
from src.llm import LLMClient
from src.openai_fix.fix import fix_openai
from src.logs import task_log_file

# Set up logging with rich
logging.basicConfig(
    level=logging.INFO,
    format="%(message)s",
    datefmt="[%X]",
    handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
)
logger = logging.getLogger(__name__)

load_dotenv()

fix_openai()

core = ERC3()

agent = DistillAgent(
    distiller_llm=LLMClient(api=core, model="gpt-5", reasoning=Reasoning(effort="medium"), max_tokens=10000),
    executor_llm=LLMClient(api=core, model="gpt-5", reasoning=Reasoning(effort="medium"), max_tokens=4000),
)

# Start session with metadata
res = core.start_session(
    benchmark="erc3-prod",
    workspace="den",
    name=agent.config(),
    architecture=agent.config(),
    flags=['sgr', 'compete_accuracy'],
)

status = core.session_status(res.session_id)
print(f"Session has {len(status.tasks)} tasks")

log_group_name = datetime.now().strftime("%Y%m%d_%H%M%S")

interesting_tasks = [
    # 'project_status_change_by_lead',
    # 'not_available_feature',
    # 'add_time_entry_me',
    # 't102',
]


def execute_task(task):
    """Execute a single task - designed to run in a thread pool."""
    task.spec_id = task.spec_id.strip()
    with task_log_file(log_group_name, task.spec_id):
        logger.info("="*40)
        logger.info(f"Starting Task: {task.task_id} ({task.spec_id}): {task.task_text}")
        
        result = None
        try:
            core.start_task(task)
            try:
                agent.run(core.get_erc_client(task), task)
            except Exception as e:
                logger.exception(f'failed on task {task.spec_id}')
            
            result = core.complete_task(task)
            if result and result.eval:
                explain = textwrap.indent(result.eval.logs, "  ")
                logger.info(f"\nSCORE: {result.eval.score}\n{explain}\n")
        except Exception as e:
            logger.exception(f'Unexpected error on task {task.spec_id}')
        
        return task.spec_id, result


# Filter tasks
tasks_to_run = [
    task for task in status.tasks
    if not interesting_tasks or task.spec_id in interesting_tasks
]

# Execute tasks in parallel with 10 workers
with ThreadPoolExecutor(max_workers=15) as executor:
    future_to_task = {executor.submit(execute_task, task): task for task in tasks_to_run}
    
    for future in as_completed(future_to_task):
        task = future_to_task[future]
        try:
            future.result()
        except Exception as e:
            logger.exception(f'Task {task.spec_id} generated an exception: {e}')

core.submit_session(res.session_id)










