from openai import OpenAI

BASE_URL = "https://<your-ngrok-id>.ngrok-free.app/v1"
NGROK_HEADERS = {"ngrok-skip-browser-warning": "true"}

lead = OpenAI(base_url=BASE_URL, api_key="sk-agent-lead-...", default_headers=NGROK_HEADERS)
dev  = OpenAI(base_url=BASE_URL, api_key="sk-agent-dev-...",  default_headers=NGROK_HEADERS)

# Turn 1: Team Lead
t1 = lead.chat.completions.create(
    model="qwen3-4b",
    messages=[{"role": "user", "content": "Goal: Habit tracker for students. Propose MVP scope."}],
    max_tokens=150,
).choices[0].message.content
print(f"[Team Lead]: {t1}\n")

# Turn 2: Developer responds to Team Lead
t2 = dev.chat.completions.create(
    model="qwen3-4b",
    messages=[{"role": "user", "content": f"[Team Lead]: {t1}\n\nPropose the simplest tech stack."}],
    max_tokens=150,
).choices[0].message.content
print(f"[Developer]: {t2}")