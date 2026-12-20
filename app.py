"""SkidGPT: a chatbot powered by OpenRouter."""

from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import operator
import os
from pathlib import Path
import re
import urllib.error
import urllib.request


ROOT = Path(__file__).parent
MAX_REQUEST_BYTES = 64 * 1024
MAX_HISTORY_MESSAGES = 20
MAX_MESSAGE_LENGTH = 4000
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"


def load_env_file() -> None:
    env_path = ROOT / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip("\"'")
        if key and key not in os.environ:
            os.environ[key] = value


load_env_file()


def reply_to(message: str) -> str:
    """Answer common questions with a small set of predictable local rules."""
    text = message.strip()
    lower = text.lower()
    if not text:
        return "Type a message and I will do my best to help."
    if re.fullmatch(r"(hi|hello|hey|yo|good morning|good afternoon|good evening)[!. ]*", lower):
        return "Hey! I am SkidGPT. What can I help you with?"
    if re.search(r"\b(how are you|how is it going)\b", lower):
        return "I am doing well and ready to help. What are you working on?"
    if re.search(r"\b(your name|who are you|what are you|who made you)\b", lower):
        return "I am SkidGPT, your simple chat companion. I answer with basic local rules."
    if re.search(r"\b(bye|goodbye|see you)\b", lower):
        return "See you later! Come back whenever you want to chat."
    if re.search(r"\b(thank|thanks)\b", lower):
        return "You are welcome!"
    if re.search(r"\b(what can you do|what can you do for me|what all can you do|what can i ask you|what can you help me with|how can you help me|what are you capable of|what are your capabilities)\b", lower):
        return (
            "Here are a few things I can help with:\n\n"
            "• Answer greetings and tell a joke\n"
            "• Give the current date and time on this computer\n"
            "• Work out simple calculations and percentages\n"
            "• Explain basic Python, HTML, CSS, JavaScript, APIs, Git, and databases\n"
            "• Show simple Python examples, like functions and loops\n"
            "• Suggest first steps for debugging an error\n"
            "• Share a basic plan for starting a website\n\n"
            "I use local question-and-answer rules, so I only know a limited set of topics. I cannot browse the web or answer every open-ended question."
        )
    if re.search(r"\b(joke|make me laugh)\b", lower):
        return "Why did the computer get cold? It left its Windows open."

    percent = re.search(r"(-?\d+(?:\.\d+)?)\s*%\s*of\s*(-?\d+(?:\.\d+)?)", lower)
    if percent:
        value = float(percent.group(1)) * float(percent.group(2)) / 100
        return f"{percent.group(1)}% of {percent.group(2)} is {value:g}."
    calculation = re.search(r"(?:what is|calculate|compute|solve)?\s*(-?\d+(?:\.\d+)?)\s*([-+*/%]|\bplus\b|\bminus\b|\btimes\b|\bdivided by\b)\s*(-?\d+(?:\.\d+)?)", lower)
    if calculation:
        left = float(calculation.group(1))
        symbol = calculation.group(2)
        right = float(calculation.group(3))
        operations = {"+": operator.add, "plus": operator.add, "-": operator.sub, "minus": operator.sub,
                      "*": operator.mul, "times": operator.mul, "/": operator.truediv, "divided by": operator.truediv,
                      "%": operator.mod}
        try:
            result = operations[symbol](left, right)
            return f"{left:g} {symbol} {right:g} = {result:g}."
        except ZeroDivisionError:
            return "You cannot divide by zero."

    if re.search(r"\b(what is|explain)\s+(python|html|css|javascript|js)\b", lower):
        concepts = {
            "python": "Python is a general-purpose programming language known for readable syntax. It is used for automation, websites, data work, and many other tasks.",
            "html": "HTML describes the structure and content of a web page, such as headings, links, and forms.",
            "css": "CSS controls how a web page looks, including its colors, spacing, layout, and fonts.",
            "javascript": "JavaScript adds behavior to web pages, such as interactive buttons and live updates.",
            "js": "JavaScript adds behavior to web pages, such as interactive buttons and live updates.",
        }
        for name, answer in concepts.items():
            if re.search(rf"\b{re.escape(name)}\b", lower):
                return answer
    if re.search(r"\b(html|css|javascript|js)\b", lower) and re.search(r"\b(difference|compare|vs|versus)\b", lower):
        return "HTML gives a page its structure, CSS styles it, and JavaScript makes it interactive. They are often used together in a website."
    if re.search(r"\b(write|show|give|make|create)\b", lower) and re.search(r"\b(python|function)\b", lower) and re.search(r"\b(function|def)\b", lower):
        return "Here is a simple Python function:\n\n```python\ndef greet(name):\n    return f\"Hello, {name}!\"\n\nprint(greet(\"Sam\"))\n```"
    if re.search(r"\b(hello world|print hello)\b", lower) and re.search(r"\b(python|code|program)\b", lower):
        return "```python\nprint(\"Hello, world!\")\n```"
    if re.search(r"\b(for loop|loop)\b", lower) and re.search(r"\b(python|code|example)\b", lower):
        return "```python\nfor number in range(1, 6):\n    print(number)\n```\nThis prints the numbers 1 through 5."
    if re.search(r"\b(debug|debugging|error|traceback|bug)\b", lower):
        return "To debug it, read the last line of the error first, check the file and line number it names, then inspect the values used there. If you paste the error and the relevant code, I can help you reason through it."
    if re.search(r"\b(git|version control|commit|branch)\b", lower):
        return "Git tracks changes to files. Common commands are `git status` to inspect changes, `git add <file>` to stage a file, `git commit -m \"message\"` to save a snapshot, and `git log` to view commits."
    if re.search(r"\b(api|apis)\b", lower):
        return "An API is a defined way for programs to communicate. One program sends a request in an agreed format, and another returns a response."
    if re.search(r"\b(database|sql|table|query)\b", lower):
        return "A database stores and organizes information. In a relational database, data is kept in tables; SQL is commonly used to query and update those tables."
    if re.search(r"\b(website|web page|webpage)\b", lower) and re.search(r"\b(build|make|start|create)\b", lower):
        return "A simple website can start with an HTML file for content, a CSS file for styling, and JavaScript for interactions. Python can serve those files and handle form submissions."
    if re.search(r"\b(time|date|today)\b", lower):
        now = datetime.now().astimezone()
        return f"It is {now.strftime('%A, %B %d, %Y at %I:%M %p')} on this computer."
    if re.search(r"\b(python|programming|code|developer|coding)\b", lower):
        return "I can offer basic coding examples and explanations. Share the language, goal, and any error message, and I will try a local response."
    return "I do not know that one yet. I use basic local replies, so try asking a simple question."


