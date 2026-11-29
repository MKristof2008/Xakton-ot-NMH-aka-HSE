import type { SVGProps } from 'react';

/**
 * Талисман «Ревизора» — Ревизорчик.
 *
 * Это ожившая лакмусовая полоска: тот же образ, что в знаке продукта.
 * Бумажка, опущенная в кислоту, — метафора проверки: сухая часть белая,
 * пропитанная меняет цвет. У персонажа есть глаза и брови, поэтому он
 * умеет реагировать на вердикт.
 *
 * Три состояния:
 *   idle      — моргает и тихо покачивается;
 *   happy     — «правда»: глаза-дуги, подскок;
 *   skeptical — «фейк»: прищур, бровь поднята.
 *
 * Цвета зашиты намеренно: персонаж должен выглядеть одинаково на тёмной
 * сцене, на белой карточке и в печати.
 */

export type MascotMood = 'idle' | 'happy' | 'skeptical';

interface Props extends SVGProps<SVGSVGElement> {
  mood?: MascotMood;
  /** Высота в пикселях; ширина считается по пропорции 3:4. */
  size?: number;
}

export function Mascot({ mood = 'idle', size = 96, ...rest }: Props) {
  const width = (size * 3) / 4;

  return (
    <svg
      viewBox="0 0 96 128"
      width={width}
      height={size}
      role="img"
      aria-label={
        mood === 'happy'
          ? 'Ревизорчик доволен: правда'
          : mood === 'skeptical'
            ? 'Ревизорчик сомневается: похоже на фейк'
            : 'Ревизорчик, талисман Ревизора'
      }
      focusable="false"
      className={`mascot mascot--${mood}`}
      {...rest}
    >
      <defs>
        <linearGradient id="mascot-acid" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffd94a" />
          <stop offset=".5" stopColor="#f5822a" />
          <stop offset="1" stopColor="#c81e2b" />
        </linearGradient>
        <clipPath id="mascot-strip">
          <rect x="20" y="10" width="56" height="104" rx="16" />
        </clipPath>
      </defs>

      {/* тень под ногами */}
      <ellipse
        className="mascot__shadow"
        cx="48" cy="120" rx="26" ry="5"
        fill="#000" opacity=".16"
      />

      <g className="mascot__body">
        {/* сухая часть бумажки */}
        <rect x="20" y="10" width="56" height="104" rx="16" fill="#f5f1e6" />

        {/* пропитанная кислотой часть с волнистым краем */}
        <g clipPath="url(#mascot-strip)">
          <path
            className="mascot__acid"
            d="M20 52q7-6 14 0t14 0 14 0 14 0V114H20Z"
            fill="url(#mascot-acid)"
          />
        </g>

        {/* контур */}
        <rect
          x="20" y="10" width="56" height="104" rx="16"
          fill="none" stroke="#0a1a33" strokeOpacity=".35" strokeWidth="2"
        />
        {/* блик на мениске */}
        <path
          d="M20 52q7-6 14 0t14 0 14 0 14 0"
          fill="none" stroke="#fff" strokeOpacity=".9" strokeWidth="2.2"
          strokeLinecap="round"
        />

        {/* глаза */}
        <g className="mascot__eyes" fill="#1d1d1f">
          {mood === 'happy' ? (
            <>
              <path d="M33 46q6-8 12 0" fill="none" stroke="#1d1d1f"
                    strokeWidth="3.4" strokeLinecap="round" />
              <path d="M51 46q6-8 12 0" fill="none" stroke="#1d1d1f"
                    strokeWidth="3.4" strokeLinecap="round" />
            </>
          ) : mood === 'skeptical' ? (
            <>
              <ellipse cx="39" cy="46" rx="4.2" ry="2.8" />
              <ellipse cx="57" cy="46" rx="4.2" ry="2.8" />
              <path d="M50 35l13 4" stroke="#1d1d1f" strokeWidth="2.6"
                    strokeLinecap="round" />
            </>
          ) : (
            <>
              <ellipse className="mascot__eye" cx="39" cy="45" rx="5" ry="6" />
              <ellipse className="mascot__eye" cx="57" cy="45" rx="5" ry="6" />
              <circle cx="41" cy="43" r="1.6" fill="#fff" opacity=".9" />
              <circle cx="59" cy="43" r="1.6" fill="#fff" opacity=".9" />
            </>
          )}
        </g>

        {/* рот */}
        {mood === 'happy' ? (
          <path d="M39 61q9 9 18 0" fill="none" stroke="#1d1d1f"
                strokeWidth="3" strokeLinecap="round" />
        ) : mood === 'skeptical' ? (
          <path d="M41 63h14" fill="none" stroke="#1d1d1f"
                strokeWidth="3" strokeLinecap="round" />
        ) : (
          <path d="M42 62q6 4 12 0" fill="none" stroke="#1d1d1f"
                strokeWidth="2.8" strokeLinecap="round" opacity=".75" />
        )}

        {/* румянец в радости — тёплый, в тон полоске */}
        {mood === 'happy' && (
          <g fill="#e8563f" opacity=".26">
            <ellipse cx="31" cy="56" rx="4" ry="2.6" />
            <ellipse cx="65" cy="56" rx="4" ry="2.6" />
          </g>
        )}
      </g>
    </svg>
  );
}
