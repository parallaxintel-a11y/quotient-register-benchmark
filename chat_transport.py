"""A sponsor-only adapter for a caller-supplied Chat Completions client.

No credentials, provider SDK, environment lookup or client construction here.
The ordinary offline tests supply a recorded or mocked callable.
"""

from runner import CAPS, EFFORT, MODEL, Reply


def parameters(request):
    if (
        request.model != MODEL
        or request.effort != EFFORT
        or request.phase not in CAPS
        or request.cap != CAPS[request.phase]
    ):
        raise ValueError("request differs from locked settings")
    return dict(
        model=MODEL,
        messages=[dict(role=role, content=body) for role, body in request.messages],
        max_completion_tokens=request.cap,
        reasoning_effort=EFFORT,
        n=1,
        store=False,
        stream=False,
        service_tier="default",
        prompt_cache_options={"mode": "explicit"},
    )


class ChatTransport:
    """Client owner supplies a local, conservative token bound and retains receipts."""

    def __init__(self, client, input_bound, save_receipt):
        if not callable(input_bound) or not callable(save_receipt):
            raise ValueError("require a local preflight and a private receipt sink")
        self.client = client.with_options(max_retries=0)
        self.bound = input_bound
        self.save_receipt = save_receipt

    def input_bound(self, request):
        return self.bound(parameters(request))

    def answer(self, request):
        body = parameters(request)
        # Exactly one sponsor-authorized request. Never widen a rejected cap or
        # make a second attempt here. The benchmark alone controls gate retries.
        response = self.client.chat.completions.create(**body)
        self.save_receipt(request.prompt_sha256, response)
        data = response.model_dump()
        if data.get("service_tier") not in (None, "default"):
            raise RuntimeError("check actual service tier")
        choices = data.get("choices")
        if (
            not choices
            or len(choices) != 1
            or choices[0].get("finish_reason") != "stop"
        ):
            raise RuntimeError("incomplete response, stop for operator review")
        msg = choices[0]["message"]
        if (
            msg.get("tool_calls")
            or msg.get("refusal")
            or type(msg.get("content")) is not str
        ):
            raise RuntimeError("expected one text reply")
        usage = data["usage"]
        inp, out = usage["prompt_tokens"], usage["completion_tokens"]
        if (
            type(inp) is not int
            or type(out) is not int
            or usage["total_tokens"] != inp + out
        ):
            raise RuntimeError("inconsistent provider usage")
        if (usage.get("completion_tokens_details") or {}).get("reasoning_tokens", 0):
            raise RuntimeError("unexpected hidden token usage")
        if (usage.get("prompt_tokens_details") or {}).get("cache_write_tokens", 0):
            raise RuntimeError("unexpected cache write charge")
        return Reply(msg["content"], inp, out, data["model"])
