@extends('layouts.app')

@section('title', 'Historis')

@section('content')
    <x-page-header title="Data Historis" :meta="number_format($total, 0, ',', '.') . ' baris · ' . $wilayahName" />

    <p class="lead">Pilih wilayah dan komoditas untuk melihat data harga historis.</p>

    {{-- Filter Wilayah (Segmented Pill) --}}
    <div class="user-filter-bar" style="margin-bottom: 12px;">
        <div class="user-filter-group">
            <label class="user-filter-label">Wilayah</label>
            <div class="seg-tabs">
                @foreach ($wilayahList as $idW => $namaW)
                    <a href="{{ route('historis', ['wilayah' => $idW, 'komoditas' => $active, 'dari' => $dari, 'sampai' => $sampai]) }}"
                       class="seg-tab {{ $wilayah === $idW ? 'is-active' : '' }}">
                        {{ $namaW }}
                    </a>
                @endforeach
            </div>
        </div>
    </div>

    {{-- Filter Komoditas (Tabs Dropdown) --}}
    <x-tabs :items="$tabs" :active="$active" route="historis" param="komoditas" :query="['wilayah' => $wilayah, 'dari' => $dari, 'sampai' => $sampai]" />

    <div class="hist">
        @include('data.partials.filter')

        <x-data-table :columns="[
            'No',
            'Tanggal',
            ['label' => 'Harga', 'align' => 'right'],
            ['label' => '%', 'align' => 'right'],
        ]">
            @forelse ($rows as $row)
                <tr>
                    <td>{{ $rows->firstItem() + $loop->index }}</td>
                    <td>{{ $row['date'] }}</td>
                    <td class="num price">Rp {{ number_format($row['price'], 0, ',', '.') }}</td>
                    <td class="num">
                        <x-change-badge :value="$row['diff']" :decimals="2" :arrow="false" :signed="true" />
                    </td>
                </tr>
            @empty
                <tr>
                    <td colspan="4" class="text-center" style="padding: 32px; color: var(--muted);">Tidak ada data pada rentang tanggal ini.</td>
                </tr>
            @endforelse

            <x-slot name="footer">
                {{ $rows->links('vendor.pagination.predikta') }}
            </x-slot>
        </x-data-table>
    </div>
@endsection
