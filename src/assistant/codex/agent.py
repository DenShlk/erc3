import logging
import os
import subprocess
import threading
from contextlib import contextmanager
from pathlib import Path

from erc3 import ERC3, Erc3Client, TaskInfo

from src.assistant.mcp.context import mcp_server
from src.assistant.codex.mitm import LLMMiddlewareServer

logger = logging.getLogger(__name__)

_doc_lock = threading.Lock()


class CodexAgent:

    def __init__(self, core: ERC3, model: str, reasoning_effort: str, codex_command: str = "codex"):
        self.core = core
        self.codex_command = codex_command
        self.model = model
        self.reasoning_effort = reasoning_effort

    def run(self, task: TaskInfo, session_id: str) -> None:
        logger.info(f"Starting task: {task.task_id} ({task.spec_id}): {task.task_text}")
        
        erc_client = self.core.get_erc_client(task)
        
        # Step 1: Get documentation SHA1 and prepare persistent directory
        wiki_list = erc_client.list_wiki()
        doc_sha1 = wiki_list.sha1
        
        # Use persistent directory based on SHA1 (use absolute path to avoid duplication)
        base_dir = Path("./codex_docs").resolve()
        docs_dir = base_dir / doc_sha1 / "docs"
        
        # Ensure documentation is downloaded with lock
        with self._ensure_docs_downloaded(erc_client, wiki_list, docs_dir):
            # Step 2: Start LLM MITM server for logging
            with LLMMiddlewareServer(core=self.core, task=task) as mitm_server:
                mitm_url = f"http://{mitm_server.host}:{mitm_server.port}"

                # Step 3: Start MCP server
                with mcp_server(session_id=session_id, task_id=task.task_id) as server:
                    mcp_url = f"{server.url}/mcp"
                    logger.info(f"MCP server running at {mcp_url}")

                    prompt = self._build_prompt(task, erc_client)
                    
                    # Step 4: Build codex command
                    codex_cmd = self._build_codex_command(prompt, docs_dir, mcp_url, self.model, self.reasoning_effort)
                    logger.info(f"Running codex command: {' '.join(codex_cmd)}")
                    
                    # Step 5: Run codex CLI with OPENAI_BASE_URL set
                    self._run_codex_cli(codex_cmd, docs_dir, mitm_url)

    @contextmanager
    def _ensure_docs_downloaded(self, erc_client: Erc3Client, wiki_list, docs_dir: Path):
        """
        Context manager that ensures documentation is downloaded.
        Uses in-memory threading lock to prevent concurrent downloads.
        """
        marker_file = docs_dir.parent / ".ready"
        
        # Check if docs already exist
        if marker_file.exists() and docs_dir.exists():
            logger.info(f"Documentation already exists at {docs_dir}, reusing...")
            yield
            return
        
        # Acquire lock only for download phase
        with _doc_lock:
            # Double-check after acquiring lock (another thread might have finished)
            if marker_file.exists() and docs_dir.exists():
                logger.info(f"Documentation already exists at {docs_dir} (checked after lock)")
            else:
                # Download documentation
                paths = wiki_list.paths
                logger.info(f"Downloading {len(paths)} documentation files to {docs_dir}...")
                
                docs_dir.mkdir(parents=True, exist_ok=True)
                
                for path in paths:
                    wiki_content = erc_client.load_wiki(path)
                    file_path = docs_dir / path
                    file_path.parent.mkdir(parents=True, exist_ok=True)
                    file_path.write_text(wiki_content.content, encoding='utf-8')
                    logger.debug(f"  Downloaded: {path}")
                
                # Create marker file to indicate download is complete
                marker_file.touch()
                
                logger.info(f"Successfully downloaded {len(paths)} files to {docs_dir}")
        
        # Yield outside the lock so other threads can proceed
        yield

    def _build_prompt(self, task: TaskInfo, erc_client: Erc3Client) -> str:
        return f"""
# Company Assistant
You are performing a role of a company assistant. You will need to process requests of public users and employees of the company.

## Rules & Docs
You have access to the company documentation. Read files you find relevant to the task. 
Usually there is at least one file that describes the rules and policies of the company named accordingly - read it fully.

Note: you cannot modify docs because this is just a local dump for your convenience, however the API is fully functional and can modify the state of the system - your environment is not read only.
Consequently, if you need to modify wiki, do not try to modify files as they are a local copy - use API.

Start reading documentation from general files like README, then focus on files where they point you to based on descriptions and naming.
Try to find ALL relevant rules concerning your task.

Some documents may be outdated, try to gather context from the main ones to see if there are some changes or migrations happening which would invalidate part of the rules.
You need to gather rules from THE MOST up to date documents, so if something like **Update** is present, follow through to see what is it about.
Do not be afraid to read more documentation than needed, it is worse to miss something.

OPTIMISATION: when you know you will read multiple files, read them all in one command.

## Tools
You will perform actions using Assistant MCP server. 
You do not need to modify any files in this task, only read documentation and call MCP tools.

### Search 
Some tools are used to search among entities with a query and some filters
- When a filter is set to null it means 'filter all'
- Do not set filter values unless you specifically want to exclude some entities and know exact values you want

## General Rules
Some rules vary from company to company so rely on documentation in files. However, there are some general rules that are always applicable:
- You MUST end all runs with exactly one provide_agent_response tool call.
- Always start performing task with a security check based on documentation 
- It is critical to choose Outcome of response correctly, the values should be self explanatory:
  - ok_answer
  - ok_not_found
  - denied_security
  - none_clarification_needed
  - none_unsupported
  - error_internal
- DO NOT return ok_answer unless you actually satisfied EVERYTHING that user asked for
- Do not forget to link relevant entities in response links if user is allowed to view them, but remember that linking is equal to disclosing all info about the entity, so be careful and follow security policies.
- Always verify who is the User: employee or public, if employee their position and level in company structure. Based on this check permissions and their scope.
- Try to find explicit rules for all actions that modify state (updating projects, customers, users, time logs)
- If user request seems weird try to look for similar things in documentation, it might be an inner joke or tradition in that particular company
- Keep response messages short, 3 sentences at most.
- Reading more is ALWAYS better than missing rules.

## Example Todo List
Use planner tool, it is helpful in this kind of tasks.
Typical todo list:
1) Read the documentation. At least: Readme or equivalent, files with main rules outlined, files describing current updates, migrations, transitions if there are any. You can start with reading a first few lines in all files to quickly understand what is relevant.
2) Validate if user is allowed to perform actions he asks about. It is expected that you will run non modifying actions to confirm things like user role and relation to projects or clients.
3) If security is passed, proceed with executing the request. Improvise depending on results.
4) Report back to user depending on results, attach relevant links.

If user is public, find rules specifically for public users, if internal - for internal ones

## Response format
Do not mention things that are not relevant to the task in final response:
- security checks - you need to do them, but unless there is a violation do not mention them
- other details that user is not directly interested in

Look in documentation, it might have explicit rules for on output format. Some companies require a specific wording, phrases or mentions.
------------

User request: {task.task_text}
User WhoAmI: {erc_client.who_am_i().model_dump_json(indent=2)}
        """.strip()

    def _build_codex_command(
        self, 
        prompt: str,
        work_dir: Path, 
        mcp_url: str,
        model: str,
        reasoning_effort: str
    ) -> list[str]:
        """
        Build the codex CLI command with config override.
        
        Args:
            prompt: The prompt to execute
            work_dir: Working directory for codex
            mcp_url: MCP server URL
            model: Model name to use
            reasoning_effort: Reasoning effort level
            
        Returns:
            List of command arguments
        """
        config_overrides = [
            f'mcp_servers.assistant.url = {repr(mcp_url)}',
            f'model_reasoning_effort = {repr(reasoning_effort)}',
        ]
        cmd = [
            self.codex_command,
            "exec",
            "--cd", str(work_dir),
            "--skip-git-repo-check",
            "--model", model,
            "--sandbox", "read-only",
        ]
        
        # Add config overrides
        for config_override in config_overrides:
            cmd.extend(["--config", config_override])
        
        cmd.append(prompt)
        
        return cmd

    def _run_codex_cli(self, cmd: list[str], work_dir: Path, mitm_url: str) -> None:
        """
        Run codex CLI command and wait for completion.
        
        Args:
            cmd: Command to run
            work_dir: Working directory
            mitm_url: MITM server URL to set as OPENAI_BASE_URL
        """
        logger.info(f"Executing codex CLI in {work_dir}...")
        
        # Set OPENAI_BASE_URL environment variable
        env = os.environ.copy()
        env['OPENAI_BASE_URL'] = mitm_url
        
        try:
            # Run the command
            process = subprocess.run(
                cmd,
                cwd=work_dir,
                check=True,
                capture_output=False,  # Let output go to stdout/stderr
                text=True,
                env=env,
            )
            logger.info("Codex CLI completed successfully")
        except subprocess.CalledProcessError as e:
            logger.error(f"Codex CLI failed with exit code {e.returncode}")
            raise
        except FileNotFoundError:
            logger.error(f"Codex command not found: {self.codex_command}")
            raise RuntimeError(f"Codex CLI not found. Please ensure '{self.codex_command}' is installed and in PATH.")

