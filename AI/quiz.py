#quiz.py
import asyncio
from collections import deque
import logging
import random
import re
import json
from datetime import datetime, timedelta

import pytz
import aiofiles

from aiogram.types import Message, PollAnswer
from aiogram import Bot

# Обновленные импорты для мультимодельности
from core.paths import USER_MESSAGES_LOG_PATH as LOG_FILE
from core.history_store import get_history_repository
from core.state import chat_settings, quiz_questions, quiz_states
from infrastructure.ai.clients import gigachat_model, groq_ai, model
from infrastructure.ai.execution import ai_feature
from AI.dialog.settings import update_chat_settings


# Версия активной сессии нужна, чтобы "викторина стоп" не гонялась
# с уже начавшейся отправкой следующего вопроса.
_quiz_generations: dict[str, int] = {}
_quiz_preparing: dict[str, int] = {}


def _start_quiz_session(chat_id_str: str) -> int:
    generation = _quiz_generations.get(chat_id_str, 0) + 1
    _quiz_generations[chat_id_str] = generation
    return generation


def _begin_quiz_preparation(chat_id_str: str) -> int | None:
    if chat_id_str in _quiz_preparing:
        return None
    generation = _start_quiz_session(chat_id_str)
    _quiz_preparing[chat_id_str] = generation
    return generation


def _end_quiz_preparation(chat_id_str: str, generation: int) -> None:
    # An older cancelled generator must not release a newer reservation.
    if _quiz_preparing.get(chat_id_str) == generation:
        _quiz_preparing.pop(chat_id_str, None)


def _cancel_quiz_session(chat_id_str: str) -> None:
    _quiz_generations[chat_id_str] = _quiz_generations.get(chat_id_str, 0) + 1


def _is_current_quiz_session(chat_id_str: str, generation: int) -> bool:
    return _quiz_generations.get(chat_id_str, 0) == generation


# Функция для получения временного диапазона
def get_time_range(days=1):
    moscow_tz = pytz.timezone('Europe/Moscow')
    now = datetime.now().astimezone(moscow_tz)

    if days == 1:
        start_time = now.replace(hour=0, minute=0, second=0, microsecond=0)
        end_time = start_time + timedelta(days=1)
    else:
        end_time = now
        start_time = end_time - timedelta(days=days)

    return start_time, end_time

# Функция для извлечения сообщений из лог-файла
async def extract_messages(log_file, chat_id=None, limit=100, days=1):
    # При обычном положительном limit сохраняем только хвост нужной выборки.
    # Историческое поведение limit <= 0 оставляет все подходящие сообщения.
    messages = deque(maxlen=limit) if limit > 0 else []
    start_time, end_time = get_time_range(days)

    repository = get_history_repository(log_file)
    if repository is not None:
        # Preserve this command's historical UTC interpretation of naive logs.
        rows = await asyncio.to_thread(repository.select, chat_id,
            start=start_time.astimezone(pytz.utc).replace(tzinfo=None),
            end=end_time.astimezone(pytz.utc).replace(tzinfo=None),
            limit=limit if limit > 0 else None, nonempty=True, exclude_commands=True)
        result = []
        for row in rows:
            name = row["full_name"] if row["full_name"] != "NoName" else row["username"]
            if name != "NoUsername":
                result.append({**row, "full_name": name})
        return result

    try:
        async with aiofiles.open(log_file, mode="r", encoding="utf-8") as f:
            async for line in f:
                match = re.search(r"(.*?) - Chat (.*?) \((.*?)\) - User (.*?) \((.*?)\) \[(.*?)\]: (.*)", line)
                if match:
                    timestamp_str, msg_chat_id, chat_title, user_id, username, full_name, text = match.groups()

                    msg_time = datetime.fromisoformat(timestamp_str)
                    msg_time = pytz.utc.localize(msg_time).astimezone(pytz.timezone('Europe/Moscow'))

                    if start_time <= msg_time <= end_time:
                        if not text or text.startswith('/') or (chat_id and str(chat_id) != str(msg_chat_id)):
                            continue

                        # Используем full_name, если оно не "NoName", иначе username
                        display_name = full_name if full_name != "NoName" else username
                        if display_name == "NoUsername": continue # Пропускаем, если нет имени

                        messages.append({
                            "text": text,
                            "user_id": user_id,
                            "username": username,
                            "full_name": display_name,
                            "chat_id": msg_chat_id,
                            "chat_title": chat_title,
                            "timestamp": timestamp_str
                        })

        return list(messages)
    except Exception as e:
        logging.error(f"Ошибка при извлечении сообщений: {e}")
        return []

