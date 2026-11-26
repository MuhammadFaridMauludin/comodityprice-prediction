@extends('layouts.app')

@section('title', 'Evaluasi')

@section('content')
    <x-page-header title="Hasil Evaluasi Model" :meta="count($models) . ' model · ' . $wilayahName" />

    <p class="lead">Pilih wilayah dan komoditas untuk melihat perbandingan evaluasi tiap model.</p>

    {{-- Filter: Wilayah (Segmented Pill) + Komoditas (Dropdown) --}}
    <div class="user-filter-bar">
        <div class="user-filter-group">
            <label class="user-filter-label">Wilayah</label>
            <div class="seg-tabs">
                @foreach ($wilayahList as $idW => $namaW)
                    <a href="{{ route('evaluasi', ['wilayah' => $idW, 'komoditas' => $active]) }}"
                       class="seg-tab {{ $wilayah === $idW ? 'is-active' : '' }}">
                        {{ $namaW }}
                    </a>
                @endforeach
            </div>
        </div>
        <div class="user-filter-group">
            <label class="user-filter-label" for="commodity-select-komoditas">Komoditas</label>
            <x-tabs :items="$tabs" :active="$active" route="evaluasi" param="komoditas" :query="['wilayah' => $wilayah]" />
        </div>
    </div>

    <div class="eval">
        <x-data-table :title="'Perbandingan Metrik · ' . $wilayahName" :columns="[
            'Model',
            ['label' => 'RMSE', 'align' => 'right'],
            ['label' => 'MAE', 'align' => 'right', 'class' => 'eval-hide-mobile'],
            ['label' => 'MAPE', 'align' => 'right'],
            ['label' => 'R²', 'align' => 'right', 'class' => 'eval-hide-mobile'],
        ]">
            @foreach ($models as $m)
                <tr @class(['is-best' => $best && $m['name'] === $best['name']])>
                    <td class="model">{{ $m['name'] }}</td>
                    <td class="num">{{ number_format($m['rmse'], 1, ',', '.') }}</td>
                    <td class="num eval-hide-mobile">{{ number_format($m['mae'], 1, ',', '.') }}</td>
                    <td class="num">{{ number_format($m['mape'], 2, ',', '.') }}%</td>
                    <td class="num eval-hide-mobile">{{ $m['r2'] !== null ? number_format($m['r2'], 3, ',', '.') : '-' }}</td>
                </tr>
            @endforeach
        </x-data-table>
        @if ($best)
            @include('evaluasi.partials.best')
        @endif
        @include('evaluasi.partials.notes')
    </div>
@endsection
