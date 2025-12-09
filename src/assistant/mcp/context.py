"""Context manager for running MCP server in a separate process."""
import os
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager


def _find_free_port() -> int:
    """Find a free port on the local machine."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('', 0))
        s.listen(1)
        port = s.getsockname()[1]
    return port


def _wait_for_server(host: str, port: int, timeout: float = 30.0) -> bool:
    """Wait for the server to be ready by checking if the port is listening."""
    start_time = time.time()
    while time.time() - start_time < timeout:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
                s.settimeout(0.5)
                result = s.connect_ex((host, port))
                if result == 0:
                    return True
        except Exception:
            pass
        time.sleep(0.1)
    return False




@contextmanager
def mcp_server(session_id: str, task_id: str, host: str = "127.0.0.1"):
    """
    Context manager that starts an MCP server in a separate process.
    
    Args:
        session_id: ERC3 session ID
        task_id: ERC3 task ID
        host: Host to bind to (default: 127.0.0.1)
    
    Yields:
        An object with a `url` attribute containing the server URL.
    
    Example:
        with mcp_server(session_id="abc", task_id="123") as server:
            print(f"Server running at {server.url}")
            # Use the server...
    """
    port = _find_free_port()
    url = f"http://{host}:{port}"
    
    env = os.environ.copy()
    env["ERC3_SESSION_ID"] = session_id
    env["ERC3_TASK_ID"] = task_id
    env["MCP_HOST"] = host
    env["MCP_PORT"] = str(port)
    
    process = subprocess.Popen(
        ["python3", "-m", "src.assistant.mcp.cli"],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    
    try:
        if not _wait_for_server(host, port):
            process.terminate()
            process.wait(timeout=5.0)
            raise RuntimeError(f"Server failed to start on {url} within timeout")
        
        class ServerContext:
            def __init__(self, url: str):
                self.url = url
        
        yield ServerContext(url)
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()

