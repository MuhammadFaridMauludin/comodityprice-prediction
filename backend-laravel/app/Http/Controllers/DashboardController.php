<?php

namespace App\Http\Controllers;

use App\Models\SystemLog;
use Illuminate\Http\Request;
use Illuminate\Support\Carbon;
use Illuminate\Support\Facades\Cache;
use Illuminate\Support\Facades\DB;
use Illuminate\Support\Facades\Http;
use Illuminate\Support\Facades\Log;
use App\Models\Harga;
use App\Models\Komoditas;


class DashboardController extends Controller
{
    private const HORIZON = 30;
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
    $komoditas = Komoditas::orderBy('id_komoditas')->get();
    abort_if($komoditas->isEmpty(), 404);

    // Wilayah aktif: ?wilayah=ID, default Kota Surabaya (37)
    $wilayahList = self::WILAYAH;
    $wilayah = (int) $request->query('wilayah', self::WILAYAH_ID);
    if (! isset($wilayahList[$wilayah])) {
        $wilayah = self::WILAYAH_ID;
    }
    $wilayahName = $wilayahList[$wilayah];

    // Komoditas utama: ?komoditas=ID, default yang pertama
    $utama = $komoditas->firstWhere('id_komoditas', (int) $request->query('komoditas'))
        ?? $komoditas->first();

    // Tren: 30 data harga terakhir milik komoditas utama dan wilayah terpilih
    $tren = Harga::where('id_komoditas', $utama->id_komoditas)
        ->where('id_wilayah', $wilayah)
        ->orderByDesc('tanggal')
        ->limit(30)
        ->get(['tanggal', 'harga'])
        ->reverse()
        ->values();

    $labels   = $tren->map(fn ($r) => Carbon::parse($r->tanggal)->translatedFormat('d M'))->all();
    $values   = $tren->map(fn ($r) => (int) (round($r->harga / 100) * 100))->all();
    $terakhir = (int) (round(($tren->last()->harga ?? 0) / 100) * 100);
    $tglAkhir = $tren->last()->tanggal ?? null;

    // Prediksi: hasil model champion riset untuk wilayah terpilih, 30 hari setelah data aktual terakhir
    $series = [];
    if ($tglAkhir) {
        $terbaru = DB::table('evaluasi_model')
            ->where('id_komoditas', $utama->id_komoditas)
            ->where('id_wilayah', $wilayah)
            ->where('horizon', self::HORIZON)
            ->where('status', 'berhasil')
            ->max('tanggal_berakhir');

        $targetChampion = self::CHAMPIONS[$wilayah][$utama->id_komoditas] ?? null;

        $idEval = DB::table('evaluasi_model as e')
            ->join('model as m', 'm.id_model', '=', 'e.id_model')
            ->where('e.id_komoditas', $utama->id_komoditas)
            ->where('e.id_wilayah', $wilayah)
            ->where('e.horizon', self::HORIZON)
            ->where('e.status', 'berhasil')
            ->where('e.tanggal_berakhir', $terbaru)
            ->whereExists(function ($q) {
                $q->select(DB::raw(1))
                    ->from('hasil_prediksi as p')
                    ->whereColumn('p.id_evaluasi', 'e.id_evaluasi');
            })
            ->when($targetChampion, fn ($q) => $q->orderByRaw("CASE WHEN m.nama_model = ? THEN 0 ELSE 1 END", [$targetChampion]))
            ->orderBy('e.rmse', 'asc')
            ->value('e.id_evaluasi');

        $forecastItems = [];
        if ($idEval) {
            $forecastRows = DB::table('hasil_prediksi')
                ->where('id_komoditas', $utama->id_komoditas)
                ->where('id_wilayah', $wilayah)
                ->where('id_evaluasi', $idEval)
                ->whereDate('tanggal_prediksi', '>', $tglAkhir)
                ->orderBy('tanggal_prediksi')
                ->limit(self::HORIZON)
                ->get(['tanggal_prediksi', 'harga_prediksi']);

            foreach ($forecastRows as $idx => $row) {
                $p = (int) (round($row->harga_prediksi / 100) * 100);
                $d = Carbon::parse($row->tanggal_prediksi)->locale('id');
                $forecastItems[] = [
                    'day'       => $idx + 1,
                    'date'      => $d->format('Y-m-d'),
                    'formatted' => $d->translatedFormat('d M Y'),
                    'price'     => $p,
                ];
            }
            $series = array_column($forecastItems, 'price');
        }
    }

    $hargaPrediksi = $series ? end($series) : $terakhir;
    $lastItem = !empty($forecastItems) ? end($forecastItems) : null;
    $targetDate = $lastItem ? $lastItem['formatted'] : null;

    $prediction = [
        'commodity'   => $utama->nama_komoditas,
        'price'       => $hargaPrediksi,
        'change'      => $terakhir ? round(($hargaPrediksi - $terakhir) / $terakhir * 100, 1) : 0,
        'series'      => $series,
        'items'       => $forecastItems,
        'target_date' => $targetDate,
    ];

