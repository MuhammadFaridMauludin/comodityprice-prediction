@props([
    'title' => 'Analisis Pasar Hari Ini',
    'text' => null,
    'empty' => 'Analisis pasar sedang diproses oleh sistem kecerdasan buatan. Silakan cek kembali beberapa saat lagi.',
])

@php
    // Bersihkan sisa markdown dari Gemini (**tebal**, `kode`, heading #)
    $clean = filled($text) ? trim(preg_replace(['/^#+\s*/m', '/\*\*|__|`/'], '', $text)) : null;
@endphp

<section {{ $attributes->class(['insight', 'is-empty' => blank($clean)]) }}>
    <div class="insight__icon" aria-hidden="true">
        <svg xmlns="http://www.w3.org/2000/svg" width="22" height="22" viewBox="0 0 24 24" fill="none"
            stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 12h1m8 -9v1m8 8h1m-15.4 -6.4l.7 .7m12.1 -.7l-.7 .7" />
            <path d="M9 16a5 5 0 1 1 6 0a3.5 3.5 0 0 0 -1 3a2 2 0 0 1 -4 0a3.5 3.5 0 0 0 -1 -3" />
            <path d="M9.7 17h4.6" />
        </svg>
    </div>

    <div class="insight__body">
        <div class="insight__head">
            <h3 class="insight__title">{{ $title }}</h3>
            <span class="insight__tag">{{ blank($clean) ? 'Memproses' : 'AI' }}</span>
        </div>
        <p class="insight__text">{!! nl2br(e($clean ?? $empty)) !!}</p>
    </div>
</section>

@once
    <style>
        .insight {
            display: flex;
            align-items: flex-start;
            gap: 16px;
            margin: 20px 0 24px;
            padding: 20px 24px;
            background: var(--card-bg, rgba(255, 255, 255, .62));
            border: 1px solid var(--card-border, rgba(255, 255, 255, .9));
            border-radius: var(--card-radius, 28px);
            box-shadow: var(--card-shadow, 0 10px 30px rgba(21, 128, 61, .08));
            backdrop-filter: blur(10px);
        }

        .insight__icon {
            flex: none;
            display: grid;
            place-items: center;
            width: 44px;
            height: 44px;
            border-radius: 14px;
            color: #fff;
            background: var(--primary, #15803d);
            box-shadow: 0 6px 16px rgba(21, 128, 61, .28);
        }

        .insight__body {
            flex: 1;
            min-width: 0;
        }

        .insight__head {
            display: flex;
            align-items: center;
            gap: 10px;
            margin-bottom: 6px;
        }

        .insight__title {
            margin: 0;
            font-size: 1.05rem;
            font-weight: 700;
            color: var(--text, #0f172a);
        }

        .insight__tag {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: .72rem;
            font-weight: 600;
            letter-spacing: .04em;
            color: var(--primary, #15803d);
            background: rgba(21, 128, 61, .1);
        }

        .insight__text {
            margin: 0;
            font-size: .95rem;
            line-height: 1.7;
            text-align: left;
            color: var(--muted, #475569);
        }

        .insight.is-empty .insight__tag::before {
            content: "";
            width: 6px;
            height: 6px;
            border-radius: 50%;
            background: currentColor;
            animation: insight-pulse 1.2s ease-in-out infinite;
        }

        @keyframes insight-pulse {

            0%,
            100% {
                opacity: .25;
            }

            50% {
                opacity: 1;
            }
        }

        @media (max-width: 640px) {
            .insight {
                padding: 16px;
                gap: 12px;
                border-radius: 22px;
            }

            .insight__icon {
                width: 38px;
                height: 38px;
                border-radius: 12px;
            }
        }

        @media (prefers-reduced-motion: reduce) {
            .insight.is-empty .insight__tag::before {
                animation: none;
            }
        }
    </style>
@endonce
