# ERC3 Solution

## packages
Always use uv

## Starting LiteLLM Proxy

```bash
uv run litellm --config litellm_config.yaml --port 4000
```

To log output to a file (with UTF-8 encoding support):

```cmd
set PYTHONIOENCODING=utf-8
uv run litellm --config litellm_config.yaml --port 4000 --detailed_debug > litellm_logs.txt 2>&1
```

The proxy will cache all requests to disk with unlimited TTL in `./.litellm_cache/`.


## Caching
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


## Fixed in erc sdk:

```python
# dtos.py
EmployeeID = Annotated[str, Field(description='Employee identifier')]
DriveID    = Annotated[str, Field(description='Drive identifier')]
CompanyID  = Annotated[str, Field(description='Company identifier')]
ProjectID  = Annotated[str, Field(description='Project identifier')]
TimeEntryID = Annotated[str, Field(description='Time entry identifier')]
```