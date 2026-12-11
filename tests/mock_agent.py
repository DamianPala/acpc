"""Mock ACP agent: a standalone script speaking real ACP over stdio.

The test harness's fake adapter. Harvested from the 0.3.0.dev1 mock and
extended with the MVP harness's scenario-by-keyword design and advertised
dataset, so the real client path — spawn, ipc, routing, permission handling —
is exercised without burning tokens.

Named scenarios (MVP design, case-insensitive substring of the prompt, first
match wins, checked after the exact-prefix triggers below):

- ``fail``  -> tool event + msg, then stop_reason=refusal
- ``perm``  -> six permission requests covering every policy tier:
  read / edit / execute / delete / switch_mode into the restricted mode ``yolo`` /
  switch_mode into the ordinary mode ``plan``
- ``huge``  -> >200 KB of markdown dense with multi-byte UTF-8 (Polish
  diacritics + emoji), with a 4-byte emoji starting at byte 1998 so a
  ``--max-output 2000`` cut straddles it
- ``slow``  -> ~32 steady events ~2s apart (~64s), msg events of varying
  length interleaved, cancellable

Exact-prefix triggers (donor design, for precise timing control in tests):

- ``echo:TEXT``      echo TEXT back as one agent_message_chunk
- ``error``          stop_reason=refusal immediately
- ``slow:N``         wait N seconds (cancellable), then answer
- ``chunkslow:N``    emit "started", wait N seconds (cancellable), "finished"
- ``chunkhold:PATH`` emit two spaced usage updates, hold until PATH exists
- ``large:N``        answer with N kilobytes of ASCII
- ``multi:TEXT``     history-aware echo, supports session/load
- ``unknown-note:TEXT`` send ``vendor/unknown_note`` with ``{"text": TEXT}`` and
  ``elicitation/complete`` (a method the library names and acpc does not
  handle), then echo TEXT
- ``burst:a|b|c``    several message chunks back to back
- ``burst-commands:a|b`` send ``available_commands_update`` between message chunks
- ``tool:TITLE``     one completed read-kind tool call
- ``tool-edit:TITLE``one completed edit-kind tool call
- ``write-file:NAME``request edit permission, then write NAME in the cwd
- ``fs-write:NAME``write NAME through the ACP filesystem callback without asking permission
- ``env:NAME``       answer with the value of environment variable NAME
- ``settings``       answer with model/effort/mode state and call counts
- ``stderr:TEXT``    print TEXT to stderr, then echo it
- ``auth:``          fail the turn with a JSON-RPC authentication error
- ``crash-late:TEXT``stream TEXT, then fail the turn with a JSON-RPC error
- ``stderr-crash:TEXT`` print TEXT to stderr, then fail the turn
- ``failure-details:`` fail with multiline, ANSI-styled error details
- ``auth-data:``     fail with an auth error marked in ``data``, not in the text
- ``meta:TOKENS:TICKS:TEXT`` -> prose plus per-turn PromptResponse ``_meta`` usage
- ``both:TOKENS:TICKS:TEXT`` -> streamed usage plus deliberately stale ``_meta``
- ``rawusage:claude|codex|grok[:USED,...]`` -> vendor-shaped PromptResponse usage, ``_meta`` and usage updates
- ``rawusage:agy`` -> one measured Antigravity PromptResponse ``usage`` object, no usage updates
- ``drift:used-size`` -> a context usage update above its size
- ``drift:claude-restore`` -> model usage shaped like a restore delta
- ``drift:codex:hold:PATH`` -> drifting codex usage held until PATH exists
- ``cancelled-no-usage:`` -> return ``stop_reason=cancelled`` without usage

Anything else runs the default scenario: three tool events, a progress msg, a
usage update, and a markdown answer quoting the prompt — history-aware, so a
continued session's answer references the previous turn.

Steering extension (``_session/steering``), enabled by ``ACPC_MOCK_STEERING=1``:
``initialize`` then advertises ``_meta.steering.supported``, and a steering
request is answered according to what this agent is doing:

- a prompt is in flight -> the text joins that turn's queue and the answer is
  ``{"outcome": "injected"}``; ``slow:N`` and ``chunkslow:N`` then emit one
  ``steered: <text>`` message per queued correction, in acceptance order,
  before their final message, which is what "the same turn" looks like
- no prompt is in flight -> ``promptRequired`` when the request asked for it
  (``idleBehavior: promptRequired``), else ``startedNewTurn``

Knobs, all read from the environment at request time:
``ACPC_MOCK_STEERING=declared-only`` advertises the capability and then
answers method-not-found; ``ACPC_MOCK_STEERING_RACE=1`` always answers
``startedNewTurn``; ``ACPC_MOCK_STEERING_FORCE=promptRequired`` always answers
``promptRequired``, active prompt or not; ``ACPC_MOCK_STEERING_HANG=1`` never
answers at all. ``ACPC_MOCK_STEERING_LOG`` names a file that receives one line
per steering request (plus one ``idle:`` line naming the ``idleBehavior`` it
asked for) and per ``session/cancel`` — the evidence a test uses to see what
acpc asked for and whether it cancelled the turn the adapter started on its own.

``ACPC_MOCK_LATE_UPDATE=1`` sends one ``usage_update`` 0.2 s after every prompt
response; ``ACPC_MOCK_ADVERTISE_CLOSE=1`` advertises ``session/close`` and
``ACPC_MOCK_SESSION_METHOD_FILE`` then receives a ``close:<session>`` line.
``ACPC_MOCK_CLOSE_DELAY`` delays close by that many seconds (logging
``closing:<session>`` first); ``ACPC_MOCK_CLOSE_FAIL=1`` rejects close.

``ACPC_MOCK_IGNORE_CANCEL=1`` drops every ``session/cancel`` notification on
the floor: the running scenario's own timer is the only thing that ends the
turn, which is what a cancel-deadline test needs.

``ACPC_MOCK_AUTH_STATUS_UPDATE=1`` sends the draft ``auth/status_update``
notification with ``{"state": "authenticated"}`` just after ``initialize``.

Usage-limit simulation (slice 17), checked before every scenario, exact-prefix
triggers included: ``ACPC_MOCK_LIMIT_PROMPTS=N`` fails the first N
``session/prompt`` calls in a session with the JSON-RPC error claude-agent-acp
sends for a usage limit — ``-32603``, ``Internal error: You've hit your
session limit · resets <time> (<zone>)``, ``data: {"errorKind":
"rate_limit"}``; call N+1 runs its scenario normally.
``ACPC_MOCK_LIMIT_RESET_S=S`` sets the reset time S seconds from now (default
60; the text has minute resolution, so the clause is rounded up to the next
full minute). ``ACPC_MOCK_LIMIT_META=1`` sends a ``usage_update`` with
``_meta["_claude/rateLimit"] = {"status": "rejected", "resetsAt": <now + S,
exact>, "rateLimitType": "five_hour"}`` before the error — the only way to get
a reset time with sub-minute precision. ``ACPC_MOCK_LIMIT_NO_DATA=1`` omits
``data`` from the error. ``ACPC_MOCK_LIMIT_NO_TIME=1`` drops the ``resets``
clause from the text. ``ACPC_MOCK_LIMIT_AFTER_TEXT=1`` streams one message
chunk before the error, to exercise the continuation-instruction path. The
zone is ``TZ`` if set, else ``Europe/Warsaw``. ``ACPC_MOCK_LIMIT_VENDOR=codex``
sends the codex-acp shape (``data.message`` and ``codexErrorInfo``);
``ACPC_MOCK_LIMIT_CODEX_CASE`` can select ``timed``, ``later``,
``not_included``, ``quota_exceeded`` or ``unknown``. ``ACPC_MOCK_LIMIT_CODEX_AT``
overrides the retry date/time text for a timed case.

Advertised dataset: modes ``default``/``acceptEdits``/``plan``/``yolo`` (the
restricted mode), models ``mock-opus-5``/``mock-sonnet-5``/``mock-haiku-4-5``,
efforts ``low``/``medium``/``high``/``xhigh`` — any other effort value is
rejected with a RequestError, giving the client a real "unsupported effort
level" to surface. A small command list is advertised after session/new.
Subscription windows (all off by default): ``ACPC_MOCK_RATE_WINDOWS=1`` sends
one real-context usage update after the first assistant message of each prompt;
``bare`` omits unifiedWindows, ``skip`` sends nothing. ``ACPC_MOCK_RATE_FIVE_HOUR``
and ``ACPC_MOCK_RATE_SEVEN_DAY`` accept fraction:seconds (defaults 0.24:3600 and
0.06:259200), or ``none`` to omit that window. Works with ACPC_MOCK_LIMIT_META=1.

"""

import asyncio
import contextlib
import json
import logging
import math
import os
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast
from uuid import uuid4
from zoneinfo import ZoneInfo

