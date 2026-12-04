<?php

namespace App\Http\Controllers;

use App\Models\Komoditas;
use Illuminate\Http\Request;
use Illuminate\Support\Facades\DB;

class EvaluasiController extends Controller
{
    public const WILAYAH_ID = 37;
    public const WILAYAH = [
        37 => 'Kota Surabaya',
        32 => 'Kota Malang',
    ];
    public const CHAMPIONS = [
        37 => [
            1 => 'LSTM',
            2 => 'LSTM',
            3 => 'BiLSTM',
        ],
        32 => [
            1 => 'LSTM',
            2 => 'LSTM',
            3 => 'BiLSTM',
        ],
    ];

    public function index(Request $request)
    {
        $komoditas = Komoditas::orderBy('id_komoditas')->pluck('nama_komoditas', 'id_komoditas');
        abort_if($komoditas->isEmpty(), 404);

        // Komoditas aktif: ?komoditas=ID, kalau tidak valid pakai yang pertama
        $active = (int) $request->query('komoditas');
        if (! $komoditas->has($active)) {
            $active = $komoditas->keys()->first();
        }

        // Wilayah aktif: ?wilayah=ID, default Kota Surabaya (37)
        $wilayahList = self::WILAYAH;
        $wilayah = (int) $request->query('wilayah', self::WILAYAH_ID);
        if (! isset($wilayahList[$wilayah])) {
            $wilayah = self::WILAYAH_ID;
        }
        $wilayahName = $wilayahList[$wilayah];

        // Ambil evaluasi pada tanggal dataset terbaru untuk komoditas dan wilayah aktif
        $terbaru = DB::table('evaluasi_model')
            ->where('id_komoditas', $active)
            ->where('id_wilayah', $wilayah)
            ->where('horizon', 30)
            ->where('status', 'berhasil')
            ->max('tanggal_berakhir');

        $runs = DB::table('evaluasi_model as e')
            ->join('model as m', 'm.id_model', '=', 'e.id_model')
            ->where('e.id_komoditas', $active)
            ->where('e.id_wilayah', $wilayah)
            ->where('e.status', 'berhasil')
            ->where('e.horizon', 30)
            ->where('e.tanggal_berakhir', $terbaru)
            ->whereNotNull('e.rmse')
            ->get(['m.nama_model', 'e.mae', 'e.rmse', 'e.mape', 'e.r2']);

        // Model champion yang dipilih berdasarkan riset
        $targetChampion = self::CHAMPIONS[$wilayah][$active] ?? null;

        // Satu baris per model: ambil run dengan RMSE terendah
        $models = $runs
            ->groupBy('nama_model')
            ->map(fn ($g) => $g->sortBy('rmse')->first())
            ->map(fn ($r) => [
                'name' => $r->nama_model,
                'mae'  => (float) $r->mae,
                'rmse' => (float) $r->rmse,
                'mape' => (float) $r->mape,
                'r2'   => $r->r2 !== null ? (float) $r->r2 : null,
            ])
            ->sortBy('rmse')
            ->values();

        // Cari best model: utamakan model champion riset jika ada, fallback ke RMSE terendah
        $best = $models->firstWhere('name', $targetChampion) ?? $models->first();

        return view('evaluasi.index', [
            'tabs'        => $komoditas->all(),        // [id_komoditas => nama]
            'active'      => $active,
            'wilayah'     => $wilayah,
            'wilayahName' => $wilayahName,
            'wilayahList' => $wilayahList,
            'models'      => $models->all(),
            'best'        => $best,                    // model terbaik = champion riset
            'maxRmse'     => $models->max('rmse') ?? 0, // dasar lebar batang
        ]);
    }
}