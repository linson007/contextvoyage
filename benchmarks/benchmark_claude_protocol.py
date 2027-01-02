"""Exercise a generated Commerce entry through the Claude Code client.

Use only with benchmark_client_setup's disposable home, project, and known
read operation. A loopback HTTP fixture sends one predetermined tool request,
checks the result from the real client and stops. No vendor model is called.
"""

from __future__ import annotations

import json
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

PREFIX = "mcp__contextvoyage__"
CALL = "toolu_fixture"
DONE = "fixture_complete"


def response(block, stream):
    """Return one text or tool block in the client's requested transport."""
    action = block["type"] == "tool_use"
    stop = "tool_use" if action else "end_turn"
    usage = {"input_tokens": 1, "output_tokens": 1}
    body = dict(
        id="msg_fixture",
        type="message",
        role="assistant",
        model="fixture",
        content=[block],
        stop_reason=stop,
        stop_sequence=None,
        usage=usage,
    )
    if not stream:
        return "application/json", json.dumps(body).encode()
    if action:
        empty = dict(block, input={})
        delta = dict(type="input_json_delta", partial_json=json.dumps(block["input"]))
    else:
        empty = dict(type="text", text="")
        delta = dict(type="text_delta", text=block["text"])
    events = [
        dict(type="message_start", message=dict(body, content=[], stop_reason=None)),
        dict(type="content_block_start", index=0, content_block=empty),
        dict(type="content_block_delta", index=0, delta=delta),
        dict(type="content_block_stop", index=0),
        dict(type="message_delta", delta=dict(stop_reason=stop, stop_sequence=None), usage=usage),
        dict(type="message_stop"),
    ]
    return "text/event-stream", "".join(
        f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events
    ).encode()


def check_protocol(root, env, tools, name, arguments, verify):
    """Bind a single request to the exact generated server and the expected tool list."""
    chosen = PREFIX + name
    result = {}
    if name not in ("contextvoyage_explore", "review_change") or name not in tools:
        raise ValueError("Use one of the two Commerce test reads")

    def message(request):
        listed = sorted(
            t["name"][len(PREFIX) :] for t in request.get("tools", []) if t["name"].startswith(PREFIX)
        )
        if "tools" not in result:
            result["tools"] = listed
            if listed != sorted(tools):
                raise ValueError("Unexpected tool list")
            return dict(type="tool_use", name=chosen, id=CALL, input=arguments)
        blocks = request["messages"][-1]["content"]
        feedback = next(b for b in blocks if b["type"] == "tool_result" and b["tool_use_id"] == CALL)
        if feedback.get("is_error"):
            raise ValueError("Client rejected the read")
        content = feedback["content"]
        if isinstance(content, str):
            content = [dict(type="text", text=content)]
        result["caller"] = verify({"content": content}, name)
        return dict(type="text", text=DONE)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # No prompts, request details, headers or paths in logs.

        def do_POST(self):
            size = int(self.headers.get("Content-Length", "0"))
            if self.path.partition("?")[0] != "/v1/messages" or not 0 < size <= 2**20:
                self.send_error(404)
                return
            try:
                request = json.loads(self.rfile.read(size))
                kind, data = response(message(request), request.get("stream"))
            except (ValueError, TypeError, AssertionError, KeyError, IndexError, StopIteration) as exc:
                result["error"] = type(exc).__name__
                self.send_error(400)
                return
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with HTTPServer(("127.0.0.1", 0), Handler) as server:
        endpoint = f"http://127.0.0.1:{server.server_port}"
        local = dict(
            env,
            ANTHROPIC_BASE_URL=endpoint,
            ANTHROPIC_API_KEY="local-test",
            ENABLE_TOOL_SEARCH="false",
            NO_PROXY="127.0.0.1",
            HTTPS_PROXY=endpoint,
            HTTP_PROXY=endpoint,
            CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC="1",
        )
        thread = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        thread.start()
        try:
            run = subprocess.run(
                [
                    "claude",
                    "--bare",
                    "--print",
                    "--no-session-persistence",
                    "--disable-slash-commands",
                    "--strict-mcp-config",
                    "--mcp-config",
                    ".mcp.json",
                    "--allowedTools",
                    chosen,
                    "--tools",
                    "",
                    "--setting-sources",
                    "project",
                    "--system-prompt",
                    "Local Commerce protocol test.",
                    "--output-format",
                    "json",
                    "--",
                    "Commerce test.",
                ],
                cwd=root,
                env=local,
                stdin=subprocess.DEVNULL,
                text=True,
                capture_output=True,
                timeout=60,
            )
        finally:
            server.shutdown()
            thread.join()
    if run.returncode or "caller" not in result or "error" in result or DONE not in run.stdout:
        raise RuntimeError(
            f"Loopback read failed (exit {run.returncode}, listed {len(result.get('tools', ()))}, "
            f"result {result.get('error', 'incomplete')}). Check the client version."
        )
    return dict(result, transport="local deterministic fixture", model_turn=False)
