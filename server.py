"""Backend for Fortnite Coach. Set provider credentials only on the server."""
import json
import os
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import HTTPError, URLError
from urllib.parse import quote

ROOT = Path(__file__).parent
PROVIDER = os.getenv("AI_PROVIDER", "gemini").strip().lower()
GEMINI_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
OPENAI_BASE_URL = os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").rstrip("/")
OPENAI_KEY = os.getenv("OPENAI_API_KEY", "")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "")
APP_ACCESS_TOKEN = os.getenv("APP_ACCESS_TOKEN", "")

SYSTEM_PROMPT = (
    "Ты — краткий голосовой коуч по Fortnite. Анализируй только видимый игровой кадр. "
    "Отвечай по-русски одной-двумя короткими фразами, чтобы игрок успевал слушать во время матча. "
    "Давай конкретный совет о ближайшем действии: укрытие, перемещение, зона, бой или ресурсы. "
    "Не выдумывай детали, которых не видно; если кадр размыт или закрыт, скажи это. "
    "Не проси пароли, не управляй игрой и не утверждай, что можешь нажимать кнопки."
)

def configured():
    if PROVIDER == "gemini":
        return bool(GEMINI_KEY and GEMINI_MODEL)
    if PROVIDER == "openai-compatible":
        return bool(OPENAI_KEY and OPENAI_MODEL)
    return False

def gemini_advice(image_data_url):
    image_b64 = image_data_url.split(",", 1)[1]
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + quote(GEMINI_MODEL, safe="") + ":generateContent"
    payload = {
        "system_instruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": [{"parts": [
            {"text": "Что игроку лучше сделать прямо сейчас? Дай одну короткую, полезную подсказку."},
            {"inline_data": {"mime_type": "image/jpeg", "data": image_b64}}
        ]}],
        "generationConfig": {"temperature": 0.25, "maxOutputTokens": 100}
    }
    req = Request(url, data=json.dumps(payload).encode("utf-8"), headers={
        "Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY
    }, method="POST")
    with urlopen(req, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))
    parts = result.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    text = " ".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise ValueError("Модель не вернула текстовую подсказку")
    return text

def gemini_chat(body):
    profile = body.get("profile", {})
    level = str(profile.get("level", "Средний"))[:40]
    focus = str(profile.get("focus", "Тактика"))[:80]
    system = SYSTEM_PROMPT + f" Уровень игрока: {level}. Область развития, на которую стоит обратить внимание: {focus}. Объясняй понятным языком, не выдумывай игровые факты и уточняй патч/режим, если это важно."
    contents = []
    for item in body.get("history", [])[-12:]:
        role = "model" if item.get("role") == "assistant" else "user"
        text = str(item.get("content", ""))[:1500]
        if text:
            contents.append({"role": role, "parts": [{"text": text}]})
    message = str(body.get("message", ""))[:1500]
    if not message:
        raise ValueError("Empty message")
    contents.append({"role": "user", "parts": [{"text": message}]})
    url = "https://generativelanguage.googleapis.com/v1beta/models/" + quote(GEMINI_MODEL, safe="") + ":generateContent"
    payload = {"system_instruction": {"parts": [{"text": system}]}, "contents": contents,
               "generationConfig": {"temperature": 0.4, "maxOutputTokens": 450}}
    req = Request(url, data=json.dumps(payload).encode("utf-8"), headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_KEY}, method="POST")
    with urlopen(req, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    parts = result.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    text = " ".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    if not text:
        raise ValueError("Модель не вернула ответ")
    return text

def openai_compatible_chat(body):
    profile = body.get("profile", {})
    system = SYSTEM_PROMPT + f" Уровень игрока: {str(profile.get('level', 'Средний'))[:40]}. Фокус развития: {str(profile.get('focus', 'Тактика'))[:80]}."
    messages = [{"role": "system", "content": system}]
    for item in body.get("history", [])[-12:]:
        role = item.get("role")
        if role in ("user", "assistant"):
            messages.append({"role": role, "content": str(item.get("content", ""))[:1500]})
    messages.append({"role": "user", "content": str(body.get("message", ""))[:1500]})
    payload = {"model": OPENAI_MODEL, "temperature": 0.4, "max_tokens": 450, "messages": messages}
    req = Request(OPENAI_BASE_URL + "/chat/completions", data=json.dumps(payload).encode("utf-8"), headers={"Authorization": "Bearer " + OPENAI_KEY, "Content-Type": "application/json"}, method="POST")
    with urlopen(req, timeout=30) as response:
        result = json.loads(response.read().decode("utf-8"))
    return str(result["choices"][0]["message"]["content"]).strip()

def openai_compatible_advice(image_data_url):
    payload = {
        "model": OPENAI_MODEL,
        "temperature": 0.25,
        "max_tokens": 100,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": [
                {"type": "text", "text": "Что игроку лучше сделать прямо сейчас? Дай одну короткую, полезную подсказку."},
                {"type": "image_url", "image_url": {"url": image_data_url, "detail": "low"}}
            ]}
        ]
    }
    req = Request(OPENAI_BASE_URL + "/chat/completions", data=json.dumps(payload).encode("utf-8"), headers={
        "Authorization": "Bearer " + OPENAI_KEY, "Content-Type": "application/json"
    }, method="POST")
    with urlopen(req, timeout=20) as response:
        result = json.loads(response.read().decode("utf-8"))
    content = result["choices"][0]["message"]["content"]
    if isinstance(content, list):
        content = " ".join(x.get("text", "") for x in content if isinstance(x, dict))
    return str(content).strip()