    // Daftar komoditas: harga terbaru + perubahan dari data sebelumnya untuk wilayah terpilih
    $commodities = $komoditas->map(function ($k) use ($wilayah) {
        $dua  = Harga::where('id_komoditas', $k->id_komoditas)
            ->where('id_wilayah', $wilayah)
            ->orderByDesc('tanggal')->limit(2)->pluck('harga');
        $now  = (int) ($dua[0] ?? 0);
        $prev = (int) ($dua[1] ?? 0);

        return [
            'id'     => $k->id_komoditas,
            'name'   => $k->nama_komoditas,
            'price'  => $now,
            'change' => $prev ? round(($now - $prev) / $prev * 100, 1) : 0,
        ];
    })->all();

    // Komoditas dengan fluktuasi absolut terbesar hari ini
    $fluktuasiTertinggi = collect($commodities)->sortByDesc(fn ($c) => abs($c['change']))->first();

    // 3 Kartu Model Champion untuk masing-masing komoditas di wilayah aktif
    $links = [];
    foreach ($komoditas as $k) {
        $terbaruEval = DB::table('evaluasi_model')
            ->where('id_komoditas', $k->id_komoditas)
            ->where('id_wilayah', $wilayah)
            ->where('horizon', self::HORIZON)
            ->where('status', 'berhasil')
            ->max('tanggal_berakhir');

        $targetChampion = self::CHAMPIONS[$wilayah][$k->id_komoditas] ?? null;

        $terbaik = DB::table('evaluasi_model as e')
            ->join('model as m', 'm.id_model', '=', 'e.id_model')
            ->where('e.id_komoditas', $k->id_komoditas)
            ->where('e.id_wilayah', $wilayah)
            ->where('e.horizon', self::HORIZON)
            ->where('e.status', 'berhasil')
            ->where('e.tanggal_berakhir', $terbaruEval)
            ->whereNotNull('e.rmse')
            ->when($targetChampion, fn ($q) => $q->orderByRaw("CASE WHEN m.nama_model = ? THEN 0 ELSE 1 END", [$targetChampion]))
            ->orderBy('e.rmse', 'asc')
            ->first(['m.nama_model', 'e.rmse', 'e.mape']);

        if ($terbaik) {
            $links[] = [
                'href'     => route('prediksiuser', ['komoditas' => $k->id_komoditas, 'wilayah' => $wilayah]),
                'icon'     => 'gauge',
                'title'    => $k->nama_komoditas . ': ' . $terbaik->nama_model,
                'subtitle' => 'Model terbaik · ' . $wilayahName . ' · RMSE ' . number_format($terbaik->rmse, 1, ',', '.')
                            . ' · MAPE ' . number_format($terbaik->mape, 2, ',', '.') . '%',
            ];
        }
    }

