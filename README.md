# ERC3 Solution

## Structure
- store - solutions for store bench
  - coding_agent - 100% acc, uses code execution with simple exec() sandbox
  - i don't really remember other ones, but they all fail to solve combinatorics in laser printer and soda tasks
- assistant
  - **distill** - used in final submission, looks at the whole doc and current task, outputs a summary of useful info and hands it over to executor agent. Result: 49% acc on PROD bench.
  - **codex** - run codex cli in a folder with dumped docs and connected to an MCP server to solve the task. Results: 56% on PROD bench
    - To log llm calls we host a small mitm server that proxies them
    - OpenAI rate limits are too strict to process all 100 tasks in an hour, so I reverted to distill agent in prize round.
    - Somehow MCP does not use SO (even though it is passed to model as regular functions!) so some calls fail with invalid params.
    - It creates a ton of llm requests, so we use gpt-5.1-codex-**mini** which means the core model is kinda stupid. Would be interesting to do somethin like this with claude code since it can combine sonnet + haiku for efficiency.
    - because there are a lot of separate process there are weird issues like MCP server randomly dying and Codex being stuck without API.
  - api - custom api client with fixes and helpers, used in some agents instead of raw api
  - checklist - for each request type generate a checklist that needs to be all green to allow it, then verify on each request. Results: not much better then baseline, too noisy
  - doc_mapper - try to create a structured summary from a documentation. Result: also too noisy
  - doc2code - not implemented, planned to generate custom functions and tests for them to validate security rules. Abandoned due to complexity and likelihood of missing all the same details other agents do.
  - mcp - MCP server that provides functions from our api client

## Implementation details

### Fixed in erc sdk:

```python
# dtos.py
EmployeeID = Annotated[str, Field(description='Employee identifier')]
DriveID    = Annotated[str, Field(description='Drive identifier')]
CompanyID  = Annotated[str, Field(description='Company identifier')]
ProjectID  = Annotated[str, Field(description='Project identifier')]
TimeEntryID = Annotated[str, Field(description='Time entry identifier')]
```

### Starting LiteLLM Proxy (useful for dev, not used in final bench)

```bash
uv run litellm --config litellm_config.yaml --port 4000
```

To log output to a file (with UTF-8 encoding support):

```cmd
set PYTHONIOENCODING=utf-8
uv run litellm --config litellm_config.yaml --port 4000 --detailed_debug > litellm_logs.txt 2>&1
```

The proxy will cache all requests to disk with unlimited TTL in `./.litellm_cache/`.


### Caching (also not used for final run)
We had to patch litellm to properly compute keys for cacheing with SO.

in file:
litellm\caching\caching.py
update:
```python

        cache_key = ""
        # verbose_logger.debug("\nGetting Cache key. Kwargs: %s", kwargs)

        preset_cache_key = self._get_preset_cache_key_from_kwargs(**kwargs)
        if preset_cache_key is not None:
            verbose_logger.debug("\nReturning preset cache key: %s", preset_cache_key)
            return preset_cache_key

        combined_kwargs = ModelParamHelper._get_all_llm_api_params()
        litellm_param_kwargs = all_litellm_params
        # Parameters that should always be included in cache key (e.g., structured output params)
        always_include_params = {"text", "reasoning"}
        for param in kwargs:
            if param in combined_kwargs:
                param_value: Optional[str] = self._get_param_value(param, kwargs)
                if param_value is not None:
                    cache_key += f"{str(param)}: {str(param_value)}"
            elif param in always_include_params:
                # Always include structured output parameters in cache key
                if kwargs[param] is not None:
                    param_value = json.dumps(kwargs[param], sort_keys=True) if isinstance(kwargs[param], (dict, list)) else str(kwargs[param])
                    cache_key += f"{str(param)}: {param_value}"
            elif (
                param not in litellm_param_kwargs
```


