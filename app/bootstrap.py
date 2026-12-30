"""Явная сборка и запуск Telegram-приложения Упупы.

Bot и Dispatcher создаются только в composition root. Прикладные модули
загружаются на startup, чтобы импорт bootstrap не запускал их side effects.
"""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from functools import partial

from aiogram import Bot, Dispatcher, Router
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.exceptions import TelegramAPIError
from aiogram.methods import TelegramMethod

from app.diagnostics import build_runtime_diagnostics, resource_snapshot_loop
from app.flood_control import RetryAfterMiddleware
from app.lifecycle import TaskSupervisor
from app.readiness import PollingHealth, ReadinessServer
from app.systemd_watchdog import systemd_watchdog_loop, watchdog_interval_seconds
from core.loader import configure_aiogram_components
from core.logging_setup import logger
from core.settings import (
    API_TOKEN,
    DEFAULT_EXECUTOR_MAX_WORKERS,
    HEALTHCHECK_PORT,
    validate_required_settings,
)
from infrastructure.ai.execution import ai_execution_lane, configure_ai_usage_recorder


QUIZ_CHAT_IDS = (-1001707530786, -1001781970364)
REQUIRED_BACKGROUND_TASKS = (
    *(f"daily-quiz:{chat_id}" for chat_id in QUIZ_CHAT_IDS),
    "birthday-scheduler", "holiday-scheduler", "proactive-loop", "channel-scheduler",
    "world-visit-expiration", "crocodile-session-persistence", "history-maintenance",
    "resource-snapshot", "crocodile-socket-server",
)

_main_router: Router | None = None


class SetBotCommunication(TelegramMethod[bool]):
    # aiogram 3.24 predates Bot API's setMySettings method.
    __api_method__ = "setMySettings"
    __returning__ = bool

    can_communicate_with_bots: bool = True


async def _enable_bot_communication(bot: Bot) -> None:
    try:
        async with asyncio.timeout(5):
            enabled = await bot(SetBotCommunication())
    except (TelegramAPIError, TimeoutError) as exc:
        logger.warning("Telegram bot-to-bot setup failed: %s", exc)
        return

    if enabled:
        logger.info("Telegram accepted bot-to-bot communication setting")
    else:
        logger.warning("Telegram did not accept bot-to-bot communication setting")


def _background_ai_factory(coro_factory):
    """Build a reusable scheduler factory that keeps R16's background AI lane."""
    async def run():
        with ai_execution_lane("background"):
            return await coro_factory()

    return run


def get_main_router() -> Router:
    """Собрать родительский router один раз, сохранив исторический порядок handlers."""
    global _main_router
    if _main_router is not None:
        return _main_router

    from features.content_filter import ContentFilterMiddleware
    from features.social_graph import SocialInteractionMiddleware
    from features.statistics import PrivateRateLimitMiddleware
    from handlers import ROUTERS

    router = Router(name="main")
    router.message.middleware(ContentFilterMiddleware())
    router.message.middleware(PrivateRateLimitMiddleware())
    router.message.middleware(SocialInteractionMiddleware())

    for child_router in ROUTERS:
        router.include_router(child_router)

    _main_router = router
    return router


