import requests
import json


def check(text, source, target):
    resp = requests.get(
        "https://clients5.google.com/translate_a/t",
        params={
            "client": "dict-chrome-ex",
            "sl": source,
            "tl": target,
            "q": text,
        },
        timeout=10,
    )
    print(f"\n=== '{text}' ({source} -> {target}) ===")
    print(f"status: {resp.status_code}")
    try:
        data = resp.json()
        print(json.dumps(data, ensure_ascii=False, indent=2))
    except Exception:
        print("Не JSON, сырой текст ответа:")
        print(resp.text[:2000])


if __name__ == "__main__":

    check("пан", "ru", "ko")
    check("빵", "ko", "ru")
    check("배", "ko", "ru")