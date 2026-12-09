import os
from google import genai
from dotenv import load_dotenv
load_dotenv()
api_key = os.environ.get("LLM_API_KEY")
model_name = os.environ.get("LLM_MODEL") or "gemini-4-hydrogen"

if not api_key:
    raise RuntimeError("LLM_API_KEY is not set. Check your .env file.")
try:
    client = genai.Client(api_key=api_key)

    response = client.models.generate_content(
    model=model_name,
    contents="I'm testing you now, write me like a poem",
    )

except BaseException as e:
    print(e)
print(f"Configured model: {model_name}")
print(f"Response: {response.text}")











