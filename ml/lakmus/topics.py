"""Динамический профиль темы: чем проверять и на что это влияет.

Идея продукта: тема запроса сама выбирает систему проверки. Утверждение
про криптовалюту сверяется с живым рынком, про санкции — с реестрами и
официальными заявлениями, про качество жизни — со статистикой. Один
общий чек-лист на всё смешивал критерии, и вердикт зависел от того,
какая тема случайно победила в модели.

Профиль темы отвечает на три вопроса:

1. **Чем проверять** — приоритетные источники, тип доказательства
   (официальный документ, рыночная котировка, статистика, сообщение
   ведомства) и сигналы, которые имеют смысл именно здесь.
2. **Какие числа сверять** — для финансов это ставка и курс, для
   демографии — численность и годы, для санкций — даты и списки.
3. **На что влияет** — практические последствия для человека: деньги,
   работа, здоровье, поездки, безопасность. Это и есть ответ на вопрос
   «как это отразится на моей жизни», который нужен и в интерфейсе,
   и в аргументации для «Макса».

Профиль строится детерминированно по ключу темы, без модели: одинаковый
вход даёт одинаковый профиль между прогонами и тарифами.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional

#: Какой тип доказательства решает в этой теме.
EVIDENCE_LABELS = {
    "official": "официальный документ или пресс-релиз",
    "market": "живая рыночная котировка",
    "statistics": "официальная статистика",
    "agency": "сообщение ведомства или агентства",
    "regulation": "текст закона или реестр",
    "observation": "наблюдение и данные приборов",
    "editorial": "первоисточник публикации",
}

#: Какие сигналы имеют смысл в теме. Порядок — приоритет.
#: Пустой список означает «все сигналы по умолчанию».
TOPIC_SIGNALS: dict[str, tuple[str, ...]] = {
    "finance": ("kb_facts", "sources", "claims", "quotes", "rhetoric"),
    "crypto": ("market", "sources", "claims", "quotes", "rhetoric"),
    "law": ("kb_facts", "sources", "claims", "quotes"),
    "politics": ("sources", "claims", "quotes", "rhetoric"),
    "sanctions": ("sources", "claims", "quotes", "rhetoric"),
    "health": ("kb_facts", "sources", "claims", "quotes"),
    "education": ("kb_facts", "sources", "claims"),
    "emergency": ("sources", "claims", "rhetoric"),
    "military": ("sources", "claims", "rhetoric"),
    "tech": ("sources", "claims", "quotes"),
    "transport": ("sources", "claims"),
    "showbiz": ("sources", "claims", "rhetoric"),
    "weather": ("observation", "sources"),
    "quality_of_life": ("statistics", "kb_facts", "sources", "claims"),
}


@dataclass(frozen=True)
class TopicProfile:
    """Всё, что тема определяет в проверке."""

    key: str
    title: str
    #: Приоритетные домены — где искать в первую очередь.
    sources: tuple[str, ...] = ()
    #: Тип доказательства, который решает в этой теме.
    evidence: str = "agency"
    #: Какие сигналы включать.
    signals: tuple[str, ...] = ()
    #: Какие числа обязаны совпасть.
    numbers: tuple[str, ...] = ()
    #: На что это влияет в жизни человека.
    impact: tuple[str, ...] = ()
    #: Вопросы, которые надо задать к утверждению.
    questions: tuple[str, ...] = ()
    #: Риск ошибки: 1 обычный, 3 высокая цена.
    risk: int = 1
    #: Нужен ли живой рынок для этой темы.
    needs_market: bool = False

    @property
    def evidence_label(self) -> str:
        return EVIDENCE_LABELS.get(self.evidence, self.evidence)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "title": self.title,
            "sources": list(self.sources),
            "evidence": self.evidence,
            "evidence_label": self.evidence_label,
            "signals": list(self.signals),
            "numbers": list(self.numbers),
            "impact": list(self.impact),
            "questions": list(self.questions),
            "risk": self.risk,
            "needs_market": self.needs_market,
        }


#: Профили по темам. Ключи совпадают с тегами и дополняют их.
PROFILES: dict[str, TopicProfile] = {
    "finance": TopicProfile(
        key="finance",
        title="Деньги и банки",
        sources=("cbr.ru", "government.ru", "nalog.gov.ru", "rbc.ru", "tass.ru"),
        evidence="official",
        signals=("kb_facts", "sources", "claims", "quotes", "rhetoric"),
        numbers=("ключевая ставка", "курс", "процент", "сумма", "лимит"),
        impact=(
            "платежи по кредитам и ипотеке",
            "доходность вкладов",
            "цены и инфляция",
            "доступность наличных и переводов",
        ),
        questions=(
            "Это решение регулятора или обсуждение?",
            "Совпадают ли числа: ставка, срок, сумма?",
            "Есть ли официальный пресс-релиз?",
        ),
        risk=3,
    ),
    "crypto": TopicProfile(
        key="crypto",
        title="Криптовалюта и биржа",
        sources=("cbr.ru", "moex.com", "coingecko.com", "rbc.ru"),
        evidence="market",
        signals=("market", "sources", "claims", "quotes", "rhetoric"),
        numbers=("цена", "процент изменения", "капитализация", "объём"),
        impact=(
            "стоимость портфеля",
            "риск ликвидации позиций",
            "законность операций в России",
            "налоги на доход от операций",
        ),
        questions=(
            "Какая цена была на самом деле в указанное время?",
            "Речь о запрете актива или о запрете оплаты им?",
            "Это биржевое движение или решение регулятора?",
        ),
        risk=3,
        needs_market=True,
    ),
    "law": TopicProfile(
        key="law",
        title="Законы и налоги",
        sources=("pravo.gov.ru", "publication.pravo.gov.ru", "nalog.gov.ru",
                 "consultant.ru", "government.ru"),
        evidence="regulation",
        signals=("kb_facts", "sources", "claims", "quotes"),
        numbers=("дата вступления", "размер штрафа", "ставка налога", "срок"),
        impact=(
            "штрафы и обязанности",
            "порядок оформления документов",
            "налоги и вычеты",
            "права при спорах",
        ),
        questions=(
            "Закон принят и подписан или только внесён?",
            "Когда вступает в силу?",
            "Кого именно касается: всех или отдельных категорий?",
        ),
        risk=3,
    ),
    "politics": TopicProfile(
        key="politics",
        title="Политика",
        sources=("kremlin.ru", "government.ru", "mid.ru", "tass.ru", "interfax.ru"),
        evidence="official",
        signals=("sources", "claims", "quotes", "rhetoric"),
        numbers=("дата встречи", "число участников", "срок"),
        impact=(
            "международные отношения",
            "поездки и визы",
            "цены на импорт",
            "деловая активность",
        ),
        questions=(
            "Кто именно это сказал и в каком статусе?",
            "Это официальная позиция или комментарий?",
            "Есть ли запись или стенограмма?",
        ),
        risk=3,
    ),
    "sanctions": TopicProfile(
        key="sanctions",
        title="Санкции и ограничения",
        sources=("ec.europa.eu", "treasury.gov", "gov.uk", "mid.ru",
                 "tass.ru", "interfax.ru"),
        evidence="official",
        signals=("sources", "claims", "quotes", "rhetoric"),
        numbers=("дата", "номер пакета", "список лиц", "срок"),
        impact=(
            "работа с иностранными банками",
            "переводы и платежи",
            "поставки товаров",
            "поездки и активы за рубежом",
        ),
        questions=(
            "Ограничение введено или только объявлено?",
            "Кого касается: физических лиц, компаний или отраслей?",
            "Есть ли официальный документ на сайте регулятора?",
        ),
        risk=3,
    ),
    "health": TopicProfile(
        key="health",
        title="Здоровье и медицина",
        sources=("minzdrav.gov.ru", "rospotrebnadzor.ru", "who.int", "tass.ru"),
        evidence="official",
        signals=("kb_facts", "sources", "claims", "quotes"),
        numbers=("дозировка", "срок", "возраст", "показатель"),
        impact=(
            "лечение и лекарства",
            "профилактика",
            "доступность помощи",
            "риски для здоровья",
        ),
        questions=(
            "Есть ли регистрация препарата или официальная рекомендация?",
            "Кто автор утверждения: ведомство, врач или аноним?",
            "Не искажены ли дозировка и условия приёма?",
        ),
        risk=3,
    ),
    "education": TopicProfile(
        key="education",
        title="Образование",
        sources=("obrnadzor.gov.ru", "minobrnauki.gov.ru", "edu.gov.ru", "tass.ru"),
        evidence="official",
        signals=("kb_facts", "sources", "claims"),
        numbers=("баллы", "сроки", "количество мест", "стоимость"),
        impact=(
            "поступление и экзамены",
            "стипендии и льготы",
            "сроки подачи документов",
            "стоимость обучения",
        ),
        questions=(
            "Это приказ или проект?",
            "На кого распространяется: на текущий год или следующий?",
            "Совпадают ли баллы и сроки с официальным документом?",
        ),
        risk=2,
    ),
    "emergency": TopicProfile(
        key="emergency",
        title="Происшествия и ЧС",
        sources=("mchs.gov.ru", "mvd.ru", "tass.ru", "interfax.ru", "ria.ru"),
        evidence="agency",
        signals=("sources", "claims", "rhetoric"),
        numbers=("число пострадавших", "время", "место", "площадь"),
        impact=(
            "безопасность",
            "маршруты и транспорт",
            "работа экстренных служб",
            "эвакуация",
        ),
        questions=(
            "Сообщает ли ведомство или только очевидцы?",
            "Совпадают ли числа пострадавших в разных источниках?",
            "Не устарело ли сообщение?",
        ),
        risk=3,
    ),
    "military": TopicProfile(
        key="military",
        title="Военные действия",
        sources=("mil.ru", "tass.ru", "interfax.ru", "ria.ru"),
        evidence="agency",
        signals=("sources", "claims", "rhetoric"),
        numbers=("дата", "населённый пункт", "техника"),
        impact=(
            "безопасность региона",
            "мобилизация и служба",
            "экономика и логистика",
        ),
        questions=(
            "Это официальное сообщение или пересказ?",
            "Есть ли подтверждение с двух сторон?",
            "Не используется ли старая съёмка?",
        ),
        risk=3,
    ),
    "tech": TopicProfile(
        key="tech",
        title="Технологии",
        sources=("tass.ru", "rbc.ru", "kommersant.ru", "vedomosti.ru"),
        evidence="editorial",
        signals=("sources", "claims", "quotes"),
        numbers=("версия", "дата релиза", "цена", "характеристики"),
        impact=(
            "доступность сервисов",
            "приватность и данные",
            "цены на устройства",
            "работа приложений",
        ),
        questions=(
            "Есть ли официальный анонс компании?",
            "Это слух или подтверждённый релиз?",
            "Совпадают ли характеристики с описанием?",
        ),
        risk=2,
    ),
    "transport": TopicProfile(
        key="transport",
        title="Транспорт",
        sources=("mintrans.gov.ru", "rzd.ru", "tass.ru", "ria.ru"),
        evidence="agency",
        signals=("sources", "claims"),
        numbers=("время", "маршрут", "цена", "номер рейса"),
        impact=(
            "поездки и перелёты",
            "расписание",
            "стоимость билетов",
        ),
        questions=(
            "Есть ли сообщение перевозчика?",
            "Совпадают ли время и маршрут?",
            "Это разовое изменение или постоянное?",
        ),
        risk=2,
    ),
    "showbiz": TopicProfile(
        key="showbiz",
        title="Культура и медиа",
        sources=("tass.ru", "ria.ru", "interfax.ru"),
        evidence="editorial",
        signals=("sources", "claims", "rhetoric"),
        numbers=("дата", "сумма", "возраст"),
        impact=(
            "репутация человека",
            "доходы и контракты",
            "общественное мнение",
        ),
        questions=(
            "Есть ли первоисточник, а не пересказ?",
            "Это подтверждено самим человеком или анонимом?",
            "Не перепечатка ли одного слуха?",
        ),
        risk=1,
    ),
    "weather": TopicProfile(
        key="weather",
        title="Погода",
        sources=("meteoinfo.ru", "hydrometcenter.ru"),
        evidence="observation",
        signals=("sources",),
        numbers=("температура", "дата", "осадки"),
        impact=(
            "планы и поездки",
            "работа транспорта",
            "здоровье",
        ),
        questions=(
            "Это прогноз или факт?",
            "Совпадает ли с данными гидрометцентра?",
        ),
        risk=1,
    ),
    "quality_of_life": TopicProfile(
        key="quality_of_life",
        title="Качество жизни",
        sources=("rosstat.gov.ru", "government.ru", "tass.ru", "rbc.ru"),
        evidence="statistics",
        signals=("statistics", "kb_facts", "sources", "claims"),
        numbers=("индекс", "процент", "рублей", "место в рейтинге"),
        impact=(
            "доходы и цены",
            "доступность услуг",
            "жильё и коммунальные платежи",
            "здравоохранение и образование",
        ),
        questions=(
            "Кто считал показатель и по какой методике?",
            "За какой период данные?",
            "Сравнение с чем: с прошлым годом или с другими странами?",
        ),
        risk=2,
    ),
}

#: Профиль для темы, которую не удалось определить.
DEFAULT_PROFILE = TopicProfile(
    key="unknown",
    title="Тема не определена",
    sources=(),
    evidence="agency",
    signals=(),
    numbers=("дата", "число", "место"),
    impact=(
        "решения, которые вы примете по этому сообщению",
        "доверие к источнику",
    ),
    questions=(
        "Кто первоисточник утверждения?",
        "Совпадают ли дата, место и числа?",
        "Есть ли подтверждение в двух независимых источниках?",
    ),
    risk=1,
)


def for_key(key: Optional[str]) -> TopicProfile:
    """Профиль по ключу темы. Неизвестная тема — общий профиль."""
    return PROFILES.get((key or "").strip().lower(), DEFAULT_PROFILE)


def signals_for(key: Optional[str], available: Optional[list[str]] = None) -> list[str]:
    """Сигналы, которые имеют смысл в этой теме.

    `available` — что реально зарегистрировано в системе; если задан,
    результат пересекается с ним, чтобы не просить несуществующий сигнал.
    """
    profile = for_key(key)
    wanted = list(profile.signals) or list(available or [])
    if available is None:
        return wanted
    known = set(available)
    return [s for s in wanted if s in known]


def describe(text: str) -> dict[str, Any]:
    """Профиль по тексту: тема, чем проверять, на что влияет."""
    try:
        from .tags import classify

        match = classify(text)
        key = match.tag.key
        title = match.tag.title
        confident = match.is_confident
    except Exception:
        key, title, confident = "unknown", DEFAULT_PROFILE.title, False

    profile = for_key(key)
    out = profile.as_dict()
    out["detected_title"] = title
    out["confident"] = confident
    return out
