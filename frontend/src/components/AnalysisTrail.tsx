import type { AutopilotAnalysis } from '../types';

/**
 * Цепочка проверки: как автопилот пришёл к метке.
 *
 * Не «модель сказала», а шаги: что проверили, что нашли, где остановились,
 * чем самопроверка подтвердила метку и какие данные её перевернут.
 * Свёрнуто по умолчанию — карточка не должна занимать экран.
 */
export function AnalysisTrail({ analysis }: { analysis: AutopilotAnalysis }) {
  const steps = analysis.steps ?? [];
  if (!steps.length) return null;

  return (
    <details className="trail">
      <summary className="trail__summary">
        Как проверяли
        <span className="trail__count">{steps.length} шагов</span>
      </summary>

      <ol className="trail__steps">
        {steps.map((step) => (
          <li key={step.key} className={`trail__step trail__step--${step.tone}`}>
            <span className="trail__title">{step.title}</span>
            <p className="trail__detail">{step.detail}</p>
            <span className="trail__outcome">{step.outcome}</span>
          </li>
        ))}
      </ol>

      {analysis.self_check && (
        <p className="trail__check">
          <span className="trail__label">Самопроверка</span>
          {analysis.self_check}
        </p>
      )}

      {analysis.counterfactual?.length > 0 && (
        <div className="trail__counter">
          <span className="trail__label">Что изменило бы вердикт</span>
          <ul>
            {analysis.counterfactual.map((line) => (
              <li key={line}>{line}</li>
            ))}
          </ul>
        </div>
      )}
    </details>
  );
}
