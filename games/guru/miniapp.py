"""A private salon for the Mini App. Only the currently visible signs leave the engine."""
from __future__ import annotations

import random
import secrets
from copy import copy
from dataclasses import replace

from games.guru import dreams, ludmila_deck, salon, seance, seance_casebook, seance_engine as engine, seance_natal
from games.guru.miniapp_guests import GUESTS
from games.guru.stories import STORIES_BY_ID

STORIES = {**STORIES_BY_ID, **{key: guest.tale for key, guest in GUESTS.items()}}
BONUS_INTERVAL = 3


def catalog(completed):
    def portraits(stories):
        return [{"id": key, "name": STORIES[key].names[0]} if key in completed else None for key in stories]

    return {"catalog": portraits(STORIES_BY_ID), "bonusCatalog": portraits(GUESTS), "bonusInterval": BONUS_INTERVAL}


def new_visit(story, items=(), *, recently_seen=()):
    if story not in STORIES:
        raise ValueError("Такого посетителя нет.")
    visit = {"id": secrets.token_hex(12), "story": story, "seed": secrets.randbits(53), "moves": [],
             "items": list(items), "greeting_pending": True}
    rng = random.Random(visit["seed"])
    if story == seance.LUDMILA:
        visit["ludmila_deck"] = ludmila_deck.draw(rng, recently_seen)
    else:
        visit["deck"] = ludmila_deck.least_recent_first(ludmila_deck.TITLES, rng, recently_seen)[:3]
    return visit


ITEM_NOTES = {
    "ball": "Перед первой практикой можно услышать одно видение без расхода вопроса. Открывает Театр видений.",
    "deck": "Можно рассмотреть ещё одну деталь, если на карте остались неосмотренные.",
    "loupe": "Можно рассмотреть ещё один участок ладони.",
    "ledger": "Можно задать ещё один вопрос в начале приёма.",
    "flyers": "Положительный гонорар за приём увеличится на 10%.",
    "neon": "Положительный гонорар за приём увеличится ещё на 15%.",
    "candles": "Свечи горят на столе, когда входит клиент.",
    "tea": "В начале встречи мадам угощает клиента чаем.",
    "armchair": "Клиент садится в новое кресло в начале встречи.",
}
SHOP_GROUPS = {salon.PROPS: "Реквизит", salon.PROMO: "Реклама", salon.COMFORT: "Уют", salon.COLLECTION: "Коллекционные вещи"}
SHOP_GROUPS = {dreams.GROUP: "Артефакты снов", **SHOP_GROUPS, salon.LUXURY: "Сокровищница"}
ITEMS = {**salon.ALL_ITEMS, **dreams.RELICS}


def room_picture(owned):
    if "orrery" in owned or len(owned) >= 12:
        return "salon-grand.jpg"
    if len(owned) >= 4:
        return "salon-established.jpg"
    if owned:
        return "salon-comfort.jpg"
    return "salon-modest.jpg"


def shop_picture(key):
    return f"display-{key}.webp" if key == "zina" or key in dreams.RELICS or key in salon.LUXURY_ITEMS else f"object-{key}.jpg"


def shop(catalog=ITEMS):
    return [{"title": title, "items": [
        {"id": item.key, "name": item.name, "price": item.price,
         "picture": shop_picture(item.key), "note": ITEM_NOTES.get(item.key, item.note if group in (salon.COLLECTION, salon.LUXURY, dreams.GROUP)
                                                                   else "Появится на витрине лавки.")}
        for item in catalog.values() if item.group == group
    ]} for group, title in SHOP_GROUPS.items()]


