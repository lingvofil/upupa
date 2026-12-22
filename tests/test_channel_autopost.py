import random
from datetime import date, datetime

from tests import test_smoke_imports  # noqa: F401  (env + heavy-library mocks)


def test_daily_scheduler_picks_five_random_slots_with_preferred_gap():
    from features.channel.scheduler import DAY_END, DAY_START, MOSCOW_TZ, POSTS_PER_DAY, _pick_daily_slots

    now = MOSCOW_TZ.localize(datetime(2026, 8, 23, 0, 0))
    slots = _pick_daily_slots(date(2026, 8, 23), now=now, rng=random.Random(42))

    assert POSTS_PER_DAY == 5
    assert len(slots) == 5
    assert slots[0].time().replace(tzinfo=None) >= DAY_START
    assert slots[-1].time().replace(tzinfo=None) <= DAY_END
    for previous, current in zip(slots, slots[1:]):
        assert (current - previous).total_seconds() >= 2 * 60 * 60


def test_late_start_reduces_slot_count_instead_of_bursting_five_posts():
    from features.channel.scheduler import MIN_GAP_MINUTES, MOSCOW_TZ, _pick_daily_slots

    now = MOSCOW_TZ.localize(datetime(2026, 8, 23, 22, 0))
    slots = _pick_daily_slots(date(2026, 8, 23), now=now, rng=random.Random(7))

    assert 1 <= len(slots) < 5
    for previous, current in zip(slots, slots[1:]):
        assert (current - previous).total_seconds() >= MIN_GAP_MINUTES * 60


def test_old_two_slot_schedule_is_marked_for_five_post_target():
    from features.channel.scheduler import MOSCOW_TZ, POSTS_PER_DAY, _top_up_schedule_slots

    now = MOSCOW_TZ.localize(datetime(2026, 8, 23, 17, 0))
    state = {
        "date": "2026-08-23",
        "slots": [
            {"at": MOSCOW_TZ.localize(datetime(2026, 8, 23, 12, 0)).isoformat(), "done": True, "missed": False},
            {"at": MOSCOW_TZ.localize(datetime(2026, 8, 23, 20, 0)).isoformat(), "done": False, "missed": False},
        ],
    }

    changed = _top_up_schedule_slots(state, now, rng=random.Random(42))

    assert changed is True
    assert state["target_posts"] == POSTS_PER_DAY == 5
    assert 2 < len(state["slots"]) <= 5


def test_chat_fragment_is_anonymized_before_ai_prompt():
    from features.channel.service import _anonymize_fragment

    fragment = _anonymize_fragment([
        {"name": "Алиса", "text": "пиши @detector https://example.com 123456789"},
        {"name": "Боб", "text": "ок"},
        {"name": "Алиса", "text": "понял"},
    ])

    assert "Алиса" not in fragment
    assert "Боб" not in fragment
    assert "@detector" not in fragment
    assert "https://example.com" not in fragment
    assert "123456789" not in fragment
    assert "Участник 1" in fragment
    assert "Участник 2" in fragment


def test_nonsense_is_a_valid_channel_post_but_exact_duplicate_is_not():
    from features.channel.service import _validate_post

    assert _validate_post("я червяк", []) is None
    assert _validate_post("мне похуй", []) is None
    assert _validate_post("я червяк", [{"text": "я червяк"}]) == "точный дубль недавнего поста"


def test_repeated_desire_openings_are_rejected_within_cooldown():
    from features.channel.service import DESIRE_OPENING_COOLDOWN_POSTS, _validate_post

    recent = [{"text": "обычный пост"} for _ in range(DESIRE_OPENING_COOLDOWN_POSTS - 1)]
    recent.append({"text": "Хочется стать тумбочкой"})

    reason = _validate_post("Хочу объявить войну табурету", recent)
    assert "другой зачин" in reason

    expired = [{"text": "Хочу стать тумбочкой"}]
    expired.extend({"text": f"другой пост {index}"} for index in range(DESIRE_OPENING_COOLDOWN_POSTS))
    assert _validate_post("Хочу объявить войну табурету", expired) is None


def test_low_energy_motifs_are_rare_but_not_completely_banned():
    from features.channel.service import LOW_ENERGY_COOLDOWN_POSTS, _validate_post

    assert _validate_post("Пойду гнить в коробке", []) is None

    recent = [{"text": "обычный пост"} for _ in range(LOW_ENERGY_COOLDOWN_POSTS - 1)]
    recent.append({"text": "Хочу исчезнуть"})

    reason = _validate_post("Пойду гнить в коробке", recent)
    assert "пассивно-унылый мотив" in reason

    expired = [{"text": "Хочу исчезнуть"}]
    expired.extend({"text": f"другой пост {index}"} for index in range(LOW_ENERGY_COOLDOWN_POSTS))
    assert _validate_post("Пойду гнить в коробке", expired) is None

