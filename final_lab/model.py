"""Optional cloud selection with a strictly checked fragment ID."""
import os
import requests

def select_fragment(question, candidates):
    key = os.getenv("DRUGLENS_MODEL_KEY")
    if not key:
        return candidates[0]
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": os.getenv("DRUGLENS_MODEL", "gpt-4.1-mini"),
              "messages": [
                  {"role": "system", "content": "Выбери один подходящий фрагмент. Верни только ссылку [id] из списка или НЕТ. Не добавляй сведения."},
                  {"role": "user", "content": question + "\n" + "\n".join(
                      f"[{row['id']}] {row['text']}" for row in candidates)}]},
        timeout=8,
    )
    response.raise_for_status()
    choice = response.json()["choices"][0]["message"]["content"].strip()
    return next((row for row in candidates if choice == f"[{row['id']}]"), None)