def replay(visit):
    items = tuple(visit.get("items", ()))
    key = visit["story"]
    rng = random.Random(visit["seed"])
    guest = GUESTS.get(key)
    tale = STORIES[key]
    case = None if key == seance.LUDMILA else seance_casebook.CasebookStory(
        tale, rng, tale.names[0], card_arts=visit.get("deck"), sign=guest.sign if guest else None,
        client_lines=guest.voice if guest else None)
    if guest and guest.word:
        content = case.content
        case.content = replace(
            content, client_word=guest.word,
            intro=tuple((line, note) for (line, _), note in zip(content.intro, guest.intro_observations, strict=True)),
            questions=tuple(replace(q, observation=note) for q, note in zip(content.questions, guest.observations, strict=True)),
            zones=tuple(replace(zone, remark=guest.word) if zone.remark else zone for zone in content.zones),
        )
    session = seance.new_session(session_id=visit["id"], chat_id=0, host_id=1, host_name="Мадам", now=0,
                                 story_id=key, rng=rng, items=items, story=case)
    session.free_order = True
    if guest:
        session.natal_override = guest.chart
        if guest.sign is None:
            session.story.content = replace(session.content, sign="✧ Гороскоп бота")
    if key == seance.LUDMILA:
        # Keep the established fact IDs: later readings can resonate with either answer.
        session.story = copy(session.story)
        questions = session.content.questions
        session.story.content = replace(session.content, cards=ludmila_deck.cards(visit.get("ludmila_deck")), questions=(
            engine.QuestionData("seen", "Что у вас в руке?",
                                "Распечатка звонков. Вот, во вторник — Алла Борисовна, в четверг — опять она. "
                                "На фотографии дама лет семидесяти. А я даже её фотографию увеличивала."),
            engine.QuestionData("sure", "Вы говорили с ним о том, чего боитесь?",
                                "Собралась вчера. Он только сказал: «Ты услышишь и всё поймёшь». "
                                "Я так и не решилась спросить, что именно услышу."),
            *questions[2:]))
    if items:
        content = session.content
        session.story.content = replace(content, question_limit=content.question_limit + ("ledger" in items),
                                        study_limit=content.study_limit + ("deck" in items),
                                        inspect_limit=content.inspect_limit + ("loupe" in items))
    events = seance.arrival_events(session)
    for index, move in enumerate(visit["moves"], 1):
        events = seance.act(session, 1, move, now=index).events
    return session, events


PORTRAIT_PALM = {"heart": (50, 43.5), "head": (57, 56.5), "mars": (71.5, 61),
                 "venus": (36, 58), "apollo": (66.5, 47), "fate": (50, 69)}
PHOTO_PALM = {"heart": (68, 48), "head": (51, 55), "mars": (35, 45),
              "venus": (38, 66), "apollo": (64, 33), "fate": (56, 71)}


def palm_view(session):
    if session.story.id == seance.LUDMILA:
        picture, positions = "palm.webp", PORTRAIT_PALM
    else:
        guest = GUESTS.get(session.story.id)
        palm = guest.palm if guest else session.story.id.replace('.', '-')
        picture, positions = f"palm-{palm}.webp", PHOTO_PALM
    inspected = session.state.draft.inspected
    zones = []
    for index, zone in enumerate(session.content.zones):
        info = {"id": zone.id, "action": f"zn:{index}", "title": zone.title, "point": positions[zone.id]}
        if zone.id in inspected:
            info.update(finding=zone.finding, remark=zone.remark)
        zones.append(info)
    return {"picture": picture, "zones": zones, "inspected": list(inspected), "limit": session.content.inspect_limit}


def natal_view(session):
    anchor, aspects = session.natal_chart
    planets = []
    for i, key in enumerate((anchor, *(aspect.planet for aspect in aspects))):
        glyph, name = seance_natal.PLANETS[key]
        planets.append({"id": f"na:{i - 1}" if i else None, "glyph": glyph, "name": name})
    selected = session.natal_aspect
    view = {"planets": planets, "selected": selected + 1 if selected is not None else None,
            "aspects": [{"id": f"na:{i}", "label": seance_natal.names(anchor, aspect), "house": aspect.house}
                        for i, aspect in enumerate(aspects)]}
    if selected is not None:
        aspect = aspects[selected]
        view.update(tension=aspect.tension, note=aspect.note)
    if session.natal_quote is not None:
        view["quote"] = seance.natal_quotes(session)[session.natal_quote]
    return view


def tarot_table(session):
    """Keep faces down until opened and reveal only examined details."""
    state = session.state
    table = []
    for index, card in enumerate(session.content.cards):
        slot = {"place": card.place}
        chosen = engine.find_reading(session.story, state.draft.readings.get(card.id, ""))
        if chosen:
            slot.update(art=card.art, title=card.title, reading=chosen[2].label)
        if session.phase == "tarot" and session.card == index:
            studied = engine.studied_on(state, card)
            slot.update(active=True, hint=card.hint, limit=min(session.content.study_limit, len(card.symbols)),
                        symbols=[{"title": symbol.title, "look": symbol.look if symbol in studied else None}
                                 for symbol in card.symbols])
        table.append(slot)
    return table


