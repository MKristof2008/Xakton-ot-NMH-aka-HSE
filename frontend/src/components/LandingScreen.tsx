import { useEffect, useState } from 'react';
import { getAutopilotRecent, getAutopilotStats } from '../api/client';
import type { AutopilotAnalysis, AutopilotItem, AutopilotStats } from '../types';

/**
 * Лендинг: первое, что видит человек.
 *
 * Задача страницы — за десять секунд показать три вещи: что проверяем,
 * как выглядит ответ и где доказательство. Поэтому в герое не картинка,
 * а настоящий вердикт автопилота с цепочкой проверки из базы.
 *
 * Ни одна цифра здесь не придумана: счётчики приходят из /api/autopilot/*,
 * шаги — из autopilot/algorithm.py.
 */

const STEPS = [
  {
    n: '01',
    title: 'Можно ли проверять',
    text: 'Вопрос, болтовня, мнение или чужой язык получают отказ с подсказкой, что прислать вместо.',
  },
  {
    n: '02',
    title: 'О чём это',
    text: 'Тема задаёт, где искать: деньги и банки сверяем с документами ЦБ, санкции — с реестрами.',
  },
  {
    n: '03',
    title: 'Что нашлось',
    text: 'Сколько источников подтянулось и есть ли среди них опровержение фактчекеров.',
  },
  {
    n: '04',
    title: 'Что говорят источники',
    text: 'Каждое утверждение сверяется с текстом источника. Цитату проверяет код, а не модель.',
  },
  {
    n: '05',
    title: 'Самопроверка',
    text: 'Следует ли метка из улик. Нет цитат — «фейк» понижается до «неясно», и никак иначе.',
  },
  {
    n: '06',
    title: 'Что изменило бы мнение',
    text: 'Прямой ответ, какие данные перевернут вердикт. Это и есть честность, а не отговорка.',
  },
];

const LIMITS = [
  'База фактов пока на 21 тему. Чего в ней нет — получает «неясно», а не догадку.',
  'Скриншоты читаются только при установленном OCR. Без него честно молчим.',
  'Умная проверка утверждений требует ключа модели. Без ключа работает детерминированная часть.',
  'Оплата в демо — симулятор. Реального списания нет.',
];

const TONE: Record<string, string> = {
  fake: 'bad',
  real: 'ok',
  uncertain: 'fog',
  not_checkable: 'fog',
};

const LABEL: Record<string, string> = {
  fake: 'Фейк',
  real: 'Правда',
  uncertain: 'Неясно',
  not_checkable: 'Не проверяем',
};

/** Итог шага человеческими словами: в базе он лежит кодом. */
const OUTCOME: Record<string, string> = {
  ok: 'готово',
  warn: 'мало данных',
  bad: 'против метки',
  stop: 'остановлено',
  none: 'нет основания',
  fake: 'фейк',
  real: 'правда',
  uncertain: 'неясно',
  not_checkable: 'не проверяем',
};