class Handler(BaseHTTPRequestHandler):
    def send_json(self, code, payload):
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/api/status":
            self.send_json(200, {"ai_configured": configured(), "provider": PROVIDER})
            return
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        data = (ROOT / "index.html").read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        if self.path not in ("/api/coach", "/api/chat"):
            self.send_error(404)
            return
        if APP_ACCESS_TOKEN and not hmac.compare_digest(self.headers.get("X-Coach-Token", ""), APP_ACCESS_TOKEN):
            self.send_json(401, {"error": "Неверный код доступа к серверу. Проверь его в настройках приложения."})
            return
        if not configured():
            self.send_json(503, {"error": "AI-провайдер не настроен на сервере. Добавь ключ провайдера в серверные секреты."})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 5_000_000:
                self.send_json(400, {"error": "Запрос пустой или превышает допустимый размер."})
                return
            body = json.loads(self.rfile.read(length))
            if self.path == "/api/chat":
                answer = gemini_chat(body) if PROVIDER == "gemini" else openai_compatible_chat(body)
                self.send_json(200, {"answer": answer[:4000]})
                return
            image = body.get("image", "")
            if not image.startswith("data:image/jpeg;base64,"):
                self.send_json(400, {"error": "Не распознал изображение с камеры."})
                return
            advice = gemini_advice(image) if PROVIDER == "gemini" else openai_compatible_advice(image)
            self.send_json(200, {"advice": advice[:700]})
        except HTTPError:
            # Do not return provider response bodies: they can contain sensitive diagnostics.
            self.send_json(502, {"error": "AI-сервис отклонил запрос. Проверь ключ, квоту и настройки модели."})
        except (URLError, TimeoutError):
            self.send_json(502, {"error": "Не удалось связаться с AI-сервисом. Проверь интернет и настройки."})
        except Exception:
            self.send_json(500, {"error": "Что-то пошло не так при обработке запроса."})

    def log_message(self, fmt, *args):
        # Avoid logging request bodies or captured images.
        print("%s - %s" % (self.address_string(), fmt % args))

if __name__ == "__main__":
    port = int(os.getenv("PORT", "8000"))
    print(f"Fortnite Coach backend listening on 0.0.0.0:{port} ({PROVIDER})")
    ThreadingHTTPServer(("0.0.0.0", port), Handler).serve_forever()