def scene(session, events, *, greeting_pending=False):
    view = seance.build_view(session)
    guest = GUESTS.get(session.story.id)
    card = None
    if session.phase == "tarot" or (session.phase == "tone" and session.state.scene == "tarot"):
        card = session.content.cards[session.card]
    lines = [event.text for event in events if event.text and event.kind != "status"]
    if session.step == 0:
        lines = [session.content.arrival, *session.heard[:2 if session.content.client_word else 1]]
        if session.story.id == seance.LUDMILA:
            lines = ["Людмила садится на самый край кресла. В руке сложенная вчетверо бумага.",
                     "— Можно, я сначала у вас спрошу? А то дома я уже один раз спросила."]
        for key in ("candles", "tea", "armchair"):
            if key in session.items:
                lines.insert(-2 if session.content.client_word else -1,
                             salon.ITEMS[key].perks.rituals[0].format(name=session.client))
    if session.story.id == seance.LUDMILA:
        opening_ids = ["q:0", "q:1"]
    else:
        questions = STORIES[session.story.id].questions
        opening_ids = [f"q:{next(i for i, q in enumerate(questions) if q.kind == kind)}" for kind in ("check", "open")]
    result = {"client": view.client, "story": view.story, "archetype": session.content.archetype,
            "phase": view.phase, "greetingPending": greeting_pending, "bonus": guest is not None,
            "questionsLeft": max(0, seance.questions_left(session)),
            "vision": session.state.vision is not None,
            "answering": any(event.kind == "voice" for event in events),
            "mood": session.state.mood, "art": card.art if card else None,
            "artTitle": card.title if card else None, "prompt": view.prompt,
            "screen": view.screen, "lines": lines, "heard": list(session.heard),
            "opening": opening_ids if session.step == 0 else [],
            "method": session.state.scene, "finishedMethods": list(session.state.done),
            "actions": [{"id": a.id, "label": a.label, "kind": a.kind} for a in view.actions if a.id != "heard"]}
    if guest:
        result.update(greeting=guest.greeting, visualClues=bool(guest.word))
    if session.state.scene == "tarot" and session.phase in {"spread", "tarot", "tone"}:
        result["table"] = tarot_table(session)
    if session.phase in {"palm", "word"}:
        result["palm"] = palm_view(session)
    if session.state.scene == "horoscope" and session.phase in {"horoscope", "forecast", "tone"}:
        result["horoscope"] = {"sign": session.content.sign,
                               "selected": session.planet if session.phase != "horoscope" else None,
                               "planets": [{"id": f"pl:{i}", "glyph": t.planet, "name": t.name, "theme": t.theme}
                                           for i, t in enumerate(session.content.tendencies)]}
    if session.phase == "natal":
        result["natal"] = natal_view(session)
    return result


def reading_cards(session):
    statement = next((st for st in session.state.statements if st.method == "tarot" and st.alive and not st.hollow), None)
    if statement is None:
        return []
    cards = []
    for key in statement.parts:
        card, symbol, reading = engine.find_reading(session.story, key)
        variants = [{"symbol": detail.title, "look": detail.look, "phrase": option.phrase}
                    for detail in card.symbols for option in detail.readings]
        cards.append({"title": card.title, "art": card.art, "symbol": symbol.title, "look": symbol.look,
                      "phrase": reading.phrase, "variants": variants})
    return cards


# The invitation is chosen from what actually happened. Replies are a second meeting.
LETTERS = {
    "accuse": ("Я отправила то сообщение. Муж ответил: «Дома поговорим». Кладу телефон рядом, а он всё греется. Можно к вам?",
               "Людмила достаёт телефон, стирает три черновика и пишет: «Давай я сначала тебя выслушаю»."),
    "reveal": ("Я ему тогда позвонила. Теперь мы оба знаем, что сюрприз раскрыт, и оба старательно изображаем удивление. Что делать?",
               "Людмила репетирует изумлённое лицо, видит себя в зеркале и первой начинает смеяться."),
    "reserve": ("Микрофон я заказала. А теперь не знаю, как начать первую строчку. Можно порепетировать у вас?",
                "Она отбивает такт каблуком. На второй строчке перестаёт смотреть на дверь."),
    "boast": ("Сестра уже накрыла стол, чтобы выслушать мою великую новость. Может, сходите со мной?",
              "Людмила набирает сестру: «Ставь две чашки. Расскажу как было»."),
    "confront": ("После нашего разговора всё высказано вслух. Только теперь до меня дошло: а ответ-то я так и не знаю. Примете?",
                 "На обороте старой записки появляется один вопрос. На этот раз посетитель оставляет под ним место для ответа."),
    "bank": ("Ваши слова уже пересказывает весь двор. Каждый добавляет что-нибудь своё. Теперь даже я не помню, как было сначала. Можно к вам?",
             "На листе остаётся первоначальная фраза. Впервые за весь день её можно прочитать в тишине."),
}