    return view('dashboard.dashboard', [
        'wilayah'            => $wilayah,
        'wilayahName'        => $wilayahName,
        'wilayahList'        => $wilayahList,
        'utama'              => $utama,
        'prediction'         => $prediction,
        'labels'             => $labels,
        'datasets'           => [['label' => 'Harga', 'values' => $values, 'color' => '#15803d']],
        'commodities'        => $commodities,
        'fluktuasiTertinggi' => $fluktuasiTertinggi,
        'links'              => $links,
    ]);
}

    public function dashboardadmin(Request $request)
    {
        $logs = SystemLog::query()
            ->when($request->proses, fn ($q, $v) => $q->where('process', $v))
            ->when($request->status, fn ($q, $v) => $q->where('status', $v))
            ->latest('logged_at')
            ->paginate(10)
            ->withQueryString();

        $prosesOptions = SystemLog::where('process', '!=', 'Ambil Cuaca')
            ->distinct()
            ->orderBy('process')
            ->pluck('process', 'process')
            ->all();
        $statusOptions = [
            'sukses'     => 'Sukses',
            'peringatan' => 'Peringatan',
            'gagal'      => 'Gagal',
        ];

        return view('dashboard.dashboardadmin', [
            'pipeline'  => $this->pipeline(),
            'updatedAt' => now(),
            'logs'      => $logs,
            'selects'   => [
                'proses' => $prosesOptions,
                'status' => $statusOptions,
            ],
        ]);
    }

    private function pipeline(): array
    {
        return [
            $this->statusSumberLog('Siskaperbapo', 'building-store'),
            $this->statusOpenMeteo(),
            $this->statusDatabase(),
            $this->statusLayananMl(),
        ];
    }

    /** Status berdasarkan log terakhir script scraping. */
    private function statusSumberLog(string $sumber, string $icon): array
    {
        $log = DB::table('system_logs')
            ->where('source', $sumber)
            ->orderByDesc('logged_at')
            ->first();

        if (!$log) {
            return [
                'label' => strtoupper($sumber),
                'value' => 'Belum ada data',
                'icon'  => $icon,
                'color' => 'secondary',
                'note'  => 'Belum pernah sinkron',
            ];
        }

        $waktu = Carbon::parse($log->logged_at);

        [$value, $color] = match ($log->status) {
            'sukses'     => ['Normal', 'green'],
            'peringatan' => ['Perhatian', 'orange'],
            default      => ['Gagal', 'red'],
        };

        // Sukses tapi sudah lama tidak jalan = tertunda
        if ($log->status === 'sukses' && $waktu->lt(now()->subHours(36))) {
            [$value, $color] = ['Tertunda', 'orange'];
        }

        return [
            'label' => strtoupper($sumber),
            'value' => $value,
            'icon'  => $icon,
            'color' => $color,
            'note'  => 'Sinkron ' . $waktu->diffForHumans(),
        ];
    }

    /** Ping Open-Meteo, di-cache 5 menit jika sukses (15 detik jika gagal). */
    private function statusOpenMeteo(): array
    {
        $hasil = Cache::get('pipeline.open_meteo');

        if ($hasil === null) {
            $mulai = microtime(true);

            try {
                $res = Http::withOptions(['force_ip_resolve' => 'v4'])
                    ->connectTimeout(5)
                    ->timeout(10)
                    ->retry(3, 400)
                    ->get('https://api.open-meteo.com/v1/forecast', [
                        'latitude'  => -7.25,
                        'longitude' => 112.75,
                        'current'   => 'temperature_2m',
                    ]);
                $ok = $res->successful();
            } catch (\Throwable $e) {
                $ok = false;
            }

            $hasil = ['ok' => $ok, 'detik' => round(microtime(true) - $mulai, 1)];
            Cache::put('pipeline.open_meteo', $hasil, $ok ? 300 : 15);
        }

        if (!$hasil['ok']) {
            [$value, $color] = ['Gagal', 'red'];
            $note = 'API tidak merespons';
        } else {
            [$value, $color] = $hasil['detik'] > 2 ? ['Lambat', 'orange'] : ['Normal', 'green'];
            $note = 'Respons ' . number_format($hasil['detik'], 1, ',', '.') . ' dtk';
        }

        return [
            'label' => 'OPEN-METEO',
            'value' => $value,
            'icon'  => 'cloud',
            'color' => $color,
            'note'  => $note,
        ];
    }

    private function statusDatabase(): array
    {
        try {
            $mulai = microtime(true);
            DB::select('SELECT 1');
            $ms = round((microtime(true) - $mulai) * 1000);

            return [
                'label' => 'DATABASE',
                'value' => 'Terhubung',
                'icon'  => 'database',
                'color' => $ms > 200 ? 'orange' : 'green',
                'note'  => "Latensi {$ms} ms",
            ];
        } catch (\Throwable $e) {
            return [
                'label' => 'DATABASE',
                'value' => 'Terputus',
                'icon'  => 'database',
                'color' => 'red',
                'note'  => 'Tidak dapat terhubung',
            ];
        }
    }

    /** Cek layanan FastAPI lewat /health, di-cache 60 detik. */
    /** Cek layanan FastAPI lewat /health. Hanya keberhasilan yang di-cache. */
private function statusLayananMl(): array
{
    $base = rtrim((string) config('services.ml_service.url'), '/');

    if ($base === '') {
        return [
            'label' => 'LAYANAN ML',
            'value' => 'Belum diatur',
            'icon'  => 'server-off',
            'color' => 'orange',
            'note'  => 'ML_SERVICE_URL kosong di .env',
        ];
    }

    $data = Cache::get('pipeline.ml_service');
    $alasan = null;

    if ($data === null) {
        try {
            $res = Http::timeout(3)->get($base . '/health');

            if ($res->successful()) {
                $data = $res->json();
                Cache::put('pipeline.ml_service', $data, 60); // simpan hanya jika sukses
            } else {
                $alasan = 'HTTP ' . $res->status();
            }
        } catch (\Throwable $e) {
            $alasan = 'Tidak dapat terhubung';
            Log::warning('Cek layanan ML gagal: ' . $e->getMessage());
        }
    }

    if ($data === null) {
        return [
            'label' => 'LAYANAN ML',
            'value' => 'Mati',
            'icon'  => 'server-off',
            'color' => 'red',
            'note'  => $alasan,
        ];
    }

    $sibuk = ($data['scraping_harga'] ?? false) || ($data['scraping_cuaca'] ?? false);

    return [
        'label' => 'LAYANAN ML',
        'value' => $sibuk ? 'Sibuk' : 'Aktif',
        'icon'  => 'server',
        'color' => $sibuk ? 'blue' : 'green',
        'note'  => $sibuk ? 'Scraping sedang berjalan' : 'Siap menerima tugas',
    ];
}
}