import { useEffect, useState } from 'react';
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

export function LiveNews() {
  const [items, setItems] = useState<LiveNewsItem[] | null>(null);

  useEffect(() => {
    let alive = true;
    getAutopilotLatest(6)
      .then((res) => {
        if (alive) setItems(res.items);
      })
      .catch(() => {
        if (alive) setItems([]);
      });
    return () => {
      alive = false;
    };
  }, []);

  if (!items || items.length === 0) return null;

  return (
    <section className="live" aria-labelledby="live-title">
      <div className="live__head">
        <h2 className="live__title" id="live-title">
          Сейчас в ленте
        </h2>
        <span className="live__note">
          собрано автопилотом с живых источников
        </span>
      </div>

      <ul className="live__list">
        {items.map((item) => (
          <li className="live__item" key={item.id}>
            <div className="live__row">
              <span className="live__source">{sourceName(item)}</span>
              <span className={`tag tag--${STATUS_TONE[item.status]}`}>
                {STATUS_LABEL[item.status]}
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