# The handwriting and the object on the doorstep belong to this particular visitor.
POSTSCRIPTS = {
    "jealous.lena": "Я теперь кладу свой телефон экраном вверх. Просто интересно, заметит ли он.",
    "jealous.bookie": "На обороте чека из отпуска написала счёт матча. До сих пор не могу выбросить.",
    "jealous.vocal": "Прилагаю кусочек той распечатки. На обороте муж записал ноты. Я сперва приняла их за номера телефонов.",
    "jealous.friend": "Пакет подруги у меня в прихожей. Забрать она его всё никак не решится.",
    "romantic.investor": "Фото яхты я оставила. Обрезала мужчину, осталось прекрасное море.",
    "romantic.ex": "Дома снова пью чай из той кружки. Надпись повернула к стене, ручку теперь держу левой.",
    "granny.petrovich": "Банку из-под огурцов можете оставить. Петрович сделал ещё шесть, соразмеряя с серьёзностью намерений.",
    "granny.grandson": "В рамке на комоде теперь два снимка. На одном он маленький. Второй пусть сам объясняет.",
    "businessman.partner": "Снял часы. Впервые удалось договорить, ни разу не проверив время.",
    "businessman.wife": "Телефон оставил в машине. Если хотите, можем поговорить целых сорок минут.",
    "skeptic.mom": "Мама спрашивает, хорошо ли я ел. Диктофон на этот вопрос ответа почему-то не записал.",
    "skeptic.believer": "Из нагрудного кармана ничего больше не выпадает. Я пришил пуговицу.",
    "romantic.platform": "Бабушка прислала плёнку. В титрах два Ильи, а опоздал на поезд, как выяснилось, один и тот же.",
    "granny.balcony": "У герани третий листок. Валентин ходит через двор его считать, хотя в бинокль тоже видно.",
    "blogger.bots": "Выключила кольцевую лампу. Представляете, лицо в зеркале осталось.",
    "blogger.capybara": "Капибара укусила штатив. Это первое, что мы с подругой не стали переснимать.",
    "blogger.donut": "У Пончика просят автограф. Подушечку для печатей купила я, лапу предоставляет он.",
    "conspiracy.fridge": "Телефон из кастрюли вынул. Супу, оказывается, всё равно, кто его слушает.",
    "conspiracy.morse": "Приложил запись стука. На обороте три расшифровки: моя, соседа и сантехника.",
    "conspiracy.pigeon": "Если на подоконник сядет голубь с зелёным пером, не гоните. Обратный адрес на нём.",
    "student.expel": "Энергетик до вас донёс запечатанным. День уже считаю удачным.",
    "student.kebab": "На чеке осталось жирное пятно, как раз там, где сумма. Можно верить в лучшее.",
    "student.crypto": "Нарисовал график настроения на тетрадном листе. Сегодня впервые не стал его продавать.",
    "tycoon.son": "Второе кресло, пожалуйста, оставьте свободным. Если сын придёт, пусть сам выберет, где сесть.",
    "tycoon.inspection": "Оба телефона молчат. Оказывается, на обычной бумаге тоже можно поставить подпись.",
    "tycoon.waitress": "Сам принёс две чашки кофе. Одну почти не расплескал.",
    "desperate.call": "Будет звонить Саша — я теперь дослушаю до конца. Даже если первые три слова хорошие.",
    "desperate.suitcase": "В чемодане нашёл место для этой открытки. Кастрюля поместилась бы только одна.",
    "desperate.cat": "Кот прошёл по письму. Обе семьи опознали след как принадлежащий исключительно их коту.",
    "jealous.detective": "Второй том доказательств похудел на сорок страниц. Там были дубликаты моих же мыслей.",
    "jealous.trash": "Взяла пакет. Если по дороге встретим рыжего пса, это ему, а не вам.",
    "skeptic.envelope": "Линейку заберу, а конверт оставлю ещё на неделю. Странно приятно чего-то не знать.",
    "skeptic.pool": "На этот раз без секундомера. Сколько надо на разговор времени, столько и надо.",
    "businessman.raf": "В конверте карточка на кофе. Если предложат укроп, понюхайте до того, как соглашаться.",
    "businessman.tender": "В школьном альбоме увидел знакомую подпись. На договоре она у него теперь совсем другая.",
    "romantic.pilot": "Оставила на фотографии один самолёт. Стало легче разглядеть, куда он вообще летит.",
    "romantic.ring": "На свитере снова шерсть двух цветов. По меньшей мере двое со мной сегодня точно согласны.",
    "granny.scam": "Кнопочный телефон зарядила. Если Денис позвонит при вас, не перебивайте: он записывает рецепт.",
    "granny.garage": "Ключи теперь на двух разных ленточках. Михалыч всё равно пробует оба.",
}


