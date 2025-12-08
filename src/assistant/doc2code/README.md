Solution for ERC3 challenge that converts documentation from a company into codebase tailored to the company rules.

## Plan

When getting a task, check docs sha1 (provided by api) - it basically gives us id of a "ruleset" which we should work with.

For each such ruleset, our system will have a separate python package.

This package will define a list of request models, as well as code that will process them, making validations and actual API requests.

The goal of making this scaffolding is to shift following strict rules from not 100% reliable LLM agent, to predictable and deterministic code.

## Implementation

### Coding agent
We will use Codex CLI as a coding agent. It has autonomous 'exec' mode where we pass it the task in plain text and it can work on it's own.

We might have to run it a few times, like write tests -> implement -> review & refactor cycle in TDD.

We might also run it before starting each task, asking to review actions and rules specifically for this task if it will frequently miss things on normal run, but hopefully we won't need this.

### Contract
To allow agent to perform tasks, we need to get a list of supported models.
The contract is to have a `discovery() -> list[type[BaseModel]]` function defined in sha1.rules.discovery package.
It will return a list of all models this package can process as requests.

### Context
How to pass all necessary context to the Coding agent?

Let's create a directory with all necessary files already packed there, so it can naturally explore them.
```txt
<sha1>
- docs/ - dir with dumped documentation
- common/ - common code that will be copied in all ruleset packages with api sources, base classes and helpers
- rules/ - implementation package
- - discovery.py - file from where we import discovery() function to get all request models
- - 
- tests/ - tests folder
- - test_discovery.py - checks that there is a discovery() function
```