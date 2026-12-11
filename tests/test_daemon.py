"""Behavioral tests for the per-target daemon.

These drive real daemon processes against the mock adapter: the properties
under test — a warm adapter keeping conversation history, a stop that finishes
sessions instead of orphaning them, an idle TTL — only exist across process
boundaries, so mocking them out would test nothing.
"""

import asyncio
import contextlib
import json
import os
import sys
import threading
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from acp import text_block
from acp.client import ClientSideConnection
from acp.schema import AgentMessageChunk
from click.testing import CliRunner

from acpc import (
    __version__,
    daemon,
    daemon_client,
    errors,
    ipc,
    output,
    proc,
    runner,
    sessions,
    vocab,
)
from acpc.cli import main
from acpc.client import REPLAY_GENERATION_KEY, AcpcClient
from acpc.permissions import PermissionLevel, select_mode
from acpc.registry import AgentRegistry
from acpc.transcript import Transcript

pytestmark = pytest.mark.timeout(120)

MOCK_AGENT_SCRIPT = str(Path(__file__).with_name("mock_agent.py"))

MOCK_ENTRY = f"""
name = "Mock Agent"
command = "{sys.executable} {MOCK_AGENT_SCRIPT}"
install_command = "true"
home = "~/.mock"
home_env = "MOCK_HOME"
mode = "default"

[modes]
default = {{ grants = "read", delegates = true }}
plan = {{ grants = "read", delegates = true }}
yolo = {{ grants = "all", delegates = false }}

[presets]
standard = {{ model = "mock-sonnet-5", effort = "high" }}
"""


@pytest.fixture
def state_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "s"
    agents = root / "agents"
    agents.mkdir(parents=True)
    (agents / "mock.toml").write_text(MOCK_ENTRY, encoding="utf-8")
    monkeypatch.setenv("ACPC_HOME", str(root))
    return root


def configure(state_root: Path, text: str) -> None:
    (state_root / "config.toml").write_text(text, encoding="utf-8")


def resolve():
    resolution = AgentRegistry().resolve_call("mock", permissions="read")
    mode, spec = select_mode(resolution.entry.modes, "read", resolution.mode)
    return replace(resolution, mode=mode, mode_spec=spec)


def target() -> str:
    return runner.call_target(resolve())


def new_session(prompt: str) -> str:
    resolution = resolve()
    meta = sessions.create_session(
        entry="mock",
        base_adapter="mock",
        prompt=prompt,
        resolution=runner.resolution_payload(resolution, cwd=None),
        target=runner.call_target(resolution),
    )
    return meta.session_id


def run_turn(session_id: str, prompt: str, **kwargs) -> runner.TurnOutcome:
    return runner.execute_turn(
        session_id, runner.TurnRequest(resolution=resolve(), prompt=prompt, **kwargs)
    )


def next_turn(session_id: str, prompt: str) -> runner.TurnOutcome:
    """Do what `continue` will do: rotate, then run against the same session."""
    sessions.rotate_turn(session_id)
    sessions.write_prompt(session_id, prompt)
    resumed = sessions.read_meta(session_id).adapter_session_id
    return run_turn(session_id, prompt, resume_adapter_session=resumed)


class _ClosedBeforePromptConnection:
    """Proxy a real ACP connection that closes before its prompt is sent."""

    def __init__(self, connection: Any) -> None:
        self._connection = connection
        self._conn = connection._conn

    async def prompt(self, **kwargs: Any) -> Any:
        await self._connection.close()
        return await self._connection.prompt(**kwargs)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._connection, name)


def dispatch_payload(prompt: str = "x") -> dict:
    return runner.daemon_payload(runner.TurnRequest(resolution=resolve(), prompt=prompt))


def rebuild(payload: dict) -> runner.TurnRequest:
    return daemon.Daemon(target())._rebuild_request(payload)