def normalize_messages(data: object) -> list[dict[str, str]]:
    if not isinstance(data, dict):
        raise ValueError("Request body must be a JSON object.")

    messages = data.get("messages")
    if messages is None:
        message = data.get("message", "")
        if not isinstance(message, str):
            raise ValueError("message must be text")
        messages = [{"role": "user", "content": message}]
    if not isinstance(messages, list) or not messages:
        raise ValueError("Please send at least one message.")

    normalized = []
    for item in messages[-MAX_HISTORY_MESSAGES:]:
        if not isinstance(item, dict) or item.get("role") not in ("user", "assistant"):
            raise ValueError("Messages must have a user or assistant role.")
        content = item.get("content")
        if not isinstance(content, str):
            raise ValueError("Message content must be text.")
        content = content.strip()
        if content:
            normalized.append({
                "role": item["role"],
                "content": content[:MAX_MESSAGE_LENGTH],
            })

    if not normalized or normalized[-1]["role"] != "user":
        raise ValueError("The latest message must be from the user.")
    return normalized


def generate_reply(messages: list[dict[str, str]]) -> str:
    api_key = os.getenv("OPENROUTER_API_KEY", "").strip()
    if not api_key:
        latest_user_message = next(
            item["content"] for item in reversed(messages) if item["role"] == "user"
        )
        return reply_to(latest_user_message)

    model = os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini").strip()
    system_message = {
        "role": "system",
        "content": (
            "You are SkidGPT, a helpful and concise assistant. "
            "Answer accurately, admit uncertainty, and keep the user's current goal in mind."
        ),
    }
    payload = json.dumps({
        "model": model,
        "messages": [system_message, *messages[-MAX_HISTORY_MESSAGES:]],
    }).encode("utf-8")
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "HTTP-Referer": os.getenv("OPENROUTER_SITE_URL", "").strip(),
        "X-Title": os.getenv("OPENROUTER_APP_NAME", "SkidGPT").strip(),
    }
    request = urllib.request.Request(
        OPENROUTER_URL,
        data=payload,
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace").strip()
        print(f"OpenRouter HTTP error {error.code}: {detail}")
        return "OpenRouter could not process that request. Please check the API key, model name, and account balance."
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as error:
        print(f"OpenRouter request failed: {error}")
        return "I could not reach OpenRouter right now. Please try again shortly."

    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, AttributeError, TypeError):
        print(f"Unexpected OpenRouter response: {data}")
        return "OpenRouter returned an unexpected response. Please try again."


class SkidGPTHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/api/status":
            self.send_json(200, {
                "provider": "openrouter",
                "configured": bool(os.getenv("OPENROUTER_API_KEY", "").strip()),
                "model": os.getenv("OPENROUTER_MODEL", "openai/gpt-4o-mini").strip(),
            })
            return
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        try:
            page = (ROOT / "index.html").read_bytes()
        except OSError as error:
            print(f"Could not load index.html: {error}")
            self.send_error(500)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(page)

    def do_HEAD(self):
        if self.path not in ("/", "/index.html"):
            self.send_error(404)
            return
        try:
            size = (ROOT / "index.html").stat().st_size
        except OSError as error:
            print(f"Could not inspect index.html: {error}")
            self.send_error(500)
            return
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(size))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

    def do_POST(self):
        if self.path != "/api/chat":
            self.send_error(404)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size <= 0:
                raise ValueError("Request body is empty.")
            if size > MAX_REQUEST_BYTES:
                self.send_json(413, {"error": "The request is too large."})
                return
            data = json.loads(self.rfile.read(size))
            messages = normalize_messages(data)
        except (ValueError, json.JSONDecodeError):
            self.send_json(400, {"error": "Please send a valid text message."})
            return

        self.send_json(200, {"reply": generate_reply(messages)})

    def send_json(self, status, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format, *args):
        print(f"{self.address_string()} - {format % args}")


if __name__ == "__main__":
    server = HTTPServer(("127.0.0.1", 8002), SkidGPTHandler)
    print("SkidGPT is running at http://127.0.0.1:8002")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nSkidGPT server stopped.")
    finally:
        server.server_close()