def test_repeated_household_prop_is_blocked_for_twelve_posts():
    from features.channel.service import HOUSEHOLD_MOTIF_COOLDOWN_POSTS, _validate_post

    recent = [{"text": f"другая тема {index}"} for index in range(HOUSEHOLD_MOTIF_COOLDOWN_POSTS - 1)]
    recent.append({"text": "Уволил холодильник."})
    reason = _validate_post("Холодильник опять охуел.", recent)
    assert "холодильник" in reason

    expired = [{"text": "Уволил холодильник."}]
    expired.extend({"text": f"другая тема {index}"} for index in range(HOUSEHOLD_MOTIF_COOLDOWN_POSTS))
    assert _validate_post("Холодильник опять охуел.", expired) is None


def test_repeated_long_opening_and_near_duplicate_are_blocked():
    from features.channel.service import _validate_post

    recent = [{"text": "Люди в чатах строчат тексты длиннее жизни, чтобы скрыть пустоту."}]
    reason = _validate_post("Люди в чатах строчат романы, чтобы скрыть, что им нечего сказать.", recent)
    assert reason is not None
    assert "зачин" in reason or "похож" in reason



def test_channel_length_distribution_is_30_55_15():
    from prompts.channel import POST_LENGTH_MODES

    weights = {mode["name"]: mode["weight"] for mode in POST_LENGTH_MODES}
    assert weights == {"micro": 30, "short": 55, "medium": 15}
    micro = next(mode for mode in POST_LENGTH_MODES if mode["name"] == "micro")
    assert micro["min_words"] == 2
    assert micro["max_words"] == 3


def test_micro_mode_discourages_cryptic_poetic_images():
    from prompts.channel import POST_LENGTH_MODES

    micro = next(mode for mode in POST_LENGTH_MODES if mode["name"] == "micro")
    instruction = micro["instruction"].casefold()

    assert "загадочный поэтический образ" in instruction
    assert "редкое исключение" in instruction


def test_micro_length_mode_is_enforced_not_just_prompted():
    from features.channel.service import _validate_length_mode
    from prompts.channel import POST_LENGTH_MODES

    micro = next(mode for mode in POST_LENGTH_MODES if mode["name"] == "micro")

    assert _validate_length_mode("я червяк", micro) is None
    assert _validate_length_mode("мне похуй", micro) is None
    assert "нужно 2–3 слов" in _validate_length_mode("я", micro)
    assert "нужно 2–3 слов" in _validate_length_mode("я теперь снова червяк", micro)


def test_all_normal_length_modes_are_bounded():
    from prompts.channel import POST_LENGTH_MODES

    assert max(mode["max_chars"] for mode in POST_LENGTH_MODES) == 240
    assert sum(mode["weight"] for mode in POST_LENGTH_MODES) == 100


def test_content_distribution_includes_varied_non_domestic_modes():
    from prompts.channel import POST_CONTENT_MODES

    weights = {mode["name"]: mode["weight"] for mode in POST_CONTENT_MODES}
    assert sum(weights.values()) == 100
    assert weights["absurd"] == 10
    assert weights["philosophy"] == 11
    assert weights["domestic"] == 5
    assert weights["mischief"] == 8
    assert weights["chat"] == 25
    assert weights["functionality"] == 10
    assert weights["outside"] == 6
    assert weights["wordplay"] == 5
    assert weights["character"] == 15
    assert weights["imperfect"] == 5


def test_mischief_mode_requires_action_without_motivational_tone():
    from prompts.channel import POST_CONTENT_MODES

    mischief = next(mode for mode in POST_CONTENT_MODES if mode["name"] == "mischief")
    instruction = mischief["instruction"].casefold()

    assert "деятельный" in instruction
    assert "движение" in instruction
    assert "конкретный глагол" in instruction
    assert "мотивац" in instruction
    assert mischief["include_capabilities"] is False
    assert mischief["use_chat_context"] is False


def test_philosophy_mode_is_ironic_sarcastic_and_can_swear():
    from prompts.channel import POST_CONTENT_MODES

    philosophy = next(mode for mode in POST_CONTENT_MODES if mode["name"] == "philosophy")
    instruction = philosophy["instruction"].casefold()

    assert "философ" in instruction
    assert "ирони" in instruction
    assert "сарказ" in instruction
    assert "мат" in instruction
    assert "без пафоса" in instruction
    assert philosophy["include_capabilities"] is False
    assert philosophy["use_chat_context"] is False


def test_functionality_mode_treats_the_channel_as_upupas_territory():
    from prompts.channel import POST_CONTENT_MODES

    functionality = next(mode for mode in POST_CONTENT_MODES if mode["name"] == "functionality")
    instruction = functionality["instruction"].casefold()

    assert "не изображай новичка" in instruction
    assert "канал" in instruction
    assert "выругаться" in instruction


