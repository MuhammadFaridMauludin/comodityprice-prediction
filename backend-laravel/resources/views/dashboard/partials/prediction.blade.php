{{-- Kartu prediksi 30 hari. Butuh: $prediction (commodity, price, change, series, items, target_date) --}}
@php
    $items = $prediction['items'] ?? [];
    $series = $prediction['series'] ?? [];
    $min = !empty($series) ? min($series) : 0;
    $max = !empty($series) ? max($series) : 1;
    $range = max($max - $min, 1);
    $change = $prediction['change'];
@endphp

<section class="card prediction dash__prediction">
    <p class="prediction__label">Prediksi 30 hari · {{ $prediction['commodity'] }}{{ isset($wilayahName) ? ' · ' . $wilayahName : '' }}</p>

    <div class="prediction__price">
        <strong>Rp {{ number_format($prediction['price'], 0, ',', '.') }}</strong>
        <span class="pill {{ $change >= 0 ? 'pill--up' : 'pill--down' }}">
            {{ $change >= 0 ? '▲' : '▼' }} {{ number_format(abs($change), 1, ',', '.') }}%
        </span>
    </div>

    @if (!empty($prediction['target_date']))
        <p class="prediction__target-date">
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <rect x="3" y="4" width="18" height="18" rx="2" ry="2"></rect>
                <line x1="16" y1="2" x2="16" y2="6"></line>
                <line x1="8" y1="2" x2="8" y2="6"></line>
                <line x1="3" y1="10" x2="21" y2="10"></line>
            </svg>
            <span>Target H+30: <strong>{{ $prediction['target_date'] }}</strong></span>
        </p>
    @endif

    <div class="prediction__bars" role="img" aria-label="Grafik batang prediksi 30 hari">
        <div class="prediction-tooltip" aria-hidden="true">
            <div class="prediction-tooltip__date">-</div>
            <div class="prediction-tooltip__price">-</div>
        </div>
        @foreach ($items as $item)
            @php
                $v = $item['price'];
                $i = $item['day'] - 1;
                $isHot = $item['day'] >= count($items) - 1;
            @endphp
            <span class="{{ $isHot ? 'is-hot' : '' }}"
                style="--h: {{ 25 + (($v - $min) / $range) * 75 }}%; --o: {{ 0.35 + ($i / max(count($items), 1)) * 0.65 }}"
                data-day="{{ $item['day'] }}"
                data-date="{{ $item['formatted'] }}"
                data-price="Rp {{ number_format($v, 0, ',', '.') }}"></span>
        @endforeach
    </div>
</section>
