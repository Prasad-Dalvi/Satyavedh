import os
import json
from groq import Groq

# Models we would like to use, best first. Groq changes its models now and then,
# so we ask Groq which ones exist and pick the first one from this list that is available.
PREFERRED_MODELS = [
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
]
NOT_CHAT_MODELS = ["whisper", "tts", "guard", "compound", "orpheus", "embed", "safeguard"]

chosen_model = None  # remembered after the first successful pick


def pick_model(client):
    """Choose a Groq model that really exists for this API key."""
    global chosen_model
    if chosen_model:
        return chosen_model

    # You can force a model by putting GROQ_MODEL=... in the .env file
    from_env = os.getenv("GROQ_MODEL", "").strip()
    if from_env:
        chosen_model = from_env
        return chosen_model

    available = [m.id for m in client.models.list().data]
    for name in PREFERRED_MODELS:
        if name in available:
            chosen_model = name
            break
    if chosen_model is None:
        for name in available:
            if not any(word in name for word in NOT_CHAT_MODELS):
                chosen_model = name
                break
    if chosen_model is None:
        raise Exception("No chat model is available for this Groq key")

    print("Using Groq model:", chosen_model)
    return chosen_model


def ask_groq_json(question):
    """Send a question to Groq. Returns (answer_dictionary, error_text).
    If it works, error_text is None. If it fails, the answer is None."""
    key = os.getenv("GROQ_API_KEY", "").strip().strip('"').strip("'")
    if key == "":
        return None, "No GROQ_API_KEY set"
    try:
        client = Groq(api_key=key)
        model = pick_model(client)
        reply = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": question}],
        )
        answer = reply.choices[0].message.content
        start = answer.find("{")
        end = answer.rfind("}") + 1
        return json.loads(answer[start:end]), None
    except Exception as error:
        print("Groq error:", error)  # also shows in the Python terminal
        return None, str(error)[:200]