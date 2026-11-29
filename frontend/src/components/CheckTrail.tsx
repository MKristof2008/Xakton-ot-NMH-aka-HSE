import type { CheckResponse, ClaimFinding } from '../types';

/**
 * «Как проверяли» — след проверки для подписки.
 *
 * Отвечает на вопрос, который задаёт главред: почему этой проверке можно
 * верить. Показывает не общие слова, а факты: какие шаги отработали,
 * где искали, что нашли, сколько заняло. Всё берётся из ответа пайплайна —
 * ничего не досочиняется на клиенте.
 */

interface Props {
  result: CheckResponse;
}

/** Шаг проверки: что делали, что получилось. */
interface Step {
  key: string;
  title: string;
  detail: string;
  tone: 'ok' | 'warn' | 'fog';
}

const STATUS_RU: Record<string, string> = {
  supported: 'подтверждено',
  contradicted: 'опровергнуто',
  context: 'нужен контекст',
  insufficient: 'данных нет',
};

function buildSteps(result: CheckResponse): Step[] {
  const claims = result.claims ?? [];
  const signals = result.signals ?? [];
  const steps: Step[] = [];

  // 1. Разбор сообщения на утверждения
  if (claims.length > 0) {
    const supported = claims.filter((c) => c.status === 'supported').length;
    const refuted = claims.filter((c) => c.status === 'contradicted').length;
    const unknown = claims.length - supported - refuted;
    steps.push({
      key: 'split',
      title: 'Разбили сообщение на утверждения',
      detail:
        `Найдено ${claims.length} проверяемых ` +
        `${claims.length === 1 ? 'утверждение' : 'утверждения'}: ` +
        `${supported} подтверждено, ${refuted} опровергнуто` +
        (unknown > 0 ? `, ${unknown} без ответа` : ''),
      tone: refuted > 0 ? 'ok' : unknown > 0 ? 'warn' : 'ok',
    });
  }

  // 2. Где искали
  if (typeof result.sources_used === 'number') {
    steps.push({
      key: 'sources',
      title: 'Искали подтверждение в источниках',
      detail:
        result.sources_used > 0
          ? `Проверено ${result.sources_used} ` +
            `${result.sources_used === 1 ? 'источник' : 'источников'}: курируемая база фактов и доверенные сайты`
          : 'Подходящих источников не нашлось — вердикт держится только на базе знаний',
      tone: result.sources_used > 0 ? 'ok' : 'warn',
    });
  }

  // 3. Цитаты: сколько дословных и у скольких есть ссылка
  const withQuote = claims.filter((c) => c.quote && c.quote.length > 0);
  const withLink = claims.filter((c) => c.source_url && c.source_url.length > 0);
  if (claims.length > 0) {
    steps.push({
      key: 'quotes',
      title: 'Сверили цитаты с текстом источника',
      detail:
        withQuote.length > 0
          ? `${withQuote.length} из ${claims.length} с дословной цитатой, ` +
            `${withLink.length} со ссылкой на первоисточник. Цитаты проверяет код, а не модель`
          : 'Дословных цитат нет: подтверждать нечем, поэтому статус понижен',
      tone: withQuote.length > 0 ? 'ok' : 'warn',
    });
  }

  // 4. Что сработало из сигналов
  const working = signals.filter((s) => s.verdict && s.verdict !== 'unavailable');
  if (signals.length > 0) {
    const names = working
      .slice(0, 4)
      .map((s) => s.name || s.id)
      .join(', ');
    steps.push({
      key: 'signals',
      title: 'Собрали независимые сигналы',
      detail:
        `${working.length} из ${signals.length} отработали` +
        (names ? `: ${names}` : '') +
        '. Каждый сигнал имеет свою надёжность — слабый не перевешивает сильный',
      tone: working.length > 0 ? 'ok' : 'fog',
    });
  }

  // 5. Правила темы
  if (result.tag?.title) {
    steps.push({
      key: 'rules',
      title: `Применили правила темы «${result.tag.title}»`,
      detail:
        'Тема определяет, какие числа и даты должны совпасть. ' +
        'Для этой темы проверяются официальный источник и точность формулировок',
      tone: 'ok',
    });
  }

  return steps;
}

function claimLine(claim: ClaimFinding): string {
  const status = STATUS_RU[claim.status] ?? claim.status;
  return `${claim.text.slice(0, 90)} — ${status}`;
}

export function CheckTrail({ result }: Props) {
  const steps = buildSteps(result);
  if (steps.length === 0) return null;

  const claims = result.claims ?? [];

  return (
    <section className="trail" aria-labelledby="trail-title">
      <div className="trail__head">
        <h2 className="trail__title" id="trail-title">
          Как проверяли
        </h2>
        {typeof result.duration_ms === 'number' && result.duration_ms > 0 && (
          <span className="trail__time">
            {result.duration_ms < 1000
              ? `${result.duration_ms} мс`
              : `${(result.duration_ms / 1000).toFixed(1)} с`}
          </span>
        )}
      </div>

      <ol className="trail__steps">
        {steps.map((step, i) => (
          <li className={`trail__step trail__step--${step.tone}`} key={step.key}>
            <span className="trail__num" aria-hidden="true">
              {i + 1}
            </span>
            <div className="trail__body">
              <strong>{step.title}</strong>
              <p>{step.detail}</p>
            </div>
          </li>
        ))}
      </ol>

      {claims.length > 0 && (
        <div className="trail__claims">
          <span className="trail__claims-label">Утверждения по порядку</span>
          <ul>
            {claims.map((c, i) => (
              <li key={i}>
                <span className={`trail__dot trail__dot--${c.status}`} aria-hidden="true" />
                {claimLine(c)}
              </li>
            ))}
          </ul>
        </div>
      )}

      {result.limits && result.limits.length > 0 && (
        <div className="trail__limits">
          <span className="trail__claims-label">Границы проверки</span>
          <ul>
            {result.limits.map((l, i) => (
              <li key={i}>{l}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
