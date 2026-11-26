{{-- Filter rentang tanggal + rata-rata. Butuh: $active, $dari, $sampai, $min, $max, $average --}}
<form method="GET" action="{{ route('historis') }}" class="card filter" id="filter-historis">
    <input type="hidden" name="komoditas" value="{{ $active }}">
    <input type="hidden" name="wilayah" value="{{ $wilayah }}">

    {{-- Quick Presets --}}
    <div class="filter__presets">
        @php
            $presets = [
                '7 Hari'   => [now()->subDays(7)->toDateString(),  now()->toDateString()],
                '30 Hari'  => [now()->subDays(30)->toDateString(), now()->toDateString()],
                'Bulan Ini'=> [now()->startOfMonth()->toDateString(), now()->toDateString()],
                '3 Bulan'  => [now()->subMonths(3)->toDateString(), now()->toDateString()],
            ];
        @endphp
        @foreach ($presets as $label => [$d, $s])
            <button type="button" class="preset-btn"
                onclick="document.getElementById('dari').value='{{ $d }}'; document.getElementById('sampai').value='{{ $s }}'; document.getElementById('filter-historis').submit();">
                {{ $label }}
            </button>
        @endforeach
    </div>

    <div class="filter__dates">
        <div class="field">
            <label for="dari">Dari tanggal</label>
            <input type="date" id="dari" name="dari" value="{{ $dari }}"
                   min="{{ $min }}" max="{{ $max }}" onchange="this.form.submit()">
        </div>
        <div class="field">
            <label for="sampai">Sampai tanggal</label>
            <input type="date" id="sampai" name="sampai" value="{{ $sampai }}"
                   min="{{ $min }}" max="{{ $max }}" onchange="this.form.submit()">
        </div>
    </div>

    <noscript><button type="submit">Terapkan</button></noscript>

    <div class="filter__avg">
        <span>Rata-rata rentang ini</span>
        <strong>Rp {{ number_format($average, 0, ',', '.') }}</strong>
    </div>
</form>
