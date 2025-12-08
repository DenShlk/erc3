# Company Ruleset

This python package provides a 'ruleset' for working with internal API of some company that will be used by an Automated LLM Agent.

## Why
Why do we need ruleset? Why can't agent use the raw API?

1. Agent is not perfect at following all the rules from documentation. We need strong security guarantees that can only be achieved with rules in code, covered with test cases.
2. Storing full documentation in context of an agent that usually performs simple actions is inefficient.
3. Raw API is quirky and it is better to implement a user-friendly version so LLM agent won't get confused and make mistakes.

## Contract
```txt
.
├── README.md - this file
├── common - code that is shared for all rulesets, it is vendored here so you have access to sources
│   ├── api - api communication
│   │   ├── client.py - TODO: delete?
│   │   ├── dtos.py - Req_ and Resp_ models that raw api uses
│   │   └── my_client.py - mocked api client
│   └── models.py - base models for Request, ResponseForbidden
├── rules - your logic
│   ├── discovery.py - required file, funciton discovery() must return all supported requests models
│   └── my_logic.py - add files with custom logic here, structure them as you want.
└── tests - test dir
    ├── test_discovery.py - required file to check contract
    └── test_my_logic.py - tests for your logic, most of the code should be covered!
```

rules/discovery.py MUST define discovery() -> list[type[common.models.BaseRequest]] function, so our system can list all supported requests. Do not forget to add new requests you define to it's return list.

BaseRequest model defines `_execute(self, api: ApiClient) -> RespT | ForbiddenResponse` method, you need to define it for each model.

The idea of defining custom request models is to give you ability to add additional data

NOTE: ALL raw API functions must be accessible with a list of models you define. We can not statically test this because of dynamic rules, as you are expected to forbid api calls without proper configuration and we can't guess it in tests. So it is your responsibility to make sure that all functionality is reachable. To make sure add at least one unit test for each raw request that expects successful execution.

How it works:
1. You write your logic, update discovery function.
2. Once you are done outer system imports this package and calls discover(). 
3. It's models are passed to LLM Agent that will execute user tasks.
4. On each LLM agent turn, it will return a request model, system will call execute() and return result to LLM agent.
5. After a number of turns LLM agent will provide response to the user.

So let's summarise responsibilities:
Ours: provide friendly and easy API wrapper. It should handle quirks, security validations, and other rules.
Executor LLM Agent: work with our API to fulfill user task.

## Development rules
This package should be developed according to TDD.
Instead of big, complex features, implement functionality in small incremental cycles:
add test -> implement functionality -> fix until tests pass -> review & refactor -> repeat

Write clean, readable and testable code.
Rely on good variable and function names for self documenting code.
Add comments for company docs references (good example: `# docs/some_doc.md, ## Access Rules: public users cannot modify docs`)

Move common code to helpers, define subfunctions for scoped functionality.

Do not be afraid to review your work and accept that there are some errors in documentation understanding or implementations, we are working with messy company docs so it's ok if you don't get everything right on the first time.
