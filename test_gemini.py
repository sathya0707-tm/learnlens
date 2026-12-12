
import os
from pathlib import Path
from dotenv import load_dotenv
from google import genai

# Find .env in the same directory as this file
BASE_DIR = Path(__file__).resolve().parent
ENV_PATH = BASE_DIR / ".env"

# Load environment variables
load_dotenv(dotenv_path=ENV_PATH, override=True)

api_key = os.getenv("GEMINI_API_KEY")
model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

print("Checking .env file:", ENV_PATH.exists())
print("Checking API key:", bool(api_key))

if not api_key:
    raise ValueError(
        "GEMINI_API_KEY missing. Check your .env file."
    )

client = genai.Client(api_key=api_key)

try:
    response = client.models.generate_content(
        model=model,
        contents="Create one simple MCQ about Algebra."
    )

    print("\nGemini connection successful!")
    print(response.text)

except Exception as e:
    print("\nGemini API error:", e)

finally:
    client.close()