def test_base_prompt_does_not_prime_batya_or_capabilities():
    from features.channel.service import _build_prompt
    from prompts.channel import CHANNEL_PERSONA, POST_CONTENT_MODES, POST_LENGTH_MODES

    assert "батя" not in CHANNEL_PERSONA.casefold()

    micro = next(mode for mode in POST_LENGTH_MODES if mode["name"] == "micro")
    absurd = next(mode for mode in POST_CONTENT_MODES if mode["name"] == "absurd")
    prompt = _build_prompt([], None, micro, absurd, False)

    assert "батя" not in prompt.casefold()
    assert "фактчекать" not in prompt.casefold()
    assert "бытовой сюрреализм" in prompt.casefold()
    assert "не упоминай свою техническую природу" in prompt.casefold()


def test_batya_is_optional_and_technical_capabilities_are_not_injected():
    from features.channel.service import _build_prompt
    from prompts.channel import POST_CONTENT_MODES, POST_LENGTH_MODES

    micro = next(mode for mode in POST_LENGTH_MODES if mode["name"] == "micro")
    functionality = next(mode for mode in POST_CONTENT_MODES if mode["name"] == "functionality")
    prompt = _build_prompt([], None, micro, functionality, True)

    assert "батя" in prompt.casefold()
    assert "фактчекать" not in prompt.casefold()
    assert "не изображай новичка" in prompt.casefold()


def test_batya_mention_is_hard_blocked_outside_rare_mode():
    from features.channel.service import _validate_batya_mention_policy

    assert _validate_batya_mention_policy("я червяк", allow_batya_mention=False) is None
    assert _validate_batya_mention_policy("батя не знает", allow_batya_mention=True) is None
    assert _validate_batya_mention_policy("батя не знает", allow_batya_mention=False) == "редкий режим бати не выбран"
    assert _validate_batya_mention_policy("папа спалит", allow_batya_mention=False) == "редкий режим бати не выбран"


def test_batya_mention_has_twenty_post_cooldown_even_if_rng_wants_it():
    from features.channel.service import BATYA_MENTION_COOLDOWN_POSTS, _should_allow_batya_mention

    class ZeroRng:
        @staticmethod
        def random():
            return 0.0

    recent = [{"text": "я червяк"} for _ in range(BATYA_MENTION_COOLDOWN_POSTS - 1)]
    recent.append({"text": "батя не знает"})
    assert _should_allow_batya_mention(recent, rng=ZeroRng()) is False

    clean_history = [{"text": "я червяк"} for _ in range(BATYA_MENTION_COOLDOWN_POSTS)]
    assert _should_allow_batya_mention(clean_history, rng=ZeroRng()) is True


def test_recent_batya_posts_are_hidden_from_normal_prompt_memory():
    from features.channel.service import _format_recent_posts

    formatted = _format_recent_posts(
        [
            {"text": "батя не знает"},
            {"text": "мне похуй"},
        ],
        allow_batya_mention=False,
    )

    assert "батя" not in formatted.casefold()
    assert "мне похуй" in formatted.casefold()


def test_external_sources_are_batya_muhtar_and_two_neural_channels():
    from features.channel.service import EXTERNAL_COMMENT_SOURCES

    by_channel = {source["channel"]: source for source in EXTERNAL_COMMENT_SOURCES}
    assert set(by_channel) == {"lukeimyourmouth", "muhtarboodka", "neuralmachine", "neuralmeduza"}
    assert by_channel["lukeimyourmouth"]["allow_batya_reference"] is True
    assert "батя" in by_channel["lukeimyourmouth"]["description"]
    assert by_channel["muhtarboodka"]["owner"] == "Мухтар"
    assert "Мухтар" in by_channel["muhtarboodka"]["description"]
    assert by_channel["neuralmachine"]["allow_batya_reference"] is False
    assert "Google Translate" in by_channel["neuralmachine"]["description"]
    assert by_channel["neuralmeduza"]["allow_batya_reference"] is False
    assert "не настоящие новости" in by_channel["neuralmeduza"]["description"]