export function LandingScreen({ onGo }: { onGo: (tab: 'check' | 'plans' | 'feed') => void }) {
  const [stats, setStats] = useState<AutopilotStats | null>(null);
  const [sample, setSample] = useState<AutopilotItem | null>(null);

  useEffect(() => {
    let alive = true;
    getAutopilotStats()
      .then((s) => alive && setStats(s))
      .catch(() => undefined);
    getAutopilotRecent(20)
      .then((r) => {
        if (!alive) return;
        // Для примера берём материал с полной цепочкой и спокойной темой:
        // карточка показывает работу системы, а не громкий заголовок.
        setSample(pickSample(r.items));
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);

  const total = stats?.items_total ?? 0;

  return (
    <div className="lp">
      {/* ---------------------------------------------------------- герой */}
      <section className="lp-hero">
        <div className="lp-wrap lp-hero__grid">
          <div className="lp-hero__copy">
            <p className="lp-kicker">
              <span className="lp-dot" aria-hidden="true" />
              Фактчекинг с проверяемой цитатой
            </p>
            <h1 className="lp-h1">
              Ревизор: фейк
              <br />
              или правда
              <br />
              <span className="lp-h1__mark">по цитате.</span>
            </h1>
            <p className="lp-lead">
              Вставьте сообщение или ссылку. Система найдёт первоисточник,
              сверит каждое утверждение и покажет, на какой фразе держится вердикт.
            </p>
            <div className="lp-actions">
              <button type="button" className="lp-btn lp-btn--solid" onClick={() => onGo('check')}>
                Проверить сообщение
              </button>
              <button type="button" className="lp-btn lp-btn--ghost" onClick={() => onGo('plans')}>
                Тарифы
              </button>
            </div>
            <dl className="lp-facts">
              <div>
                <dt>материалов собрано</dt>
                <dd>{total.toLocaleString('ru-RU')}</dd>
              </div>
              <div>
                <dt>эталонный набор</dt>
                <dd>28/28</dd>
              </div>
              <div>
                <dt>шагов проверки</dt>
                <dd>6</dd>
              </div>
            </dl>
          </div>

          <div className="lp-hero__aside">{sample ? <Dossier item={sample} /> : <DossierSkeleton />}</div>
        </div>
      </section>

      {/* ------------------------------------------------- как проверяем */}
      <section className="lp-section" id="how">
        <div className="lp-wrap">
          <header className="lp-head">
            <h2 className="lp-h2">Шесть шагов, которые видит человек</h2>
            <p className="lp-sub">
              Всё, кроме сверки с источниками, считает код. Поэтому один материал
              даёт один и тот же ответ между прогонами.
            </p>
          </header>

          <ol className="lp-steps">
            {STEPS.map((s) => (
              <li className="lp-step" key={s.n}>
                <span className="lp-step__n">{s.n}</span>
                <h3 className="lp-step__t">{s.title}</h3>
                <p className="lp-step__d">{s.text}</p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      {/* ------------------------------------------------ вердикт и правила */}
      <section className="lp-section lp-section--paper">
        <div className="lp-wrap">
          <header className="lp-head">
            <h2 className="lp-h2">Метка держится на правиле, а не на уверенности</h2>
            <p className="lp-sub">
              Модель может ошибиться. Правило ниже — нет: оно записано в коде
              и проверяется тестами.
            </p>
          </header>

          <div className="lp-rules">
            <article className="lp-rule lp-rule--bad">
              <h3 className="lp-rule__t">«Фейк»</h3>
              <p className="lp-rule__d">
                Держится, если найдено опровержение фактчекеров или утверждение
                опровергнуто дословной цитатой. Без этого метка понижается до «неясно».
              </p>
              <p className="lp-rule__foot">Стиль текста без источников даёт максимум 55%.</p>
            </article>

            <article className="lp-rule lp-rule--ok">
              <h3 className="lp-rule__t">«Правда»</h3>
              <p className="lp-rule__d">
                Держится, если утверждение подтверждено дословной цитатой
                и подтверждение пришло из двух независимых доверенных доменов.
              </p>
              <p className="lp-rule__foot">Один источник может быть пресс-релизом о самом себе.</p>
            </article>

            <article className="lp-rule lp-rule--fog">
              <h3 className="lp-rule__t">«Неясно»</h3>
              <p className="lp-rule__d">
                Честный ответ, когда данных не хватило. В карточке всегда написано,
                что именно перевернуло бы вердикт.
              </p>
              <p className="lp-rule__foot">Это не ошибка системы, а её состояние.</p>
            </article>
          </div>
        </div>
      </section>

      {/* ------------------------------------------------- против чат-бота */}
      <section className="lp-section">
        <div className="lp-wrap lp-vs">
          <header className="lp-head lp-head--left">
            <h2 className="lp-h2">Чем отличается от вопроса чат-боту</h2>
            <p className="lp-sub">
              Чат-бот отвечает правдоподобно. Здесь ответ можно проверить —
              вплоть до фразы в источнике.
            </p>
          </header>

          <div className="lp-table" role="table" aria-label="Сравнение с чат-ботом">
            <div className="lp-table__row lp-table__row--head" role="row">
              <span role="columnheader">Что сравниваем</span>
              <span role="columnheader">Чат-бот</span>
              <span role="columnheader">Ревизор</span>
            </div>
            {[
              ['Откуда ответ', 'Из памяти модели', 'Из текста источника'],
              ['Ссылка на источник', 'Может выдумать', 'Проверена кодом'],
              ['Когда данных нет', 'Догадается', 'Скажет «неясно»'],
              ['Один и тот же текст', 'Ответ может меняться', 'Одинаковый результат'],
              ['Обучение', 'Раз в полгода', 'На каждом подтверждённом случае'],
            ].map(([what, bot, us]) => (
              <div className="lp-table__row" role="row" key={what}>
                <span role="cell" className="lp-table__what">{what}</span>
                <span role="cell" className="lp-table__bot">{bot}</span>
                <span role="cell" className="lp-table__us">{us}</span>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* --------------------------------------------------------- тарифы */}
      <section className="lp-section lp-section--paper" id="price">
        <div className="lp-wrap">
          <header className="lp-head">
            <h2 className="lp-h2">Вердикт бесплатно. Платно — разбор</h2>
            <p className="lp-sub">
              Качество ответа не зависит от оплаты. Подписка открывает объяснение:
              утверждения, цитаты и готовый текст для пересылки.
            </p>
          </header>

          <div className="lp-plans">
            <article className="lp-plan">
              <h3 className="lp-plan__n">База</h3>
              <p className="lp-plan__price">0 ₽</p>
              <p className="lp-plan__d">10 проверок в день, вердикт и тема сообщения.</p>
            </article>
            <article className="lp-plan lp-plan--pick">
              <h3 className="lp-plan__n">Плюс</h3>
              <p className="lp-plan__price">300 ₽<span>/мес</span></p>
              <p className="lp-plan__d">Без лимита, рубрика, цитаты и «что делать».</p>
            </article>
            <article className="lp-plan">
              <h3 className="lp-plan__n">Макс</h3>
              <p className="lp-plan__price">5 000 ₽<span>/мес</span></p>
              <p className="lp-plan__d">Всё из «Плюса», готовый текст для пересылки и API.</p>
            </article>
          </div>

          <div className="lp-actions lp-actions--center">
            <button type="button" className="lp-btn lp-btn--solid" onClick={() => onGo('check')}>
              Проверить сообщение
            </button>
            <button type="button" className="lp-btn lp-btn--ghost" onClick={() => onGo('plans')}>
              Сравнить тарифы
            </button>
          </div>
        </div>
      </section>

      {/* --------------------------------------------------- честные границы */}
      <section className="lp-section">
        <div className="lp-wrap">
          <header className="lp-head lp-head--left">
            <h2 className="lp-h2">Чего мы не делаем</h2>
            <p className="lp-sub">
              Границы продукта названы прямо, потому что молчание о них —
              это и есть та самая недостоверность.
            </p>
          </header>

          <ul className="lp-limits">
            {LIMITS.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      </section>

      {/* ---------------------------------------------------------- финал */}
      <section className="lp-close">
        <div className="lp-wrap lp-close__inner">
          <h2 className="lp-close__t">Проверьте первое сообщение за минуту</h2>
          <p className="lp-close__d">
            Вставьте текст из чата, поста или пришлите ссылку. Если данных не хватит,
            вы получите «неясно» — и список того, что изменило бы ответ.
          </p>
          <div className="lp-actions lp-actions--center">
            <button type="button" className="lp-btn lp-btn--solid" onClick={() => onGo('check')}>
              Проверить сообщение
            </button>
          </div>
        </div>
      </section>
    </div>
  );
}

/** Пример для героя: спокойная тема, полная цепочка, без мессенджеров. */
const UNSAFE = /убил|застрел|погиб|смерт|изнасил|теракт|войн|ранен|труп|самоуб/i;

function pickSample(items: AutopilotItem[]): AutopilotItem | null {
  const ok = items.filter(
    (i) =>
      !i.source_id.startsWith('tg') &&
      !UNSAFE.test(`${i.title} ${i.excerpt}`) &&
      (i.title || '').length >= 25 &&
      (i.analysis?.steps.length ?? 0) >= 5,
  );
  return ok.sort((a, b) => (b.analysis?.steps.length ?? 0) - (a.analysis?.steps.length ?? 0))[0] ?? null;
}
function Dossier({ item }: { item: AutopilotItem }) {
  const analysis: AutopilotAnalysis | null = item.analysis ?? null;
  const steps = (analysis?.steps ?? []).slice(0, 4);

  return (
    <article className="lp-dossier">
      <header className="lp-dossier__head">
        <span className={`lp-tag lp-tag--${TONE[item.label] ?? 'fog'}`}>
          {LABEL[item.label] ?? item.label}
        </span>
        <span className="lp-dossier__src">
          живой пример · {item.source_name || item.source_id}
        </span>
      </header>

      <p className="lp-dossier__claim">{item.title || item.excerpt}</p>

      {steps.length > 0 ? (
        <ol className="lp-dossier__steps">
          {steps.map((s) => (
            <li key={s.key} className={`lp-dstep lp-dstep--${s.tone}`}>
              <span className="lp-dstep__t">{s.title}</span>
              <span className="lp-dstep__o">{OUTCOME[s.outcome] ?? s.outcome}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="lp-dossier__note">{item.label_reason || 'Материал в очереди на проверку.'}</p>
      )}

      {analysis?.self_check && <p className="lp-dossier__check">{analysis.self_check}</p>}
    </article>
  );
}

function DossierSkeleton() {
  return (
    <article className="lp-dossier lp-dossier--skeleton" aria-hidden="true">
      <span className="lp-sk lp-sk--tag" />
      <span className="lp-sk lp-sk--line" />
      <span className="lp-sk lp-sk--line" />
      <span className="lp-sk lp-sk--line lp-sk--short" />
      <span className="lp-sk lp-sk--line" />
    </article>
  );
}