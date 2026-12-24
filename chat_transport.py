"""A sponsor-only adapter for a caller-supplied Chat Completions client.

No credentials, provider SDK, environment lookup or client construction here.
The ordinary offline tests supply a recorded or mocked callable.
"""

from budget import CACHE_MIN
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
        prompt_cache_options={"mode": "implicit", "ttl": "30m"},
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
        if not choices or len(choices) != 1:
            raise RuntimeError("need exactly one completion")
        choice = choices[0]
        reason = choice.get("finish_reason")
        message = choice.get("message") or {}
        if (
            not isinstance(message, dict)
            or message.get("tool_calls")
            or message.get("function_call")
        ):
            raise RuntimeError("unexpected output channel")
        usage = data.get("usage")
        if not isinstance(usage, dict):
            raise RuntimeError("missing usage, reconcile the request")
        inp, out, total = (
            usage.get(k) for k in ("prompt_tokens", "completion_tokens", "total_tokens")
        )
        if any(type(v) is not int for v in (inp, out, total)) or total != inp + out:
            raise RuntimeError("inconsistent provider usage")
        completion = usage.get("completion_tokens_details") or {}
        if not isinstance(completion, dict) or any(
            completion.get(k)
            for k in (
                "reasoning_tokens",
                "audio_tokens",
                "accepted_prediction_tokens",
                "rejected_prediction_tokens",
            )
        ):
            raise RuntimeError("unexpected hidden token usage")
        details = usage.get("prompt_tokens_details") or {}
        if (
            not isinstance(details, dict)
            or details.get("audio_tokens")
            or details.get("image_tokens")
        ):
            raise RuntimeError("invalid input breakdown")
        # Missing optional counts default to zero for sub-threshold prompts.
        # For eligible inputs, preserve uncertainty instead of assuming a rate.
        reads = details.get("cached_tokens")
        writes = details.get("cache_write_tokens")
        if inp >= CACHE_MIN and (reads is None or writes is None):
            raise RuntimeError("missing cache accounting, reconcile the request")
        if reads is None:
            reads = 0
        if writes is None:
            writes = 0
        if inp < CACHE_MIN and (reads or writes):
            raise RuntimeError("unexpected cache usage below threshold")
        result = Reply(
            message.get("content"),
            inp,
            out,
            data.get("model"),
            reads,
            writes,
            reason,
            message.get("refusal"),
        )
        try:
            result.validate(inp, request.cap, None)
        except ValueError as exc:
            raise RuntimeError("invalid usage or finish status") from exc
        return result
