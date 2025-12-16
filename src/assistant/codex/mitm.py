"""HTTP server middleware for intercepting and logging LLM API requests from codex CLI."""
import json
import logging
import random
import socket
import threading
import time
from http.server import HTTPServer, BaseHTTPRequestHandler
from typing import Optional

import requests

from erc3 import ERC3, TaskInfo
from rich.logging import RichHandler



logger = logging.getLogger(__name__)


def find_free_port() -> int:
    """Find a free port by binding to port 0 and getting the assigned port."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(('', 0))
        s.listen(1)
        port = s.getsockname()[1]
    return port


class ReusableHTTPServer(HTTPServer):
    """HTTPServer that allows address reuse."""
    allow_reuse_address = True


class LLMMiddlewareHandler(BaseHTTPRequestHandler):
    """HTTP request handler that forwards /responses to ChatGPT and logs responses."""
    
    def __init__(self, core: Optional[ERC3], task: Optional[TaskInfo], *args, **kwargs):
        self.core = core
        self.task = task
        super().__init__(*args, **kwargs)
    
    def log_message(self, format, *args):
        """Override to suppress default logging."""
        pass
    
    def do_POST(self):
        """Handle POST requests - forward /responses to ChatGPT, reject others."""
        if self.path == "/responses":
            self._handle_responses()
        else:
            logger.warning(f"Unsupported request: POST {self.path}")
            self._send_error_response(404, "Not Found")
    
    def _handle_responses(self):
        """Forward /responses request to ChatGPT and log the response."""
        content_length = self.headers.get('Content-Length', 0)
        body = b''
        
        if content_length:
            try:
                body = self.rfile.read(int(content_length))
            except Exception as e:
                logger.error(f"Failed to read request body: {e}")
                self._send_error_response(400, "Bad Request")
                return
        
        # Parse request body to extract input messages
        if not body:
            raise ValueError("Request body is required")
        
        request_data = json.loads(body.decode('utf-8'))
        input_messages = [
            { 'role': 'system', 'content': request_data['instructions'] },
            *request_data['input'],
        ]
        
        # Forward request to ChatGPT
        target_url = "https://api.openai.com/v1/responses"
        started = time.time()
        
        try:
            # Prepare headers for forwarding (exclude host and connection)
            forward_headers = {}
            for header, value in self.headers.items():
                header_lower = header.lower()
                if header_lower not in ('host', 'connection', 'content-length'):
                    forward_headers[header] = value
            
            # Update Content-Length
            forward_headers['Content-Length'] = str(len(body))
            
            # Send streaming request
            response = requests.post(
                target_url,
                data=body,
                headers=forward_headers,
                stream=True
            )
            
            # Collect response chunks for logging
            response_chunks = []
            
            # Stream response to client
            self.send_response(response.status_code)
            for header, value in response.headers.items():
                header_lower = header.lower()
                # Filter out headers that shouldn't be forwarded
                if header_lower not in ('connection', 'transfer-encoding'):
                    self.send_header(header, value)
            self.end_headers()
            
            # Stream response body
            for chunk in response.iter_content(chunk_size=8192):
                if chunk:
                    response_chunks.append(chunk)
                    self.wfile.write(chunk)
                    self.wfile.flush()
            
            # Log the complete response
            full_response = b''.join(response_chunks)
            duration_sec = time.time() - started
            self._log_response(full_response, input_messages, duration_sec)
        
        except requests.exceptions.RequestException as e:
            logger.error(f"Error forwarding request to ChatGPT: {e}")
            self._send_error_response(502, "Bad Gateway")
        except Exception as e:
            logger.error(f"Unexpected error: {e}", exc_info=True)
            self._send_error_response(500, "Internal Server Error")
    
    def _log_response(self, response_body: bytes, input_messages: Optional[list], duration_sec: float):
        """Parse SSE response, extract response.completed event, and log using core.log_llm()."""
        response_str = response_body.decode('utf-8')
        
        # Parse SSE format to find response.completed event
        completed_data = self._parse_sse_response(response_str)
        if not completed_data or 'response' not in completed_data:
            logger.warning(response_str)
            logger.warning(completed_data)
            time.sleep(random.random() * 10)
            return

        # Extract response object from the completed event
        response_obj = completed_data['response']
        
        # Extract model
        model = response_obj['model']
        
        # Extract usage information
        usage = response_obj['usage']
        prompt_tokens = usage['input_tokens']
        completion_tokens = usage['output_tokens']
        input_tokens_details = usage['input_tokens_details']
        cached_prompt_tokens = input_tokens_details['cached_tokens']
        
        # Extract output text from response.output
        output_text = self._extract_output_text(response_obj['output'])

        def log(**kwargs):
            if self.core:
                self.core.log_llm(task_id=self.task.task_id, **kwargs)
            else:
                logger.info(kwargs)
        log(
            model=model,
            duration_sec=duration_sec,
            prompt=json.dumps(input_messages),
            completion=output_text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            cached_prompt_tokens=cached_prompt_tokens,
        )
        
        logger.info(f"Logged LLM request: {model}, {prompt_tokens} input tokens, {completion_tokens} output tokens")
    
    def _parse_sse_response(self, response_str: str) -> Optional[dict]:
        """Parse SSE format and extract response.completed event data."""
        lines = response_str.split('\n')
        current_event = None
        
        for i, line in enumerate(lines):
            line = line.strip()
            
            # Check for event line
            if line.startswith('event: '):
                current_event = line[7:].strip()
                continue
            
            # Check for data line
            if line.startswith('data: '):
                data_str = line[6:].strip()
                if not data_str:
                    continue
                
                data_json = json.loads(data_str)
                
                # Check if this is the response.completed event
                if current_event == 'response.completed' and data_json['type'] == 'response.completed':
                    return data_json
        
        return None
    
    def _extract_output_text(self, output_items: list) -> str:
        """Extract text content from response output items."""
        if not output_items:
            raise ValueError("output_items cannot be empty")
        text_parts = []
        for item in output_items:
            if item['type'] == 'message':
                content = item['content']
                for content_item in content:
                    if content_item['type'] == 'output_text':
                        text = content_item['text']
                        text_parts.append(text)
            elif item['type'] == 'function_call':
                args = ''.join(f"    {k}={v},\n" for k, v in json.loads(item['arguments']).items())
                text_parts.append(f"{item['name']}(\n{args})")
        
        return ''.join(text_parts)
    
    def _send_error_response(self, status_code: int, message: str):
        """Send an error response."""
        error_body = json.dumps({"error": message}).encode('utf-8')
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(error_body)))
        self.end_headers()
        self.wfile.write(error_body)
        self.wfile.flush()


def create_handler_factory(core: Optional[ERC3], task: Optional[TaskInfo]):
    """Create a handler factory that injects core and task."""
    def handler_factory(*args, **kwargs):
        return LLMMiddlewareHandler(core, task, *args, **kwargs)
    return handler_factory


class LLMMiddlewareServer:
    """HTTP server that intercepts LLM API requests."""
    
    def __init__(
        self,
        port: Optional[int] = None,
        core: Optional[ERC3] = None,
        task: Optional[TaskInfo] = None,
        host: str = "localhost"
    ):
        if port is None:
            port = find_free_port()
            logger.info(f"Auto-selected free port: {port}")
        self.port = port
        self.host = host
        self.core = core
        self.task = task
        self.server: Optional[HTTPServer] = None
        self.thread: Optional[threading.Thread] = None
    
    def start(self) -> str:
        """Start the server in a background thread and return the URL."""
        if self.server is not None:
            logger.warning(f"Server already running on port {self.port}")
            return f"http://{self.host}:{self.port}"
        
        handler_factory = create_handler_factory(self.core, self.task)
        self.server = ReusableHTTPServer((self.host, self.port), handler_factory)
        
        def run_server():
            try:
                self.server.serve_forever()
            except Exception as e:
                logger.error(f"Server error: {e}")
        
        self.thread = threading.Thread(target=run_server, daemon=True)
        self.thread.start()
        
        url = f"http://{self.host}:{self.port}"
        logger.info(f"LLM middleware server running at {url}")
        return url
    
    def stop(self):
        """Stop the server."""
        if self.server is None:
            return
        
        logger.info(f"Stopping LLM middleware server on port {self.port}")
        try:
            self.server.shutdown()
            self.server.server_close()
        except Exception as e:
            logger.warning(f"Error stopping server: {e}")
        
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=5)
            if self.thread.is_alive():
                logger.warning("Server thread did not stop within timeout")
        
        self.server = None
        self.thread = None
    
    def __enter__(self):
        """Context manager entry."""
        self.start()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        """Context manager exit."""
        self.stop()


def create_server(port: Optional[int] = None, core: Optional[ERC3] = None, task: Optional[TaskInfo] = None) -> LLMMiddlewareServer:
    """Create a new LLM middleware server on the specified port. If port is None, a free port will be automatically selected."""
    return LLMMiddlewareServer(port, core, task)

if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        datefmt="[%X]",
        handlers=[RichHandler(rich_tracebacks=True, show_path=False)],
    )

    import time
    with LLMMiddlewareServer(port=8001) as server:
        url = server.start()  # This is redundant but harmless due to the check
        print(f"Server running at {url}. Press Ctrl+C to stop.")
        try:
            time.sleep(100)
        except KeyboardInterrupt:
            print("\nStopping server...")
