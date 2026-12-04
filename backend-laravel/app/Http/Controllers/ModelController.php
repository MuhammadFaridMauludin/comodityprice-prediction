<?php

namespace App\Http\Controllers;

use App\Models\EvaluasiModel;
use App\Models\Komoditas;
use Illuminate\Http\Client\ConnectionException;
use Illuminate\Http\Request;
use Illuminate\Support\Collection;
use Illuminate\Support\Facades\Http;
use Illuminate\Validation\Rule;

class ModelController extends Controller
{

    private const HORIZON_AKTIF = 30;

    private const STATUS_OK = 'berhasil';

    private const WILAYAH = [
        37 => 'Kota Surabaya',
        32 => 'Kota Malang',
    ];

    private const CHAMPIONS = [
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

    public function model(Request $request)
    {
        return view('model.model', [
            'active' => $this->modelAktif(self::HORIZON_AKTIF),
            'horizonAktif' => self::HORIZON_AKTIF,

            'commodities' => Komoditas::orderBy('id_komoditas')
                ->pluck('nama_komoditas', 'id_komoditas'),

            'steps' => [
                'Agregasi data cuaca',
                'Menyiapkan dataset multivariat',
                'Pembagian data dan scaling',
                'Melatih model',
                'Evaluasi model',
                'Mengembalikan hasil training',
            ],

            'history' => $this->riwayat(),
            'wilayahList' => self::WILAYAH,
        ]);
    }

    public function train(Request $request)
    {
        $validated = $request->validate([
            'komoditas' => ['required', 'integer', Rule::in([1, 2, 3])],
            'wilayah' => ['required', 'integer', Rule::in(array_keys(self::WILAYAH))],
            'dari' => ['required', 'date_format:Y-m-d'],
            'sampai' => [
                'required',
                'date_format:Y-m-d',
                'after_or_equal:dari',
            ],
            'model' => ['required', Rule::in(['LSTM', 'BiLSTM', 'GRU'])],
            'strategi' => ['required', Rule::in(['ST-1', 'ST-2', 'ST-3'])],
            'target_mode' => ['required', Rule::in(['price', 'difference'])],
            'horizon' => ['required', 'integer', Rule::in([1, 7, 30])],
        ]);

        try {
            $res = Http::withHeaders([
                'X-API-Key' => config('services.ml_service.key'),
            ])
                ->timeout(10)
                ->post(
                    rtrim(config('services.ml_service.url'), '/') . '/train',
                    $validated
                );
        } catch (ConnectionException $e) {
            return response()->json([
                'message' => 'ML service tidak bisa dihubungi.',
            ], 503);
        }

        return response()->json(
            $res->json() ?? ['message' => 'Respons ML service tidak valid.'],
            $res->status()
        );
    }

    public function trainingStatus()
    {
        try {
            $res = Http::withHeaders([
                'X-API-Key' => config('services.ml_service.key'),
            ])
                ->timeout(10)
                ->get(
                    rtrim(config('services.ml_service.url'), '/') . '/train/status'
                );
        } catch (ConnectionException $e) {
            return response()->json([
                'message' => 'ML service tidak bisa dihubungi.',
            ], 503);
        }

        return response()->json(
            $res->json() ?? ['message' => 'Respons ML service tidak valid.'],
            $res->status()
        );
    }

    public function predictDaily(Request $request)
    {
        try {
            $res = Http::withHeaders([
                'X-API-Key' => config('services.ml_service.key'),
            ])
                ->timeout(180)
                ->post(
                    rtrim(config('services.ml_service.url'), '/') . '/predict/daily'
                );
        } catch (ConnectionException $e) {
            return response()->json([
                'message' => 'ML service tidak bisa dihubungi.',
            ], 503);
        }

        return response()->json(
            $res->json() ?? ['message' => 'Respons ML service tidak valid.'],
            $res->status()
        );
    }

    /**
     * Satu model aktif per komoditas pada horizon tertentu.
     * Hanya run pada data terbaru yang saling dibandingkan,
     * dipilih dari RMSE data uji terendah.
     */
    private function modelAktif(int $horizon): Collection
    {
        return EvaluasiModel::with(['modelPrediksi', 'komoditas'])
            ->where('status', self::STATUS_OK)
            ->where('horizon', $horizon)
            ->whereNotNull('rmse')
            ->get()
            ->groupBy(fn ($r) => $r->id_komoditas . '-' . $r->id_wilayah)
            ->map(function ($grup) {
                $terbaru = (string) $grup->max(
                    fn ($r) => (string) $r->tanggal_berakhir
                );

                $candidates = $grup->filter(fn ($r) => (string) $r->tanggal_berakhir === $terbaru);

                $first = $candidates->first();
                $targetChampion = self::CHAMPIONS[$first->id_wilayah][$first->id_komoditas] ?? null;

                if ($targetChampion) {
                    $champion = $candidates->first(fn ($r) => ($r->modelPrediksi->nama_model ?? '') === $targetChampion);
                    if ($champion) {
                        return $champion;
                    }
                }

                return $candidates
                    // RMSE data uji naik; jika sama, yang terbaru dulu.
                    ->sort(fn ($a, $b) => [$a->rmse, $b->tanggal_evaluasi]
                        <=> [$b->rmse, $a->tanggal_evaluasi])
                    ->first();
            })
            ->filter()
            ->map(fn ($r) => [
                'commodity' => $r->komoditas->nama_komoditas ?? '-',
                'model' => $r->modelPrediksi->nama_model ?? '-',
                'rmse' => $r->rmse,
                'mape' => $r->mape,
                'r2' => $r->r2,
                'trained' => $r->tanggal_evaluasi,
                'region' => self::WILAYAH[$r->id_wilayah] ?? '-',
            ])
            ->values();
    }

    private function riwayat()
    {
        return EvaluasiModel::with(['modelPrediksi', 'komoditas'])
            ->orderByDesc('tanggal_evaluasi')
            ->paginate(5)
            ->through(fn ($r) => [
                'model' => $r->modelPrediksi->nama_model ?? '-',
                'commodity' => $r->komoditas->nama_komoditas ?? '-',
                'region' => self::WILAYAH[$r->id_wilayah] ?? '-',
                'horizon' => $r->horizon,
                'trained' => $r->tanggal_evaluasi,
                'period' => ($r->tanggal_mulai && $r->tanggal_berakhir)
                    ? $r->tanggal_mulai->translatedFormat('d M Y')
                        . ' – ' . $r->tanggal_berakhir->translatedFormat('d M Y')
                    : '-',
                'rmse' => $r->rmse,
                'mae' => $r->mae,
                'mape' => $r->mape,
                'r2' => $r->r2,
                'status' => $r->status,
            ]);
    }
}