
import os
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

# Load the project's .env file
PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env")

# Read the API key
api_key = os.getenv("OPENAI_API_KEY")

if not api_key:
    raise ValueError("OPENAI_API_KEY is missing from .env")

# Connect to OpenAI
client = OpenAI(api_key=api_key)

# Send a simple test question
response = client.responses.create(
    model="gpt-4.1-mini",
    input="In one sentence, explain what a company knowledge assistant does."
)

print("\nOpenAI connection successful!")
print("\nAI Response:")
print(response.output_text)