def test_public_feed_parser_keeps_text_and_photo_posts():
    from features.channel.batya_source import _parse_public_feed

    html = """
    <div class="tgme_widget_message" data-post="muhtarboodka/101">
      <div class="tgme_widget_message_text">первый <b>пост</b></div>
    </div>
    <div class="tgme_widget_message" data-post="muhtarboodka/102">
      <a class="tgme_widget_message_photo_wrap" style="background-image:url('https://cdn.example/photo.jpg')"></a>
      <div class="tgme_widget_message_text">второй<br>пост</div>
    </div>
    <div class="tgme_widget_message" data-post="muhtarboodka/103">
      <a class="tgme_widget_message_photo_wrap" style="background-image:url('https://cdn.example/only-photo.jpg')"></a>
    </div>
    <div class="tgme_widget_message" data-post="muhtarboodka/104"></div>
    <div class="tgme_widget_message" data-post="other/1">
      <div class="tgme_widget_message_text">чужое</div>
    </div>
    """

    posts = _parse_public_feed(html, channel="muhtarboodka")

    assert posts == [
        {
            "message_id": 101,
            "url": "https://t.me/muhtarboodka/101",
            "text": "первый пост",
        },
        {
            "message_id": 102,
            "url": "https://t.me/muhtarboodka/102",
            "text": "второй пост",
            "image_url": "https://cdn.example/photo.jpg",
        },
        {
            "message_id": 103,
            "url": "https://t.me/muhtarboodka/103",
            "text": "",
            "image_url": "https://cdn.example/only-photo.jpg",
        },
    ]


def test_external_comment_prefers_longer_reactions_and_keeps_source_policy():
    from features.channel.service import (
        _pick_uncommented_external_post,
        _validate_external_comment,
    )

    source_posts = [
        {"url": "https://t.me/muhtarboodka/101", "text": "старое"},
        {"url": "https://t.me/muhtarboodka/102", "text": "новое"},
        {"url": "https://t.me/muhtarboodka/103", "text": "", "image_url": "https://cdn.example/photo.jpg"},
    ]
    published = [
        {"external_source_url": "https://t.me/muhtarboodka/101", "text": "что-то"},
        {"external_source_url": "https://t.me/muhtarboodka/102", "text": "что-то ещё"},
    ]

    picked = _pick_uncommented_external_post(source_posts, published)
    assert picked["url"] == "https://t.me/muhtarboodka/103"
    assert _validate_external_comment("дебил") is None
    assert _validate_external_comment("а б в г д е ё ж з и") is None
    assert _validate_external_comment("а б в г д е ё ж з и й к л м") is None
    assert "многословный" in _validate_external_comment("а б в г д е ё ж з и й к л м н")
    assert _validate_external_comment("") == "пустой ответ"
    assert _validate_external_comment("https://t.me/muhtarboodka/102 дебил") == "модель сама добавила Telegram-ссылку"
    assert "легенду про батю" in _validate_external_comment("батя ну ты чего")
    assert _validate_external_comment("батя ну ты чего", allow_batya_mention=True) is None


def test_external_prompt_knows_muhtar_owns_muhtarboodka():
    from features.channel.service import EXTERNAL_COMMENT_SOURCES, _build_external_prompt

    source = next(source for source in EXTERNAL_COMMENT_SOURCES if source["channel"] == "muhtarboodka")
    prompt = _build_external_prompt(source, {"text": "тест", "url": "https://t.me/muhtarboodka/1"})

    assert "@muhtarboodka" in prompt
    assert "Мухтар" in prompt
    assert "тест" in prompt
    assert "5–10 слов" in prompt


def test_external_prompt_explains_neuralmachine_posts_are_translator_glitches():
    from features.channel.service import EXTERNAL_COMMENT_SOURCES, _build_external_prompt

    source = next(source for source in EXTERNAL_COMMENT_SOURCES if source["channel"] == "neuralmachine")
    prompt = _build_external_prompt(
        source,
        {"text": "Всё во Вселенной нереально, кроме тебя и пива.", "url": "https://t.me/neuralmachine/8189"},
    )

    assert "@neuralmachine" in prompt
    assert "глюки нейросети Google Translate" in prompt
    assert "кроме тебя и пива" in prompt


def test_batya_external_prompt_can_address_him_and_include_photo_description():
    from features.channel.service import EXTERNAL_COMMENT_SOURCES, _build_external_prompt

    source = next(source for source in EXTERNAL_COMMENT_SOURCES if source["channel"] == "lukeimyourmouth")
    prompt = _build_external_prompt(
        source,
        {"text": "", "url": "https://t.me/lukeimyourmouth/1", "image_url": "https://cdn.example/photo.jpg"},
        image_description="На фото мужчина держит огромную кружку и смотрит в камеру.",
    )

    assert "твой батя" in prompt.casefold()
    assert "обратиться к нему напрямую" in prompt.casefold()
    assert "ОПИСАНИЕ ФОТО" in prompt
    assert "огромную кружку" in prompt


def test_channel_storage_roundtrip(tmp_path, monkeypatch):
    from features.channel import storage

    posts_file = tmp_path / "posts.json"
    monkeypatch.setattr(storage, "POSTS_FILE", posts_file)

    storage.append_post({"text": "я червяк"})
    storage.append_post({"text": "уже нет"})

    assert storage.load_posts() == [{"text": "я червяк"}, {"text": "уже нет"}]
    assert storage.load_posts(limit=1) == [{"text": "уже нет"}]
