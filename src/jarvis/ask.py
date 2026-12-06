"""One stateless request to a manually started loopback llama-server."""

import json
import signal
from contextlib import closing, contextmanager
from http.client import HTTPConnection, HTTPException

MAX_PROMPT_BYTES = 4096
MAX_MEMORY_BYTES = 8192
MEMORY_CONTEXT_TOKENS = 4096
MAX_TOKENS = 256
MAX_RESPONSE_BYTES = 64 * 1024


class AskError(ValueError):
    """A local model request or reply could not be used."""


@contextmanager
def _request_deadline(timeout: float):
    # The foreground CLI owns SIGALRM only for the HTTP exchange.
    if any(signal.getitimer(signal.ITIMER_REAL)):
        raise AskError("cannot start request while a process alarm is active")

    def expire(signum, frame):
        raise TimeoutError

    previous = signal.signal(signal.SIGALRM, expire)
    try:
        try:
            signal.setitimer(signal.ITIMER_REAL, timeout)
            yield
        finally:
            signal.setitimer(signal.ITIMER_REAL, 0)
    finally:
        signal.signal(signal.SIGALRM, previous)


def _post(connection: HTTPConnection, path: str, payload: dict):
    connection.request("POST", path, json.dumps(payload).encode("utf-8"),
                       {"Content-Type": "application/json"})
    with connection.getresponse() as response:
        if response.status != 200:
            raise AskError(f"local server returned HTTP {response.status}")
        raw = response.read(MAX_RESPONSE_BYTES + 1)
    if len(raw) > MAX_RESPONSE_BYTES:
        raise AskError(f"reply exceeds {MAX_RESPONSE_BYTES} bytes")
    try:
        return json.loads(raw)
    except (ValueError, RecursionError):
        raise AskError("invalid reply from local server") from None


def _check_memory_tokens(connection: HTTPConnection, payload: dict) -> None:
    rendered = _post(connection, "/apply-template", payload)
    if not isinstance(rendered, dict) or not isinstance(rendered.get("prompt"), str) or not rendered["prompt"]:
        raise AskError("invalid rendered prompt from local server")
    # llama-server uses both special-token flags when consuming a chat prompt.
    counted = _post(connection, "/tokenize", {
        "content": rendered["prompt"], "add_special": True, "parse_special": True,
    })
    tokens = counted.get("tokens") if isinstance(counted, dict) else None
    if not isinstance(tokens, list) or not tokens or any(type(token) is not int or token < 0 for token in tokens):
        raise AskError("invalid prompt token count from local server")
    limit = MEMORY_CONTEXT_TOKENS - MAX_TOKENS
    if len(tokens) > limit:
        raise AskError(f"rendered memory prompt exceeds {limit} tokens ({len(tokens)} tokens)")


def ask(question: str, timeout: float, *, memory: bool = False) -> str:
    limit = MAX_MEMORY_BYTES if memory else MAX_PROMPT_BYTES
    try:
        if len(question) > limit or len(question.encode("utf-8")) > limit:
            raise AskError(f"question exceeds {limit} UTF-8 bytes")
    except UnicodeEncodeError:
        raise AskError("question is not valid UTF-8 text") from None

    payload = {
        "messages": [{"role": "user", "content": question}],
        "max_tokens": MAX_TOKENS,
        "stream": False,
        "cache_prompt": False,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    try:
        with _request_deadline(timeout), closing(HTTPConnection("127.0.0.1", 8080, timeout=timeout)) as connection:
            if memory:
                _check_memory_tokens(connection, payload)
            reply = _post(connection, "/v1/chat/completions", payload)
    except TimeoutError:
        raise AskError("local server timed out") from None
    except (OSError, HTTPException):
        raise AskError("local server unavailable or connection failed") from None
    try:
        choice = reply["choices"][0]
        message = choice["message"]
        answer = message["content"]
    except (ValueError, KeyError, IndexError, TypeError, RecursionError):
        raise AskError("invalid reply from local server") from None
    if isinstance(answer, str) and answer.strip():
        return answer
    if (answer is None or isinstance(answer, str)) and message.get("reasoning_content"):
        if choice.get("finish_reason") == "length":
            raise AskError("local server reached the token limit without a final answer")
        raise AskError("local server returned reasoning but no final answer")
    raise AskError("local server returned no text")
