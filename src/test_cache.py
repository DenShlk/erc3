import time
from pydantic import BaseModel
from openai import OpenAI
from openai.types import Reasoning

LITELLM_PROXY_URL = "http://localhost:4000"
client = OpenAI(
    base_url=f"{LITELLM_PROXY_URL}/v1",
    api_key="my-litellm-master-key",
)

class SimpleResponse(BaseModel):
    message: str
    number: int

MODEL_ID = "gpt-5-nano"

input_messages = [
    {"role": "user", "content": "Say hello and pick a number between 1 and 10"}
]

print("=" * 60)
print("Testing LiteLLM Cache with Structured Outputs")
print("=" * 60)

# First request - should be a cache miss
print("\n[Request 1] First request (cache miss expected)...")
started = time.time()
response1 = client.responses.parse(
    model=MODEL_ID,
    input=input_messages,
    text_format=SimpleResponse,
    reasoning=Reasoning(effort="low"),
)
duration1 = time.time() - started
print(f"Duration: {duration1:.2f}s")
print(f"Response: {response1.output_parsed.model_dump_json(indent=2)}")
print(f"Usage: {response1.usage}")

# Second request - should be a cache hit
print("\n[Request 2] Second request (cache hit expected)...")
started = time.time()
response2 = client.responses.parse(
    model=MODEL_ID,
    input=input_messages,
    text_format=SimpleResponse,
    reasoning=Reasoning(effort="low"),
)
duration2 = time.time() - started
print(f"Duration: {duration2:.2f}s")
print(f"Response: {response2.output_parsed.model_dump_json(indent=2)}")
print(f"Usage: {response2.usage}")

# Compare results
print("\n" + "=" * 60)
print("Cache Test Results:")
print("=" * 60)
print(f"First request duration:  {duration1:.2f}s")
print(f"Second request duration: {duration2:.2f}s")
if duration2 < 0.1:
    print("✓ Cache appears to be working (second request <0.1s)")
else:
    print("✗ Cache may not be working (second request >=0.1s)")
print(f"Speedup: {duration1/duration2:.2f}x")