# Универсальная функция генерации через любую модель
@ai_feature("викторина", only_if_unset=True)
async def generate_with_active_model(prompt: str, chat_id: str) -> str:
    """
    Генерирует текст используя активную модель из настроек чата.
    Режим 'history' НЕ поддерживается для викторин (нужна генерация).
    """
    update_chat_settings(chat_id)
    current_settings = chat_settings.get(chat_id, {})
    active_model = current_settings.get("active_model", "gemini")

    # Режим истории не подходит для генерации вопросов
    if active_model == "history":
        logging.info("Quiz: режим 'history' не поддерживается, переключаюсь на gemini")
        active_model = "gemini"

    logging.info(f"Quiz generation: используется модель {active_model}")

    try:
        def sync_model_call():
            from infrastructure.ai import routing
            if routing.enabled():
                return routing.generate(prompt, feature="game", max_tokens=2048, chat_id=chat_id)
            if active_model == "gigachat":
                response = gigachat_model.generate_content(prompt, chat_id=int(chat_id))
                return response.text
            elif active_model == "groq":
                return groq_ai.generate_text(prompt, max_tokens=2048)
            else:  # gemini
                response = model.generate_content(prompt)
                return response.text

        return await asyncio.to_thread(sync_model_call)

    except Exception as e:
        logging.error(f"Quiz generation error ({active_model}): {e}")
        raise

# Обновленная функция генерации вопросов
async def generate_quiz_with_gemini(messages, chat_id: str, num_questions=1):
    if not messages:
        return []

    sample_messages = random.sample(messages, min(500, len(messages)))
    messages_text = "\n".join([msg["text"] for msg in sample_messages])

    prompt = f"""
    Создай {num_questions} вопросов для викторины, основываясь на следующих сообщениях из чата.
    Каждый вопрос должен иметь 4 варианта ответа, из которых только один правильный.
    Вопросы должны быть основаны на содержании сообщений, их темах, упомянутых фактах,
    используй нецензурную лексику, максимальный сарказм, хамство.

    Верни результат строго в формате JSON:
    [
      {{
        "text": "Текст вопроса",
        "options": ["Вариант 1", "Вариант 2", "Вариант 3", "Вариант 4"],
        "correct_answer": "Правильный вариант (должен совпадать с одним из вариантов в options)"
      }}
    ]

    Сообщения:
    {messages_text}
    """

    try:
        response_text = await generate_with_active_model(prompt, chat_id)

        json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
        json_str = json_match.group(1) if json_match else response_text.strip()

        questions = json.loads(json_str)

        validated_questions = [
            q for q in questions
            if isinstance(q, dict)
            and all(key in q for key in ('text', 'options', 'correct_answer'))
            and q['correct_answer'] in q['options']
        ]

        return validated_questions

    except Exception as e:
        logging.error(f"Ошибка при генерации вопросов: {e}")
        return [{
            'text': 'Не удалось сгенерировать вопросы. Что вам больше нравится?',
            'options': ['Пайти нахуй', 'Пайти фпизду', 'Попугаи', 'Золотой понос'],
            'correct_answer': 'Пайти нахуй'
        }]

# Функция для автоматической отправки викторины
@ai_feature("викторина: ежедневная")
async def send_daily_quiz(bot: Bot, chat_id: int):
    chat_id_str = str(chat_id)
    generation = _begin_quiz_preparation(chat_id_str)
    if generation is None:
        return
    try:
        messages = await extract_messages(LOG_FILE, chat_id, days=1)
        if not _is_current_quiz_session(chat_id_str, generation):
            return
        if not messages:
            await bot.send_message(chat_id, "Недостаточно сообщений для создания викторины.")
            return

        questions = await generate_quiz_with_gemini(messages, chat_id_str)
        if not _is_current_quiz_session(chat_id_str, generation):
            return
        if not questions:
            await bot.send_message(chat_id, "Не удалось создать викторину.")
            return

        quiz_questions[chat_id_str] = questions
        await send_question(bot, chat_id, 0, generation=generation)
    finally:
        _end_quiz_preparation(chat_id_str, generation)

