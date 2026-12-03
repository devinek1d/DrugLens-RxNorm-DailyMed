"""Optional cloud selection with a strictly checked fragment ID."""
import json
import os
import requests

def compose_answer(question, candidates):
    key = os.getenv("DRUGLENS_MODEL_KEY")
    if not key:
        return exact_answer(candidates[0])
    response = requests.post(
        "https://api.openai.com/v1/chat/completions",
        headers={"Authorization": f"Bearer {key}"},
        json={"model": os.getenv("DRUGLENS_MODEL", "gpt-4.1-mini"),
              "response_format": {"type": "json_object"},
              "messages": [
                  {"role": "system", "content": "Сформируй ответ на вопрос точной выдержкой из одного фрагмента. Верни JSON с полями id и quote. quote должен быть дословной непрерывной выдержкой. Не добавляй чисел и сведений. Если ответа нет, верни пустой объект."},
                  {"role": "user", "content": question + "\n" + "\n".join(
                      f"[{row['id']}] {row['text']}" for row in candidates)}]},
        timeout=8,
    )
    response.raise_for_status()
    selected = json.loads(response.json()["choices"][0]["message"]["content"])
    quote = selected.get("quote")
    row = next((row for row in candidates if row["id"] == selected.get("id")), None)
    return exact_answer(row, quote) if row and isinstance(quote, str) and quote.strip() and quote in row["text"] else None


def exact_answer(row, quote=None):
    text = quote if quote is not None else row["text"]
    source = f"В инструкции к {row['source']} указано:\n" if row.get("url") else ""
    return f"{source}{text} [{row['id']}]"