def close_visit(session, events):
    outcome = session.outcome
    guest = GUESTS.get(session.story.id)
    incident = next((e for e in session.state.events if e.id in LETTERS), None)
    if incident:
        invitation, resolution = LETTERS[incident.id]
        memory = session.content.events[incident.id].label
    elif outcome.client_state == "content":
        invitation = "У меня с собой одна вещь с того дня. Хочу рассказать, что было дальше. У вас есть минутка?"
        resolution = "На стол ложится маленький свёрток. На бумаге написано: «Чтобы вы тоже запомнили»."
        memory = outcome.afterword
    else:
        invitation = "Всё думаю о том, что вы сказали на прощание. Тогда мне не хватило слов. Сегодня хочу договорить."
        resolution = "Долгое молчание наконец заканчивается. На этот раз рассказ дослушан до конца."
        memory = outcome.afterword
    if guest:
        letter, resolution = guest.postscript, guest.return_scene
    else:
        letter = invitation + "\n\n" + POSTSCRIPTS[session.story.id]
    spoken = next((st.summary for st in reversed(session.state.statements) if st.alive and not st.hollow), "")
    natal = next((st.data["natal"] for st in session.state.statements if "natal" in st.data), None)
    gift = salon.GIFTS[session.content.archetype]
    fee = session.fee
    if fee > 0:
        fee = round(fee * (1 + salon.perks_of(session.items).fee))
    return {"id": session.session_id, "story": session.story.id, "client": session.client, "type": session.content.archetype,
            "ending": session.ending, "title": outcome.title, "text": outcome.text, "quote": outcome.quote,
            "afterword": outcome.afterword, "epilogue": seance.epilogue(outcome), "fee": fee,
            "payment": {"base": session.content.fee, "rate": round(seance.fee_rate(outcome) * 100),
                        "bonus": fee - session.fee},
            "events": [e.text for e in events if e.text and e.kind in ("hint", "answer")],
            "cards": reading_cards(session), "letter": letter,
            "bonus": guest is not None,
            "memory": memory, "spoken": spoken, "natal": natal,
            "resolution": resolution, "thread": incident.id if incident else "visit",
            "reply": None, "keepsake": gift.name if outcome.client_state == "content" else None}


REPLIES = {
    "listen": ("«Расскажите, как всё было»", "Вы придвигаете второй стул. Посетитель сам выбирает, с чего начать."),
    "admit": ("«Кажется, я могла ошибиться»", "«А я всю дорогу придумываю, как вам об этом сказать. Спасибо». Кресло придвигают ближе."),
    "ask": ("«А чего теперь хотите вы?»", "Вместо очередного прогноза вы задаёте вопрос. Ответ приходит после долгой паузы: «Попробовать по-своему»."),
}


def second_visit(record, choice):
    label, opening = REPLIES[choice]
    guest = GUESTS.get(record["story"])
    if guest and guest.word:
        detail = {"listen": guest.return_scene,
                  "admit": "Pepe ещё раз открывает исходный реплай и оставляет экран повёрнутым к вам.",
                  "ask": "Pepe рисует на полях две стрелки. Теперь каждая указывает на свой стикер."}[choice]
        response = guest.postscript if choice == "listen" else guest.voice[f"followup.{choice}"]
        return [label, f"— {response}", detail]
    if guest:
        if choice == "listen":
            return [label, guest.return_scene]
        return [label, f"— {guest.voice[f'followup.{choice}']}", guest.return_scene]
    if choice == "listen":
        ending = record["resolution"]
    elif choice == "admit":
        if record["thread"] in {"accuse", "confront", "bank", "boast"}:
            ending = "Вы вместе составляете короткое письмо тем, кого задели ваши слова. Клиент уносит черновик: отправить его решит дома."
        else:
            ending = f"В журнале появляется приписка к делу «{record['title']}». Вы даёте прочитать её вслух и меняете одно слово по просьбе гостя."
    elif record["thread"] in {"reveal", "reserve"}:
        ending = "Людмила накрывает телефон ладонью. «Сама придумаю, как его удивить. А вам потом расскажу первой»."
    else:
        ending = "На чистом листке появляются две строки: «Что зависит от меня» и «С кем хочу поговорить». Эту записку гость забирает с собой."
    return [label, opening, ending]