@dataclass
class UpupaApplication:
    bot: Bot
    dispatcher: Dispatcher
    supervisor: TaskSupervisor = field(default_factory=TaskSupervisor)
    polling_health: PollingHealth = field(default_factory=PollingHealth)
    _dispatcher_configured: bool = field(default=False, init=False)
    _background_tasks_started: bool = field(default=False, init=False)

    def initialize_state(self) -> None:
        from core.paths import HISTORY_DB_PATH, STATISTICS_DB_PATH, USER_MESSAGES_LOG_PATH, WORLD_DB_PATH
        from core.history_store import configure_history_repository
        from infrastructure.persistence.sqlite_history import SQLiteHistoryRepository
        from features.chat_settings import load_chat_state
        from features.group_bans import load_group_bans
        from features.content_filter import load_antispam_settings
        from features.guru_wallets import load_guru_wallets
        from features.lab.flags import load_lab_flags
        from features.sms_settings import load_sms_disabled_chats
        from features.social_graph import (
            configure_social_graph_repository,
            init_db as init_social_graph_db,
        )
        from features.stat_rank_settings import configure_counter_repository, load_stat_rank_state
        from infrastructure.persistence.sqlite_rank_counters import SQLiteRankCountersRepository
        import features.statistics as bot_statistics
        from features.world.service import WorldService, configure_world_service
        from infrastructure.persistence import (
            SQLiteSocialGraphRepository,
            SQLiteStatisticsRepository,
            SQLiteWorldRepository,
        )

        load_chat_state()
        load_group_bans()
        load_antispam_settings()
        load_sms_disabled_chats()
        load_lab_flags()
        load_guru_wallets()
        configure_counter_repository(SQLiteRankCountersRepository(STATISTICS_DB_PATH))
        load_stat_rank_state()
        bot_statistics.configure_statistics_repository(
            SQLiteStatisticsRepository(STATISTICS_DB_PATH)
        )
        bot_statistics.init_db()
        configure_ai_usage_recorder(bot_statistics.log_model_request)
        configure_social_graph_repository(SQLiteSocialGraphRepository(STATISTICS_DB_PATH))
        init_social_graph_db()

        world_repository = SQLiteWorldRepository(WORLD_DB_PATH)
        world_repository.init_schema()
        configure_world_service(WorldService(world_repository))
        history = SQLiteHistoryRepository(HISTORY_DB_PATH, USER_MESSAGES_LOG_PATH)
        history.initialize()
        configure_history_repository(history)

    def start_background_tasks(self) -> None:
        if self._background_tasks_started:
            return

        from AI.birthday_calendar import birthday_scheduler
        from AI import dnd as dnd_game
        from AI.dnd import configure_task_supervisor as configure_dnd_tasks
        from AI.dnd_player_agency import configure_dnd_player_agency
        from AI.dnd_result_recovery import configure_dnd_result_recovery
        from AI.dnd_runtime import configure_dnd_runtime
        from AI.dnd_style import configure_dnd_style
        from AI.dnd_target_mentions import configure_dnd_target_mentions
        from AI.quiz import schedule_daily_quiz
        from features.channel.scheduler import channel_scheduler_loop
        from features.proactive import proactive_loop
        from features.world.interactions import visit_expiration_loop
        from games import crocodile
        from games.crocodile_persistence import (
            crocodile_session_persistence_loop,
            restore_crocodile_sessions,
        )
        from games.crocodile_runtime import configure_crocodile_runtime
        from core.chronicle_sink import configure_chronicle_sink
        from features.chronicle.runtime import register_external_candidate
        from features.social_graph.relationships import relationship_snapshot_loop
        from features.social_graph.digest import social_digest_loop
        from games.crocodile_socket_server import crocodile_socket_server_loop
        from handlers.guru_salon import guru_salon_timeout_loop
        from services.history_maintenance import history_maintenance_loop
        from services.holidays import schedule_daily_holidays

        # DnD composition is explicit here: mechanics/runtime first, then
        # presentation style, player-agency guard and target notifications.
        configure_dnd_runtime()
        configure_dnd_style()
        configure_dnd_player_agency()
        configure_dnd_target_mentions()
        # Install the durable generated-result outbox after presentation so it sees the exact
        # final response after style/agency wrappers and the final parse surface.
        configure_dnd_result_recovery()
        # UI/local execution wraps the final durable surface; navigation performs
        # no generation and mechanical results are persisted before delivery.
        from AI.dnd_local_runtime import configure_dnd_local_runtime

        configure_dnd_local_runtime()
        # Games and features report notable moments (verdicts, finales, records)
        # to the Chronicle through a decoupled sink.
        configure_chronicle_sink(register_external_candidate)
        configure_dnd_tasks(self.supervisor)
        crocodile.configure_task_supervisor(self.supervisor)
        configure_crocodile_runtime()
        dnd_game.restore_dnd_sessions(self.bot)
        restore_crocodile_sessions()
        crocodile._scores_load()

        for chat_id in QUIZ_CHAT_IDS:
            self.supervisor.start_resilient(
                _background_ai_factory(
                    lambda chat_id=chat_id: schedule_daily_quiz(self.bot, chat_id)
                ),
                name=f"daily-quiz:{chat_id}",
            )

        self.supervisor.start_resilient(
            _background_ai_factory(lambda: birthday_scheduler(self.bot)),
            name="birthday-scheduler",
        )
        self.supervisor.start_resilient(
            _background_ai_factory(lambda: schedule_daily_holidays(self.bot)),
            name="holiday-scheduler",
        )
        self.supervisor.start_resilient(
            _background_ai_factory(lambda: proactive_loop(self.bot)),
            name="proactive-loop",
        )
        self.supervisor.start_resilient(
            _background_ai_factory(lambda: channel_scheduler_loop(self.bot)),
            name="channel-scheduler",
        )
        self.supervisor.start_resilient(
            _background_ai_factory(lambda: visit_expiration_loop(self.bot)),
            name="world-visit-expiration",
        )
        self.supervisor.start_resilient(
            crocodile_session_persistence_loop,
            name="crocodile-session-persistence",
        )
        self.supervisor.start_resilient(
            history_maintenance_loop,
            name="history-maintenance",
        )
        self.supervisor.start_resilient(
            relationship_snapshot_loop,
            name="relationship-snapshots",
        )
        self.supervisor.start_resilient(
            _background_ai_factory(lambda: social_digest_loop(self.bot)),
            name="social-digest",
        )
        self.supervisor.start_resilient(
            lambda: resource_snapshot_loop(self.supervisor),
            name="resource-snapshot",
        )
        self.supervisor.start_resilient(
            crocodile_socket_server_loop,
            name="crocodile-socket-server",
        )
        self.supervisor.start_resilient(
            lambda: guru_salon_timeout_loop(self.bot),
            name="guru-salon-timeouts",
        )
        from infrastructure.ai import routing
        if routing.enabled():
            self.supervisor.start_resilient(
                _background_ai_factory(routing.health_loop), name="gemini-status",
            )
        watchdog_interval = watchdog_interval_seconds()
        if watchdog_interval is not None:
            self.supervisor.start_resilient(
                lambda: systemd_watchdog_loop(watchdog_interval),
                name="systemd-watchdog",
            )
        self._background_tasks_started = True

    def configure_dispatcher(self) -> None:
        if self._dispatcher_configured:
            return

        from AI.dnd import dnd_router
        from core.middlewares import (
            AIUsageContextMiddleware,
            BlockedUserMiddleware,
            BotCommandTextMiddleware,
            IncomingMessageLogMiddleware,
            StaleUpdateMiddleware,
        )

        # Очередь Telegram не сбрасывается при рестарте; сообщения, ждавшие
        # дольше лимита, пропускаются до любой обработки.
        self.dispatcher.update.outer_middleware(StaleUpdateMiddleware())

        # Глобальный бан должен срабатывать до любого router, включая DnD.
        self.dispatcher.update.outer_middleware(BlockedUserMiddleware())

        # Этот middleware стоит над обоими router'ами, поэтому атрибуция
        # model usage работает и для DnD, и для обычных команд.
        self.dispatcher.update.outer_middleware(AIUsageContextMiddleware())

        self.dispatcher.message.outer_middleware(IncomingMessageLogMiddleware())

        # Сообщения чата транслируются художнику «Крокодила» до любых
        # фильтров/handlers, чтобы он видел все попытки отгадать.
        from features.crocodile_chat_relay import CrocodileChatRelayMiddleware

        self.dispatcher.message.outer_middleware(CrocodileChatRelayMiddleware())

        from features.dialogue_video import DialogueVideoHistoryMiddleware

        self.dispatcher.message.outer_middleware(DialogueVideoHistoryMiddleware())
        self.dispatcher.message.outer_middleware(BotCommandTextMiddleware())

        # dnd_router исторически подключён отдельно и раньше общего main router,
        # поэтому на него не распространяются middleware main router.
        main_router = get_main_router()
        attached = tuple(getattr(self.dispatcher, "sub_routers", ()))

        if dnd_router not in attached:
            self.dispatcher.include_router(dnd_router)
        if main_router not in attached:
            self.dispatcher.include_router(main_router)

        self._dispatcher_configured = True

    def create_readiness_server(self) -> ReadinessServer:
        from core.paths import HISTORY_DB_PATH, STATISTICS_DB_PATH, WORLD_DB_PATH
        from infrastructure.persistence.health import check_databases

        return ReadinessServer(
            self.polling_health,
            self.supervisor,
            partial(check_databases, STATISTICS_DB_PATH, WORLD_DB_PATH, HISTORY_DB_PATH),
            REQUIRED_BACKGROUND_TASKS,
            diagnostics_probe=partial(build_runtime_diagnostics, self.supervisor),
            port=HEALTHCHECK_PORT,
        )

    async def run(self) -> None:
        from features.dialogue_video import DialogueVideoSentMessagesMiddleware

        readiness = self.create_readiness_server()
        self.bot.session.middleware(self.polling_health.observe)
        self.bot.session.middleware(RetryAfterMiddleware())
        self.bot.session.middleware(DialogueVideoSentMessagesMiddleware())
        try:
            self.initialize_state()
            self.start_background_tasks()
            self.configure_dispatcher()

            # Сообщения, пришедшие во время деплоя, не выбрасываем: слишком
            # старые отсекает StaleUpdateMiddleware.
            await self.bot.delete_webhook(drop_pending_updates=False)
            await _enable_bot_communication(self.bot)
            await readiness.start()
            logger.info("Starting polling bot_id=%s", id(self.bot))
            await self.dispatcher.start_polling(self.bot, close_bot_session=False)
        finally:
            try:
                await readiness.stop()
            finally:
                try:
                    await self.supervisor.stop()
                finally:
                    await self.bot.session.close()


