import { useCallback, useEffect, useState } from 'react';
import { getQueue, labelItem, verifyItem } from '../api/client';
import type { QueueItem } from '../types';

/**
 * Очередь проверки: материалы, которым автопилот ещё не поставил метку.
 *
 * Два пути: нажать «Проверить» — материал прогоняется через пайплайн
 * (LLM, если ключ есть, иначе детерминированные сигналы), или поставить
 * метку вручную. Ручная метка — самый ценный сигнал для обучения:
 * она идёт в корпус с полным весом и автопилот её не перетирает.
 *
 * Блок виден только тем, у кого есть право разметки: сервер отвечает 403
 * на «Базе», и блок тогда просто не показывается.
 */
interface Props {
  /** Можно ли размечать: тариф «Плюс» или «Макс». */
  canEdit: boolean;
}

type Busy = { id: number; action: 'verify' | 'label' } | null;

export function VerificationQueue({ canEdit }: Props) {
  const [items, setItems] = useState<QueueItem[] | null>(null);
  const [total, setTotal] = useState(0);
  const [busy, setBusy] = useState<Busy>(null);
  const [error, setError] = useState<string | null>(null);
  const [note, setNote] = useState<Record<number, string>>({});

  const load = useCallback(async () => {
    try {
      const res = await getQueue(12);
      setItems(res.items);
      setTotal(res.total);
      setError(null);
    } catch {
      setItems([]);
      setError(null);
    }
  }, []);

  useEffect(() => {
    if (!canEdit) return;
    void load();
  }, [canEdit, load]);

  if (!canEdit) return null;
  if (items === null) return null;
  if (items.length === 0) {
    return (
      <section className="queue">
        <div className="queue__head">
          <h2 className="queue__title">Очередь проверки</h2>
          <span className="queue__count">пусто</span>
        </div>
        <p className="queue__note">
          Все собранные материалы уже размечены. Автопилот добавит новые
          на следующем цикле.
        </p>
      </section>
    );
  }

  async function runVerify(item: QueueItem) {
    setBusy({ id: item.id, action: 'verify' });
    setError(null);
    try {
      const res = await verifyItem(item.id);
      setItems((prev) => (prev ?? []).filter((i) => i.id !== item.id));
      setTotal((n) => Math.max(0, n - 1));
      if (res.label === 'uncertain') {
        setError(
          `«${item.title.slice(0, 60)}» — не удалось подтвердить: ${res.reason.slice(0, 120)}`,
        );
      }
    } catch {
      setError('Проверка не запустилась. Попробуйте ещё раз.');
    } finally {
      setBusy(null);
    }
  }

  async function runLabel(item: QueueItem, verdict: 'fake' | 'real' | 'uncertain') {
    setBusy({ id: item.id, action: 'label' });
    setError(null);
    try {
      await labelItem(item.id, verdict, note[item.id] ?? '');
      setItems((prev) => (prev ?? []).filter((i) => i.id !== item.id));
      setTotal((n) => Math.max(0, n - 1));
    } catch {
      setError('Метка не сохранилась. Попробуйте ещё раз.');
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="queue" aria-labelledby="queue-title">
      <div className="queue__head">
        <div>
          <h2 className="queue__title" id="queue-title">
            Очередь проверки
          </h2>
          <p className="queue__lead">
            Материалы без метки. Проверить можно автоматически или поставить
            метку самому — ручная метка идёт в обучение с полным весом.
          </p>
        </div>
        <span className="queue__count">{total} в очереди</span>
      </div>

      {error && (
        <p className="queue__error" role="alert">
          {error}
        </p>
      )}

      <ul className="queue__list">
        {items.map((item) => {
          const isBusy = busy?.id === item.id;
          const prob = item.ml_prob ?? item.fake_prob;
          return (
            <li className="queue__item" key={item.id}>
              <div className="queue__item-head">
                <span className="queue__source">
                  {item.source_name || item.source_id}
                </span>
                {prob !== null && prob !== undefined && (
                  <span
                    className={`queue__prob${
                      prob >= 0.65 ? ' is-fake' : prob <= 0.35 ? ' is-real' : ''
                    }`}
                    title="Стилевая оценка нашей модели"
                  >
                    модель: {Math.round(prob * 100)}%
                  </span>
                )}
              </div>

              <p className="queue__text">{item.title || item.excerpt}</p>

              <input
                className="queue__note"
                type="text"
                placeholder="Комментарий к метке (необязательно)"
                value={note[item.id] ?? ''}
                onChange={(e) =>
                  setNote((prev) => ({ ...prev, [item.id]: e.target.value }))
                }
                aria-label="Комментарий к метке"
              />

              <div className="queue__actions">
                <button
                  type="button"
                  className="btn btn--primary btn--small"
                  onClick={() => void runVerify(item)}
                  disabled={isBusy}
                >
                  {isBusy && busy?.action === 'verify' ? 'Проверяем…' : 'Проверить'}
                </button>
                <button
                  type="button"
                  className="btn btn--small queue__btn-fake"
                  onClick={() => void runLabel(item, 'fake')}
                  disabled={isBusy}
                >
                  Это фейк
                </button>
                <button
                  type="button"
                  className="btn btn--small queue__btn-real"
                  onClick={() => void runLabel(item, 'real')}
                  disabled={isBusy}
                >
                  Это правда
                </button>
                <a
                  className="queue__link"
                  href={item.url}
                  target="_blank"
                  rel="noreferrer"
                >
                  Источник ↗
                </a>
              </div>
            </li>
          );
        })}
      </ul>
    </section>
  );
}
