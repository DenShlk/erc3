import logging
import os
import threading
from contextlib import contextmanager


_task_context = threading.local()


class TaskLogFilter(logging.Filter):
    """Filter to only allow log messages from the current task."""
    def __init__(self, task_spec_id: str):
        super().__init__()
        self.task_spec_id = task_spec_id
    
    def filter(self, record):
        return getattr(_task_context, 'task_spec_id', None) == self.task_spec_id


@contextmanager
def task_log_file(group_name: str, task_spec_id: str):
    """Context manager to set up task-specific file logging."""
    task_spec_id = task_spec_id.replace('/', '_')
    log_dir = f"logs/{group_name}"
    os.makedirs(log_dir, exist_ok=True)
    log_file = f"{log_dir}/{task_spec_id}.txt"
    
    file_handler = logging.FileHandler(log_file, mode='w', encoding='utf-8')
    file_handler.setLevel(logging.INFO)
    file_formatter = logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    file_handler.setFormatter(file_formatter)
    file_handler.addFilter(TaskLogFilter(task_spec_id))
    
    root_logger = logging.getLogger()
    root_logger.addHandler(file_handler)
    
    _task_context.task_spec_id = task_spec_id
    
    try:
        yield
    finally:
        root_logger.removeHandler(file_handler)
        file_handler.close()
        if hasattr(_task_context, 'task_spec_id'):
            delattr(_task_context, 'task_spec_id')