# Функция для запуска ежедневной викторины
async def schedule_daily_quiz(bot: Bot, chat_id: int):
    while True:
        moscow_tz = pytz.timezone('Europe/Moscow')
        now = datetime.now().astimezone(moscow_tz)

        target_time = now.replace(hour=23, minute=0, second=0, microsecond=0)
        if now >= target_time:
            target_time += timedelta(days=1)

        wait_seconds = (target_time - now).total_seconds()
        await asyncio.sleep(wait_seconds)

        await send_daily_quiz(bot, chat_id)

TELEGRAM_POLL_QUESTION_MAX = 300
TELEGRAM_POLL_OPTION_MAX = 100


def _fit_telegram_text(text, limit: int) -> str:
    text = " ".join(str(text).split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


def prepare_quiz_poll(question: dict, index: int, total: int) -> tuple[str, list[str], int]:
    """Fit an AI-generated question into Telegram poll limits.

    Telegram rejects the whole poll if the question exceeds 300 characters or
    any option exceeds 100, and the quiz then stalls on «ошибка при создании
    вопроса». Shorten instead, keeping options unique and the correct index."""
    correct_index = question['options'].index(question['correct_answer'])
    options: list[str] = []
    for option in question['options']:
        fitted = _fit_telegram_text(option, TELEGRAM_POLL_OPTION_MAX)
        suffix = 2
        base = fitted
        while fitted in options:
            marker = f" ({suffix})"
            fitted = _fit_telegram_text(base, TELEGRAM_POLL_OPTION_MAX - len(marker)) + marker
            suffix += 1
        options.append(fitted)
    title = _fit_telegram_text(
        f"Вопрос {index + 1}/{total}\n{question['text']}",
        TELEGRAM_POLL_QUESTION_MAX,
    )
    # _fit_telegram_text collapses whitespace; keep the header on its own line.
    header = f"Вопрос {index + 1}/{total}"
    if title.startswith(header + " "):
        title = header + "\n" + title[len(header) + 1 :]
    return title, options, correct_index


# Обновленная функция send_question
async def send_question(bot, chat_id, question_index, *, generation=None):
    try:
        chat_id_str = str(chat_id)
        if generation is None:
            generation = _quiz_generations.get(chat_id_str, 0)

        if not _is_current_quiz_session(chat_id_str, generation):
            return

        if chat_id_str not in quiz_questions or question_index >= len(quiz_questions[chat_id_str]):
            quiz_states.pop(chat_id_str, None)
            quiz_questions.pop(chat_id_str, None)
            return

        questions = quiz_questions[chat_id_str]
        question = questions[question_index]

        logging.info(f"Отправка вопроса {question_index + 1} в чат {chat_id}")

        is_anonymous_quiz = True if chat_id_str == '-1001781970364' else False

        poll_question, poll_options, correct_option_id = prepare_quiz_poll(
            question, question_index, len(questions)
        )
        poll = await bot.send_poll(
            chat_id=chat_id,
            question=poll_question,
            options=poll_options,
            type='quiz',
            correct_option_id=correct_option_id,
            is_anonymous=is_anonymous_quiz,
            allows_multiple_answers=False
        )

        # Команда остановки могла прийти, пока Telegram создавал poll.
        # Такой poll сразу закрываем и не восстанавливаем состояние викторины.
        if (
            not _is_current_quiz_session(chat_id_str, generation)
            or chat_id_str not in quiz_questions
        ):
            try:
                await bot.stop_poll(chat_id=chat_id, message_id=poll.message_id)
            except Exception as exc:
                logging.warning(
                    "Не удалось закрыть отменённый poll викторины chat_id=%s message_id=%s: %s",
                    chat_id,
                    poll.message_id,
                    exc,
                )
            return

        quiz_states[chat_id_str] = {
            'current_question': question_index,
            'poll_id': poll.poll.id,
            'message_id': poll.message_id,
            'generation': generation,
        }

        logging.info(f"Вопрос успешно отправлен, poll_id: {poll.poll.id}")

    except Exception as e:
        logging.error(f"Ошибка при отправке вопроса: {e}")
        await bot.send_message(chat_id, "Произошла ошибка при создании вопроса.")


async def stop_quiz(bot: Bot, chat_id: int) -> bool:
    """Остановить текущую викторину и инвалидировать все переходы к следующему вопросу."""
    chat_id_str = str(chat_id)
    state = quiz_states.pop(chat_id_str, None)
    had_quiz = (state is not None or chat_id_str in quiz_questions
                or chat_id_str in _quiz_preparing)
    _quiz_preparing.pop(chat_id_str, None)

    _cancel_quiz_session(chat_id_str)
    quiz_questions.pop(chat_id_str, None)

    if state and state.get('message_id') is not None:
        try:
            await bot.stop_poll(chat_id=chat_id, message_id=state['message_id'])
        except Exception as exc:
            # Состояние всё равно должно быть очищено: poll мог уже закрыться сам.
            logging.warning(
                "Не удалось закрыть poll при остановке викторины chat_id=%s message_id=%s: %s",
                chat_id,
                state['message_id'],
                exc,
            )

    return had_quiz

# Вынесенная обработка "Викторина"
@ai_feature("викторина")
async def process_quiz_start(message: Message, bot: Bot) -> tuple[bool, str]:
    chat_id = message.chat.id
    chat_id_str = str(chat_id)

    logging.info(f"Получена команда викторины в чате {chat_id}")

    if quiz_states.get(chat_id_str) and chat_id_str != '-1001781970364':
        return False, "В этом чате уже идет викторина! Отъебись"

    generation = _begin_quiz_preparation(chat_id_str)
    if generation is None:
        return False, "Викторина уже готовится."

    try:
        messages = await extract_messages(LOG_FILE, chat_id, days=4)
        if not _is_current_quiz_session(chat_id_str, generation):
            return False, "Подготовка викторины отменена."
        logging.info(f"Извлечено {len(messages)} сообщений для викторины")

        if not messages:
            return False, "Недостаточно сообщений для создания викторины. Общайтесь больше!"

        num_questions = 1 if chat_id_str == '-1001781970364' else 5

        questions = await generate_quiz_with_gemini(messages, chat_id_str, num_questions)
        if not _is_current_quiz_session(chat_id_str, generation):
            return False, "Подготовка викторины отменена."
        logging.info(f"Сгенерировано {len(questions)} вопросов")

        if not questions:
            return False, "Не удалось создать вопросы для викторины."

        quiz_questions[chat_id_str] = questions

        await send_question(bot, chat_id, 0, generation=generation)
        return True, ""

    except Exception as e:
        logging.error(f"Ошибка при запуске викторины: {e}")
        return False, "Произошла ошибка при создании викторины."
    finally:
        _end_quiz_preparation(chat_id_str, generation)


# Вынесенная обработка ответов
async def process_poll_answer(poll_answer: PollAnswer, bot: Bot) -> None:
    try:
        logging.info(f"Получен ответ на опрос: {poll_answer.poll_id}")

        chat_id_str = None
        quiz_state = None

        for current_chat_id, state in quiz_states.items():
            if state and state.get('poll_id') == poll_answer.poll_id:
                chat_id_str = current_chat_id
                quiz_state = state
                break

        if chat_id_str and quiz_state:
            logging.info(f"Найдена активная викторина в чате {chat_id_str}")
            generation = quiz_state.get(
                'generation',
                _quiz_generations.get(chat_id_str, 0),
            )

            await asyncio.sleep(3)

            current_state = quiz_states.get(chat_id_str)
            if (
                not current_state
                or current_state.get('poll_id') != poll_answer.poll_id
                or current_state.get('generation', generation) != generation
                or not _is_current_quiz_session(chat_id_str, generation)
            ):
                logging.info(
                    "Переход к следующему вопросу отменён chat_id=%s poll_id=%s",
                    chat_id_str,
                    poll_answer.poll_id,
                )
                return

            await send_question(
                bot,
                int(chat_id_str),
                quiz_state['current_question'] + 1,
                generation=generation,
            )

    except Exception as e:
        logging.error(f"Ошибка при обработке ответа на опрос: {e}")

# Новая функция для генерации викторины по участникам
async def generate_participant_quiz(messages, chat_id: str, num_questions=5):
    if not messages:
        return []

    participants = {}
    for msg in messages:
        participants[msg['full_name']] = True

    unique_participants = list(participants.keys())

    if len(unique_participants) < 2:
        return []

    sample_messages = random.sample(messages, min(500, len(messages)))
    messages_text = "\n".join([f"{msg['full_name']}: {msg['text']}" for msg in sample_messages])

    prompt = f"""
    Ты - ехидный и саркастичный создатель викторин.
    Проанализируй эти сообщения из чата:
    {messages_text}

    Твоя задача - создать викторину из {num_questions} вопросов.
    Каждый вопрос должен быть реальной, характерной, смешной или тупой фразой одного из участников.
    Для каждого вопроса создай от 2 до 4 вариантов ответа. Все варианты ответа ДОЛЖНЫ быть именами из этого списка: {', '.join(unique_participants)}. Не выдумывай несуществующих участников. Один из вариантов должен быть настоящим автором фразы.
    Вопрос должен быть в формате: "Кто из этих долбоёбов сказал: '[цитата]'?".
    Будь максимально дерзким, используй мат, если это уместно для стиля чата.

    Верни результат СТРОГО в формате JSON:
    [
      {{
        "text": "Текст вопроса с цитатой",
        "options": ["Имя участника 1", "Имя участника 2", "Имя реального автора"],
        "correct_answer": "Имя реального автора"
      }}
    ]
    """

    try:
        response_text = await generate_with_active_model(prompt, chat_id)

        json_match = re.search(r'```json\s*(.*?)\s*```', response_text, re.DOTALL)
        json_str = json_match.group(1) if json_match else response_text.strip()

        questions = json.loads(json_str)

        validated_questions = [
            q for q in questions
            if isinstance(q, dict)
            and all(key in q for key in ('text', 'options', 'correct_answer'))
            and isinstance(q['options'], list) and len(q['options']) > 0
            and q['correct_answer'] in q['options']
        ]

        return validated_questions

    except Exception as e:
        logging.error(f"Ошибка при генерации викторины по участникам: {e}")
        return []


# Новая функция-обработчик для запуска викторины по участникам
@ai_feature("викторина: участники")
async def process_participant_quiz_start(message: Message, bot: Bot) -> tuple[bool, str]:
    chat_id = message.chat.id
    chat_id_str = str(chat_id)

    logging.info(f"Получена команда 'викторина участники' в чате {chat_id}")

    if quiz_states.get(chat_id_str) and chat_id_str != '-1001781970364':
        return False, "Угомонись, тут уже идет другая викторина. Отъебись."

    generation = _begin_quiz_preparation(chat_id_str)
    if generation is None:
        return False, "Викторина уже готовится."

    try:
        messages = await extract_messages(LOG_FILE, chat_id, days=7)
        if not _is_current_quiz_session(chat_id_str, generation):
            return False, "Подготовка викторины отменена."
        logging.info(f"Извлечено {len(messages)} сообщений для викторины по участникам")

        if len(messages) < 20:
            return False, "Слишком мало сообщений в чате, чтобы понять, кто тут что высирает. Общайтесь больше, далбаёбы!"

        questions = await generate_participant_quiz(messages, chat_id_str, num_questions=5)
        if not _is_current_quiz_session(chat_id_str, generation):
            return False, "Подготовка викторины отменена."

        if not questions:
            logging.error("Не удалось сгенерировать вопросы для викторины по участникам.")
            return False, "Не смог придумать вопросы. Видимо, вы все одинаково скучные."

        quiz_questions[chat_id_str] = questions
        await send_question(bot, chat_id, 0, generation=generation)
        return True, ""

    except Exception as e:
        logging.error(f"Критическая ошибка при запуске викторины по участникам: {e}")
        return False, "Что-то пошло по пизде при создании викторины."
    finally:
        _end_quiz_preparation(chat_id_str, generation)
