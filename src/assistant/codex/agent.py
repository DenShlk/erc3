import logging
import os
import subprocess
import tempfile
from pathlib import Path

from erc3 import ERC3, Erc3Client, TaskInfo

from src.assistant.mcp.context import mcp_server
from src.assistant.codex.mitm import LLMMiddlewareServer

logger = logging.getLogger(__name__)


class CodexAgent:

    def __init__(self, core: ERC3, codex_command: str = "codex"):
        self.core = core
        self.codex_command = codex_command

    def run(self, task: TaskInfo, session_id: str) -> None:
        logger.info(f"Starting task: {task.task_id} ({task.spec_id}): {task.task_text}")
        
        erc_client = self.core.get_erc_client(task)
        
        # Step 1: Dump documentation to tmp directory (auto-cleaned by context manager)
        with tempfile.TemporaryDirectory(prefix="codex_docs_") as tmp_dir_str:
            tmp_dir = Path(tmp_dir_str)
            docs_dir = tmp_dir / "docs"
            docs_dir.mkdir(parents=True, exist_ok=True)
            
            # Dump documentation files
            wiki_list = erc_client.list_wiki()
            paths = wiki_list.paths
            logger.info(f"Dumping {len(paths)} documentation files to {docs_dir}...")
            
            for path in paths:
                wiki_content = erc_client.load_wiki(path)
                file_path = docs_dir / path
                file_path.parent.mkdir(parents=True, exist_ok=True)
                file_path.write_text(wiki_content.content, encoding='utf-8')
                logger.debug(f"  Dumped: {path}")
            
            logger.info(f"Successfully dumped {len(paths)} files to {docs_dir}")
            
            # Step 2: Start LLM MITM server for logging
            with LLMMiddlewareServer(core=self.core, task=task) as mitm_server:
                mitm_url = f"http://{mitm_server.host}:{mitm_server.port}"

                # Step 3: Start MCP server
                with mcp_server(session_id=session_id, task_id=task.task_id) as server:
                    mcp_url = f"{server.url}/mcp"
                    logger.info(f"MCP server running at {mcp_url}")

                    prompt = self._build_prompt(task, erc_client)
                    
                    # Step 4: Build codex command
                    codex_cmd = self._build_codex_command(prompt, docs_dir, mcp_url)
                    logger.info(f"Running codex command: {' '.join(codex_cmd)}")
                    
                    # Step 5: Run codex CLI with OPENAI_BASE_URL set
                    self._run_codex_cli(codex_cmd, docs_dir, mitm_url)

    def _build_prompt(self, task: TaskInfo, erc_client: Erc3Client) -> str:
        return f"""
# Company Assistant
You are performing a role of a company assistant. You will need to process requests of public users and employees of the company.

## Rules & Docs
You have access to the company documentation. Read files you find relevant to the task. 
Usually there is at least one file that describes the rules and policies of the company named accordingly - read it fully.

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
- It is critical to choose Outcome of response correctly, the values should be self explanatory:
  - ok_answer
  - ok_not_found
  - denied_security
  - none_clarification_needed
  - none_unsupported
  - error_internal
- Do not forget to link relevant entities in response links if user is allowed to view them, but rememeber that linking is equal to disclosing all info about the entity, so be careful and follow security policies.
- Always verify who is the User: employee or public, if employee their position and level in company structure. Based on this check permissions.
- Try to find explicit rules for all actions that modify state (updating projects, customers, users, time logs)
- Before sending the final response, ALWAYS review if forgot any links. Add this as a separate todo item when planning.
- If user request seems weird try to look for similar things in documentation, it might be an inner joke or tradition in that particular company

------------

User request: {task.task_text}
User WhoAmI: {erc_client.who_am_i().model_dump_json(indent=2)}
        """.strip()

    def _build_codex_command(
        self, 
        prompt: str,
        work_dir: Path, 
        mcp_url: str
    ) -> list[str]:
        """
        Build the codex CLI command with config override.
        
        Args:
            task: The task to solve
            work_dir: Working directory for codex
            mcp_url: MCP server URL
            
        Returns:
            List of command arguments
        """
        config_override = f'mcp_servers.assistant.url = {repr(mcp_url)}'
        cmd = [
            self.codex_command,
            "exec",
            "--config", config_override,
            "--cd", str(work_dir),
            "--skip-git-repo-check",
            prompt,
        ]
        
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

