"""Канонические пути к постоянным данным приложения.

Данные физически пока остаются в корне репозитория. Отличие в том, что путь
не зависит от текущей рабочей директории процесса.
"""

from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]

# Пока не переносим данные в отдельный каталог: существующие production-файлы
# должны продолжать использоваться без отдельной миграции.
DATA_DIR = PROJECT_ROOT

CHAT_SETTINGS_PATH = DATA_DIR / "chat_settings.json"
USER_MESSAGES_LOG_PATH = DATA_DIR / "user_messages.log"
HISTORY_DB_PATH = DATA_DIR / "history.db"
MESSAGE_STATS_PATH = DATA_DIR / "message_stats.json"
CHAT_LIST_PATH = DATA_DIR / "chats.json"
SMS_DISABLED_CHATS_PATH = DATA_DIR / "sms_disabled_chats.json"
STATISTICS_DB_PATH = DATA_DIR / "statistics.db"
WORLD_DB_PATH = DATA_DIR / "world.db"
COURT_CASES_PATH = DATA_DIR / "court_cases.json"
ANTISPAM_SETTINGS_PATH = DATA_DIR / "antispam_enabled.json"
RANK_NOTIFICATIONS_PATH = DATA_DIR / "rank_notifications_settings.json"
DND_STATE_PATH = DATA_DIR / "dnd_sessions.json"
CROCODILE_STATE_PATH = DATA_DIR / "crocodile_sessions.json"
CROCODILE_ARTIST_SCORES_PATH = DATA_DIR / "crocodile_artist_scores.json"
BIRTHDAYS_PATH = DATA_DIR / "birthdays.json"
NEW_YEAR_TREES_PATH = DATA_DIR / "new_year_trees.json"

GROUP_BANS_PATH = DATA_DIR / "group_bans.json"

# Игровая лаборатория: флаги экспериментов по чатам и журнал событий.
LAB_FLAGS_PATH = DATA_DIR / "lab_experiments.json"
LAB_EVENTS_PATH = DATA_DIR / "lab_events.jsonl"
GURU_WALLETS_PATH = DATA_DIR / "guru_wallets.json"
GURU_VISITS_PATH = DATA_DIR / "guru_visits.db"
SASULKA_RANKING_PATH = DATA_DIR / "sasulka_ranking.db"
DIALOGUE_BACKGROUND_MUSIC_PATH = DATA_DIR / "dialogue_background.mp3"
