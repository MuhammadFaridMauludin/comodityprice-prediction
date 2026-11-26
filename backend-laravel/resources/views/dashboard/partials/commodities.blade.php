{{-- Empat kartu ringkasan harga komoditas + fluktuasi tertinggi. Klik untuk ganti fokus grafik --}}
<div class="dash__commodities">
    @foreach ($commodities as $c)
        <a href="{{ route('dashboard', ['wilayah' => $wilayah, 'komoditas' => $c['id']]) }}"
           class="card commodity {{ $c['id'] === $utama->id_komoditas ? 'commodity--active' : '' }}"
           title="Klik untuk melihat tren {{ $c['name'] }}">
            <p class="commodity__name">{{ $c['name'] }}</p>
            <p class="commodity__price">Rp {{ number_format($c['price'], 0, ',', '.') }}</p>
            <x-change-badge :value="$c['change']" suffix="hari ini" />
        </a>
    @endforeach

    @if (!empty($fluktuasiTertinggi))
        <a href="{{ route('dashboard', ['wilayah' => $wilayah, 'komoditas' => $fluktuasiTertinggi['id']]) }}"
           class="card commodity commodity--highlight {{ $fluktuasiTertinggi['id'] === $utama->id_komoditas ? 'commodity--active' : '' }}"
           title="Klik untuk melihat tren {{ $fluktuasiTertinggi['name'] }}">
            <div class="commodity__badge-top">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>
                </svg>
                <span>Fluktuasi Tertinggi</span>
            </div>
            <p class="commodity__name">{{ $fluktuasiTertinggi['name'] }}</p>
            <p class="commodity__price">Rp {{ number_format($fluktuasiTertinggi['price'], 0, ',', '.') }}</p>
            <x-change-badge :value="$fluktuasiTertinggi['change']" suffix="hari ini" />
        </a>
    @endif
</div>

