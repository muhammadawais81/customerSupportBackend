import os
import httpx
from dotenv import load_dotenv

load_dotenv(".env")
key = os.getenv("ELEVENLABS_API_KEY")
r = httpx.get(
    "https://api.elevenlabs.io/v1/voices",
    headers={"xi-api-key": key},
)
print("status:", r.status_code)
for v in r.json().get("voices", []):
    name = v.get("name", "?")
    voice_id = v.get("voice_id")
    category = v.get("category")
    is_owner = v.get("is_owner")
    api_ok = is_owner or (category or "").lower() in {"cloned", "generated", "professional"}
    print(f"{name:20} | {voice_id} | {category:12} | owner={is_owner} | api_ok={api_ok}")
