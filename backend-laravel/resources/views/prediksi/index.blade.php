@extends('layouts.app')

@section('title', 'Prediksi')

@section('content')
    <x-page-header title="Prediksi Komoditas" :meta="'Model ' . $modelName . ' · ' . $wilayahName" />

    <p class="lead">Pilih wilayah dan komoditas untuk melihat hasil prediksi 30 hari ke depan.</p>

    {{-- Filter: Wilayah (Segmented Pill) + Komoditas (Dropdown) --}}
    <div class="user-filter-bar">
        <div class="user-filter-group">
            <label class="user-filter-label">Wilayah</label>
            <div class="seg-tabs">
                @foreach ($wilayahList as $idW => $namaW)
                    <a href="{{ route('prediksiuser', ['wilayah' => $idW, 'komoditas' => $active]) }}"
                       class="seg-tab {{ $wilayah === $idW ? 'is-active' : '' }}">
                        {{ $namaW }}
                    </a>
                @endforeach
            </div>
        </div>
        <div class="user-filter-group">
            <label class="user-filter-label" for="commodity-select-komoditas">Komoditas</label>
            <x-tabs :items="$tabs" :active="$active" route="prediksiuser" param="komoditas" :query="['wilayah' => $wilayah]" />
        </div>
    </div>

    <div class="pred">
        <x-line-chart :title="$name . ' · ' . $wilayahName" subtitle="aktual vs prediksi · /kg" :labels="$labels" :datasets="$datasets"
            :legend="true" />

        <x-data-table title="Tabel Hasil Prediksi" :columns="['Tanggal', 'Prediksi', ['label' => 'Selisih', 'align' => 'right']]">
            @forelse ($rows as $row)
                <tr>
                    <td>{{ $row['date'] }}</td>
                    <td class="price">Rp {{ number_format($row['price'], 0, ',', '.') }}</td>
                    <td class="num">
                        <x-change-badge :value="$row['diff']" :decimals="2" :arrow="false" :signed="true" />
                    </td>
                </tr>
            @empty
                <tr>
                    <td colspan="3">Belum ada hasil prediksi.</td>
                </tr>
            @endforelse
        </x-data-table>
    </div>

    {{-- AI Insight di bawah tabel agar grafik tampil langsung tanpa digusur --}}
    <x-insight-card :text="$insight" />
@endsection
