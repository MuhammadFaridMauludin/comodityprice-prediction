@extends('layouts.app')

@section('title', 'Dasbor')

@section('content')
    <x-page-header title="Dasbor" :meta="$wilayahName" />

    {{-- Pilihan Wilayah (Segmented Pill Tabs seragam) --}}
    <div style="margin-bottom: 20px;">
        <div class="seg-tabs">
            @foreach ($wilayahList as $idW => $namaW)
                <a href="{{ route('dashboard', ['wilayah' => $idW, 'komoditas' => $utama->id_komoditas]) }}"
                    class="seg-tab {{ $wilayah == $idW ? 'is-active' : '' }}">
                    {{ $namaW }}
                </a>
            @endforeach
        </div>
    </div>

    <div class="dash">
        @include('dashboard.partials.commodities')
        @include('dashboard.partials.prediction')

        <x-line-chart class="dash__trend" title="Tren Harga" :subtitle="$prediction['commodity'] . ' · 30 hari · ' . $wilayahName" :labels="$labels" :datasets="$datasets" />

        @include('dashboard.partials.links')
    </div>
@endsection
