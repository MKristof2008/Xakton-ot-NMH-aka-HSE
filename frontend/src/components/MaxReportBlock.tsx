import { useEffect, useState } from 'react';
import { getMaxReport } from '../api/client';
import type { MaxReport, MaxSource } from '../types';

/**
 * Разбор тарифа «Макс»: что именно проверили и почему.
 *
 * Показывает то, чего нет в «Плюсе»: вклад каждого источника, таблицу
 * утверждений, график активности и сверку с живой биржей. Всё считается
 * на бэкенде из сохранённой проверки — клиент только рисует.
 */

const KIND_LABEL: Record<MaxSource['kind'], string> = {
  trusted: 'доверенный',
  satire: 'сатира',
  other: 'прочий',
  knowledge_base: 'база знаний',
};

const ROLE_TONE: Record<string, string> = {
  'подтверждает': 'ok',
  'опровергает': 'bad',
  'уточняет': 'fog',
  'молчит': 'faint',
};

interface Props {
  checkId: string;
}

export function MaxReportBlock({ checkId }: Props) {
  const [report, setReport] = useState<MaxReport | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    getMaxReport(checkId, 14)
      .then((res) => {
        if (alive) setReport(res);
      })
      .catch(() => {
        if (alive) setError('Разбор не загрузился.');
      });
    return () => {
      alive = false;
    };
  }, [checkId]);

  if (error) {
    return <p className="max__note">{error}</p>;
  }
  if (!report) {
    return <p className="max__note">Собираем разбор…</p>;
  }

  return (
    <div className="max">
      <section className="max__block">
        <h3 className="max__title">По источникам</h3>
        <p className="max__lead">
          Кто именно повлиял на вердикт: доверенные издания, база знаний
          и всё, что не попало в них.
        </p>
        {report.sources.length === 0 ? (
          <p className="max__note">Источников в этой проверке нет.</p>
        ) : (
          <ul className="max__sources">
            {report.sources.map((src) => (
              <li className="max__source" key={src.domain}>
                <div className="max__source-main">
                  <span className="max__source-name">
                    {src.title || src.domain}
                  </span>
                  <span className={`max__role max__role--${ROLE_TONE[src.role] ?? 'faint'}`}>
                    {src.role}
                  </span>
                </div>
                <div className="max__source-meta">
                  <span className={`max__kind max__kind--${src.kind}`}>
                    {KIND_LABEL[src.kind]}
                  </span>
                  <span>{src.claims} утв.</span>
                  <span>{src.quotes} цитат</span>
                  {src.url && (
                    <a href={src.url} target="_blank" rel="noreferrer">
                      открыть ↗
                    </a>
                  )}
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {report.claims.length > 0 && (
        <section className="max__block">
          <h3 className="max__title">Утверждения по порядку</h3>
          <ol className="max__claims">
            {report.claims.map((c, i) => (
              <li key={i} className={`max__claim max__claim--${c.status}`}>
                <div className="max__claim-top">
                  <span className="max__claim-num">{i + 1}</span>
                  <span className="max__claim-text">{c.text}</span>
                </div>
                {c.quote && <p className="max__claim-quote">«{c.quote}»</p>}
                {c.explanation && (
                  <p className="max__claim-exp">{c.explanation}</p>
                )}
                {c.action && (
                  <p className="max__claim-action">
                    <span>Что делать</span>
                    {c.action}
                  </p>
                )}
              </li>
            ))}
          </ol>
        </section>
      )}
    </div>
  );
}

