import asyncio

import pytest
from aiogram.exceptions import TelegramBadRequest

# Настраивает fake env и моки тяжёлых библиотек до импорта app.bootstrap.
from tests import test_smoke_imports

# Импорт нужен ради настройки fake env и тяжёлых SDK-моков.
del test_smoke_imports

from app.bootstrap import QUIZ_CHAT_IDS, UpupaApplication, create_application


class RecordingSupervisor:
    def __init__(self):
        self.names = []
        self.plain_names = []
        self.resilient_names = []

    def start(self, coro, *, name):
        self.names.append(name)
        self.plain_names.append(name)
        coro.close()
        return None

    def start_resilient(self, factory, *, name, **kwargs):
        self.names.append(name)
        self.resilient_names.append(name)
        return None

    async def stop(self):
        return None


def test_create_application_allows_dependency_injection():
    fake_bot = object()
    fake_dispatcher = object()
    supervisor = RecordingSupervisor()

    application = create_application(
        bot_instance=fake_bot,
        dispatcher=fake_dispatcher,
        supervisor=supervisor,
    )

    assert application.bot is fake_bot
    assert application.dispatcher is fake_dispatcher
    assert application.supervisor is supervisor


def test_background_task_set_is_explicit_idempotent_and_resilient():
    supervisor = RecordingSupervisor()
    application = UpupaApplication(
        bot=object(),
        dispatcher=object(),
        supervisor=supervisor,
    )

    application.start_background_tasks()
    application.start_background_tasks()

    expected = [
        *(f"daily-quiz:{chat_id}" for chat_id in QUIZ_CHAT_IDS),
        "birthday-scheduler",
        "holiday-scheduler",
        "proactive-loop",
        "channel-scheduler",
        "world-visit-expiration",
        "crocodile-session-persistence",
        "history-maintenance",
        "relationship-snapshots",
        "social-digest",
        "resource-snapshot",
        "crocodile-socket-server",
        "guru-salon-timeouts",
    ]
    assert supervisor.names == expected
    assert supervisor.resilient_names == expected
    assert supervisor.plain_names == []


def test_systemd_watchdog_task_runs_only_when_systemd_requests_it(monkeypatch):
    import app.bootstrap as bootstrap

    def started_tasks():
        supervisor = RecordingSupervisor()
        UpupaApplication(
            bot=object(),
            dispatcher=object(),
            supervisor=supervisor,
        ).start_background_tasks()
        return supervisor.resilient_names

    monkeypatch.setattr(bootstrap, "watchdog_interval_seconds", lambda: None)
    assert "systemd-watchdog" not in started_tasks()

    monkeypatch.setattr(bootstrap, "watchdog_interval_seconds", lambda: 90.0)
    assert "systemd-watchdog" in started_tasks()


def test_background_tasks_reload_crocodile_scores_after_session_restore(monkeypatch):
    from AI import dnd
    from games import crocodile
    from games import crocodile_persistence as persistence

    events = []
    monkeypatch.setattr(dnd, "restore_dnd_sessions", lambda _bot: events.append("dnd"))
    monkeypatch.setattr(
        persistence,
        "restore_crocodile_sessions",
        lambda: events.append("sessions"),
    )
    monkeypatch.setattr(crocodile, "_scores_load", lambda: events.append("scores"))

    application = UpupaApplication(
        bot=object(),
        dispatcher=object(),
        supervisor=RecordingSupervisor(),
    )
    application.start_background_tasks()

    assert events == ["dnd", "sessions", "scores"]


def test_dispatcher_keeps_dnd_before_main_router(monkeypatch):
    import app.bootstrap as bootstrap
    from AI.dnd import dnd_router

    fake_main_router = object()

    class RecordingObserver:
        def __init__(self):
            self.outer_middlewares = []

        def outer_middleware(self, middleware):
            self.outer_middlewares.append(middleware)

    class RecordingDispatcher:
        def __init__(self):
            self.sub_routers = []
            self.update = RecordingObserver()
            self.message = RecordingObserver()

        def include_router(self, router):
            self.sub_routers.append(router)

    dispatcher = RecordingDispatcher()
    application = UpupaApplication(
        bot=object(),
        dispatcher=dispatcher,
        supervisor=RecordingSupervisor(),
    )
    monkeypatch.setattr(bootstrap, "get_main_router", lambda: fake_main_router)

    application.configure_dispatcher()
    application.configure_dispatcher()

    assert dispatcher.sub_routers == [dnd_router, fake_main_router]
    assert [type(middleware).__name__ for middleware in dispatcher.update.outer_middlewares] == [
        "StaleUpdateMiddleware",
        "BlockedUserMiddleware",
        "AIUsageContextMiddleware",
    ]
    assert [type(middleware).__name__ for middleware in dispatcher.message.outer_middlewares] == [
        "IncomingMessageLogMiddleware",
        "CrocodileChatRelayMiddleware",
        "DialogueVideoHistoryMiddleware",
        "BotCommandTextMiddleware",
    ]