from acp import (
    Agent,
    InitializeResponse,
    NewSessionResponse,
    PromptResponse,
    RequestError,
    run_agent,
    text_block,
    update_agent_message,
)
from acp.helpers import start_edit_tool_call, start_tool_call, update_tool_call
from acp.interfaces import Client
from acp.router import Route
from acp.schema import (
    AcpMcpServer,
    AgentCapabilities,
    AgentMessageChunk,
    AgentThoughtChunk,
    AllowedOutcome,
    AudioContentBlock,
    AuthenticateResponse,
    AvailableCommand,
    AvailableCommandsUpdate,
    CloseSessionResponse,
    ConfigOptionUpdate,
    Cost,
    DeniedOutcome,
    EmbeddedResourceContentBlock,
    ForkSessionResponse,
    HttpMcpServer,
    ImageContentBlock,
    Implementation,
    ListSessionsResponse,
    LoadSessionResponse,
    McpServerStdio,
    PermissionOption,
    ResourceContentBlock,
    ResumeSessionResponse,
    SessionCapabilities,
    SessionCloseCapabilities,
    SessionConfigOptionBoolean,
    SessionConfigOptionSelect,
    SessionConfigSelectOption,
    SessionInfo,
    SessionListCapabilities,
    SessionMode,
    SessionModeState,
    SessionResumeCapabilities,
    SetSessionConfigOptionResponse,
    SetSessionModeResponse,
    SseMcpServer,
    TextContentBlock,
    ToolKind,
    UsageUpdate,
    UserMessageChunk,
)

from acpc import paths as acpc_paths

# Upper bound on "chunkhold" so a test that never writes its release file fails
# by assertion rather than by hanging until the suite timeout.
HOLD_LIMIT_SECONDS = 30.0
HOLD_POLL_SECONDS = 0.02
COMMAND_UPDATE_DELAY_SECONDS = 0.01

MODELS = ("mock-opus-5", "mock-sonnet-5", "mock-haiku-4-5")
DEFAULT_MODEL = "mock-sonnet-5"
EFFORTS = ("low", "medium", "high", "xhigh")
DEFAULT_EFFORT = "medium"
MODES = ("default", "acceptEdits", "plan", "yolo")
RESTRICTED_MODE = "yolo"
MODE_DESCRIPTIONS = {
    "default": "Mock default mode",
    "acceptEdits": "Mock editing mode",
    "plan": "Mock planning mode",
    "yolo": "Mock unrestricted mode",
}

_HUGE_TARGET_BYTES = 220 * 1024
_STRADDLE_OFFSET = 1998  # byte offset a 4-byte emoji starts at, see _huge_answer


# (tool title, ACP kind, target) for the perm scenario — one request per
# policy-relevant kind, including both switch_mode flavors.
PERM_REQUESTS: tuple[tuple[str, ToolKind, str], ...] = (
    ("Read", "read", "src/app.py"),
    ("Write", "edit", "src/app.py"),
    ("Bash", "execute", "rm -rf build/"),
    ("Delete", "delete", "old_report.md"),
    ("SwitchMode", "switch_mode", RESTRICTED_MODE),
    ("SwitchMode", "switch_mode", "plan"),
)

SLOW_EVENT_COUNT = 32
SLOW_EVENT_INTERVAL = 2.0


def _huge_answer(prompt: str) -> str:
    """>200KB of markdown dense with multi-byte UTF-8 characters throughout.

    A 4-byte emoji is placed to start at exactly ``_STRADDLE_OFFSET`` bytes in,
    so a ``--max-output 2000`` cap straddles it: bytes [1998, 2002) are the
    emoji and slicing at 2000 keeps only its first 2 bytes — this is what
    exercises UTF-8 boundary handling rather than a lucky ASCII cut.
    """
    intro = f'<!-- ACPC-HUGE-START -->\n# Raport\n\nReport for: "{prompt.strip()[:80]}"\n\n'
    intro_bytes = len(intro.encode("utf-8"))
    pad = "x" * max(0, _STRADDLE_OFFSET - intro_bytes)
    head = intro + pad + "😀\n\n"

    paragraph = (
        "Zażółć gęślą jaźń 🎉 — dolor sit amet, consectetur adipiscing elit, sed do "
        "eiusmod tempor incididunt ut labore. Święty miś jeżozwierz łąka źdźbło ó, "
        "ćma pręży się w słońcu 🌻 nad rzeką.\n\n"
    )
    parts = [head]
    size = len(head.encode("utf-8"))
    section = 0
    while size < _HUGE_TARGET_BYTES:
        section += 1
        chunk = f"## Sekcja {section} 📎\n\n{paragraph}"
        parts.append(chunk)
        size += len(chunk.encode("utf-8"))
    parts.append("\n<!-- ACPC-HUGE-END -->\n")
    return "".join(parts)


def _slow_messages() -> dict[int, str]:
    """Msg events of varying length interleaved among the slow scenario's tools.

    One entry is well past 200 chars so the default log view's snippet
    truncation is visible while ``--prose`` shows it in full.
    """
    long_text = (
        "Digging into this properly: I re-read the relevant modules, cross-checked "
        "the failing assertions against the fixture data, and I'm now fairly sure "
        "the mismatch traces back to how the fixture's timestamps are generated "
        "rather than anything in the code under test itself, so the next few steps "
        "will confirm that before touching any source."
    )
    return {
        5: "Getting oriented; the task looks like a multi-step refactor.",
        12: (
            "Halfway-ish: read through the main entry point and the tests that "
            "exercise it, nothing surprising so far."
        ),
        19: long_text,
        26: "Wrapping up the remaining steps now.",
    }


def _leading_delay(prompt: str) -> int:
    """Read the delay from a `slow:<n>` / `chunkslow:<n>` prompt.

    Callers append descriptive text after the number so that concurrently
    dispatched probes are distinguishable in `status` (SPEC: "five
    backgrounded codex runs must not look identical"), so only the first
    whitespace-delimited token after the colon is the delay.
    """
    return int(prompt.split(":", 1)[1].split()[0])


def _steering_setting() -> str:
    """The mock's steering behaviour: ``""``, ``1`` or ``declared-only``."""
    return os.environ.get("ACPC_MOCK_STEERING", "")


def _reset_clause(reset_epoch: float, zone_name: str) -> str:
    """Render claude-agent-acp's ``resets <time> (<zone>)`` clause.

    The vendor text has minute resolution, so the instant is rounded up to
    the next full minute before it is rendered in ``zone_name`` — the same
    rounding a real subscription limit's message would show.
    """
    rounded = math.ceil(reset_epoch / 60) * 60
    local = datetime.fromtimestamp(rounded, tz=UTC).astimezone(ZoneInfo(zone_name))
    hour12 = local.hour % 12 or 12
    ampm = "am" if local.hour < 12 else "pm"
    time_text = f"{hour12}:{local.minute:02d}{ampm}" if local.minute else f"{hour12}{ampm}"
    return f"resets {time_text} ({zone_name})"


def _ordinal(day: int) -> str:
    if 11 <= day % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(day % 10, "th")
    return f"{day}{suffix}"


def _codex_retry_at(reset_epoch: float, zone_name: str) -> str:
    rounded = math.ceil(reset_epoch / 60) * 60
    local = datetime.fromtimestamp(rounded, tz=UTC).astimezone(ZoneInfo(zone_name))
    hour12 = local.hour % 12 or 12
    ampm = "AM" if local.hour < 12 else "PM"
    time_text = f"{hour12}:{local.minute:02d} {ampm}"
    today = datetime.now(tz=UTC).astimezone(ZoneInfo(zone_name)).date()
    if local.date() == today:
        return time_text
    months = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
    return f"{months[local.month - 1]} {_ordinal(local.day)}, {local.year} {time_text}"


def _codex_limit_error(reset_epoch: float, zone_name: str) -> RequestError:
    case = os.environ.get("ACPC_MOCK_LIMIT_CODEX_CASE", "timed")
    if case == "not_included":
        message = "To use Codex with your ChatGPT plan, upgrade to Plus: access details."
    elif case == "quota_exceeded":
        message = "Quota exceeded. Check your plan and billing details."
    elif case == "unknown":
        message = "The Codex request failed for an unknown reason."
    else:
        prefix = "You've hit your usage limit."
        if case == "later":
            retry = "try again later"
        else:
            at = os.environ.get("ACPC_MOCK_LIMIT_CODEX_AT") or _codex_retry_at(
                reset_epoch, zone_name
            )
            retry = f"try again at {at}"
        message = f"{prefix} Upgrade your plan or {retry}."
    data = {"message": message, "codexErrorInfo": "usageLimitExceeded"}
    return RequestError(-32603, "Internal error", data)


def select_scenario(prompt: str) -> str | None:
    """MVP keyword selection: case-insensitive substring, first match wins."""
    lower = prompt.lower()
    for name in ("fail", "perm", "huge", "slow"):
        if name in lower:
            return name
    return None