def create_application(
    *,
    bot_instance: Bot | None = None,
    dispatcher: Dispatcher | None = None,
    supervisor: TaskSupervisor | None = None,
) -> UpupaApplication:
    """Создать и связать aiogram-ресурсы; тесты могут подменить инфраструктуру."""
    resolved_bot = bot_instance
    if resolved_bot is None:
        validate_required_settings()
        resolved_bot = Bot(
            token=API_TOKEN,
            session=AiohttpSession(timeout=60),
        )

    resolved_dispatcher = dispatcher if dispatcher is not None else Dispatcher()
    configure_aiogram_components(
        bot_instance=resolved_bot,
        dispatcher=resolved_dispatcher,
    )

    return UpupaApplication(
        bot=resolved_bot,
        dispatcher=resolved_dispatcher,
        supervisor=TaskSupervisor() if supervisor is None else supervisor,
    )


def configure_default_executor(
    loop: asyncio.AbstractEventLoop | None = None,
) -> ThreadPoolExecutor:
    """Задать размер пула asyncio.to_thread явно, а не min(32, cpu + 4).

    Через этот пул идут записи SQLite на каждое сообщение и синхронные
    AI SDK; на VPS с 1–2 vCPU пул по умолчанию — всего 5–6 потоков.
    asyncio.run закрывает его сам через shutdown_default_executor.
    """
    executor = ThreadPoolExecutor(
        max_workers=DEFAULT_EXECUTOR_MAX_WORKERS,
        thread_name_prefix="upupa-default",
    )
    (loop or asyncio.get_running_loop()).set_default_executor(executor)
    return executor


async def run_application() -> None:
    configure_default_executor()
    application = create_application()
    await application.run()
