import { useCallback, useEffect, useRef, useState } from 'react';
import { getAutopilotLatest } from '../api/client';
import type { LiveNewsItem } from '../types';

/**
 * Витрина живого потока: последние материалы, которые автопилот собрал
 * с настоящих лент и каналов. Пользователь видит, что система работает
 * на реальных новостях, а не на демо-примерах.
 *
 * Если материала ещё нет — блок честно молчит, а не показывает заглушку.
 */
const SOURCE_LABEL: Record<string, string> = {
  tass: 'ТАСС',
  ria: 'РИА Новости',
  interfax: 'Интерфакс',
  lenta: 'Lenta.ru',
  kommersant: 'Коммерсантъ',
  vedomosti: 'Ведомости',
  cbr: 'Банк России',
  provereno: 'Проверено.Медиа',
  stopfake: 'StopFake',
  snopes: 'Snopes',
  tg_breakingmash: 'Telegram · Breaking Mash',
  tg_bazabazon: 'Telegram · База',
  tg_readovka: 'Telegram · Readovka',
};

const STATUS_LABEL: Record<LiveNewsItem['status'], string> = {
  fake: 'Фейк',
  real: 'Правда',
  uncertain: 'Неясно',
  pending: 'В очереди',
};

const ML_LABEL: Record<NonNullable<LiveNewsItem['ml_verdict']>, string> = {
  fake: 'фейк',
  real: 'правда',
  unclear: 'неясно',
};

const ML_TONE: Record<NonNullable<LiveNewsItem['ml_verdict']>, string> = {
  fake: 'bad',
  real: 'ok',
  unclear: 'fog',
};

const STATUS_TONE: Record<LiveNewsItem['status'], string> = {
  fake: 'bad',
  real: 'ok',
  uncertain: 'fog',
  pending: 'ghost',
};

function sourceName(item: LiveNewsItem): string {
  return SOURCE_LABEL[item.source_id] || item.source_name || item.source_id;
}

function cleanTitle(text: string): string {
  return text.replace(/\s+/g, ' ').trim();
}

/** Как часто обновлять ленту на главной: раз в час. */
const REFRESH_MS = 60 * 60 * 1000;

export function LiveNews() {
  const [items, setItems] = useState<LiveNewsItem[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [updatedAt, setUpdatedAt] = useState<Date | null>(null);
  const alive = useRef(true);

  const load = useCallback(async (manual = false) => {
    if (manual) setBusy(true);
    try {
      const res = await getAutopilotLatest(6);
      if (alive.current) {
        setItems(res.items);
        setUpdatedAt(new Date());
      }
    } catch {
      if (alive.current && items === null) setItems([]);
    } finally {
      if (alive.current && manual) setBusy(false);
    }
  }, [items]);

  useEffect(() => {
    alive.current = true;
    void load();
    // Лента обновляется сама раз в час: автопилот собирает новости
    // в фоне, страница не должна требовать перезагрузки.
    const timer = window.setInterval(() => void load(), REFRESH_MS);
    return () => {
      alive.current = false;
      window.clearInterval(timer);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  if (!items || items.length === 0) return null;

  return (
    <section className="live" aria-labelledby="live-title">
      <div className="live__head">
        <div className="live__heading">
          <h2 className="live__title" id="live-title">
            Сейчас в ленте
          </h2>
          <span className="live__note">
            собрано автопилотом с живых источников
            {updatedAt && ` · обновлено ${updatedAt.toLocaleTimeString('ru-RU', { hour: '2-digit', minute: '2-digit' })}`}
          </span>
        </div>
        <button
          type="button"
          className="live__refresh"
          onClick={() => void load(true)}
          disabled={busy}
          aria-label="Обновить ленту"
        >
          <span className={`live__refresh-icon${busy ? ' is-spinning' : ''}`} aria-hidden="true">
            ↻
          </span>
          {busy ? 'Обновляем' : 'Обновить'}
        </button>
      </div>

      <ul className="live__list">
        {items.map((item) => (
          <li className="live__item" key={item.id}>
            <div className="live__row">
              <span className="live__source">{sourceName(item)}</span>
              <span className="live__tags">
                {item.ml_verdict && (
                  <span
                    className={`tag tag--${ML_TONE[item.ml_verdict]}`}
                    title={`Стилевая оценка нашей модели: ${Math.round((item.ml_prob ?? 0) * 100)}%`}
                  >
                    Модель: {ML_LABEL[item.ml_verdict]}
                  </span>
                )}
                <span className={`tag tag--${STATUS_TONE[item.status]}`}>
                  {STATUS_LABEL[item.status]}
                </span>
              </span>
            </div>
            <p className="live__text">{cleanTitle(item.title || item.excerpt)}</p>
            {item.url && (
              <a
                className="live__link"
                href={item.url}
                target="_blank"
                rel="noreferrer"
              >
                Первоисточник
                <span aria-hidden="true">↗</span>
              </a>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
