"""Structured-output LLM gateway with deadlines and explicit fallback accounting."""
import asyncio
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
import json
import logging
import os
from time import perf_counter
from typing import Awaitable, Callable, Literal
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

request_log = logging.getLogger("llm_gateway.requests")

class SafeValidationError(BaseModel):
    error: Literal["Invalid request"]
    request_id: str

class Query(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    message: str = Field(min_length=1, max_length=4000)

class Answer(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    category: Literal["billing", "technical", "general"]
    summary: str = Field(min_length=1, max_length=400)

class Usage(BaseModel):
    model_config = ConfigDict(extra="ignore", strict=True)
    prompt_tokens: int = Field(ge=0, le=10_000_000)
    completion_tokens: int = Field(ge=0, le=10_000_000)

@dataclass(frozen=True)
class Result:
    content: str
    usage: Usage | None

@dataclass(frozen=True)
class Provider:
    name: str
    complete: Callable[[str], Awaitable[Result]]
    # Dollars per one million tokens, from operator-supplied estimates.
    rates: tuple[Decimal, Decimal] | None = None

    def estimate(self, usage):
        if usage is None or self.rates is None:
            return None
        return str((usage.prompt_tokens * self.rates[0] + usage.completion_tokens * self.rates[1])
                   .scaleb(-6).quantize(Decimal("0.00000001")))

class ProviderError(Exception):
    def __init__(self, code, *, fallback=True, usage=None):
        super().__init__(code)
        self.code = code
        self.fallback = fallback
        self.usage = usage

class NoResult(Exception):
    def __init__(self, attempts, status):
        super().__init__("No usable model result")
        self.attempts = attempts
        self.status = status

def attempt_entry(provider, started, result, usage=None):
    return {"provider":provider.name, "outcome":result,
            "latency_ms":round((perf_counter()-started)*1000, 2),
            "usage":usage.model_dump() if usage else None,
            "estimated_cost_usd":provider.estimate(usage)}

async def route(message, providers, *, total_timeout=4.0, attempt_timeout=1.5):
    if total_timeout <= 0 or attempt_timeout <= 0:
        raise ValueError("Timeout budgets must be positive")
    expires = perf_counter() + total_timeout
    attempts = []
    for provider in providers:
        remaining = expires - perf_counter()
        if remaining <= 0:
            break
        started = perf_counter()
        try:
            async with asyncio.timeout(min(remaining, attempt_timeout)):
                result = await provider.complete(message)
            try:
                answer = Answer.model_validate_json(result.content)
            except ValidationError as exc:
                raise ProviderError("invalid_structured_output", usage=result.usage) from exc
        except TimeoutError:
            attempts.append(attempt_entry(provider, started, "timeout"))
        except ProviderError as exc:
            attempts.append(attempt_entry(provider, started, exc.code, exc.usage))
            if not exc.fallback:
                raise NoResult(attempts, 502) from exc
        else:
            attempts.append(attempt_entry(provider, started, "success", result.usage))
            return {"answer":answer.model_dump(), "provider":provider.name,
                    "fallback_used":len(attempts)>1, "attempts":attempts}
    status = 504 if perf_counter() >= expires or (attempts and all(x["outcome"]=="timeout" for x in attempts)) else 502
    raise NoResult(attempts, status)

def mock_provider(name, behavior):
    async def complete(message):
        if behavior == "timeout":
            await asyncio.sleep(10)
        if behavior == "rate-limit":
            raise ProviderError("rate_limited")
        usage = Usage(prompt_tokens=max(1,len(message.split())),completion_tokens=8)
        if behavior == "invalid":
            return Result('{"category":"not-a-category","summary":"Invalid mock"}',usage)
        category = "billing" if any(w in message.lower() for w in ("bill","invoice")) else "technical" if any(w in message.lower() for w in ("error","timeout")) else "general"
        return Result(json.dumps({"category":category,"summary":f"Route ticket to {category} support."}),usage)
    return Provider(name, complete, (Decimal("0.10"), Decimal("0.20")))

def parse_usage(raw):
    try:
        return Usage.model_validate(raw)
    except ValidationError:
        return None

def compatible_provider(name, endpoint, key, model, rates=None, *, transport=None):
    """Opt-in server-configured HTTPS endpoint; callers cannot choose endpoints."""
    import urllib.parse
    parsed = urllib.parse.urlsplit(endpoint)
    if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment or parsed.query:
        raise ValueError(f"{name} requires an HTTPS endpoint with no credentials, query or fragment")
    if not key or not model:
        raise ValueError(f"{name} requires an API key and model")
    async def complete(message):
        try:
            async with httpx.AsyncClient(transport=transport, follow_redirects=False, timeout=None, trust_env=False) as client:
                response = await client.post(endpoint, headers={"Authorization":f"Bearer {key}"},
                    json={"model":model,"messages":[
                        {"role":"system","content":'Classify the ticket. Respond only with JSON: {"category":"billing|technical|general","summary":"short string"}.'},
                        {"role":"user","content":message}
                    ],"response_format":{"type":"json_object"},"max_tokens":250})
        except httpx.TransportError as exc:
            raise ProviderError("transport_error") from exc
        if not 200 <= response.status_code < 300:
            c = response.status_code
            raise ProviderError("rate_limited" if c==429 else "upstream_error" if c>=500 else "upstream_rejected",
                                fallback=c in (408,429) or c>=500)
        usage = None
        try:
            data = response.json()
            usage = parse_usage(data.get("usage"))
            output = data["choices"][0]["message"]["content"]
            if not isinstance(output,str):
                raise ValueError("expected string content")
            return Result(output, usage)
        except (ValueError, TypeError, KeyError, IndexError, AttributeError) as exc:
            raise ProviderError("invalid_provider_response", usage=usage) from exc
    return Provider(name,complete,rates)

def env_providers():
    mode = os.environ.get("LLM_MODE", "mock")
    if mode == "mock":
        return [mock_provider("mock-primary","timeout"), mock_provider("mock-secondary","ok")]
    if mode != "live":
        raise ValueError("LLM_MODE must be mock or live")
    providers = []
    for n in ("PRIMARY","SECONDARY"):
        prefix = f"LLM_{n}_"
        inp, out = (os.getenv(prefix+x) for x in ("INPUT_USD_PER_M","OUTPUT_USD_PER_M"))
        rates = None
        if inp is not None or out is not None:
            try:
                if inp is None or out is None: raise InvalidOperation
                rates = (Decimal(inp),Decimal(out))
                if not all(x.is_finite() and 0<=x<=100_000 for x in rates): raise InvalidOperation
            except InvalidOperation as exc:
                raise ValueError(f"Invalid rate pair for {n}") from exc
        providers.append(compatible_provider(n.lower(), *(os.getenv(prefix+x,"") for x in ("URL","API_KEY","MODEL")), rates))
    return providers

def create_app(providers=None, total_timeout=None, attempt_timeout=None):
    if providers is None:
        providers = env_providers()
    mock = bool(providers) and all(p.name.startswith("mock-") for p in providers)
    if total_timeout is None:
        total_timeout = 4.0
    if attempt_timeout is None:
        attempt_timeout = 0.04 if mock else 1.5
    app = FastAPI(title="LLM Gateway with Fallbacks")

    @app.middleware("http")
    async def classify_event(request: Request, call_next):
        if request.method != "POST" or request.url.path != "/classify":
            return await call_next(request)
        started = perf_counter()
        request_id = str(uuid4())
        request.state.classify_id = request_id
        try:
            response = await call_next(request)
        except Exception:
            # Boundary: do not return or log an unexpected exception or its
            # traceback, which could contain provider or request data.
            response = JSONResponse(status_code=500, content={
                "error": "Internal error", "request_id": request_id,
            })
        response.headers["X-Request-ID"] = request_id
        request_log.info("%s", json.dumps({
            "event": "classify_request",
            "request_id": request_id,
            "status": response.status_code,
            "elapsed_ms": round((perf_counter() - started) * 1000, 2),
        }))
        return response

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request: Request, _exc: RequestValidationError):
        # FastAPI's default validation errors may include rejected input.
        request_id = getattr(request.state, "classify_id", None) or str(uuid4())
        return JSONResponse(status_code=422, content={
            "error": "Invalid request", "request_id": request_id,
        }, headers={"X-Request-ID": request_id})

    @app.post("/classify", responses={422: {"model": SafeValidationError, "description": "Invalid request"}})
    async def classify(query: Query):
        try:
            return await route(query.message, providers, total_timeout=total_timeout, attempt_timeout=attempt_timeout)
        except NoResult as exc:
            raise HTTPException(exc.status, {"error":"No usable provider response","attempts":exc.attempts}) from exc

    @app.get("/health")
    async def health():
        return {"status":"ok","mode":"mock" if mock else "configured"}

    return app