def test_main_delegates_to_application_runner(monkeypatch):
    import main

    calls = []

    async def fake_run_application():
        calls.append("run")

    monkeypatch.setattr(main, "run_application", fake_run_application)
    asyncio.run(main.main())

    assert calls == ["run"]


@pytest.mark.parametrize("telegram_accepts_bot_communication", [True, False])
def test_application_run_executes_startup_and_shutdown(monkeypatch, telegram_accepts_bot_communication):
    events = []

    class FakeSession:
        def middleware(self, observer):
            events.append(("middleware",))

        async def close(self):
            events.append(("close-session",))

    class FakeBot:
        session = FakeSession()

        async def delete_webhook(self, *, drop_pending_updates):
            events.append(("delete_webhook", drop_pending_updates))

        async def __call__(self, method):
            events.append((method.__api_method__, method.model_dump()))
            if not telegram_accepts_bot_communication:
                raise TelegramBadRequest(method=method, message="method unavailable")
            return True

    class FakeDispatcher:
        async def start_polling(self, bot, *, close_bot_session):
            assert close_bot_session is False
            events.append(("start_polling", bot))

    class FakeSupervisor:
        async def stop(self):
            events.append(("stop",))

    class FakeReadiness:
        async def start(self):
            events.append(("ready-start",))

        async def stop(self):
            events.append(("ready-stop",))

    bot = FakeBot()
    application = UpupaApplication(
        bot=bot,
        dispatcher=FakeDispatcher(),
        supervisor=FakeSupervisor(),
    )
    monkeypatch.setattr(application, "initialize_state", lambda: events.append(("state",)))
    monkeypatch.setattr(application, "create_readiness_server", FakeReadiness)
    monkeypatch.setattr(
        application,
        "start_background_tasks",
        lambda: events.append(("background",)),
    )
    monkeypatch.setattr(
        application,
        "configure_dispatcher",
        lambda: events.append(("dispatcher",)),
    )
    asyncio.run(application.run())

    assert events == [
        ("middleware",),
        ("middleware",),
        ("middleware",),
        ("state",),
        ("background",),
        ("dispatcher",),
        ("delete_webhook", False),
        ("setMySettings", {"can_communicate_with_bots": True}),
        ("ready-start",),
        ("start_polling", bot),
        ("ready-stop",),
        ("stop",),
        ("close-session",),
    ]


def test_create_application_builds_and_configures_default_resources(monkeypatch):
    import app.bootstrap as bootstrap
    import core.loader as loader

    events = []
    fake_bot = object()
    fake_dispatcher = object()

    class FakeBotFactory:
        def __new__(cls, *, token, session):
            events.append(("bot", token, session))
            return fake_bot

    class FakeDispatcherFactory:
        def __new__(cls):
            events.append(("dispatcher",))
            return fake_dispatcher

    monkeypatch.setattr(bootstrap, "Bot", FakeBotFactory)
    monkeypatch.setattr(bootstrap, "Dispatcher", FakeDispatcherFactory)
    monkeypatch.setattr(
        bootstrap,
        "AiohttpSession",
        lambda *, timeout: ("session", timeout),
    )
    monkeypatch.setattr(
        bootstrap,
        "validate_required_settings",
        lambda: events.append(("validate",)),
    )

    application = create_application()

    assert application.bot is fake_bot
    assert application.dispatcher is fake_dispatcher
    assert loader.get_bot() is fake_bot
    assert loader.get_dispatcher() is fake_dispatcher
    assert events == [
        ("validate",),
        ("bot", bootstrap.API_TOKEN, ("session", 60)),
        ("dispatcher",),
    ]