def test_hung_initialize_fails_the_session_with_a_handshake_diagnosis(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del state_root
    monkeypatch.setenv("ACPC_MOCK_INIT_HANG", "1")
    monkeypatch.setattr(daemon, "HOST_START_TIMEOUT", 0.2)
    session_id = new_session("handshake timeout")
    instance = daemon.Daemon(target())

    async def start() -> dict[str, Any]:
        try:
            return await instance._start(
                {"session_id": session_id, "payload": dispatch_payload("handshake timeout")}
            )
        finally:
            await instance.host.close()

    async def start_with_test_deadline() -> dict[str, Any]:
        return await asyncio.wait_for(start(), timeout=2)

    started_at = time.monotonic()
    reply = asyncio.run(start_with_test_deadline())
    elapsed = time.monotonic() - started_at
    meta = sessions.read_meta(session_id)

    assert elapsed < 2
    assert reply["ok"] is False
    assert reply["kind"] == errors.AGENT_ERROR
    assert "handshake" in reply["error"]
    assert meta.state == "failed"
    assert meta.stop_reason == "error"
    assert "handshake" in (meta.failure or "")
    assert meta.failure_class == "connection"
    assert meta.steer_mode == vocab.STEER_CANCEL_THEN_START


def test_handshake_failure_still_finalizes_when_mode_metadata_fails(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del state_root
    monkeypatch.setenv("ACPC_MOCK_INIT_HANG", "1")
    monkeypatch.setattr(daemon, "HOST_START_TIMEOUT", 0.2)
    session_id = new_session("metadata write failure")
    instance = daemon.Daemon(target())

    def fail_mode_write(session: str, **changes: Any) -> Any:
        del session, changes
        raise OSError("metadata write failed")

    monkeypatch.setattr(sessions, "update_meta", fail_mode_write)

    async def start() -> dict[str, Any]:
        try:
            return await instance._start(
                {"session_id": session_id, "payload": dispatch_payload("metadata write failure")}
            )
        finally:
            await instance.host.close()

    asyncio.run(start())

    assert sessions.read_meta(session_id).state == "failed"


def test_a_stop_during_the_handshake_records_the_stop_reason(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    del state_root
    monkeypatch.setenv("ACPC_MOCK_INIT_HANG", "1")
    session_id = new_session("stopped during handshake")
    instance = daemon.Daemon(target())

    async def start_then_stop() -> dict[str, Any]:
        starting = asyncio.create_task(
            instance._start(
                {"session_id": session_id, "payload": dispatch_payload("stopped during handshake")}
            )
        )
        try:
            while session_id not in instance.turns or not instance.host._starting.locked():
                await asyncio.sleep(0.02)
            await instance._shut_down_sessions("the daemon was stopped")
            return await asyncio.wait_for(starting, timeout=2)
        finally:
            await instance.host.close()

    reply = asyncio.run(start_then_stop())
    meta = sessions.read_meta(session_id)

    assert reply["ok"] is False
    assert reply["error"] == "the daemon was stopped"
    assert meta.state == "failed"
    assert meta.stop_reason == "the daemon was stopped"
    assert "the daemon was stopped" in (meta.failure or "")


@asynccontextmanager
async def real_client_connection(client: Any) -> AsyncIterator[ClientSideConnection]:
    """Use ACP's real dispatcher and router without starting an adapter."""
    accepted: asyncio.Future[tuple[asyncio.StreamReader, asyncio.StreamWriter]] = (
        asyncio.get_running_loop().create_future()
    )

    async def accept(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        if not accepted.done():
            accepted.set_result((reader, writer))
        else:
            writer.close()

    server = await asyncio.start_server(accept, "127.0.0.1", 0)
    address = server.sockets[0].getsockname()
    client_reader, client_writer = await asyncio.open_connection(address[0], address[1])
    _server_reader, server_writer = await accepted
    connection = ClientSideConnection(client, client_writer, client_reader, listening=False)
    try:
        yield connection
    finally:
        await connection.close()
        server_writer.close()
        await server_writer.wait_closed()
        server.close()
        await server.wait_closed()


# --- rebuilding a dispatched turn -------------------------------------------


def test_a_rebuilt_turn_ignores_a_mode_fact_the_entry_gained_after_dispatch(
    state_root: Path,
) -> None:
    """SPEC: editing an entry never changes a session mid-conversation.

    The selected mode facts travel in the dispatch payload, so an entry cannot
    reclaim the mode by changing its TOML after dispatch.
    """
    payload = dispatch_payload()
    assert payload["mode"] == "default"

    (state_root / "agents" / "mock.toml").write_text(
        MOCK_ENTRY.replace('mode = "default"', 'mode = "plan"'), encoding="utf-8"
    )

    rebuilt = rebuild(payload)
    assert rebuilt.resolution.mode == "default"
    assert rebuilt.resolution.entry.modes["yolo"].grants == "all"


def test_a_mode_above_the_policy_reaching_the_daemon_fails_the_turn(state_root: Path) -> None:
    """Backstop only: arriving here at all means the CLI guard was evaded."""
    payload = dispatch_payload() | {
        "mode": "yolo",
        "grants": "all",
        "delegates": False,
        "permissions": "read",
    }

    with pytest.raises(daemon.DaemonError, match="grants all"):
        rebuild(payload)


def test_a_mode_without_measured_facts_is_rejected_by_the_daemon(state_root: Path) -> None:
    payload = dispatch_payload() | {"mode": "yolo", "permissions": "edit"}
    payload.pop("grants")
    payload.pop("delegates")

    with pytest.raises(daemon.DaemonError, match="missing mode facts"):
        rebuild(payload)


def test_a_mode_at_the_all_ceiling_still_rebuilds(state_root: Path) -> None:
    payload = dispatch_payload() | {
        "mode": "yolo",
        "grants": "all",
        "delegates": False,
        "permissions": "all",
    }

    assert rebuild(payload).resolution.mode == "yolo"


def test_a_turn_that_cannot_be_built_is_refused_in_a_reply_not_a_dropped_connection(
    state_root: Path,
) -> None:
    """A refusal the caller cannot read is worse than no refusal at all.

    Raising out of `_start` leaves the connection with no frame, so the client
    sees a socket error rather than the reason, and the session it already
    created stays `starting` until orphan detection finds it.
    """
    frame = {
        "session_id": new_session("x"),
        "payload": dispatch_payload() | {"mode": "yolo", "grants": "all", "delegates": False},
    }

    reply = asyncio.run(daemon.Daemon(target())._start(frame))

    assert reply["ok"] is False
    assert "grants all" in reply["error"]


def test_daemon_acceptance_has_a_running_disk_claim_before_the_turn_task_runs(
    state_root: Path,
) -> None:
    session_id = new_session("accepted turn")
    instance = daemon.Daemon(target())

    async def scenario() -> None:
        reply = await instance._start(
            {"session_id": session_id, "payload": dispatch_payload("accepted turn")}
        )
        assert reply["ok"] is True
        claimed = sessions.read_meta(session_id)
        assert claimed.state == "running"
        assert claimed.pid is not None
        await instance._shut_down_sessions("test cleanup")
        await instance.host.close()

    asyncio.run(scenario())


def test_daemon_status_leaves_a_daemon_of_another_build_running(
    state_root: Path, live_daemon: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A read-only command reports a version it does not share; it does not resolve it.

    Greeting is what stands a daemon of another build down, taking its
    sessions with it, so the observing path must not greet.
    """
    session_id = new_session("a daemon turn")
    run_turn(session_id, "a daemon turn")
    monkeypatch.setattr(daemon_client, "__version__", "0.0.0-another-build")
    cli = CliRunner()

    first = cli.invoke(main, ["daemon", "status", "--json"], catch_exceptions=False)
    second = cli.invoke(main, ["daemon", "status", "--json"], catch_exceptions=False)

    reported = json.loads(first.stdout)["items"]
    assert [entry["target"] for entry in reported] == [target()]
    assert reported[0]["version"] == __version__
    # Still there for the next look: the first one changed nothing.
    assert json.loads(second.stdout)["items"][0]["pid"] == reported[0]["pid"]


# --- routing ----------------------------------------------------------------


def test_a_turn_runs_on_the_daemon_and_finishes_the_session(
    state_root: Path, live_daemon: None
) -> None:
    session_id = new_session("a daemon turn")

    outcome = run_turn(session_id, "a daemon turn")

    assert outcome.state == "succeeded"
    assert outcome.route_note is None
    assert sessions.read_meta(session_id).state == "succeeded"


def test_warm_daemon_rejects_a_changed_spawn_argv(
    state_root: Path, live_daemon: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    entry = MOCK_ENTRY.replace(
        'home_env = "MOCK_HOME"',
        'home_env = "MOCK_HOME"\neffort_via = "cli"\neffort_cli_flag = "--mock-effort"',
    )
    (state_root / "agents" / "mock.toml").write_text(entry, encoding="utf-8")
    resolution = resolve()
    meta = sessions.create_session(
        entry="mock",
        base_adapter="mock",
        prompt="first",
        resolution=runner.session_resolution(resolution, cwd=None),
        target=runner.call_target(resolution),
    )
    event_file = state_root / "adapter-events.ndjson"
    monkeypatch.setenv("ACPC_MOCK_EVENT_FILE", str(event_file))
    run_turn(meta.session_id, "first")
    first = sessions.read_meta(meta.session_id)
    sessions.update_meta(meta.session_id, context={"used": 1234, "size": None, "peak": 1234})
    assert first.target is not None
    old_target = first.target

    changed = entry.replace(
        'effort_cli_flag = "--mock-effort"',
        'effort_cli_flag = "--different-effort"',
    )
    (state_root / "agents" / "mock.toml").write_text(changed, encoding="utf-8")
    sessions.rotate_turn(
        meta.session_id,
        target_from_meta=lambda _meta: old_target,
        prompt="second",
    )
    current = sessions.read_meta(meta.session_id)
    request = runner.continue_request(current, "second")

    async def drive() -> dict[str, Any]:
        connection = await daemon_client.connect(old_target)
        assert connection is not None
        try:
            started = await connection.start_turn(meta.session_id, runner.daemon_payload(request))
            assert started["ok"] is True
            return (await connection.await_turn(meta.session_id))["outcome"]
        finally:
            await connection.close()

    outcome = asyncio.run(drive())
    assert outcome["state"] == "failed"
    failed = sessions.read_meta(meta.session_id)
    assert failed.state == "failed"
    assert failed.context == {"used": 1234, "size": None, "peak": 1234}
    assert failed.failure_class == "acpc"
    answer = sessions.answer_path(meta.session_id).read_text(encoding="utf-8")
    assert "argv mismatch" in answer
    assert "--mock-effort high" in answer
    assert "--different-effort high" in answer
    assert f"acpc daemon stop {old_target}" in answer
    errors = [
        event["message"]
        for event in Transcript(sessions.transcript_path(meta.session_id)).read().events
        if event["type"] == "error"
    ]
    assert errors and "argv mismatch" in errors[-1]
    prompt_events = [
        line
        for line in event_file.read_text(encoding="utf-8").splitlines()
        if line.startswith("prompt:")
    ]
    assert len(prompt_events) == 1


def test_cancel_before_daemon_acceptance_is_the_no_such_turn_case(
    state_root: Path, live_daemon: None
) -> None:
    session_id = new_session("already finished")
    run_turn(session_id, "already finished")

    async def cancel_finished() -> dict[str, Any]:
        connection = await daemon_client.connect(target())
        assert connection is not None
        try:
            return await connection.cancel(session_id)
        finally:
            await connection.close()

    reply = asyncio.run(cancel_finished())

    assert reply["ok"] is False
    assert "not running here" in reply["error"]
    assert sessions.read_meta(session_id).state == "succeeded"


def test_cancel_with_a_stale_turn_token_is_a_conflict_that_leaves_the_turn_running(
    state_root: Path, live_daemon: None
) -> None:
    """SPEC.md `cancel`: a request naming an older token than the one this
    daemon now holds does not touch the turn actually running."""
    session_id = new_session("slow:1 daemon token race")
    first = run_turn(session_id, "slow:1 daemon token race")
    assert first.state == "succeeded"
    stale_token = sessions.read_meta(session_id).turns

    second_holder: list[runner.TurnOutcome] = []
    second = threading.Thread(
        target=lambda: second_holder.append(next_turn(session_id, "slow:2 daemon token race next")),
        daemon=True,
    )
    second.start()
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline and sessions.load(session_id).state != "running":
        time.sleep(0.02)
    assert sessions.load(session_id).state == "running"

    async def cancel_stale() -> dict[str, Any]:
        connection = await daemon_client.connect(target())
        assert connection is not None
        try:
            return await connection.cancel(session_id, turn_token=stale_token)
        finally:
            await connection.close()

    reply = asyncio.run(cancel_stale())

    assert reply == {
        "ok": False,
        "kind": errors.CONFLICT,
        "stale": True,
        "turn_token": stale_token + 1,
    }
    assert sessions.load(session_id).state == "running"

    second.join(timeout=15)
    assert second_holder and second_holder[0].state == "succeeded"


def test_daemon_replay_tag_survives_restore_client_release_and_live_rebind(
    state_root: Path, caplog: pytest.LogCaptureFixture
) -> None:
    """A late restore callback is dropped after the daemon binds the live client."""

    class RawConnection:
        def __init__(self) -> None:
            self.observers: list[object] = []

        def add_observer(self, observer: object) -> None:
            self.observers.append(observer)

        async def _process_message(self, message: object) -> None:
            del message

        async def receive(self, message: dict) -> None:
            event = SimpleNamespace(direction=SimpleNamespace(value="incoming"), message=message)
            for observer in self.observers:
                assert callable(observer)
                observer(event)
            await self._process_message(message)

    raw = RawConnection()
    mux = daemon._MultiplexClient()
    mux.on_connect(SimpleNamespace(_conn=raw))
    session_id = new_session("same")
    restore_transcript = Transcript(state_root / "restore.ndjson")
    live_transcript = Transcript(sessions.transcript_path(session_id))
    restore_client = AcpcClient(restore_transcript, PermissionLevel.READ)
    live_client = AcpcClient(live_transcript, PermissionLevel.READ)
    adapter_session_id = "adapter-session"
    frame = {
        "jsonrpc": "2.0",
        "method": "session/update",
        "params": {
            "sessionId": adapter_session_id,
            "update": {
                "sessionUpdate": "agent_message_chunk",
                "content": {"type": "text", "text": "same"},
                "messageId": "replay-message",
            },
        },
    }
    replay_update = AgentMessageChunk(
        content=text_block("same"),
        message_id="replay-message",
        session_update="agent_message_chunk",
    )

    async def scenario() -> None:
        mux.bind(adapter_session_id, restore_client)
        async with restore_client.replaying(adapter_session_id, raw):
            await raw.receive(frame)
        generation = frame["params"]["_meta"][REPLAY_GENERATION_KEY]

        mux.release(adapter_session_id)
        mux.bind(adapter_session_id, live_client)
        await mux.session_update(
            adapter_session_id,
            replay_update,
            **{REPLAY_GENERATION_KEY: generation},
        )
        await mux.session_update(adapter_session_id, replay_update)
        live_client.flush()

    with caplog.at_level("WARNING", logger="acpc.client"):
        asyncio.run(scenario())
    sessions.write_answer(session_id, live_client.answer)

    assert live_client.answer == "same"
    assert sessions.answer_path(session_id).read_text(encoding="utf-8") == "same"
    assert [event["text"] for event in live_transcript.read().events] == ["same"]
    assert restore_transcript.read().events == []
    assert not any("replay suppression:" in record.getMessage() for record in caplog.records)


def test_daemon_live_routing_uses_top_level_session_id_not_peer_metadata(
    state_root: Path,
) -> None:
    mux = daemon._MultiplexClient()
    client_a = AcpcClient(Transcript(state_root / "a.ndjson"), PermissionLevel.READ)
    client_b = AcpcClient(Transcript(state_root / "b.ndjson"), PermissionLevel.READ)
    frame = {
        "jsonrpc": "2.0",
        "method": "session/update",
        "params": {
            "sessionId": "adapter-a",
            "_meta": {"session_id": "adapter-b"},
            "update": {
                "sessionUpdate": "agent_message_chunk",
                "content": {"type": "text", "text": "ROUTED_STALE"},
            },
        },
    }

    async def scenario() -> None:
        async with real_client_connection(mux) as connection:
            mux.bind("adapter-a", client_a)
            mux.bind("adapter-b", client_b)
            await connection._conn._process_message(frame)
            assert REPLAY_GENERATION_KEY not in frame["params"]["_meta"]
            for _ in range(1000):
                if client_a.answer == "ROUTED_STALE":
                    break
                await asyncio.sleep(0)
            client_a.flush()
            client_b.flush()

    asyncio.run(scenario())
    assert client_a.answer == "ROUTED_STALE"
    assert client_b.answer == ""
    assert [event["text"] for event in client_a.transcript.read().events] == ["ROUTED_STALE"]
    assert client_b.transcript.read().events == []


def test_duplicate_replay_callback_does_not_spend_another_frame_identity(
    state_root: Path,
) -> None:
    class RawConnection:
        def __init__(self) -> None:
            self.observers: list[object] = []

        def add_observer(self, observer: object) -> None:
            self.observers.append(observer)

        async def _process_message(self, message: object) -> None:
            del message

        async def receive(self, message: dict) -> None:
            event = SimpleNamespace(direction=SimpleNamespace(value="incoming"), message=message)
            for observer in self.observers:
                assert callable(observer)
                observer(event)
            await self._process_message(message)

    raw = RawConnection()
    mux = daemon._MultiplexClient()
    mux.on_connect(SimpleNamespace(_conn=raw))
    tracker = mux._replay_tracker
    assert tracker is not None
    restore_client = AcpcClient(Transcript(state_root / "restore.ndjson"), PermissionLevel.READ)
    live_client = AcpcClient(Transcript(state_root / "live.ndjson"), PermissionLevel.READ)
    frames = [
        {
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "adapter-session",
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": "ONE"},
                },
            },
        },
        {
            "jsonrpc": "2.0",
            "method": "session/update",
            "params": {
                "sessionId": "adapter-session",
                "update": {
                    "sessionUpdate": "agent_message_chunk",
                    "content": {"type": "text", "text": "TWO"},
                },
            },
        },
    ]

    async def scenario() -> None:
        mux.bind("adapter-session", restore_client)
        async with restore_client.replaying("adapter-session", raw):
            for frame in frames:
                await raw.receive(frame)
        first_tag = frames[0]["params"]["_meta"][REPLAY_GENERATION_KEY]
        second_tag = frames[1]["params"]["_meta"][REPLAY_GENERATION_KEY]
        mux.release("adapter-session")
        mux.bind("adapter-session", live_client)
        update = AgentMessageChunk(
            content=text_block("stale"), session_update="agent_message_chunk"
        )
        await mux.session_update("adapter-session", update, **{REPLAY_GENERATION_KEY: first_tag})
        await mux.session_update("adapter-session", update, **{REPLAY_GENERATION_KEY: first_tag})
        await mux.session_update("adapter-session", update, **{REPLAY_GENERATION_KEY: second_tag})
        await mux.session_update(
            "adapter-session",
            AgentMessageChunk(content=text_block("LIVE"), session_update="agent_message_chunk"),
        )
        live_client.flush()

    asyncio.run(scenario())
    assert live_client.answer == "LIVE"
    assert tracker._generations == {}


def test_failed_restore_replay_tag_does_not_reach_retry_turn(
    state_root: Path, caplog: pytest.LogCaptureFixture
) -> None:
    class RawConnection:
        def __init__(self) -> None:
            self.observers: list[object] = []

        def add_observer(self, observer: object) -> None:
            self.observers.append(observer)

        async def _process_message(self, message: object) -> None:
            del message

        async def receive(self, message: dict) -> None:
            event = SimpleNamespace(direction=SimpleNamespace(value="incoming"), message=message)
            for observer in self.observers:
                assert callable(observer)
                observer(event)
            await self._process_message(message)

    raw = RawConnection()
    mux = daemon._MultiplexClient()
    mux.on_connect(SimpleNamespace(_conn=raw))
    session_id = new_session("retry")
    restore_transcript = Transcript(state_root / "restore-failed.ndjson")
    retry_transcript = Transcript(sessions.transcript_path(session_id))
    restore_client = AcpcClient(restore_transcript, PermissionLevel.READ)
    retry_client = AcpcClient(retry_transcript, PermissionLevel.READ)
    frame = {
        "jsonrpc": "2.0",
        "method": "session/update",
        "params": {
            "sessionId": "adapter-session",
            "update": {
                "sessionUpdate": "agent_message_chunk",
                "content": {"type": "text", "text": "failed-stale"},
            },
        },
    }

    async def scenario() -> None:
        mux.bind("adapter-session", restore_client)
        with pytest.raises(RuntimeError, match="restore failed"):
            async with restore_client.replaying("adapter-session", raw):
                await raw.receive(frame)
                raise RuntimeError("restore failed")
        mux.release("adapter-session")

        mux.bind("adapter-session", retry_client)
        tag = frame["params"]["_meta"][REPLAY_GENERATION_KEY]
        stale = AgentMessageChunk(
            content=text_block("failed-stale"), session_update="agent_message_chunk"
        )
        await mux.session_update("adapter-session", stale, **{REPLAY_GENERATION_KEY: tag})
        await mux.session_update(
            "adapter-session",
            AgentMessageChunk(
                content=text_block("retry-answer"), session_update="agent_message_chunk"
            ),
        )
        retry_client.flush()

    with caplog.at_level("WARNING", logger="acpc.client"):
        asyncio.run(scenario())

    assert retry_client.answer == "retry-answer"
    assert [event["text"] for event in retry_transcript.read().events] == ["retry-answer"]
    assert restore_transcript.read().events == []
    assert "unknown generation" not in caplog.text
    assert "replay suppression:" not in caplog.text


def test_replay_binding_is_exclusive_while_generation_is_open(state_root: Path) -> None:
    class RawConnection:
        def __init__(self) -> None:
            self.observers: list[object] = []

        def add_observer(self, observer: object) -> None:
            self.observers.append(observer)

        async def _process_message(self, message: object) -> None:
            del message

    raw = RawConnection()
    mux = daemon._MultiplexClient()
    mux.on_connect(SimpleNamespace(_conn=raw))
    adapter_session_id = "adapter-session"
    restore_client = AcpcClient(Transcript(state_root / "restore.ndjson"), PermissionLevel.READ)
    replacement_client = AcpcClient(
        Transcript(state_root / "replacement.ndjson"), PermissionLevel.READ
    )

    async def scenario() -> None:
        mux.bind(adapter_session_id, restore_client)
        async with restore_client.replaying(adapter_session_id, raw):
            mux.release(adapter_session_id)
            with pytest.raises(daemon.DaemonError, match="cannot bind"):
                mux.bind(adapter_session_id, replacement_client)

    asyncio.run(scenario())


def test_replay_binding_rejects_a_different_client_while_generation_is_open(
    state_root: Path,
) -> None:
    class RawConnection:
        def __init__(self) -> None:
            self.observers: list[object] = []

        def add_observer(self, observer: object) -> None:
            self.observers.append(observer)

        async def _process_message(self, message: object) -> None:
            del message

    raw = RawConnection()
    mux = daemon._MultiplexClient()
    mux.on_connect(SimpleNamespace(_conn=raw))
    adapter_session_id = "adapter-session"
    first_client = AcpcClient(Transcript(state_root / "first.ndjson"), PermissionLevel.READ)
    second_client = AcpcClient(Transcript(state_root / "second.ndjson"), PermissionLevel.READ)

    async def scenario() -> None:
        mux.bind(adapter_session_id, first_client)
        async with first_client.replaying(adapter_session_id, raw):
            with pytest.raises(daemon.DaemonError, match="second acpc session"):
                mux.bind(adapter_session_id, second_client)

    asyncio.run(scenario())


def test_replay_generation_scope_does_not_block_another_daemon_session(
    state_root: Path,
) -> None:
    class RawConnection:
        def __init__(self) -> None:
            self.observers: list[object] = []

        def add_observer(self, observer: object) -> None:
            self.observers.append(observer)

        async def _process_message(self, message: object) -> None:
            del message

    raw = RawConnection()
    mux = daemon._MultiplexClient()
    mux.on_connect(SimpleNamespace(_conn=raw))
    restore_client = AcpcClient(Transcript(state_root / "restore.ndjson"), PermissionLevel.READ)
    live_client = AcpcClient(Transcript(state_root / "live.ndjson"), PermissionLevel.READ)

    async def scenario() -> None:
        mux.bind("adapter-x", restore_client)
        async with restore_client.replaying("adapter-x", raw):
            mux.bind("adapter-y", live_client)
            await mux.session_update(
                "adapter-y",
                AgentMessageChunk(
                    content=text_block("session y"), session_update="agent_message_chunk"
                ),
            )
            live_client.flush()

    asyncio.run(scenario())
    assert live_client.answer == "session y"


def test_a_turn_is_not_started_if_daemon_task_registration_fails(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    session_id = new_session("turn one")
    run_turn(session_id, "turn one")
    meta = sessions.read_meta(session_id)
    assert meta.adapter_session_id is not None
    request = runner.TurnRequest(
        resolution=resolve(),
        prompt="must not prompt",
        resume_adapter_session=meta.adapter_session_id,
        defer_rotation=True,
    )
    instance = daemon.Daemon(target())

    def fail_task_registration(*args: object, **kwargs: object) -> None:
        raise OSError("injected task registration failure")

    monkeypatch.setattr(daemon.asyncio, "create_task", fail_task_registration)

    reply = asyncio.run(
        instance._start(
            {
                "session_id": session_id,
                "payload": runner.daemon_payload(request),
            }
        )
    )

    assert reply["ok"] is False
    failed = sessions.read_meta(session_id)
    assert failed.state == "succeeded"
    assert failed.turns == 1


def test_a_refused_switch_leaves_the_daemon_warm_for_continue(
    state_root: Path, live_daemon: None
) -> None:
    session_id = new_session("run the perm scenario")

    refused = run_turn(session_id, "run the perm scenario")

    assert refused.route_note is None
    assert refused.state == "failed"
    assert refused.stop_reason == "permission_denied"
    assert refused.exit_code == vocab.EXIT_USAGE
    meta = sessions.read_meta(session_id)
    assert meta.state == "failed"
    assert meta.stop_reason == "permission_denied"
    assert meta.exit_code == vocab.EXIT_USAGE
    assert meta.denial_details["switch_mode:yolo"] == {
        "category": "switch_mode",
        "target": "yolo",
        "minimum_policy": "all",
        "remedy": "pass --permissions all",
    }
    envelope = output.result_envelope(meta, sessions.answer_path(session_id).read_text())
    assert envelope["denied"][-1] == {
        "category": "switch_mode",
        "target": "yolo",
        "count": 1,
        "minimum_policy": "all",
        "remedy": "pass --permissions all",
    }
    mode = meta.resolution["resolved"]["mode"]
    assert mode["value"] == "default"
    assert mode["grants"] == "read"
    assert mode["delegates"] is True

    continued = next_turn(session_id, "multi:after the refused switch")

    assert continued.route_note is None
    assert continued.state == "succeeded"
    assert sessions.read_meta(session_id).state == "succeeded"
    assert "turn 2: after the refused switch" in sessions.answer_path(session_id).read_text()


def test_the_daemon_writes_the_answer_the_client_never_saw(
    state_root: Path, live_daemon: None
) -> None:
    session_id = new_session("who writes the answer")

    outcome = run_turn(session_id, "who writes the answer")

    on_disk = sessions.answer_path(session_id).read_text(encoding="utf-8")
    assert "who writes the answer" in on_disk
    assert outcome.answer == on_disk


def test_daemon_carries_incomplete_delivery_into_a_cold_resume(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The daemon must persist the delivery fact it learned on its own path."""
    original_mark = sessions.mark_prompt_delivered

    def fail_first_marker(session_id: str, prompt: str) -> sessions.SessionMeta:
        if prompt == "daemon marker outage":
            raise OSError("the daemon cannot persist this marker")
        return original_mark(session_id, prompt)

    monkeypatch.setattr(sessions, "mark_prompt_delivered", fail_first_marker)
    resolution = resolve()
    session_id = sessions.create_session(
        entry="mock",
        base_adapter="mock",
        prompt="daemon marker outage",
        resolution=runner.session_resolution(resolution, cwd=None),
        target=runner.call_target(resolution),
    ).session_id

    async def run_daemon_turns() -> tuple[runner.TurnOutcome, str, dict[str, Any]]:
        instance = daemon.Daemon(target())
        try:
            first = await instance._run_turn(
                session_id,
                runner.TurnRequest(
                    resolution=resolution,
                    prompt="daemon marker outage",
                    cwd=str(Path.cwd()),
                ),
                daemon._Turn(session_id=session_id, task=None, cancel=runner._CancelSignal()),
            )
            first_meta = sessions.read_meta(session_id)
            await instance.host.close()

            request = runner.continue_request(
                first_meta, "daemon cold follow-up", defer_rotation=True
            )
            # The claim and rotation belong to acceptance, so the continuation
            # goes through it rather than reproducing that sequence here.
            accepted = await instance._start(
                {"session_id": session_id, "payload": runner.daemon_payload(request)}
            )
            assert accepted["ok"] is True
            preparation = await instance._await_preparation({"session_id": session_id})
            assert preparation["ok"] is True, preparation
            resume_status = sessions.read_meta(session_id).extra["resume"]
            second = await instance._await({"session_id": session_id})
            return first, resume_status, second["outcome"]
        finally:
            await instance.host.close()

    first, resume_status, second = asyncio.run(run_daemon_turns())

    assert first.state == "succeeded"
    assert first.delivery_record_incomplete is True
    assert sessions.read_meta(session_id).extra[sessions.DELIVERY_RECORD_INCOMPLETE] is True
    assert resume_status == "unverified — delivery record incomplete"
    assert second["state"] == "succeeded"


def test_daemon_keeps_a_pre_send_failure_record_complete_on_cold_resume(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed prompt that never crossed ACP must not poison later verification."""
    original_spawn = daemon.spawn_adapter

    @contextlib.asynccontextmanager
    async def spawn_closed_before_prompt(*args: Any, **kwargs: Any) -> AsyncIterator[Any]:
        async with original_spawn(*args, **kwargs) as (connection, process):
            yield _ClosedBeforePromptConnection(connection), process

    monkeypatch.setattr(daemon, "spawn_adapter", spawn_closed_before_prompt)
    resolution = resolve()
    session_id = sessions.create_session(
        entry="mock",
        base_adapter="mock",
        prompt="daemon before-wire",
        resolution=runner.session_resolution(resolution, cwd=None),
        target=runner.call_target(resolution),
    ).session_id

    async def run_failed_turn() -> runner.TurnOutcome:
        instance = daemon.Daemon(target())
        try:
            return await instance._run_turn(
                session_id,
                runner.TurnRequest(
                    resolution=resolution, prompt="daemon before-wire", cwd=str(Path.cwd())
                ),
                daemon._Turn(session_id=session_id, task=None, cancel=runner._CancelSignal()),
            )
        finally:
            await instance.host.close()

    first = asyncio.run(run_failed_turn())
    first_meta = sessions.read_meta(session_id)
    assert first.state == "failed"
    assert first_meta.extra.get(sessions.DELIVERY_RECORD_INCOMPLETE) is not True
    assert "delivered_prompts" not in first_meta.extra

    monkeypatch.setattr(daemon, "spawn_adapter", original_spawn)

    async def run_cold_resume() -> str:
        instance = daemon.Daemon(target())
        try:
            request = runner.continue_request(
                first_meta, "daemon later prompt", defer_rotation=True
            )
            accepted = await instance._start(
                {"session_id": session_id, "payload": runner.daemon_payload(request)}
            )
            assert accepted["ok"] is True
            preparation = await instance._await_preparation({"session_id": session_id})
            assert preparation["ok"] is True, preparation
            resume_status = sessions.read_meta(session_id).extra["resume"]
            outcome = await instance._await({"session_id": session_id})
            assert outcome["outcome"]["state"] == "succeeded"
            return resume_status
        finally:
            await instance.host.close()

    assert asyncio.run(run_cold_resume()) == "verified"


def test_await_with_a_stale_turn_returns_the_in_flight_turns_own_token(
    state_root: Path,
) -> None:
    """M1g: a caller pinned to a turn the daemon has already rotated past gets
    `stale` at once, naming the turn actually in flight, instead of waiting on
    a turn that will never end from under it."""
    session_id = new_session("stale in-flight")
    instance = daemon.Daemon(target())
    instance.turns[session_id] = daemon._Turn(
        session_id=session_id,
        task=None,
        cancel=runner._CancelSignal(),
        turn_token=2,
    )

    reply = asyncio.run(instance._await({"session_id": session_id, "turn": 1}))

    assert reply == {"ok": True, "stale": True, "turn": 2}


def test_await_with_a_stale_turn_and_no_in_flight_reads_the_current_turn_from_disk(
    state_root: Path,
) -> None:
    """The daemon has no turn of its own in flight — the session already
    finished and rotated (direct path, or after this daemon restarted) — so
    the mismatch is detected from `meta.json` instead."""
    session_id = new_session("stale on disk")
    sessions.mark_running(session_id, pid=1, process_start_time="tok")
    sessions.transition(session_id, "succeeded", exit_code=0)
    sessions.rotate_turn(session_id)
    instance = daemon.Daemon(target())

    reply = asyncio.run(instance._await({"session_id": session_id, "turn": 1}))

    assert reply == {"ok": True, "stale": True, "turn": 2}


def test_await_with_an_untokened_in_flight_turn_reads_the_current_turn_from_disk(
    state_root: Path,
) -> None:
    """A turn `_start` has claimed but not yet assigned a token to (backend
    initialization still running) must not silently attach the caller as a
    waiter on the wrong turn; the on-disk turn count still tells `stale`
    from current, the same source `_start` itself falls back to once the
    token becomes available."""
    session_id = new_session("no token yet")
    sessions.mark_running(session_id, pid=1, process_start_time="tok")
    sessions.transition(session_id, "succeeded", exit_code=0)
    sessions.rotate_turn(session_id)
    instance = daemon.Daemon(target())
    instance.turns[session_id] = daemon._Turn(
        session_id=session_id,
        task=None,
        cancel=runner._CancelSignal(),
    )

    reply = asyncio.run(instance._await({"session_id": session_id, "turn": 1}))

    assert reply == {"ok": True, "stale": True, "turn": 2}


def test_await_with_an_untokened_in_flight_turn_still_waits_for_that_same_turn(
    state_root: Path,
) -> None:
    """The other side of the untokened window: the pinned turn is the one in
    flight (a cold `run --bg` still initializing), so the caller must wait for
    it and be woken by its outcome, not be told `stale` or left hanging."""
    session_id = new_session("cold start, no token yet")
    sessions.mark_running(session_id, pid=1, process_start_time="tok")
    instance = daemon.Daemon(target())
    instance.turns[session_id] = daemon._Turn(
        session_id=session_id,
        task=None,
        cancel=runner._CancelSignal(),
    )

    async def scenario() -> tuple[bool, dict[str, Any]]:
        pending = asyncio.ensure_future(instance._await({"session_id": session_id, "turn": 1}))
        await asyncio.sleep(0.2)
        still_waiting = not pending.done()
        instance._finish(
            session_id, runner.TurnOutcome(state="succeeded", stop_reason="end_turn", answer="done")
        )
        return still_waiting, await asyncio.wait_for(pending, timeout=5)

    still_waiting, reply = asyncio.run(scenario())

    assert still_waiting
    assert "stale" not in reply
    assert reply["outcome"]["state"] == "succeeded"


def test_await_with_no_turn_argument_behaves_as_before(state_root: Path) -> None:
    """Omitting `turn` keeps the pre-M1g leniency: serve whatever this daemon
    currently holds, or the on-disk outcome when it holds nothing."""
    session_id = new_session("no turn pin")
    sessions.mark_running(session_id, pid=1, process_start_time="tok")
    sessions.transition(session_id, "succeeded", exit_code=0)
    instance = daemon.Daemon(target())

    reply = asyncio.run(instance._await({"session_id": session_id}))

    assert reply["ok"] is True
    assert "stale" not in reply
    assert reply["outcome"]["state"] == "succeeded"


def test_a_dispatch_without_a_working_directory_is_rejected(state_root: Path) -> None:
    payload = dispatch_payload()
    payload.pop("cwd")

    with pytest.raises(daemon.DaemonError, match="working directory"):
        daemon.Daemon(target())._rebuild_request(payload)


@pytest.mark.parametrize("value", [-1, "0s", True, float("nan")])
def test_a_dispatch_with_an_invalid_limit_wait_is_rejected(state_root: Path, value: Any) -> None:
    payload = dispatch_payload()
    assert rebuild(payload).limit_wait_max is None
    assert rebuild({**payload, "limit_wait_max": 0.0}).limit_wait_max == 0.0
    with pytest.raises(daemon.DaemonError, match="limit_wait_max"):
        rebuild({**payload, "limit_wait_max": value})


def test_one_daemon_serves_several_sessions(state_root: Path, live_daemon: None) -> None:
    first = new_session("first session")
    second = new_session("second session")

    run_turn(first, "first session")
    run_turn(second, "second session")

    async def pids() -> int:
        connection = await daemon_client.connect(target())
        assert connection is not None
        try:
            return (await connection.status())["pid"]
        finally:
            await connection.close()

    assert asyncio.run(pids()) > 0
    assert sessions.read_meta(first).state == "succeeded"
    assert sessions.read_meta(second).state == "succeeded"


# --- warm versus cold, the contract `continue` depends on -------------------


def test_a_warm_second_turn_still_knows_the_first(state_root: Path, live_daemon: None) -> None:
    """The daemon holds the adapter, so its own history survives the turn."""
    session_id = new_session("turn one of the conversation")
    run_turn(session_id, "turn one of the conversation")

    next_turn(session_id, "turn two, please build on turn one")

    answer = sessions.answer_path(session_id).read_text(encoding="utf-8")
    assert "turn one of the conversation" in answer


def test_daemon_turn_usage_names_the_adapter_on_cold_and_warm_turns(
    state_root: Path, live_daemon: None
) -> None:
    """SPEC.md transcript: the turn-end `usage` event carries `initialize`'s adapter."""
    session_id = new_session("rawusage:codex")
    run_turn(session_id, "rawusage:codex")
    next_turn(session_id, "rawusage:claude")

    events = Transcript(sessions.transcript_path(session_id)).read().events
    adapters = [
        event["meta"]["adapter"]
        for event in events
        if event["type"] == "usage" and event.get("meta", {}).get("scope") == "turn"
    ]
    assert adapters == [{"name": "mock-agent", "version": "0.1.0"}] * 2


def test_a_cold_resume_restores_the_adapter_persisted_history(state_root: Path) -> None:
    """Without a daemon, `session/load` restores the adapter's durable history."""
    session_id = new_session("turn one of the conversation")
    run_turn(session_id, "turn one of the conversation")

    next_turn(session_id, "turn two, please build on turn one")

    answer = sessions.answer_path(session_id).read_text(encoding="utf-8")
    assert "turn one of the conversation" in answer


def test_a_daemon_cold_resume_consumes_replayed_history_silently(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    method_file = tmp_path / "session-method"
    monkeypatch.setenv("ACPC_MOCK_SESSION_METHOD_FILE", str(method_file))
    session_id = new_session("turn one of the conversation")
    run_turn(session_id, "turn one of the conversation")
    asyncio.run(_stop_target())

    next_turn(session_id, "turn two, please build on turn one")

    answer = sessions.answer_path(session_id).read_text(encoding="utf-8")
    assert method_file.read_text(encoding="utf-8") == "load\n"
    assert not answer.startswith("history")
    assert 'You asked: "turn two, please build on turn one"' in answer
    events = sessions.transcript_path(session_id).read_text(encoding="utf-8").splitlines()
    assert not any('"text": "history"' in line for line in events)


def test_a_daemon_cold_resume_prefers_session_resume(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    method_file = tmp_path / "session-method"
    monkeypatch.setenv("ACPC_MOCK_ADVERTISE_RESUME", "1")
    monkeypatch.setenv("ACPC_MOCK_SESSION_METHOD_FILE", str(method_file))
    session_id = new_session("turn one")
    run_turn(session_id, "turn one")
    asyncio.run(_stop_target())

    next_turn(session_id, "turn two")

    answer = sessions.answer_path(session_id).read_text(encoding="utf-8")
    assert method_file.read_text(encoding="utf-8") == "resume\n"
    assert not answer.startswith("history")
    assert 'You asked: "turn two"' in answer


# --- cancellation spelling ---------------------------------------------------


def test_an_adapter_side_cancel_normalizes_the_stop_reason_spelling(
    state_root: Path, live_daemon: None
) -> None:
    """SPEC.md *Session states*: `stop_reason: canceled` whichever side
    canceled it. The mock adapter itself reports the ACP wire spelling
    `cancelled` in its `PromptResponse` once acpc's `cancel` reaches it
    (`tests/mock_agent.py`'s `slow:` scenario); acpc's own `stop_reason`
    normalizes that to `canceled` — never the raw ACP literal.
    """
    session_id = new_session("slow:30 adapter cancel")
    problem = asyncio.run(
        runner.dispatch_background(
            session_id, runner.TurnRequest(resolution=resolve(), prompt="slow:30 adapter cancel")
        )
    )
    assert problem is None
    _assert_state(session_id, "running")

    cli = CliRunner()
    canceled = cli.invoke(main, ["cancel", session_id, "--json"], catch_exceptions=False)
    assert canceled.exit_code == vocab.EXIT_OK, canceled.stderr
    cancel_payload = json.loads(canceled.stdout)
    assert cancel_payload["status"] == "canceled"
    assert cancel_payload["stop_reason"] == "canceled"

    meta = _wait_for_finished(session_id)
    assert meta.state == "canceled"
    assert meta.stop_reason == "canceled"

    status = cli.invoke(main, ["status", session_id, "--json"], catch_exceptions=False)
    assert json.loads(status.stdout)["stop_reason"] == "canceled"

    waited = cli.invoke(main, ["wait", session_id, "--json"], catch_exceptions=False)
    assert json.loads(waited.stdout)["stop_reason"] == "canceled"

    transcript_text = sessions.transcript_path(session_id).read_text(encoding="utf-8")
    assert '"cancelled"' not in transcript_text


def test_a_legacy_meta_json_cancelled_stop_reason_reads_back_normalized(
    state_root: Path,
) -> None:
    session_id = new_session("legacy cancelled spelling")
    meta_path = sessions.session_dir(session_id) / "meta.json"
    raw = json.loads(meta_path.read_text(encoding="utf-8"))
    raw["status"] = "canceled"
    raw["stop_reason"] = "cancelled"
    meta_path.write_text(json.dumps(raw), encoding="utf-8")

    meta = sessions.read_meta(session_id)

    assert meta.stop_reason == "canceled"


def test_a_legacy_meta_json_preparation_cancelled_spelling_reads_back_normalized(
    state_root: Path,
) -> None:
    """Slice 23 round 2: `cancelled during preparation` was acpc's own
    pre-slice-23 spelling of the no-prompt-sent reason, and is normalized on
    read the same way the ACP wire spelling `cancelled` is."""
    session_id = new_session("legacy preparation-cancelled spelling")
    meta_path = sessions.session_dir(session_id) / "meta.json"
    raw = json.loads(meta_path.read_text(encoding="utf-8"))
    raw["status"] = "canceled"
    raw["stop_reason"] = "cancelled during preparation"
    meta_path.write_text(json.dumps(raw), encoding="utf-8")

    meta = sessions.read_meta(session_id)

    assert meta.stop_reason == "canceled during preparation"
    assert meta.stop_reason == runner.PREPARATION_CANCELLED_REASON


# --- stopping ---------------------------------------------------------------


def test_daemon_stop_fails_its_active_sessions_rather_than_orphaning_them(
    state_root: Path, live_daemon: None
) -> None:
    session_id = new_session("slow:30 stop victim")
    problem = asyncio.run(
        runner.dispatch_background(
            session_id, runner.TurnRequest(resolution=resolve(), prompt="slow:30 stop victim")
        )
    )
    assert problem is None
    _assert_state(session_id, "running")

    asyncio.run(_stop_target())

    meta = _wait_for_finished(session_id)
    assert meta.state == "failed"
    assert meta.stop_reason
    assert meta.exit_code == vocab.EXIT_AGENT_ERROR
    error_events = [event for event in _events(session_id) if event.get("type") == "error"]
    assert error_events
    assert "daemon was stopped" in error_events[-1]["message"]
    assert meta.failure_class == "acpc"
    assert meta.failure_next_step == f"continue the session: acpc continue {session_id}"
    assert error_events[-1]["class"] == "acpc"
    # acpc ended this turn. Blaming the adapter would send the reader hunting
    # for a vendor problem that never happened.
    assert error_events[-1]["observation"].startswith("acpc ended the turn")
    assert "adapter failure" not in error_events[-1]["message"]


def test_killed_adapter_records_a_failure_event(state_root: Path, live_daemon: None) -> None:
    import os
    import signal

    session_id = new_session("slow:30 killed adapter")
    problem = asyncio.run(
        runner.dispatch_background(
            session_id,
            runner.TurnRequest(resolution=resolve(), prompt="slow:30 killed adapter"),
        )
    )
    assert problem is None
    _assert_state(session_id, "running")

    daemon_pid = asyncio.run(_daemon_pid())
    children_path = Path(f"/proc/{daemon_pid}/task/{daemon_pid}/children")
    if not children_path.exists():  # pragma: no cover - non-Linux
        pytest.skip("requires /proc/<pid>/children")
    adapters = [int(pid) for pid in children_path.read_text().split()]
    assert len(adapters) == 1
    os.kill(adapters[0], signal.SIGKILL)

    meta = _wait_for_finished(session_id)
    assert meta.state == "failed"
    assert meta.failure_class == "connection"
    error_events = [event for event in _events(session_id) if event.get("type") == "error"]
    assert error_events
    assert "adapter" in error_events[-1]["message"].lower(), error_events
    assert error_events[-1]["observation"]
    assert error_events[-1]["next_step"].startswith("inspect the daemon log at")


def test_a_daemon_killed_during_turn_one_still_leaves_a_continuable_session(
    state_root: Path, live_daemon: None
) -> None:
    """SPEC.md *State on disk*: the adapter session id is recorded as soon as
    the adapter has accepted the session, before the prompt is sent — so a
    daemon killed mid-turn-1 still leaves `adapter_session_id` on disk and
    `continue` takes the normal cold-resume path instead of `corrupt_state`.
    """
    import os
    import signal

    # `new_session`'s inline `resolution_payload` lacks the `adapter`/full
    # `command` fields `continue` needs (they only land through a real CLI
    # dispatch's `session_resolution`), so this session is started for real.
    cli = CliRunner()
    started = cli.invoke(
        main,
        ["run", "mock", "slow:30 daemon killed turn one", "--bg", "--json"],
        catch_exceptions=False,
    )
    assert started.exit_code == vocab.EXIT_OK, started.stderr
    session_id = json.loads(started.stdout)["session_id"]
    _assert_state(session_id, "running")

    # `running` is marked before `session/new` returns, so poll rather than
    # assume: once the adapter has accepted the session (still well inside
    # `slow:`'s own wait), its id must already be on disk.
    deadline = time.monotonic() + 10
    adapter_session_id = None
    while time.monotonic() < deadline:
        adapter_session_id = sessions.read_meta(session_id).adapter_session_id
        if adapter_session_id is not None:
            break
        time.sleep(0.05)
    assert adapter_session_id is not None

    daemon_pid = asyncio.run(_daemon_pid())
    os.kill(daemon_pid, signal.SIGKILL)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and _pid_alive(daemon_pid):
        time.sleep(0.1)
    assert not _pid_alive(daemon_pid)

    # An exiting process drops its cmdline before it reaches the zombie state
    # liveness reads, so `_pid_alive` can go false a moment before `load`
    # calls the host dead. Poll instead of racing that window.
    deadline = time.monotonic() + 20
    observed = sessions.load(session_id)
    while observed.state == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
        observed = sessions.load(session_id)
    assert observed.state == "unknown"
    assert sessions.read_meta(session_id).adapter_session_id is not None

    continued = cli.invoke(
        main, ["continue", session_id, "again", "--json"], catch_exceptions=False
    )

    assert continued.exit_code == vocab.EXIT_OK, continued.stderr
    document = json.loads(continued.stdout)
    assert document["turn"] == 2
    assert document.get("resume")


def test_authentication_refusal_records_the_remedy_even_with_an_empty_log(
    state_root: Path, live_daemon: None
) -> None:
    resolution = resolve()
    log_file = daemon.log_path_for_target(runner.call_target(resolution))
    log_file.parent.mkdir(parents=True, exist_ok=True)
    warm_session = new_session("warm the daemon before testing an empty log")
    warm_problem = asyncio.run(
        runner.dispatch_background(
            warm_session,
            runner.TurnRequest(
                resolution=resolution,
                prompt="warm the daemon before testing an empty log",
            ),
        )
    )
    assert warm_problem is None
    assert runner.wait_for_session(warm_session, timeout=5) == (1, "succeeded")

    # The daemon starts and its adapter initializes before the log is cleared.
    # The test now owns the empty-log precondition for the following auth
    # request rather than racing daemon startup and adapter initialization.
    log_file.write_bytes(b"")
    session_id = new_session("auth:vendor needs credentials")
    problem = asyncio.run(
        runner.dispatch_background(
            session_id,
            runner.TurnRequest(resolution=resolution, prompt="auth:vendor needs credentials"),
        )
    )
    assert problem is None

    assert runner.wait_for_session(session_id, timeout=5) == (1, "failed")
    meta = sessions.read_meta(session_id)
    assert meta.state == "failed"
    error_events = [event for event in _events(session_id) if event.get("type") == "error"]
    assert error_events
    event = error_events[-1]
    assert "authentication was refused" in event["message"]
    assert event["next_step"] == "run 'mock login'"
    assert "adapter_log" in event
    assert "adapter_log_tail" not in event, event.get("adapter_log_tail")


def test_a_failure_quotes_its_own_turn_and_not_an_earlier_one(
    state_root: Path, live_daemon: None
) -> None:
    """The per-target log is shared and append-only across every session.

    So a failure may quote only what its own turn wrote: attributing an earlier
    session's stderr to this one would be a confident, wrong diagnosis.
    """
    earlier = new_session("stderr:words from an earlier session")
    run_turn(earlier, "stderr:words from an earlier session")
    log_file = daemon.log_path_for_target(target())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if "words from an earlier session" in log_file.read_text(encoding="utf-8"):
            break
        time.sleep(0.1)
    else:
        pytest.fail("adapter stderr never reached the log")

    session_id = new_session("stderr-crash:words from the failing turn")
    problem = asyncio.run(
        runner.dispatch_background(
            session_id,
            runner.TurnRequest(
                resolution=resolve(), prompt="stderr-crash:words from the failing turn"
            ),
        )
    )
    assert problem is None

    assert _wait_for_finished(session_id).state == "failed"
    event = [event for event in _events(session_id) if event.get("type") == "error"][-1]
    assert "words from the failing turn" in event["adapter_log_tail"]
    assert "words from an earlier session" not in event["adapter_log_tail"]
    assert "words from an earlier session" not in event["message"]


def test_daemon_failure_strips_ansi_from_transcript_but_not_raw_log(
    state_root: Path, live_daemon: None
) -> None:
    styled = "\x1b[2mdim\x1b[0m plain \x1b]0;adapter title\x07tail\x1b"
    prompt = f"stderr-crash:{styled}"
    session_id = new_session(prompt)
    problem = asyncio.run(
        runner.dispatch_background(
            session_id,
            runner.TurnRequest(resolution=resolve(), prompt=prompt),
        )
    )
    assert problem is None

    assert _wait_for_finished(session_id).state == "failed"
    event = [event for event in _events(session_id) if event.get("type") == "error"][-1]
    assert "\x1b" not in event["message"]
    assert "\x1b" not in event["adapter_log_tail"]
    assert "dim plain tail" in event["adapter_log_tail"]

    raw_log = daemon.log_path_for_target(target()).read_bytes()
    assert b"\x1b[2m" in raw_log
    assert b"\x1b]0;adapter title\x07" in raw_log
    assert raw_log.endswith(b"\x1b") or b"\x1b\n" in raw_log


def test_daemon_failure_persists_observation_without_the_message_tail(
    state_root: Path, live_daemon: None
) -> None:
    prompt = "stderr-crash:words from the failing turn"
    session_id = new_session(prompt)
    problem = asyncio.run(
        runner.dispatch_background(
            session_id,
            runner.TurnRequest(resolution=resolve(), prompt=prompt),
        )
    )
    assert problem is None

    meta = _wait_for_finished(session_id)
    event = [event for event in _events(session_id) if event.get("type") == "error"][-1]

    assert "adapter log tail:" in event["message"]
    assert meta.failure is not None
    assert meta.failure == event["observation"]
    assert "adapter log tail:" not in meta.failure


def test_an_auth_refusal_is_recognized_from_its_data_not_its_text(
    state_root: Path, live_daemon: None
) -> None:
    """Adapters mark auth failures in `data`; the message may say nothing."""
    session_id = new_session("auth-data:no readable text")
    problem = asyncio.run(
        runner.dispatch_background(
            session_id,
            runner.TurnRequest(resolution=resolve(), prompt="auth-data:no readable text"),
        )
    )
    assert problem is None

    assert _wait_for_finished(session_id).state == "failed"
    event = [event for event in _events(session_id) if event.get("type") == "error"][-1]
    assert "authentication was refused" in event["message"]
    assert event["next_step"] == "run 'mock login'"


def test_adapter_refusal_without_an_exception_records_a_failure_event(
    state_root: Path, live_daemon: None
) -> None:
    session_id = new_session("please fail this on purpose")
    problem = asyncio.run(
        runner.dispatch_background(
            session_id,
            runner.TurnRequest(resolution=resolve(), prompt="please fail this on purpose"),
        )
    )
    assert problem is None

    meta = _wait_for_finished(session_id)
    assert meta.state == "failed"
    events = _events(session_id)
    error_events = [event for event in events if event.get("type") == "error"]
    assert error_events
    assert "stop reason: refusal" in error_events[-1]["message"]
    failed_state_index = next(
        index
        for index, event in enumerate(events)
        if event.get("type") == "state" and event.get("to") == "failed"
    )
    assert all(
        index < failed_state_index
        for index, event in enumerate(events)
        if event.get("type") == "error"
    )


def test_daemon_stop_leaves_an_already_finished_session_alone(
    state_root: Path, live_daemon: None
) -> None:
    session_id = new_session("a finished session")
    run_turn(session_id, "a finished session")

    asyncio.run(_stop_target())

    assert sessions.read_meta(session_id).state == "succeeded"


async def _stop_target() -> None:
    connection = await daemon_client.connect(target())
    assert connection is not None
    try:
        await connection.stop()
    finally:
        await connection.close()


def test_the_target_heals_after_its_adapter_dies(state_root: Path, live_daemon: None) -> None:
    import os
    import signal

    first = new_session("warm the adapter")
    assert run_turn(first, "warm the adapter").state == "succeeded"

    daemon_pid = asyncio.run(_daemon_pid())
    children_path = Path(f"/proc/{daemon_pid}/task/{daemon_pid}/children")
    if not children_path.exists():  # pragma: no cover - non-Linux
        pytest.skip("requires /proc/<pid>/children")
    adapters = [int(pid) for pid in children_path.read_text().split()]
    assert len(adapters) == 1
    os.kill(adapters[0], signal.SIGKILL)

    # The daemon must recover the target with a fresh adapter; without the
    # heal every turn fails with a dead connection until `daemon stop`.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        session_id = new_session("after the crash")
        try:
            if run_turn(session_id, "after the crash").state == "succeeded":
                return
        except runner.RunnerError:
            pass  # the daemon may still be tearing the dead turn down
        time.sleep(0.2)
    pytest.fail("the target never recovered after its adapter died")


# --- idle expiry ------------------------------------------------------------


def test_an_idle_daemon_expires_after_its_ttl(state_root: Path, live_daemon: None) -> None:
    configure(state_root, 'daemon_ttl = "1s"\n')
    session_id = new_session("start something warm")
    run_turn(session_id, "start something warm")

    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if asyncio.run(daemon_client.connect(target())) is None:
            break
        time.sleep(0.25)
    else:  # pragma: no cover - only on a genuinely stuck daemon
        pytest.fail("the daemon never expired")

    assert asyncio.run(daemon_client.connect(target())) is None


# --- concurrency ------------------------------------------------------------


def test_a_turn_past_the_slot_limit_is_reported_as_queued(
    state_root: Path, live_daemon: None
) -> None:
    configure(state_root, "daemon_max_concurrent = 1\n")
    blocker = new_session("slow:30 slot holder")
    asyncio.run(
        runner.dispatch_background(
            blocker, runner.TurnRequest(resolution=resolve(), prompt="slow:30 slot holder")
        )
    )
    _assert_state(blocker, "running")

    second = new_session("waiting for a slot")
    outcome = asyncio.run(_start_and_report(second, "waiting for a slot"))

    assert outcome is True


async def _start_and_report(session_id: str, prompt: str) -> bool:
    connection = await daemon_client.connect(target())
    assert connection is not None
    try:
        reply = await connection.start_turn(
            session_id,
            runner.daemon_payload(runner.TurnRequest(resolution=resolve(), prompt=prompt)),
        )
        return bool(reply["queued"])
    finally:
        await connection.close()


# --- observability ----------------------------------------------------------


def test_status_reports_the_pid_uptime_and_log_path(state_root: Path, live_daemon: None) -> None:
    session_id = new_session("something to report")
    run_turn(session_id, "something to report")

    async def status() -> dict:
        connection = await daemon_client.connect(target())
        assert connection is not None
        try:
            return await connection.status()
        finally:
            await connection.close()

    reply = asyncio.run(status())

    assert reply["pid"] > 0
    assert reply["uptime_seconds"] >= 0
    assert reply["log"] == str(daemon.log_path_for_target(target()))


def test_adapter_stderr_lands_in_the_per_target_log(state_root: Path, live_daemon: None) -> None:
    session_id = new_session("stderr:a word from the adapter")

    run_turn(session_id, "stderr:a word from the adapter")

    log = daemon.log_path_for_target(target())
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if "a word from the adapter" in log.read_text(encoding="utf-8"):
            return
        time.sleep(0.1)
    pytest.fail(f"adapter stderr never reached {log}")


def test_the_daemon_keeps_each_session_transcript_separate(
    state_root: Path, live_daemon: None
) -> None:
    """One adapter, many sessions: an update must not land on the wrong file."""
    first = new_session("echo:belongs to the first")
    second = new_session("echo:belongs to the second")

    run_turn(first, "echo:belongs to the first")
    run_turn(second, "echo:belongs to the second")

    first_text = _transcript_text(first)
    second_text = _transcript_text(second)
    assert "belongs to the first" in first_text
    assert "belongs to the first" not in second_text
    assert "belongs to the second" in second_text


def test_concurrent_sessions_never_land_on_each_others_transcripts(
    state_root: Path, live_daemon: None, tmp_path: Path
) -> None:
    """Two turns started in the same tick, so they are provably in flight together.

    That is the only window where the demux and the adapter start lock matter:
    each transcript must hold exactly one `holding` message — its own — and
    both turns must reach the one adapter the daemon started.
    """
    releases = [tmp_path / "release-a", tmp_path / "release-b"]
    prompts = [f"chunkhold:{release}" for release in releases]
    ids = [new_session(prompt) for prompt in prompts]

    asyncio.run(_start_together(list(zip(ids, prompts, strict=True))))
    for session_id in ids:
        _wait_for_message(session_id, "holding")

    try:
        assert [_count_messages(session_id, "holding") for session_id in ids] == [1, 1]
    finally:
        for release in releases:
            release.write_text("go", encoding="utf-8")
        for session_id in ids:
            _wait_for_finished(session_id)

    assert [sessions.read_meta(session_id).state for session_id in ids] == [
        "succeeded",
        "succeeded",
    ]


async def _start_together(work: list[tuple[str, str]]) -> None:
    """Hand the daemon both turns before either has begun running."""
    routed = await daemon_client.ensure_daemon(target())
    assert not isinstance(routed, daemon_client.DaemonUnavailable)
    try:
        for session_id, prompt in work:
            reply = await routed.start_turn(
                session_id,
                runner.daemon_payload(runner.TurnRequest(resolution=resolve(), prompt=prompt)),
            )
            assert reply["ok"], reply
    finally:
        await routed.close()


def _messages(session_id: str) -> list[dict]:
    path = sessions.transcript_path(session_id)
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    return [event for event in events if event.get("type") == "msg"]


def _count_messages(session_id: str, needle: str) -> int:
    return sum(needle in event.get("text", "") for event in _messages(session_id))


def _wait_for_message(session_id: str, needle: str, timeout: float = 90.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if _count_messages(session_id, needle):
            return
        time.sleep(0.1)
    pytest.fail(f"session {session_id} never emitted {needle!r}")


def _transcript_text(session_id: str) -> str:
    path = sessions.transcript_path(session_id)
    return "\n".join(
        json.dumps(json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line
    )


def _events(session_id: str) -> list[dict]:
    path = sessions.transcript_path(session_id)
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _assert_state(session_id: str, state: str) -> None:
    assert sessions.read_meta(session_id).state == state


def _wait_for_finished(session_id: str, timeout: float = 20.0) -> sessions.SessionMeta:
    _turn, state = runner.wait_for_session(session_id, timeout=timeout)
    assert state is not None
    meta = sessions.read_meta(session_id)
    assert meta.is_finished
    return meta


def test_a_daemon_whose_socket_is_gone_stops_itself(state_root: Path, live_daemon: None) -> None:
    """Nothing can reach a daemon whose endpoint was removed, so it retires."""
    session_id = new_session("start the daemon")
    run_turn(session_id, "start the daemon")

    pid = asyncio.run(_daemon_pid())
    socket_path = ipc.socket_path_for_target(target())
    assert socket_path.exists()
    socket_path.unlink()

    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if not _pid_alive(pid):
            return
        time.sleep(0.25)
    pytest.fail("the daemon outlived its socket")


async def _daemon_pid() -> int:
    connection = await daemon_client.connect(target())
    assert connection is not None
    try:
        return (await connection.status())["pid"]
    finally:
        await connection.close()


def _pid_alive(pid: int) -> bool:
    """True only while the process is really running.

    Not `os.kill(pid, 0)`: the daemon is a child of this test process and
    nothing reaps it, so an exited daemon lingers as a zombie that still
    accepts signal 0. A zombie has no cmdline.
    """
    return bool(proc.process_cmdline(pid))


def test_a_daemon_that_loses_the_endpoint_retires(state_root: Path, live_daemon: None) -> None:
    """Binding unlinks whatever is at the path, so ownership can change hands.

    The displaced daemon has to notice: otherwise it lives on unreachable,
    holding an adapter and answering to nobody.
    """
    session_id = new_session("first daemon up")
    run_turn(session_id, "first daemon up")
    original = asyncio.run(_daemon_pid())

    socket_path = ipc.socket_path_for_target(target())
    socket_path.unlink()
    socket_path.touch()

    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if not _pid_alive(original):
            return
        time.sleep(0.25)
    pytest.fail("the displaced daemon kept running")


# --- in-place steering -------------------------------------------------------


async def _wait_for_delivered_prompt(session_id: str, timeout: float = 30.0) -> None:
    """Wait on the disk record, which is written after the phase turns running."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        meta = sessions.read_meta(session_id)
        delivered = meta.extra.get("delivered_prompts")
        if isinstance(delivered, list) and any(
            isinstance(entry, dict) and entry.get("turn") == meta.turns for entry in delivered
        ):
            return
        await asyncio.sleep(0.02)
    raise AssertionError("the prompt never reached the adapter")


def _steer_during_a_turn(
    prompt: str,
    *,
    monkeypatch: pytest.MonkeyPatch,
    timeout: float | None = None,
) -> tuple[dict[str, Any], str]:
    """Start one daemon turn, let its prompt land, then steer it."""
    session_id = new_session(prompt)
    instance = daemon.Daemon(target())
    if timeout is not None:
        monkeypatch.setattr(daemon, "STEER_REQUEST_TIMEOUT", timeout)

    async def scenario() -> dict[str, Any]:
        try:
            reply = await instance._start(
                {"session_id": session_id, "payload": dispatch_payload(prompt)}
            )
            assert reply["ok"] is True
            await _wait_for_delivered_prompt(session_id)
            return await instance._steer({"session_id": session_id, "text": "stop"})
        finally:
            await instance._shut_down_sessions("test cleanup")
            await instance.host.close()

    return asyncio.run(scenario()), session_id


def test_steering_a_turn_that_is_not_running_is_a_conflict(state_root: Path) -> None:
    """SPEC `steer`: only a turn in flight has an adapter session to correct."""
    session_id = new_session("nothing in flight")

    reply = asyncio.run(daemon.Daemon(target())._steer({"session_id": session_id, "text": "stop"}))

    assert reply["ok"] is False
    assert reply["kind"] == "conflict"


def test_steering_an_adapter_without_the_capability_is_not_supported(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The refusal comes from the capability the daemon stored, not a failed send."""
    reply, session_id = _steer_during_a_turn("chunkslow:30 plain", monkeypatch=monkeypatch)

    assert reply["ok"] is False
    assert reply["kind"] == "not_supported"
    assert sessions.read_meta(session_id).turns == 1


def test_a_steering_request_that_is_never_answered_is_an_unknown_outcome(
    state_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """SPEC `steer`: the request crossed and the reply never did, so the outcome
    is unknown — and the daemon answers instead of hanging its client on it."""
    monkeypatch.setenv("ACPC_MOCK_STEERING", "1")
    monkeypatch.setenv("ACPC_MOCK_STEERING_HANG", "1")

    reply, session_id = _steer_during_a_turn(
        "chunkslow:30 hang", monkeypatch=monkeypatch, timeout=0.5
    )

    assert reply == {"ok": False, "kind": "outcome_unknown", "sent": True}
    assert sessions.read_meta(session_id).turns == 1


def test_steering_a_turn_still_preparing_is_a_conflict(state_root: Path) -> None:
    """SPEC `steer`: a preparing turn has sent no prompt, so there is nothing
    for the adapter to add the instruction to — the gate is the phase, not the
    turn's mere presence."""
    session_id = new_session("still preparing")
    instance = daemon.Daemon(target())
    instance.turns[session_id] = daemon._Turn(
        session_id=session_id, task=None, cancel=runner._CancelSignal()
    )

    reply = asyncio.run(instance._steer({"session_id": session_id, "text": "stop"}))

    assert reply["ok"] is False
    assert reply["kind"] == "conflict"


# --- system prompt and tool list through the daemon --------------------------

JUDGE_TEXT = "You are a daemon judge. " * 40


def write_judge_entry(state_root: Path, extra: str = "") -> None:
    facts = 'system_prompt_via = "acp_meta"\ntools_via = "acp_meta"\n'
    text = MOCK_ENTRY.replace("\n[modes]", f"\n{facts}{extra}\n[modes]", 1)
    (state_root / "agents" / "judge.toml").write_text(text, encoding="utf-8")


def judge_resolution(*, system_prompt: str | None = None):
    """The `judge` entry resolved as `run` does, with its prompt size recorded."""
    resolution = AgentRegistry().resolve_call(
        "judge", permissions="read", system_prompt_file=system_prompt
    )
    mode, spec = select_mode(resolution.entry.modes, "read", resolution.mode)
    resolution = replace(resolution, mode=mode, mode_spec=spec)
    if resolution.system_prompt is not None:
        size = len(JUDGE_TEXT.encode("utf-8"))
        resolution = replace(resolution, system_prompt=replace(resolution.system_prompt, size=size))
    return resolution


def new_judge_session(resolution, prompt: str) -> str:
    meta = sessions.create_session(
        entry="judge",
        base_adapter="judge",
        prompt=prompt,
        system_prompt=JUDGE_TEXT if resolution.system_prompt is not None else None,
        resolution=runner.session_resolution(resolution, cwd=None),
        target=runner.call_target(resolution),
    )
    return meta.session_id


async def _stop_judge_target(resolution) -> None:
    connection = await daemon_client.connect(runner.call_target(resolution))
    assert connection is not None
    try:
        await connection.stop()
    finally:
        await connection.close()


def test_the_dispatch_payload_carries_tools_and_the_prompt_source_but_not_its_text(
    state_root: Path,
) -> None:
    (state_root / "agents" / "p.md").write_text(JUDGE_TEXT, encoding="utf-8")
    write_judge_entry(state_root, 'system_prompt_file = "p.md"\ntools = ["Read", "Grep"]\n')
    resolution = judge_resolution()

    payload = runner.daemon_payload(runner.TurnRequest(resolution=resolution, prompt="x"))

    assert payload["tools"] == ["Read", "Grep"]
    assert payload["system_prompt"] == {
        "value": str(state_root / "agents" / "p.md"),
        "source": "entry",
        "bytes": len(JUDGE_TEXT.encode("utf-8")),
    }
    assert (payload["system_prompt_via"], payload["tools_via"]) == ("acp_meta", "acp_meta")
    assert JUDGE_TEXT not in json.dumps(payload)


def test_the_daemon_rebuilds_prompt_and_tools_from_the_payload_not_the_live_entry(
    state_root: Path,
) -> None:
    (state_root / "agents" / "p.md").write_text(JUDGE_TEXT, encoding="utf-8")
    write_judge_entry(state_root, 'system_prompt_file = "p.md"\ntools = ["Read"]\n')
    payload = runner.daemon_payload(runner.TurnRequest(resolution=judge_resolution(), prompt="x"))
    # Entry edited after dispatch: different tools, no prompt, and then an
    # entry whose adapter has no route at all.
    write_judge_entry(state_root, 'tools = ["Bash"]\n')
    edited = daemon.Daemon("judge")._rebuild_request(payload)
    (state_root / "agents" / "judge.toml").write_text(
        MOCK_ENTRY.replace("\n[modes]", "\ntools = []\n\n[modes]", 1), encoding="utf-8"
    )
    unroutable = daemon.Daemon("judge")._rebuild_request(payload)

    for request in (edited, unroutable):
        assert request.resolution.tools == ("Read",)
        assert request.resolution.system_prompt is not None
        assert request.resolution.system_prompt.source == "entry"
        assert request.resolution.entry.system_prompt_via == "acp_meta"
        assert request.resolution.entry.tools_via == "acp_meta"


def test_a_key_the_live_entry_gained_without_a_route_does_not_refuse_a_running_session(
    state_root: Path,
) -> None:
    (state_root / "agents" / "judge.toml").write_text(MOCK_ENTRY, encoding="utf-8")
    payload = runner.daemon_payload(runner.TurnRequest(resolution=judge_resolution(), prompt="x"))
    # The session began with no tool list; the entry now sets one on an adapter
    # whose tools_via is none. The payload's facts win and nothing is refused.
    (state_root / "agents" / "judge.toml").write_text(
        MOCK_ENTRY.replace("\n[modes]", "\ntools = []\n\n[modes]", 1), encoding="utf-8"
    )

    request = daemon.Daemon("judge")._rebuild_request(payload)

    assert request.resolution.tools is None
    assert request.resolution.system_prompt is None


def test_a_payload_without_prompt_or_tools_rebuilds_without_them(state_root: Path) -> None:
    write_judge_entry(state_root)
    payload = runner.daemon_payload(runner.TurnRequest(resolution=judge_resolution(), prompt="x"))

    request = daemon.Daemon("judge")._rebuild_request(payload)

    assert payload["tools"] is None
    assert payload["system_prompt"] is None
    assert request.resolution.tools is None
    assert request.resolution.system_prompt is None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("tools", "Read"),
        ("tools", [1]),
        ("system_prompt", {"value": 3, "source": "entry", "bytes": 1}),
        ("system_prompt", {"value": "/x", "source": "other", "bytes": 1}),
        ("system_prompt", {"value": "/x", "source": "entry"}),
        ("system_prompt_via", "bogus"),
        ("tools_via", "codex_config"),
    ],
)
def test_a_malformed_prompt_or_tool_payload_is_rejected(
    state_root: Path, field: str, value: object
) -> None:
    write_judge_entry(state_root)
    payload = runner.daemon_payload(runner.TurnRequest(resolution=judge_resolution(), prompt="x"))
    payload[field] = value

    with pytest.raises(daemon.DaemonError):
        daemon.Daemon("judge")._rebuild_request(payload)


def test_a_live_daemon_run_sends_the_prompt_and_tools_as_meta(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wire_file = tmp_path / "wire.jsonl"
    monkeypatch.setenv("ACPC_MOCK_WIRE_FILE", str(wire_file))
    (state_root / "agents" / "p.md").write_text(JUDGE_TEXT, encoding="utf-8")
    write_judge_entry(state_root, 'system_prompt_file = "p.md"\ntools = []\n')
    resolution = judge_resolution()
    session_id = new_judge_session(resolution, "judge this")

    outcome = runner.execute_turn(
        session_id, runner.TurnRequest(resolution=resolution, prompt="judge this")
    )

    assert outcome.state == "succeeded"
    events = [json.loads(line) for line in wire_file.read_text(encoding="utf-8").splitlines()]
    assert [event["params"]["meta"] for event in events if event["method"] == "session/new"] == [
        {"systemPrompt": JUDGE_TEXT, "claudeCode": {"options": {"tools": []}}}
    ]
    assert sessions.system_path(session_id).read_text(encoding="utf-8") == JUDGE_TEXT
    asyncio.run(_stop_judge_target(resolution))


def test_a_daemon_cold_resume_sends_the_stored_prompt_and_tools_again(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wire_file = tmp_path / "wire.jsonl"
    monkeypatch.setenv("ACPC_MOCK_WIRE_FILE", str(wire_file))
    write_judge_entry(state_root, "tools = []\n")
    resolution = judge_resolution(system_prompt=str(state_root / "agents" / "p.md"))
    (state_root / "agents" / "p.md").write_text(JUDGE_TEXT, encoding="utf-8")
    session_id = new_judge_session(resolution, "turn one")
    runner.execute_turn(session_id, runner.TurnRequest(resolution=resolution, prompt="turn one"))
    asyncio.run(_stop_judge_target(resolution))

    sessions.rotate_turn(session_id)
    sessions.write_prompt(session_id, "turn two")
    resumed = sessions.read_meta(session_id).adapter_session_id
    outcome = runner.execute_turn(
        session_id,
        runner.TurnRequest(
            resolution=resolution, prompt="turn two", resume_adapter_session=resumed
        ),
    )

    assert outcome.state == "succeeded"
    events = [json.loads(line) for line in wire_file.read_text(encoding="utf-8").splitlines()]
    expected = {"systemPrompt": JUDGE_TEXT, "claudeCode": {"options": {"tools": []}}}
    assert [e["params"]["meta"] for e in events if e["method"] == "session/new"] == [expected]
    assert [e["params"]["meta"] for e in events if e["method"] == "session/load"] == [expected]
    asyncio.run(_stop_judge_target(resolution))


# --- one_shot through the daemon ----------------------------------------------


def test_the_dispatch_payload_carries_one_shot_and_the_daemon_keeps_the_session_fact(
    state_root: Path,
) -> None:
    write_judge_entry(state_root, "one_shot = true\n")
    on = runner.daemon_payload(runner.TurnRequest(resolution=judge_resolution(), prompt="x"))
    write_judge_entry(state_root)
    off = runner.daemon_payload(runner.TurnRequest(resolution=judge_resolution(), prompt="x"))

    # The live entry says the opposite of each payload by now.
    rebuilt_on = daemon.Daemon("judge")._rebuild_request(on)
    write_judge_entry(state_root, "one_shot = true\n")
    rebuilt_off = daemon.Daemon("judge")._rebuild_request(off)

    assert (on["one_shot"], off["one_shot"]) == (True, False)
    assert rebuilt_on.resolution.one_shot is True
    assert rebuilt_off.resolution.one_shot is False


@pytest.mark.parametrize("value", ["yes", 1, [], {"value": True}])
def test_a_malformed_one_shot_payload_is_rejected(state_root: Path, value: object) -> None:
    write_judge_entry(state_root)
    payload = runner.daemon_payload(runner.TurnRequest(resolution=judge_resolution(), prompt="x"))
    payload["one_shot"] = value

    with pytest.raises(daemon.DaemonError):
        daemon.Daemon("judge")._rebuild_request(payload)


def test_a_daemon_reduces_a_one_shot_session_and_wait_delivers_once(
    state_root: Path, live_daemon: None
) -> None:
    write_judge_entry(state_root, "one_shot = true\n")
    cli = CliRunner()

    started = cli.invoke(
        main, ["run", "judge", "echo:daemon one shot", "--bg", "--json"], catch_exceptions=False
    )
    assert started.exit_code == vocab.EXIT_OK, started.stderr
    session_id = json.loads(started.stdout)["session_id"]
    first = cli.invoke(main, ["wait", session_id, "--json"], catch_exceptions=False)
    second = cli.invoke(main, ["wait", session_id, "--json"], catch_exceptions=False)

    meta = sessions.read_meta(session_id)
    # The turn ran in the daemon, so the daemon's `_finalize` did the reducing.
    assert meta.pid is not None and meta.pid != os.getpid()
    assert meta.retained is False
    assert sorted(item.name for item in sessions.session_dir(session_id).iterdir()) == [
        "lock",
        "meta.json",
    ]
    assert first.exit_code == vocab.EXIT_OK, first.stderr
    assert json.loads(first.stdout)["answer"] == "daemon one shot"
    assert second.exit_code == vocab.EXIT_AGENT_ERROR
    assert json.loads(second.stderr.splitlines()[-1])["error"]["kind"] == "conflict"
    status = json.loads(cli.invoke(main, ["status", session_id, "--json"]).stdout)
    assert status["retained"] is False and status["status"] == "succeeded"


def test_daemon_ignores_unknown_adapter_notifications_in_its_log(
    state_root: Path, live_daemon: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ACPC_MOCK_AUTH_STATUS_UPDATE", "1")
    cli = CliRunner()

    started = cli.invoke(
        main,
        ["run", "mock", "unknown-note:hello", "--bg", "--json"],
        catch_exceptions=False,
    )
    assert started.exit_code == vocab.EXIT_OK, started.stderr
    session_id = json.loads(started.stdout)["session_id"]

    waited = cli.invoke(main, ["wait", session_id, "--json"], catch_exceptions=False)

    assert waited.exit_code == vocab.EXIT_OK, waited.stderr
    assert json.loads(waited.stdout)["answer"] == "hello"
    log_path = daemon.log_path_for_target(target())
    log = log_path.read_text(encoding="utf-8")
    assert all(marker not in log for marker in ("Traceback", "Unhandled error", "Method not found"))


def test_a_late_adapter_update_never_writes_into_a_reduced_session(
    state_root: Path, live_daemon: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("ACPC_MOCK_LATE_UPDATE", "1")
    write_judge_entry(state_root, "one_shot = true\n")
    cli = CliRunner()

    started = cli.invoke(
        main, ["run", "judge", "echo:late update", "--bg", "--json"], catch_exceptions=False
    )
    session_id = json.loads(started.stdout)["session_id"]
    waited = cli.invoke(main, ["wait", session_id, "--json"], catch_exceptions=False)
    # The mock sends its usage update 0,2 s after the prompt response.
    time.sleep(0.5)

    assert waited.exit_code == vocab.EXIT_OK, waited.stderr
    assert sorted(item.name for item in sessions.session_dir(session_id).iterdir()) == [
        "lock",
        "meta.json",
    ]
    status = cli.invoke(main, ["status", session_id, "--json"], catch_exceptions=False)
    assert status.exit_code == vocab.EXIT_OK, status.stderr
    assert json.loads(status.stdout)["retained"] is False


def test_the_daemon_closes_the_adapter_session_of_a_reduced_one_shot_session(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    method_file = tmp_path / "session-method"
    monkeypatch.setenv("ACPC_MOCK_ADVERTISE_CLOSE", "1")
    monkeypatch.setenv("ACPC_MOCK_SESSION_METHOD_FILE", str(method_file))
    write_judge_entry(state_root, "one_shot = true\n")
    cli = CliRunner()

    started = cli.invoke(
        main, ["run", "judge", "echo:close me", "--bg", "--json"], catch_exceptions=False
    )
    session_id = json.loads(started.stdout)["session_id"]
    cli.invoke(main, ["wait", session_id, "--json"], catch_exceptions=False)
    adapter_session_id = sessions.read_meta(session_id).adapter_session_id
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline and not method_file.exists():
        time.sleep(0.05)

    assert method_file.read_text(encoding="utf-8") == f"close:{adapter_session_id}\n"


def test_a_session_that_is_not_one_shot_keeps_its_adapter_session_open(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    method_file = tmp_path / "session-method"
    monkeypatch.setenv("ACPC_MOCK_ADVERTISE_CLOSE", "1")
    monkeypatch.setenv("ACPC_MOCK_SESSION_METHOD_FILE", str(method_file))
    write_judge_entry(state_root)
    cli = CliRunner()

    started = cli.invoke(
        main, ["run", "judge", "echo:stay", "--bg", "--json"], catch_exceptions=False
    )
    session_id = json.loads(started.stdout)["session_id"]
    cli.invoke(main, ["wait", session_id, "--json"], catch_exceptions=False)
    time.sleep(0.5)

    assert not method_file.exists()
    assert sessions.read_meta(session_id).retained is True


def test_a_daemon_continue_loads_the_adapter_session_with_the_stored_meta(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wire_file = tmp_path / "wire.jsonl"
    monkeypatch.setenv("ACPC_MOCK_WIRE_FILE", str(wire_file))
    write_judge_entry(state_root, "setting_sources = []\ntools = []\n")
    cli = CliRunner()
    failed = cli.invoke(main, ["run", "judge", "auth:rejected", "--quiet", "--json"])
    session_id = json.loads(failed.stdout)["session_id"]
    # A cold daemon holds no warm mapping, so `continue` loads the adapter session.
    asyncio.run(_stop_judge_target(judge_resolution()))

    result = cli.invoke(main, ["continue", session_id, "echo:again", "--quiet", "--json"])

    assert result.exit_code == vocab.EXIT_OK, result.stderr
    assert sessions.read_meta(session_id).pid != os.getpid()
    events = [json.loads(line) for line in wire_file.read_text(encoding="utf-8").splitlines()]
    options = {"tools": [], "settingSources": [], "strictMcpConfig": True}
    assert [e["params"]["meta"] for e in events if e["method"] == "session/load"] == [
        {"claudeCode": {"options": options}}
    ]


def test_log_follow_across_the_daemon_reduction_ends_with_conflict(
    state_root: Path, live_daemon: None
) -> None:
    write_judge_entry(state_root, "one_shot = true\n")
    cli = CliRunner()

    started = cli.invoke(
        main, ["run", "judge", "chunkslow:2", "--bg", "--json"], catch_exceptions=False
    )
    session_id = json.loads(started.stdout)["session_id"]
    followed = cli.invoke(
        main, ["log", session_id, "--follow", "--timeout", "20"], catch_exceptions=False
    )

    assert followed.exit_code == vocab.EXIT_AGENT_ERROR, followed.stderr
    assert "Traceback" not in followed.stderr
    lines = [line for line in followed.stderr.splitlines() if line.strip()]
    error = json.loads(lines[-1])["error"]
    assert error["kind"] == "conflict"
    assert "one_shot" in error["message"]


def test_background_transcript_flag_refused_and_timeout_keeps_pending_data(
    state_root: Path,
    live_daemon: None,
    tmp_path: Path,
) -> None:
    write_judge_entry(state_root, "one_shot = true\n")
    cli = CliRunner()
    bad = cli.invoke(
        main,
        [
            "run",
            "judge",
            "echo:no",
            "--bg",
            "--json",
            "--transcript-file",
            str(tmp_path / "bad.ndjson"),
        ],
    )
    assert bad.exit_code == vocab.EXIT_USAGE
    error = json.loads(bad.stderr)["error"]
    assert error["kind"] == "invalid_input"
    assert error["hint"] == "--transcript-file belongs to: acpc wait <id> --transcript-file FILE"
    assert sessions.list_sessions() == []
    started = cli.invoke(main, ["run", "judge", "slow:2 pending", "--bg", "--json"])
    session_id = json.loads(started.stdout)["session_id"]
    timed = cli.invoke(
        main,
        [
            "wait",
            session_id,
            "--timeout",
            "0.1",
            "--json",
            "--transcript-file",
            str(tmp_path / "timeout.ndjson"),
        ],
    )
    assert timed.exit_code == vocab.EXIT_TIMEOUT
    assert timed.stdout == ""
    assert not (tmp_path / "timeout.ndjson").exists()
    assert sessions.transcript_path(session_id).exists()
    target = tmp_path / "wait.ndjson"
    waited = cli.invoke(main, ["wait", session_id, "--json", "--transcript-file", str(target)])
    assert waited.exit_code == 0, waited.stderr
    assert json.loads(waited.stdout)["transcript_file"] == str(target)
    assert any(json.loads(line).get("type") == "state" for line in target.read_bytes().splitlines())
    assert sorted(p.name for p in sessions.session_dir(session_id).iterdir()) == [
        "lock",
        "meta.json",
    ]


def test_daemon_foreground_consumes_once(state_root: Path, live_daemon: None) -> None:
    write_judge_entry(state_root, "one_shot = true\n")
    cli = CliRunner()
    result = cli.invoke(main, ["run", "judge", "echo:foreground", "--json", "--quiet"])
    assert result.exit_code == 0, result.stderr
    document = json.loads(result.stdout)
    assert document["answer"] == "foreground"
    meta = sessions.read_meta(document["session_id"])
    assert meta.pid != os.getpid()
    assert sorted(p.name for p in sessions.session_dir(meta.session_id).iterdir()) == [
        "lock",
        "meta.json",
    ]


def test_a_daemon_run_sends_the_entry_setting_sources_on_session_new(
    state_root: Path, live_daemon: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wire_file = tmp_path / "wire.jsonl"
    monkeypatch.setenv("ACPC_MOCK_WIRE_FILE", str(wire_file))
    write_judge_entry(state_root, 'setting_sources = ["user", "project"]\n')

    result = CliRunner().invoke(main, ["run", "judge", "echo:settings", "--quiet", "--json"])

    assert result.exit_code == vocab.EXIT_OK, result.stderr
    assert sessions.read_meta(json.loads(result.stdout)["session_id"]).pid != os.getpid()
    events = [json.loads(line) for line in wire_file.read_text(encoding="utf-8").splitlines()]
    options = {"settingSources": ["user", "project"]}
    assert [e["params"]["meta"] for e in events if e["method"] == "session/new"] == [
        {"claudeCode": {"options": options}}
    ]
