import os
from litellm import completion
from dotenv import load_dotenv

load_dotenv()
api_key = os.environ.get("LLM_API_KEY")
model_name = os.environ.get("LLM_MODEL") or "gemini/gemini-4-hydrogen"

if not api_key:
    raise RuntimeError("LLM_API_KEY is not set. Check your .env file.")
try:
    message = [{"role": "user", "content": "Hello, is ts working"}]
    response = completion(
        model=model_name,
        messages=message,
        api_key=api_key,
        num_retries=3,
    )
except BaseException as e:
    print(f"Error: {BaseException.__name__}\n details: {e}")


print(f"Configured model: {model_name}")
print(f"Response: {response.choices[0].message.content}")
