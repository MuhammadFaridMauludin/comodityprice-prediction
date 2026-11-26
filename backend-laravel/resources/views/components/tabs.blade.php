@props(['items' => [], 'active' => null, 'route', 'param' => 'tab', 'query' => []])

{{-- Select dropdown untuk pemilihan komoditas --}}
<div class="commodity-select-wrapper">
    <div class="commodity-select-box">
        <select id="commodity-select-{{ $param }}" class="commodity-select"
            onchange="if (this.value) window.location.href = this.value;">
            @foreach ($items as $key => $label)
                @php
                    $url = route($route, array_merge($query, [$param => $key]));
                @endphp
                <option value="{{ $url }}" {{ $active === $key ? 'selected' : '' }}>
                    {{ $label }}
                </option>
            @endforeach
        </select>
        <span class="commodity-select-arrow" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor"
                stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round">
                <polyline points="6 9 12 15 18 9" />
            </svg>
        </span>
    </div>
</div>