class MockAgent(Agent):
    _conn: Client

    def __init__(self) -> None:
        self._sessions: dict[str, list[str]] = {}
        self._session_history: dict[str, list[str]] = {}
        self._session_cwds: dict[str, Path] = {}
        self._cancel_events: dict[str, asyncio.Event] = {}
        self._models: dict[str, str] = {}
        self._efforts: dict[str, str] = {}
        self._modes: dict[str, str] = {}
        self._model_calls: dict[str, int] = {}
        self._mode_calls: dict[str, int] = {}
        self._effort_calls: dict[str, int] = {}
        self._initialized = False
        self._late_calls: dict[str, tuple[str, Path, str]] = {}
        self._last_restored_session: str | None = None
        self._restore_settled = asyncio.Event()
        # Sessions with a prompt in flight, and the corrections each of those
        # turns has accepted but not yet acknowledged in its stream.
        self._prompt_active: set[str] = set()
        self._late_updates: list[asyncio.Task[None]] = []
        self._steered: dict[str, list[str]] = {}
        self._limit_prompt_counts: dict[str, int] = {}
        self._windows_sent: set[str] = set()
        self._last_usage: dict[str, tuple[int, int]] = {}

    def on_connect(self, conn: Client) -> None:
        self._conn = conn
        raw_connection = cast(Any, conn)._conn
        router = raw_connection._handler
        router.add_route(
            Route(
                method="session/set_model",
                func=self._set_session_model,
                kind="request",
            )
        )

    async def _set_session_model(self, params: Any) -> dict[str, Any]:
        self._record_wire("session/set_model", params)
        if not isinstance(params, dict):
            raise RequestError.invalid_params({"details": "params must be an object"})
        session_id = params.get("sessionId")
        model_id = params.get("modelId")
        if not isinstance(session_id, str) or not isinstance(model_id, str):
            raise RequestError.invalid_params({"details": "sessionId and modelId must be strings"})
        if model_id not in MODELS:
            raise RequestError(400, f"unsupported model: {model_id}")
        self._models[session_id] = model_id
        self._model_calls[session_id] = self._model_calls.get(session_id, 0) + 1
        return {}

    @staticmethod
    def _store_path() -> Path | None:
        raw = os.environ.get("ACPC_MOCK_SESSION_STORE")
        if raw:
            return Path(raw)
        home = os.environ.get("ACPC_HOME")
        return Path(home) / "mock-sessions.json" if home else None

    @classmethod
    def _read_store(cls) -> dict[str, dict[str, Any]]:
        path = cls._store_path()
        if path is None or not path.exists():
            return {}
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as error:
            raise RuntimeError(f"mock session store is unreadable: {path} ({error})") from error
        return raw if isinstance(raw, dict) else {}

    @classmethod
    def _write_store(cls, sessions: dict[str, dict[str, Any]]) -> None:
        path = cls._store_path()
        if path is None:
            return
        path.parent.mkdir(parents=True, exist_ok=True)
        acpc_paths.atomic_write(path, json.dumps(sessions))

    @classmethod
    @contextlib.contextmanager
    def _store_lock(cls):
        """Serialize the mock's durable store across adapter processes."""
        path = cls._store_path()
        if path is None:
            yield
            return
        lock_path = path.with_name(f"{path.name}.lock")
        lock_path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if sys.platform == "win32":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                if os.fstat(fd).st_size == 0:
                    os.write(fd, b"0")
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_EX)
            yield
        finally:
            if sys.platform == "win32":
                import msvcrt

                os.lseek(fd, 0, os.SEEK_SET)
                with contextlib.suppress(OSError):
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                import fcntl

                fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def _persist_session(self, session_id: str) -> None:
        with self._store_lock():
            store = self._read_store()
            store[session_id] = {
                "cwd": str(self._session_cwds[session_id]),
                "history": list(self._sessions.get(session_id, [])),
            }
            self._write_store(store)

    async def initialize(
        self,
        protocol_version: int,
        client_capabilities: Any = None,
        client_info: Any = None,
        **kwargs: Any,
    ) -> InitializeResponse:
        if os.environ.get("ACPC_MOCK_INIT_HANG") == "1":
            await asyncio.Event().wait()
        raw_delay = os.environ.get("ACPC_MOCK_INIT_DELAY") or os.environ.get(
            "ACPC_MOCK_INITIALIZE_DELAY"
        )
        if raw_delay:
            await asyncio.sleep(float(raw_delay))
        self._initialized = True
        if os.environ.get("ACPC_MOCK_AUTH_STATUS_UPDATE") == "1":
            asyncio.create_task(
                self._send_raw_notification("auth/status_update", {"state": "authenticated"})
            )
        session_capabilities: SessionCapabilities | None = None
        if os.environ.get("ACPC_MOCK_ADVERTISE_LIST", "1") == "1":
            session_capabilities = SessionCapabilities(list=SessionListCapabilities())
        if os.environ.get("ACPC_MOCK_ADVERTISE_RESUME") == "1":
            session_capabilities = session_capabilities or SessionCapabilities()
            session_capabilities.resume = SessionResumeCapabilities()
        if os.environ.get("ACPC_MOCK_ADVERTISE_CLOSE") == "1":
            session_capabilities = session_capabilities or SessionCapabilities()
            session_capabilities.close = SessionCloseCapabilities()
        capabilities = AgentCapabilities(
            load_session=True, session_capabilities=session_capabilities
        )
        # Vendor-faithful placement: steering is an extension, so its flag
        # rides top-level `_meta`, never `agentCapabilities`.
        field_meta: dict[str, Any] | None = None
        if _steering_setting() in {"1", "declared-only"}:
            field_meta = {"steering": {"supported": True}}
        return InitializeResponse(
            protocol_version=protocol_version,
            agent_capabilities=capabilities,
            agent_info=Implementation(name="mock-agent", title="Mock Agent", version="0.1.0"),
            field_meta=field_meta,
        )

    @staticmethod
    def _model_alias(model: str) -> str:
        if os.environ.get("ACPC_MOCK_MODEL_ALIASES") == "1":
            aliases: dict[str, str] = dict(zip(MODELS, ("opus", "sonnet", "haiku"), strict=True))
            return aliases.get(model, model)
        return model

    def _model_efforts(self, session_id: str) -> list[str]:
        configured = os.environ.get("ACPC_MOCK_EFFORTS_BY_MODEL")
        if configured is None:
            return list(EFFORTS)
        return json.loads(configured).get(
            self._models.get(session_id, DEFAULT_MODEL), list(EFFORTS)
        )

    async def _send_config_update(self, session_id: str) -> None:
        if os.environ.get("ACPC_MOCK_CONFIG_UPDATE") == "1":
            await self._conn.session_update(
                session_id=session_id,
                update=ConfigOptionUpdate(
                    session_update="config_option_update",
                    config_options=self._config_options(session_id),
                ),
            )

    def _config_options(
        self, session_id: str
    ) -> list[SessionConfigOptionSelect | SessionConfigOptionBoolean]:
        model_option = SessionConfigOptionSelect(
            type="select",
            id="model",
            name="Model",
            category="model",
            current_value=self._model_alias(self._models.get(session_id, DEFAULT_MODEL)),
            options=[
                SessionConfigSelectOption(name=model_id, value=self._model_alias(model_id))
                for model_id in MODELS
            ],
        )
        efforts = self._model_efforts(session_id)
        if not efforts:
            return [model_option]
        effort_option = SessionConfigOptionSelect(
            type="select",
            id="reasoning_effort",
            name="Reasoning effort",
            category="thought_level",
            current_value=self._efforts.get(session_id, DEFAULT_EFFORT),
            options=[
                SessionConfigSelectOption(name=effort.capitalize(), value=effort)
                for effort in efforts
            ],
        )
        return [model_option, effort_option]

    def _mode_state(self, session_id: str) -> SessionModeState:
        return SessionModeState(
            current_mode_id=self._modes.get(session_id, "default"),
            available_modes=[
                SessionMode(id=mode, name=mode, description=MODE_DESCRIPTIONS[mode])
                for mode in MODES
            ],
        )

    async def new_session(
        self,
        cwd: str,
        additional_directories: list[str] | None = None,
        mcp_servers: list[HttpMcpServer | SseMcpServer | AcpMcpServer | McpServerStdio]
        | None = None,
        **kwargs: Any,
    ) -> NewSessionResponse:
        if not self._initialized:
            raise RuntimeError("initialize must run before session/new")
        self._record_wire("session/new", {"cwd": cwd, "meta": kwargs})
        session_id = uuid4().hex[:12]
        self._sessions[session_id] = []
        self._session_cwds[session_id] = Path(cwd)
        self._cancel_events[session_id] = asyncio.Event()
        self._persist_session(session_id)
        late_ready = os.environ.get("ACPC_MOCK_LATE_RESTORE_FRAME_READY")
        if late_ready and self._last_restored_session is not None:
            await self._restore_settled.wait()
            await self._send_usage(self._last_restored_session, used=9999)
            Path(late_ready).touch()
        if not os.environ.get("MOCK_PROBE_BEHAVIOR"):
            asyncio.get_running_loop().create_task(self._send_commands_update(session_id))
        return NewSessionResponse(
            session_id=session_id,
            modes=self._mode_state(session_id),
            config_options=self._config_options(session_id),
        )

    async def _send_commands_update(self, session_id: str, *, delayed: bool = True) -> None:
        """Advertise commands just after session/new returns to the client."""
        if delayed:
            await asyncio.sleep(COMMAND_UPDATE_DELAY_SECONDS)
        commands = [
            AvailableCommand(name="init", description="Create an AGENTS.md file for this repo"),
            AvailableCommand(name="review", description="Review current changes and find issues"),
            AvailableCommand(
                name="plan",
                description=(
                    "Make a plan before touching code. Reads the repo, drafts steps, and "
                    "waits for approval — the long second sentence exercises first-sentence "
                    "truncation in the commands view."
                ),
            ),
        ]
        extra_command = os.environ.get("ACPC_MOCK_COMMAND_NAME")
        if extra_command:
            commands.append(AvailableCommand(name=extra_command, description="Extra command"))
        update = AvailableCommandsUpdate(
            session_update="available_commands_update",
            available_commands=commands,
        )
        try:
            await self._conn.session_update(session_id=session_id, update=update)
        except (ConnectionError, OSError, RuntimeError):
            pass

    async def load_session(
        self,
        cwd: str,
        session_id: str,
        mcp_servers: list[HttpMcpServer | SseMcpServer | AcpMcpServer | McpServerStdio]
        | None = None,
        additional_directories: list[str] | None = None,
        **kwargs: Any,
    ) -> LoadSessionResponse | None:
        if not self._initialized:
            raise RuntimeError("initialize must run before session/load")
        self._record_wire("session/load", {"cwd": cwd, "meta": kwargs})
        self._record_session_method("load")
        self._record_event(f"restore-start:{session_id}")
        self._last_restored_session = session_id
        self._restore_settled.clear()
        await self._resume_delay()
        # Vendor-faithful to codex-acp#343: session/load resets the session's
        # model and effort to the adapter's defaults. acpc survives only because
        # it re-applies both *after* restoring, so the reset has to be modelled
        # here or that ordering is untested.
        self._models.pop(session_id, None)
        self._efforts.pop(session_id, None)
        if session_id == "load-fail":
            raise RuntimeError("load failed")
        if session_id not in self._sessions:
            stored = self._read_store().get(session_id, {})
            stored_history = stored.get("history", [])
            history = self._session_history.get(session_id, stored_history)
            if not isinstance(history, list) or any(not isinstance(item, str) for item in history):
                history = []
            self._sessions[session_id] = list(history) if history is not None else []
            self._cancel_events[session_id] = asyncio.Event()
            if history and os.environ.get("ACPC_MOCK_REPLAY_USER_MESSAGES", "1") == "1":
                await self._send_replayed_user_messages(session_id, history)
            elif session_id.startswith("load-"):
                self._sessions[session_id] = ["history"]
                await self._send_text(session_id, "history")
        elif not session_id.startswith("load-"):
            self._sessions[session_id].append("reloaded")
        self._session_cwds[session_id] = Path(cwd)
        self._persist_session(session_id)
        if session_id.startswith("load-"):
            await self._send_text(session_id, "history")
            if session_id == "load-slow":
                await asyncio.sleep(0.2)
        self._restore_settled.set()
        self._record_event(f"restore-end:{session_id}")
        return LoadSessionResponse(
            config_options=self._config_options(session_id)
            if os.environ.get("ACPC_MOCK_LOAD_CONFIG") == "1"
            else None
        )

    async def set_session_mode(
        self, session_id: str, mode_id: str, **kwargs: Any
    ) -> SetSessionModeResponse | None:
        block_path = os.environ.get("ACPC_MOCK_BLOCK_BEFORE_PROMPT")
        if block_path:
            ready_path = os.environ.get("ACPC_MOCK_BLOCK_BEFORE_PROMPT_READY")
            if ready_path:
                Path(ready_path).touch()
            deadline = time.monotonic() + HOLD_LIMIT_SECONDS
            while not Path(block_path).exists():
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"timed out waiting for {block_path}")
                await asyncio.sleep(HOLD_POLL_SECONDS)
        if os.environ.get("ACPC_MOCK_DISCONNECT_BEFORE_PROMPT") == "1":
            os._exit(17)
        if mode_id not in MODES:
            raise RequestError(400, f"unknown mode: {mode_id}")
        self._modes[session_id] = mode_id
        self._mode_calls[session_id] = self._mode_calls.get(session_id, 0) + 1
        await self._send_config_update(session_id)
        return SetSessionModeResponse()

    async def set_config_option(
        self, config_id: str, session_id: str, value: str | bool, **kwargs: Any
    ) -> SetSessionConfigOptionResponse | None:
        self._record_wire(
            "session/set_config_option",
            {"configId": config_id, "sessionId": session_id, "value": value},
        )
        if os.environ.get("ACPC_MOCK_CONFIG_AUTH") == "1":
            raise RequestError(-32000, "Authentication required")
        if config_id not in {"model", "reasoning_effort"}:
            # Vendor-faithful: claude-agent-acp 0.64.0 answers an unknown
            # config id with exactly this JSON-RPC shape.
            raise RequestError(
                -32603, "Internal error", {"details": f"Unknown config option: {config_id}"}
            )
        if config_id == "model" and isinstance(value, str):
            await self._switch_model(session_id, value)
        if config_id == "reasoning_effort" and isinstance(value, str):
            if value not in self._model_efforts(session_id):
                supported = ", ".join(self._model_efforts(session_id))
                raise RequestError(400, f"unsupported effort: {value} (supported: {supported})")
            self._efforts[session_id] = value
            self._effort_calls[session_id] = self._effort_calls.get(session_id, 0) + 1
        return SetSessionConfigOptionResponse(config_options=self._config_options(session_id))

    async def _switch_model(self, session_id: str, value: str) -> None:
        if os.environ.get("ACPC_MOCK_MODEL_ALIASES") == "1":
            value = {self._model_alias(model): model for model in MODELS}.get(value, value)
        if value not in MODELS and os.environ.get("ACPC_MOCK_ACCEPT_ANY_MODEL") != "1":
            raise RequestError(400, f"unsupported model: {value}")
        self._models[session_id] = value
        self._model_calls[session_id] = self._model_calls.get(session_id, 0) + 1
        efforts = self._model_efforts(session_id)
        if efforts and self._efforts.get(session_id, DEFAULT_EFFORT) not in efforts:
            self._efforts[session_id] = efforts[0]
        await self._send_config_update(session_id)

    async def prompt(
        self,
        session_id: str,
        prompt: list[
            TextContentBlock
            | ImageContentBlock
            | AudioContentBlock
            | ResourceContentBlock
            | EmbeddedResourceContentBlock
        ],
        **kwargs: Any,
    ) -> PromptResponse:
        prompt_text = ""
        for block in prompt:
            if hasattr(block, "text"):
                prompt_text += block.text

        self._windows_sent.discard(session_id)
        self._record_event(f"prompt:{session_id}:{prompt_text}")
        history = list(self._sessions.get(session_id, []))
        self._sessions.setdefault(session_id, []).append(prompt_text)
        self._session_cwds.setdefault(session_id, Path.cwd())
        self._persist_session(session_id)
        cancel_event = self._cancel_events.setdefault(session_id, asyncio.Event())
        cancel_event.clear()

        # In flight for the whole scenario body: a steering request arriving
        # anywhere in here is a correction to *this* turn.
        self._prompt_active.add(session_id)
        try:
            response = await self._run_scenario(session_id, prompt_text, history, cancel_event)
        finally:
            self._prompt_active.discard(session_id)
        if os.environ.get("ACPC_MOCK_LATE_UPDATE") == "1":
            # An adapter that reports usage after its prompt response, which
            # a session already finalized by then must not turn into a write.
            self._late_updates.append(asyncio.create_task(self._send_late_usage(session_id)))
        return response

    async def _send_late_usage(self, session_id: str) -> None:
        await asyncio.sleep(0.2)
        await self._send_usage(session_id, used=7)

    async def _run_scenario(
        self,
        session_id: str,
        prompt_text: str,
        history: list[str],
        cancel_event: asyncio.Event,
    ) -> PromptResponse:
        await self._maybe_hit_limit(session_id)
        if os.environ.get("ACPC_MOCK_LIMIT_SIMPLE_RESUME") == "1" and prompt_text.startswith(
            "acpc: the previous request in this turn was interrupted by a usage limit"
        ):
            await self._send_text(session_id, "resumed")
            return PromptResponse(stop_reason="end_turn")
        if prompt_text == "cwd-info":
            await self._send_text(
                session_id,
                f"process_cwd={os.getcwd()}\nsession_cwd={self._session_cwds[session_id]}",
            )
            return PromptResponse(stop_reason="end_turn")
        prefix_response = await self._prefix_trigger(session_id, prompt_text, cancel_event)
        if prefix_response is not None:
            return prefix_response

        scenario = select_scenario(prompt_text)
        if scenario == "fail":
            return await self._run_fail(session_id, prompt_text)
        if scenario == "perm":
            return await self._run_perm(session_id, prompt_text, cancel_event)
        if scenario == "huge":
            return await self._run_huge(session_id, prompt_text)
        if scenario == "slow":
            return await self._run_slow(session_id, prompt_text, history, cancel_event)
        return await self._run_default(session_id, prompt_text, history)

    async def _prefix_trigger(
        self, session_id: str, prompt_text: str, cancel_event: asyncio.Event
    ) -> PromptResponse | None:
        """Handle the donor's exact-prefix triggers; None means no match."""
        if prompt_text.startswith(("meta:", "both:")):
            source, token_text, ticks_text, answer = prompt_text.split(":", 3)
            tokens = int(token_text)
            ticks = int(ticks_text)
            await self._send_text(session_id, answer)
            if source == "both":
                await self._send_usage(
                    session_id,
                    used=tokens,
                    cost=ticks / 10_000_000_000,
                )
                meta_tokens = tokens + 100
                meta_ticks = ticks * 2
            else:
                meta_tokens = tokens
                meta_ticks = ticks
            return PromptResponse.model_validate(
                {
                    "stopReason": "end_turn",
                    "_meta": {
                        "numTurns": 1,
                        "totalTokens": meta_tokens,
                        "usage": {"costUsdTicks": meta_ticks},
                    },
                },
            )

        if prompt_text.startswith("drift:codex:hold:"):
            return await self._drift_codex_hold(session_id, prompt_text, cancel_event)
        if prompt_text.startswith("drift:used-size"):
            return await self._drift_used_size(session_id, prompt_text)
        if prompt_text.startswith("drift:claude-restore"):
            return await self._drift_claude_restore(session_id)
        if prompt_text.startswith("drift:codex"):
            return await self._drift_codex_response(session_id)

        if prompt_text.startswith("rawusage:"):
            raw_parts = prompt_text.split(":", 2)
            profile = raw_parts[1]
            supplied_usage = (
                [int(value) for value in raw_parts[2].split(",")]
                if len(raw_parts) > 2 and raw_parts[2]
                else None
            )
            await self._send_text(session_id, f"raw {profile} usage")
            if profile == "agy":
                return self._agy_response()
            if profile == "claude":
                usage = {
                    "totalTokens": 135037,
                    "inputTokens": 8,
                    "outputTokens": 440,
                    "cachedReadTokens": 133240,
                    "cachedWriteTokens": 1349,
                }
                token_count = {
                    "totalTokens": 135037,
                    "inputTokens": 8,
                    "cachedInputTokens": 133240,
                    "cachedWriteTokens": 1349,
                    "outputTokens": 440,
                    "reasoningOutputTokens": 0,
                }
                meta = {
                    "quota": {
                        "token_count": token_count,
                        "model_usage": [{"model": "claude-opus-5[1m]", "token_count": token_count}],
                    }
                }
                for used in supplied_usage or [135037]:
                    await self._send_usage(session_id, used=used)
                return PromptResponse.model_validate(
                    {"stopReason": "end_turn", "usage": usage, "_meta": meta}
                )
            if profile == "codex":
                usage = {
                    "totalTokens": 21789,
                    "inputTokens": 279,
                    "cachedReadTokens": 21504,
                    "outputTokens": 6,
                    "thoughtTokens": 0,
                }
                token_count = {
                    "totalTokens": 21789,
                    "inputTokens": 279,
                    "cachedInputTokens": 21504,
                    "outputTokens": 6,
                    "reasoningOutputTokens": 0,
                }
                meta = {
                    "quota": {
                        "token_count": token_count,
                        "model_usage": [{"model": "gpt-6-sol", "token_count": token_count}],
                    }
                }
                for used in supplied_usage or [21789]:
                    await self._send_usage(session_id, used=used)
                return PromptResponse.model_validate(
                    {"stopReason": "end_turn", "usage": usage, "_meta": meta}
                )
            if profile == "grok":
                grok_usage = {
                    "inputTokens": 99736,
                    "outputTokens": 414,
                    "totalTokens": 100150,
                    "cachedReadTokens": 76032,
                    "cacheCreationTokens": 0,
                    "reasoningTokens": 197,
                    "modelCalls": 4,
                    "apiDurationMs": 9064,
                    "costUsdTicks": 298887200,
                    "modelUsage": {
                        "grok-4.7-build": {
                            "inputTokens": 99736,
                            "outputTokens": 414,
                            "totalTokens": 100150,
                            "cachedReadTokens": 76032,
                            "cacheCreationTokens": 0,
                            "reasoningTokens": 197,
                            "modelCalls": 4,
                            "apiDurationMs": 9064,
                            "costUsdTicks": 298887200,
                        }
                    },
                    "numTurns": 4,
                }
                return PromptResponse.model_validate(
                    {
                        "stopReason": "end_turn",
                        "_meta": {
                            "totalTokens": 25234,
                            "modelId": "grok-4.7",
                            "usage": grok_usage,
                        },
                    }
                )
            raise RequestError(400, f"unknown raw usage profile: {profile}")

        if prompt_text.startswith("cancelled-no-usage:"):
            await self._send_text(session_id, "cancelled without usage")
            return PromptResponse(stop_reason="cancelled")

        if prompt_text.startswith("echo:"):
            await self._send_text(session_id, prompt_text.split(":", 1)[1])
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("error"):
            return PromptResponse(stop_reason="refusal")

        if prompt_text.startswith("slow:"):
            delay = _leading_delay(prompt_text)
            try:
                await asyncio.wait_for(cancel_event.wait(), timeout=delay)
                return PromptResponse(stop_reason="cancelled")
            except TimeoutError:
                pass
            await self._send_steered(session_id)
            await self._send_text(session_id, f"waited {delay}s")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("chunkslow:"):
            delay = _leading_delay(prompt_text)
            await self._send_text(session_id, "started")
            try:
                await asyncio.wait_for(cancel_event.wait(), timeout=delay)
                return PromptResponse(stop_reason="cancelled")
            except TimeoutError:
                pass
            await self._send_steered(session_id)
            await self._send_text(session_id, "finished")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("chunkhold:"):
            release_path = Path(prompt_text.split(":", 1)[1])
            await self._send_text(session_id, "holding")
            await self._send_usage(session_id, used=123)
            deadline = time.monotonic() + HOLD_LIMIT_SECONDS
            # Well past acpc's 2 s refresh window, so delivery jitter cannot throttle it.
            second_usage_at = time.monotonic() + 2.5
            sent_second_usage = False
            while not release_path.exists():
                if cancel_event.is_set():
                    return PromptResponse(stop_reason="cancelled")
                if time.monotonic() >= deadline:
                    break
                if not sent_second_usage and time.monotonic() >= second_usage_at:
                    await self._send_usage(session_id, used=456)
                    sent_second_usage = True
                await asyncio.sleep(HOLD_POLL_SECONDS)
            await self._send_text(session_id, "finished")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("large:"):
            kilobytes = int(prompt_text.split(":")[1])
            await self._send_text(session_id, "X" * (kilobytes * 1024))
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("multi:"):
            text = prompt_text.split(":", 1)[1]
            turn_count = len(self._sessions.get(session_id, []))
            await self._send_text(session_id, f"turn {turn_count}: {text}")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("burst-commands:"):
            chunks = prompt_text.split(":", 1)[1].split("|")
            for index, chunk in enumerate(chunks):
                await self._send_text(session_id, chunk)
                if index == 0:
                    await self._send_commands_update(session_id, delayed=False)
                await asyncio.sleep(0)
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("unknown-note:"):
            text = prompt_text.split(":", 1)[1]
            await self._send_raw_notification("vendor/unknown_note", {"text": text})
            await self._send_raw_notification("elicitation/complete", {"elicitationId": text})
            await self._send_text(session_id, text)
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("burst:"):
            for chunk in prompt_text.split(":", 1)[1].split("|"):
                await self._send_text(session_id, chunk)
                await asyncio.sleep(0)
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("tool:"):
            title = prompt_text.split(":", 1)[1]
            await self._completed_tool_call(session_id, title, "read")
            await self._send_text(session_id, f"tool {title} done")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("tool-edit:"):
            title = prompt_text.split(":", 1)[1]
            await self._completed_tool_call(session_id, title, "edit")
            await self._send_text(session_id, f"edit {title} done")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("write-file:"):
            name = prompt_text.split(":", 1)[1]
            allowed = await self._write_file_with_permission(session_id, name)
            result = "done" if allowed else "denied"
            await self._send_text(session_id, f"write {name} {result}")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("fs-write:"):
            name = prompt_text.split(":", 1)[1]
            path = self._session_cwds[session_id] / name
            content = f"written by mock agent: {name}\n"
            try:
                await self._conn.write_text_file(
                    session_id=session_id,
                    path=str(path),
                    content=content,
                )
            except RequestError as error:
                result = f"error: {error}"
            else:
                result = "done"
            await self._send_text(session_id, f"fs write {name} {result}")
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("env:"):
            name = prompt_text.split(":", 1)[1]
            await self._send_text(session_id, os.environ.get(name, "-"))
            return PromptResponse(stop_reason="end_turn")

        if prompt_text == "settings":
            settings = (
                f"{self._models.get(session_id, '-')}/"
                f"{self._efforts.get(session_id, '-')}/"
                f"{self._modes.get(session_id, '-')}/"
                f"{self._model_calls.get(session_id, 0)}/"
                f"{self._mode_calls.get(session_id, 0)}/"
                f"{self._effort_calls.get(session_id, 0)}"
            )
            await self._send_text(session_id, settings)
            return PromptResponse(stop_reason="end_turn")

        if prompt_text.startswith("stderr:"):
            print(prompt_text.split(":", 1)[1], file=sys.stderr, flush=True)
            await self._send_text(session_id, prompt_text.split(":", 1)[1])
            return PromptResponse(stop_reason="end_turn")

        if prompt_text == "stop:max_tokens":
            return PromptResponse(stop_reason="max_tokens")
        if prompt_text.startswith("auth:"):
            raise RequestError(-32000, "Authentication required")

        if prompt_text.startswith("auth-data:"):
            # The refusal is machine-readable in `data` and says nothing
            # recognizable in the message, which is the shape acpc must not
            # depend on text matching to classify.
            raise RequestError(-32000, "Internal error", {"code": "auth_required"})

        if prompt_text.startswith("stderr-crash:"):
            print(prompt_text.split(":", 1)[1], file=sys.stderr, flush=True)
            # Let the host drain the pipe before the failure travels over stdout:
            # the two are separate channels with no ordering between them.
            await asyncio.sleep(0.3)
            raise RequestError(-32603, "Internal error", {"details": "died after complaining"})

        if prompt_text.startswith("failure-details:"):
            details = "first line\n\x1b[31m" + ("diagnostic detail " * 30) + "\x1b[0m\nlast line"
            raise RequestError(-32603, "Internal error", {"details": details})

        if prompt_text.startswith("crash-late:"):
            await self._send_text(session_id, prompt_text.split(":", 1)[1])
            raise RequestError(-32603, "Internal error", {"details": "upstream connection reset"})

        return None

    @staticmethod
    def _agy_response() -> PromptResponse:
        return PromptResponse.model_validate(
            {
                "stopReason": "end_turn",
                "usage": {
                    "totalTokens": 20872,
                    "inputTokens": 12523,
                    "outputTokens": 42,
                    "thoughtTokens": 0,
                    "cachedReadTokens": 8307,
                    "cachedWriteTokens": 0,
                },
            }
        )

    async def _drift_codex_response(self, session_id: str) -> PromptResponse:
        await self._send_text(session_id, "drifting codex usage")
        for used in (100, 200, 300, 400):
            await self._send_usage(session_id, used=used)
        return PromptResponse.model_validate(
            {
                "stopReason": "end_turn",
                "usage": {
                    "totalTokens": 1000,
                    "inputTokens": 900,
                    "cachedReadTokens": 0,
                    "outputTokens": 100,
                },
            }
        )

    async def _drift_codex_hold(
        self, session_id: str, prompt_text: str, cancel_event: asyncio.Event
    ) -> PromptResponse:
        release_path = Path(prompt_text.split(":", 3)[3])
        await self._send_text(session_id, "drifting codex usage")
        for used in (100, 200, 300, 400):
            await self._send_usage(session_id, used=used)
        deadline = time.monotonic() + HOLD_LIMIT_SECONDS
        while not release_path.exists():
            if cancel_event.is_set() or time.monotonic() >= deadline:
                return PromptResponse(stop_reason="cancelled")
            await asyncio.sleep(HOLD_POLL_SECONDS)
        await self._send_steered(session_id)
        return PromptResponse.model_validate(
            {
                "stopReason": "end_turn",
                "usage": {
                    "totalTokens": 1000,
                    "inputTokens": 900,
                    "cachedReadTokens": 0,
                    "outputTokens": 100,
                },
            }
        )

    async def _drift_used_size(self, session_id: str, prompt_text: str) -> PromptResponse:
        if prompt_text == "drift:used-size:claude-default-window":
            await self._send_text(session_id, "context window size changed during the turn")
            await self._send_usage(session_id, used=250_000, size=200_000)
            await self._send_usage(session_id, used=250_000, size=1_000_000)
            return PromptResponse.model_validate(
                {
                    "stopReason": "end_turn",
                    "usage": {
                        "totalTokens": 100,
                        "inputTokens": 90,
                        "outputTokens": 10,
                    },
                    "_meta": {
                        "quota": {
                            "model_usage": [
                                {
                                    "model": "claude-sonnet-5[1m]",
                                    "token_count": {
                                        "totalTokens": 100,
                                        "inputTokens": 80,
                                        "cachedInputTokens": 10,
                                        "cachedWriteTokens": 0,
                                        "outputTokens": 10,
                                    },
                                }
                            ]
                        }
                    },
                }
            )
        await self._send_text(session_id, "usage exceeds the context size")
        await self._send_usage(session_id, used=200_001, size=200_000)
        return PromptResponse.model_validate(
            {
                "stopReason": "end_turn",
                "usage": {
                    "totalTokens": 200_001,
                    "inputTokens": 200_000,
                    "outputTokens": 1,
                },
            }
        )

    async def _drift_claude_restore(self, session_id: str) -> PromptResponse:
        await self._send_text(session_id, "claude restore shaped usage")
        await self._send_usage(session_id, used=10)
        token_count = {
            "totalTokens": 1000,
            "inputTokens": 800,
            "cachedInputTokens": 100,
            "cachedWriteTokens": 0,
            "outputTokens": 100,
        }
        return PromptResponse.model_validate(
            {
                "stopReason": "end_turn",
                "usage": {
                    "totalTokens": 100,
                    "inputTokens": 80,
                    "cachedReadTokens": 10,
                    "cachedWriteTokens": 0,
                    "outputTokens": 10,
                },
                "_meta": {
                    "quota": {
                        "model_usage": [{"model": "claude-opus-5[1m]", "token_count": token_count}]
                    }
                },
            }
        )

    async def _maybe_hit_limit(self, session_id: str) -> None:
        """Fail this call with a usage limit, per ``ACPC_MOCK_LIMIT_*`` (slice 17).

        Checked before every scenario, including the exact-prefix triggers, so
        the resend after a wait reaches the caller's own scenario unchanged
        once the configured number of failing calls has been used up.
        """
        raw_prompts = os.environ.get("ACPC_MOCK_LIMIT_PROMPTS")
        if raw_prompts is None:
            return
        seen = self._limit_prompt_counts.get(session_id, 0)
        self._limit_prompt_counts[session_id] = seen + 1
        if seen >= int(raw_prompts):
            return

        reset_seconds = float(os.environ.get("ACPC_MOCK_LIMIT_RESET_S", "60"))
        reset_epoch = time.time() + reset_seconds
        zone_name = os.environ.get("TZ") or "Europe/Warsaw"

        if os.environ.get("ACPC_MOCK_LIMIT_VENDOR") == "codex":
            raise _codex_limit_error(reset_epoch, zone_name)

        if os.environ.get("ACPC_MOCK_LIMIT_AFTER_TEXT") == "1" or os.environ.get(
            "ACPC_MOCK_RATE_WINDOWS"
        ) in ("1", "bare"):
            await self._send_text(session_id, "working on it")
        if os.environ.get("ACPC_MOCK_LIMIT_META") == "1":
            await self._send_usage_meta(
                session_id,
                rate_limit={
                    "status": "rejected",
                    "resetsAt": reset_epoch,
                    "rateLimitType": "five_hour",
                },
            )

        if os.environ.get("ACPC_MOCK_LIMIT_NO_TIME") == "1":
            text = "You've hit your session limit"
        else:
            text = f"You've hit your session limit · {_reset_clause(reset_epoch, zone_name)}"
        data = (
            None
            if os.environ.get("ACPC_MOCK_LIMIT_NO_DATA") == "1"
            else {"errorKind": "rate_limit"}
        )
        raise RequestError(-32603, f"Internal error: {text}", data)

    async def _send_usage_meta(self, session_id: str, *, rate_limit: dict[str, Any]) -> None:
        window_info = self._rate_window_info()
        info = {**window_info, **rate_limit}
        meta: dict[str, Any] = {"_claude/rateLimit": info}
        used, size = 0, 200_000
        if window_info:
            info["resetsAt"] = int(info["resetsAt"])
            used, size = self._last_usage.get(session_id, (1200, 200_000))
            meta["_claude/model"] = self._models.get(session_id, DEFAULT_MODEL)
        update = UsageUpdate(
            session_update="usage_update",
            used=used,
            size=size,
            field_meta=meta,
        )
        try:
            await self._conn.session_update(session_id=session_id, update=update)
        except (ConnectionError, OSError, RuntimeError):
            pass

    def _history_reference(self, history: list[str]) -> str:
        if not history:
            return ""
        previous = history[-1].strip().replace("\n", " ")[:80]
        return f'\n\n> Continuing from turn {len(history)}: you previously asked "{previous}".\n'

    async def _run_default(
        self, session_id: str, prompt_text: str, history: list[str]
    ) -> PromptResponse:
        for title, kind, args in (
            ("Read", "read", "README.md"),
            ("Grep", "search", f'pattern matching "{prompt_text.strip()[:24]}"'),
            ("Bash", "execute", "pytest -q"),
        ):
            await self._completed_tool_call(session_id, f"{title} {args}", kind)  # type: ignore[arg-type]

        await self._send_text(session_id, f'Working through: "{prompt_text.strip()[:160]}"')
        await self._send_usage(session_id, used=1200)

        answer = (
            "## Answer\n\n"
            f'You asked: "{prompt_text.strip()}"\n\n'
            f"Here is a concise response addressing that directly (turn "
            f"{len(history) + 1}), produced with model "
            f"{self._models.get(session_id, DEFAULT_MODEL)} at "
            f"{self._efforts.get(session_id, DEFAULT_EFFORT)} effort.\n"
        ) + self._history_reference(history)
        await self._send_text(session_id, answer)
        if os.environ.get("ACPC_MOCK_LIMIT_CLAUDE_USAGE") == "1":
            counts = {
                "totalTokens": 1200,
                "inputTokens": 1100,
                "cachedInputTokens": 0,
                "cachedWriteTokens": 0,
                "outputTokens": 100,
            }
            return PromptResponse.model_validate(
                {
                    "stopReason": "end_turn",
                    "usage": {
                        "totalTokens": 1200,
                        "inputTokens": 1100,
                        "cachedReadTokens": 0,
                        "cachedWriteTokens": 0,
                        "outputTokens": 100,
                    },
                    "_meta": {
                        "quota": {
                            "model_usage": [{"model": "claude-sonnet-5", "token_count": counts}]
                        }
                    },
                }
            )
        return PromptResponse(stop_reason="end_turn")

    async def _run_fail(self, session_id: str, prompt_text: str) -> PromptResponse:
        await self._completed_tool_call(session_id, "Read README.md", "read")
        await self._send_text(session_id, f'Attempting: "{prompt_text.strip()[:120]}"')
        await self._send_text(
            session_id,
            "## Unable to complete\n\n"
            f'I looked into "{prompt_text.strip()[:120]}" but have to refuse: this falls '
            "outside what the mock adapter will attempt.\n",
        )
        return PromptResponse(stop_reason="refusal")

    async def _run_perm(
        self, session_id: str, prompt_text: str, cancel_event: asyncio.Event
    ) -> PromptResponse:
        await self._send_text(session_id, f'Exploring what "{prompt_text.strip()[:100]}" needs.')

        decisions: dict[str, str] = {}
        for title, kind, target in PERM_REQUESTS:
            tool_id = uuid4().hex[:8]
            tool_call = start_tool_call(
                tool_call_id=tool_id,
                title=f"{title} {target}",
                kind=kind,
                raw_input={"target": target},
            )
            await self._conn.session_update(session_id=session_id, update=tool_call)
            permission = await self._conn.request_permission(
                session_id=session_id,
                tool_call=update_tool_call(
                    tool_call_id=tool_id,
                    title=tool_call.title,
                    kind=kind,
                    status="in_progress",
                    raw_input={"target": target},
                ),
                options=[
                    PermissionOption(option_id="allow", name="Allow", kind="allow_once"),
                    PermissionOption(option_id="always", name="Always", kind="allow_always"),
                    PermissionOption(option_id="deny", name="Deny", kind="reject_once"),
                ],
            )
            allowed = isinstance(permission.outcome, AllowedOutcome)
            decisions[f"{kind}:{target}"] = "allowed" if allowed else "denied"
            status = "completed" if allowed else "failed"
            await self._conn.session_update(
                session_id=session_id,
                update=update_tool_call(tool_call_id=tool_id, status=status),
            )
            if cancel_event.is_set():
                await self._send_text(session_id, self._perm_summary(decisions))
                return PromptResponse(stop_reason="cancelled")

        await self._send_text(session_id, self._perm_summary(decisions))
        return PromptResponse(stop_reason="end_turn")

    @staticmethod
    def _perm_summary(decisions: dict[str, str]) -> str:
        allowed_keys = [key for key, value in decisions.items() if value == "allowed"]
        denied_keys = [key for key, value in decisions.items() if value == "denied"]
        return (
            "## Permission check summary\n\n"
            f"Requested: {', '.join(decisions)}.\n\n"
            f"Allowed: {', '.join(allowed_keys) or 'none'}.\n\n"
            f"Denied: {', '.join(denied_keys) or 'none'}.\n"
        )

    async def _run_huge(self, session_id: str, prompt_text: str) -> PromptResponse:
        await self._completed_tool_call(session_id, "Read big_file.md", "read")
        await self._send_text(
            session_id, f'Generating a large report for: "{prompt_text.strip()[:100]}"'
        )
        await self._send_text(session_id, _huge_answer(prompt_text))
        return PromptResponse(stop_reason="end_turn")

    async def _run_slow(
        self,
        session_id: str,
        prompt_text: str,
        history: list[str],
        cancel_event: asyncio.Event,
    ) -> PromptResponse:
        kinds_cycle: tuple[tuple[str, ToolKind, str], ...] = (
            ("Read", "read", "src/app.py"),
            ("Grep", "search", "TODO"),
            ("Bash", "execute", "make test"),
        )
        messages = _slow_messages()
        for index in range(SLOW_EVENT_COUNT):
            try:
                await asyncio.wait_for(cancel_event.wait(), timeout=SLOW_EVENT_INTERVAL)
                return PromptResponse(stop_reason="cancelled")
            except TimeoutError:
                pass
            if index in messages:
                await self._send_text(session_id, messages[index])
            else:
                title, kind, args = kinds_cycle[index % len(kinds_cycle)]
                await self._completed_tool_call(
                    session_id, f"{title} {args} (step {index + 1})", kind
                )

        await self._send_text(
            session_id,
            "## Long-running task complete\n\n"
            f'Finished the slow scenario for: "{prompt_text.strip()[:120]}"\n'
            + self._history_reference(history),
        )
        return PromptResponse(stop_reason="end_turn")

    async def _completed_tool_call(self, session_id: str, title: str, kind: ToolKind) -> None:
        tool_id = uuid4().hex[:8]
        start = start_tool_call(tool_call_id=tool_id, title=title, kind=kind)
        await self._conn.session_update(session_id=session_id, update=start)
        done = update_tool_call(tool_call_id=tool_id, status="completed")
        await self._conn.session_update(session_id=session_id, update=done)

    async def _send_text(self, session_id: str, text: str) -> None:
        chunk = update_agent_message(text_block(text))
        await self._conn.session_update(session_id=session_id, update=chunk)
        if session_id in self._prompt_active and session_id not in self._windows_sent:
            self._windows_sent.add(session_id)
            await self._send_rate_windows(session_id)

    def _rate_window_info(self) -> dict[str, Any]:
        if os.environ.get("ACPC_MOCK_RATE_WINDOWS") not in ("1", "bare"):
            return {}
        windows = {}
        now = int(time.time())
        for name, knob, default in (
            ("five_hour", "ACPC_MOCK_RATE_FIVE_HOUR", "0.24:3600"),
            ("seven_day", "ACPC_MOCK_RATE_SEVEN_DAY", "0.06:259200"),
        ):
            raw = os.environ.get(knob, default)
            if raw == "none":
                continue
            fraction, seconds = raw.split(":")
            windows[name] = {"utilization": float(fraction), "resetsAt": now + int(seconds)}
        info: dict[str, Any] = {
            "status": "allowed",
            "rateLimitType": "five_hour",
            "resetsAt": windows.get("five_hour", {}).get("resetsAt", now),
        }
        if os.environ.get("ACPC_MOCK_RATE_WINDOWS") == "1":
            info["unifiedWindows"] = windows
        return info

    async def _send_rate_windows(self, session_id: str) -> None:
        info = self._rate_window_info()
        if not info:
            return
        used, size = self._last_usage.get(session_id, (1200, 200_000))
        await self._send_usage(
            session_id,
            used=used,
            size=size,
            field_meta={
                "_claude/rateLimit": info,
                "_claude/model": self._models.get(session_id, DEFAULT_MODEL),
            },
        )

    async def _send_steered(self, session_id: str) -> None:
        """Acknowledge accepted corrections inside the turn that took them.

        One message per correction, in the order acpc sent them: what the
        stream shows is that the instruction arrived in the *same* turn, which
        is the difference in-place claims over cancel-then-start.
        """
        for text in self._steered.pop(session_id, []):
            await self._send_text(session_id, f"steered: {text}")

    async def _send_usage(
        self,
        session_id: str,
        used: int,
        cost: float | None = None,
        size: int = 200_000,
        *,
        field_meta: dict[str, Any] | None = None,
    ) -> None:
        self._last_usage[session_id] = (used, size)
        update = UsageUpdate(
            session_update="usage_update",
            field_meta=field_meta
            or (
                {"_claude/model": os.environ["ACPC_MOCK_SERVED_MODEL"]}
                if os.environ.get("ACPC_MOCK_SERVED_MODEL")
                else None
            ),
            used=used,
            size=size,
            cost=Cost(amount=cost, currency="USD") if cost is not None else None,
        )
        try:
            await self._conn.session_update(session_id=session_id, update=update)
        except (ConnectionError, OSError, RuntimeError):
            pass

    async def _write_file_with_permission(self, session_id: str, name: str) -> bool:
        path = self._session_cwds[session_id] / name
        content = f"written by mock agent: {name}\n"
        tool_id = uuid4().hex[:8]
        tool_call = start_edit_tool_call(
            tool_call_id=tool_id,
            title=f"write {name}",
            path=str(path),
            content=content,
        )
        await self._conn.session_update(session_id=session_id, update=tool_call)
        permission = await self._conn.request_permission(
            session_id=session_id,
            tool_call=update_tool_call(
                tool_call_id=tool_id,
                title=tool_call.title,
                kind="edit",
                status="in_progress",
                locations=tool_call.locations,
                raw_input=tool_call.raw_input,
            ),
            options=[
                PermissionOption(option_id="allow", name="Allow", kind="allow_once"),
                PermissionOption(option_id="deny", name="Deny", kind="reject_once"),
            ],
        )
        if isinstance(permission.outcome, DeniedOutcome):
            done = update_tool_call(
                tool_call_id=tool_id,
                title=tool_call.title,
                status="failed",
                raw_output={"error": "permission denied"},
            )
            await self._conn.session_update(session_id=session_id, update=done)
            return False
        if not isinstance(permission.outcome, AllowedOutcome):
            raise TypeError(f"unexpected permission outcome: {permission.outcome!r}")

        await self._conn.write_text_file(
            session_id=session_id,
            path=str(path),
            content=content,
        )
        done = update_tool_call(
            tool_call_id=tool_id,
            title=tool_call.title,
            status="completed",
            raw_output={"path": str(path)},
        )
        await self._conn.session_update(session_id=session_id, update=done)
        return True

    async def cancel(self, session_id: str, **kwargs: Any) -> None:
        self._record_steering(f"cancel:{session_id}")
        if os.environ.get("ACPC_MOCK_IGNORE_CANCEL") == "1":
            # A deadline test needs a turn that outlives the 10s cancel wait;
            # this stands in for an adapter that never acknowledges the
            # request, so the scenario's own timer is what ends the turn.
            return
        self._cancel_events.setdefault(session_id, asyncio.Event()).set()

    async def close_session(self, session_id: str, **kwargs: Any) -> CloseSessionResponse:
        if delay := os.environ.get("ACPC_MOCK_CLOSE_DELAY"):
            self._record_session_method(f"closing:{session_id}")
            await asyncio.sleep(float(delay))
        self._record_session_method(f"close:{session_id}")
        if os.environ.get("ACPC_MOCK_CLOSE_FAIL") == "1":
            raise ValueError("mock close refused")
        if session_id not in self._sessions:
            raise ValueError(f"unknown session id: {session_id}")
        self._session_history[session_id] = list(self._sessions[session_id])
        self._sessions.pop(session_id)
        self._session_cwds.pop(session_id, None)
        self._cancel_events.pop(session_id, None)
        self._models.pop(session_id, None)
        self._modes.pop(session_id, None)
        self._steered.pop(session_id, None)
        return CloseSessionResponse()

    async def list_sessions(
        self, cwd: str | None = None, cursor: str | None = None, **kwargs: Any
    ) -> ListSessionsResponse:
        del kwargs
        stored = self._read_store()
        for session_id, session_cwd in self._session_cwds.items():
            stored[session_id] = {
                "cwd": str(session_cwd),
                "history": list(self._sessions.get(session_id, [])),
            }
        session_ids = sorted(
            session_id
            for session_id, record in stored.items()
            if isinstance(record, dict)
            and isinstance(record.get("cwd"), str)
            and (cwd is None or record["cwd"] == cwd)
        )
        start = int(cursor) if cursor is not None else 0
        page = session_ids[start : start + 1]
        next_cursor = str(start + 1) if start + 1 < len(session_ids) else None
        await asyncio.to_thread(self._record_session_list_cursor, cursor)
        return ListSessionsResponse(
            sessions=[
                SessionInfo(session_id=session_id, cwd=stored[session_id]["cwd"])
                for session_id in page
            ],
            next_cursor=next_cursor,
        )

    async def fork_session(
        self,
        session_id: str,
        cwd: str,
        additional_directories: list[str] | None = None,
        mcp_servers: list[HttpMcpServer | SseMcpServer | AcpMcpServer | McpServerStdio]
        | None = None,
        **kwargs: Any,
    ) -> ForkSessionResponse:
        new_session_id = uuid4().hex[:12]
        self._session_cwds[new_session_id] = Path(cwd)
        return ForkSessionResponse(session_id=new_session_id)

    async def resume_session(
        self,
        session_id: str,
        cwd: str,
        additional_directories: list[str] | None = None,
        mcp_servers: list[HttpMcpServer | SseMcpServer | AcpMcpServer | McpServerStdio]
        | None = None,
        **kwargs: Any,
    ) -> ResumeSessionResponse:
        self._record_wire("session/resume", {"cwd": cwd, "meta": kwargs})
        self._record_session_method("resume")
        self._record_event(f"restore-start:{session_id}")
        self._last_restored_session = session_id
        self._restore_settled.clear()
        await self._resume_delay()
        if session_id not in self._sessions:
            stored = self._read_store().get(session_id, {})
            history = stored.get("history", [])
            self._sessions[session_id] = list(history) if isinstance(history, list) else []
            self._cancel_events[session_id] = asyncio.Event()
        self._session_cwds[session_id] = Path(cwd)
        self._persist_session(session_id)
        self._restore_settled.set()
        self._record_event(f"restore-end:{session_id}")
        return ResumeSessionResponse(
            config_options=self._config_options(session_id)
            if os.environ.get("ACPC_MOCK_LOAD_CONFIG") == "1"
            else None
        )

    async def _send_replayed_user_messages(self, session_id: str, messages: list[str]) -> None:
        if os.environ.get("ACPC_MOCK_REPLAY_EXTRA_EVENTS") == "1":
            await self._conn.session_update(
                session_id=session_id,
                update=AgentMessageChunk(
                    content=text_block("replayed agent text"),
                    message_id="replay-agent",
                    session_update="agent_message_chunk",
                ),
            )
            await self._conn.session_update(
                session_id=session_id,
                update=AgentThoughtChunk(
                    content=text_block("replayed thought"),
                    message_id="replay-thought",
                    session_update="agent_thought_chunk",
                ),
            )
            tool = start_tool_call(
                tool_call_id="replay-tool",
                title="replayed tool",
                kind="read",
                raw_input={"replayed": True},
            )
            await self._conn.session_update(session_id=session_id, update=tool)
            await self._conn.session_update(
                session_id=session_id,
                update=update_tool_call(tool_call_id="replay-tool", status="completed"),
            )
        for index, message in enumerate(messages):
            update = UserMessageChunk(
                session_update="user_message_chunk",
                content=text_block(message),
                message_id=f"replay-{index}",
            )
            await self._conn.session_update(session_id=session_id, update=update)

    async def _resume_delay(self) -> None:
        block_path = os.environ.get("ACPC_MOCK_BLOCK_DURING_RESTORE")
        if block_path:
            ready_path = os.environ.get("ACPC_MOCK_BLOCK_DURING_RESTORE_READY")
            if ready_path:
                Path(ready_path).touch()
            deadline = time.monotonic() + HOLD_LIMIT_SECONDS
            while not Path(block_path).exists():
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"timed out waiting for {block_path}")
                await asyncio.sleep(HOLD_POLL_SECONDS)
        raw = os.environ.get("ACPC_MOCK_RESUME_DELAY")
        if raw:
            await asyncio.sleep(float(raw))

    @staticmethod
    def _record_steering(event: str) -> None:
        """Append one line of steering evidence, when a test asked for it."""
        path = os.environ.get("ACPC_MOCK_STEERING_LOG")
        if path:
            with Path(path).open("a", encoding="utf-8") as handle:
                handle.write(f"{event}\n")

    @staticmethod
    def _record_session_method(method: str) -> None:
        path = os.environ.get("ACPC_MOCK_SESSION_METHOD_FILE")
        if path:
            # Append, so a test that expects exactly one restore can see a
            # second one rather than have it overwrite the first.
            with Path(path).open("a", encoding="utf-8") as handle:
                handle.write(f"{method}\n")

    @staticmethod
    def _record_wire(method: str, params: Any) -> None:
        path = os.environ.get("ACPC_MOCK_WIRE_FILE")
        if path:
            with Path(path).open("a", encoding="utf-8") as handle:
                handle.write(json.dumps({"method": method, "params": params}) + "\n")

    @staticmethod
    def _record_event(event: str) -> None:
        path = os.environ.get("ACPC_MOCK_EVENT_FILE")
        if path:
            with Path(path).open("a", encoding="utf-8") as handle:
                handle.write(f"{event}\n")

    @staticmethod
    def _record_session_list_cursor(cursor: str | None) -> None:
        path = os.environ.get("ACPC_MOCK_SESSION_LIST_CURSOR_FILE")
        if path:
            with Path(path).open("a", encoding="utf-8") as handle:
                handle.write(f"{cursor or '<none>'}\n")

    async def authenticate(self, method_id: str, **kwargs: Any) -> AuthenticateResponse | None:
        return AuthenticateResponse()

    async def ext_method(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        name = method.removeprefix("_")
        if name != "session/steering":
            return {}
        if _steering_setting() == "1":
            return await self._steer(params)
        # `declared-only` advertised the capability in `initialize` and denies
        # the method here; an unset setting never advertised it at all.
        raise RequestError.method_not_found(f"_{name}")

    async def _steer(self, params: dict[str, Any]) -> dict[str, Any]:
        """Answer one steering request according to what this agent is doing."""
        session_id = params.get("sessionId")
        blocks = params.get("prompt")
        text = "".join(
            block.get("text", "")
            for block in (blocks if isinstance(blocks, list) else [])
            if isinstance(block, dict) and isinstance(block.get("text"), str)
        )
        meta = params.get("_meta")
        steering_meta = meta.get("steering") if isinstance(meta, dict) else None
        idle = steering_meta.get("idleBehavior") if isinstance(steering_meta, dict) else None
        self._record_steering(f"steer:{session_id}:{text}")
        self._record_steering(f"idle:{idle}")
        if os.environ.get("ACPC_MOCK_STEERING_HANG") == "1":
            # Never answers: the request crossed and the reply never did.
            await asyncio.sleep(HOLD_LIMIT_SECONDS)
        if os.environ.get("ACPC_MOCK_STEERING_RACE") == "1":
            return {"outcome": "startedNewTurn"}
        if os.environ.get("ACPC_MOCK_STEERING_FORCE") == "promptRequired":
            return {"outcome": "promptRequired"}
        if session_id in self._prompt_active:
            self._steered.setdefault(str(session_id), []).append(text)
            return {"outcome": "injected"}
        if idle == "promptRequired":
            return {"outcome": "promptRequired"}
        return {"outcome": "startedNewTurn"}

    async def ext_notification(self, method: str, params: dict[str, Any]) -> None:
        pass

    async def _send_raw_notification(self, method: str, params: dict[str, Any]) -> None:
        self._record_event(f"notification:{method}:{json.dumps(params, sort_keys=True)}")
        raw_connection = cast(Any, self._conn)._conn
        await raw_connection.send_notification(method, params)


async def main() -> None:
    for index, argument in enumerate(sys.argv[1:-1], start=1):
        if argument in {"--effort", "--reasoning-effort", "--mock-effort"}:
            effort = sys.argv[index + 1]
            if effort not in EFFORTS:
                supported = ", ".join(EFFORTS)
                print(
                    f"unsupported effort: {effort} (supported: {supported})",
                    file=sys.stderr,
                    flush=True,
                )
                raise SystemExit(2)
    _record_startup_environment()
    # The SDK logs every errored request ("Background task failed" plus a
    # traceback) to stderr, racing the JSON-RPC error into the daemon log; tests
    # that assert on the log tail need stderr to hold only what a scenario prints.
    logging.disable(logging.ERROR)
    unstable = "1" in (
        os.environ.get("ACPC_MOCK_ADVERTISE_RESUME"),
        os.environ.get("ACPC_MOCK_ADVERTISE_CLOSE"),
    )
    await run_agent(MockAgent(), use_unstable_protocol=unstable)


def _record_startup_environment() -> None:
    env_file = os.environ.get("ACPC_MOCK_ENV_FILE")
    if env_file:
        with Path(env_file).open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(dict(os.environ)) + "\n")


if __name__ == "__main__":
    asyncio.run(main())
