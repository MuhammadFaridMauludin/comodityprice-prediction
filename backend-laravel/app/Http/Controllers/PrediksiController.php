<?php

namespace App\Http\Controllers;
use Carbon\Carbon;
use Illuminate\Support\Facades\DB;
use Illuminate\Http\Request;
use App\Models\Harga;
use App\Models\Komoditas;


class PrediksiController extends Controller
{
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

        // Aktual: 3 data harga terakhir untuk komoditas dan wilayah aktif
        $aktual = Harga::where('id_komoditas', $active)
            ->where('id_wilayah', $wilayah)
            ->orderByDesc('tanggal')
            ->limit(3)
            ->get(['tanggal', 'harga'])
            ->reverse()
            ->values();

        $actualDates  = $aktual->map(fn ($r) => Carbon::parse($r->tanggal)->startOfDay());
        $actualValues = $aktual->map(fn ($r) => (int) (round($r->harga / 100) * 100))->all();
        $lastDate     = $actualDates->last();
        $lastActual   = end($actualValues) ?: 0;

        $forecastRows = collect();
        $modelName    = '-';
        $insightText  = null;
        $terbaru = DB::table('evaluasi_model')
            ->where('id_komoditas', $active)
            ->where('id_wilayah', $wilayah)
            ->where('horizon', self::HORIZON)
            ->where('status', 'berhasil')
            ->max('tanggal_berakhir');

        // Pilih model champion untuk komoditas dan wilayah ini
        $targetChampion = self::CHAMPIONS[$wilayah][$active] ?? null;

        $idEval = DB::table('evaluasi_model as e')
            ->join('model as m', 'm.id_model', '=', 'e.id_model')
            ->where('e.id_komoditas', $active)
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

        if ($idEval && $lastDate) {
            $forecastRows = DB::table('hasil_prediksi as h')
                ->join('model as m', 'm.id_model', '=', 'h.id_model')
                ->where('h.id_komoditas', $active)
                ->where('h.id_wilayah', $wilayah)
                ->where('h.id_evaluasi', $idEval)
                ->whereDate('h.tanggal_prediksi', '>', $lastDate->toDateString())
                ->orderBy('h.tanggal_prediksi')
                ->limit(self::HORIZON)
                ->get(['h.tanggal_prediksi', 'h.harga_prediksi', 'm.nama_model', 'h.teks_insight']);

            $firstRow = $forecastRows->first();
            if ($firstRow) {
                $modelName   = $firstRow->nama_model ?? '-';
                $insightText = $forecastRows->first(fn ($r) => filled($r->teks_insight))?->teks_insight;
            }
        }

        // Fallback: jika workflow n8n menulis teks_insight di id_evaluasi lain
        // untuk komoditas & wilayah yang sama, ambil insight forecast terbaru.
        if (blank($insightText)) {
            $insightText = DB::table('hasil_prediksi')
                ->where('id_komoditas', $active)
                ->where('id_wilayah', $wilayah)
                ->where('jenis', 'forecast')
                ->whereNotNull('teks_insight')
                ->where('teks_insight', '!=', '')
                ->orderByDesc('tanggal_prediksi')
                ->orderByDesc('id_evaluasi')
                ->value('teks_insight');
        }
        // dd($active, $komoditas[$active], $idEval, $forecastRows->first());
//         dd(
//     $active,
//     $idEval,
//     $lastDate?->toDateString(),
//     $forecastRows->map(fn ($r) => [
//         $r->tanggal_prediksi,
//         $r->teks_insight ? 'ADA' : 'null',
//     ])->all()
// );

        $forecastDates  = $forecastRows->map(fn ($r) => Carbon::parse($r->tanggal_prediksi));
        $forecastValues = $forecastRows->map(fn ($r) => (int) (round($r->harga_prediksi / 100) * 100))->all();

        // Label grafik: tanggal aktual + tanggal prediksi
        $labels = $actualDates->merge($forecastDates)
            ->map(fn ($d) => $d->translatedFormat('d M'))
            ->values()
            ->all();

        // Garis grafik: prediksi disambung dari titik aktual terakhir
        $nForecast = count($forecastValues);
        $actual    = array_merge($actualValues, array_fill(0, $nForecast, null));
        $forecast  = $nForecast
            ? array_merge(array_fill(0, max(0, count($actualValues) - 1), null), [$lastActual], $forecastValues)
            : array_fill(0, count($actualValues), null);

        // Tabel: persentase selisih harian
        $rows = [];
        $prev = $lastActual;
        foreach ($forecastValues as $i => $price) {
            $rows[] = [
                'date'  => $forecastDates[$i]->translatedFormat('d M'),
                'price' => $price,
                'diff'  => $prev ? (($price - $prev) / $prev) * 100 : 0,
            ];
            $prev = $price;
        }
// dd(count($forecastValues), count($rows), count($labels));
        return view('prediksi.index', [
            'tabs'        => $komoditas->all(),   // [id_komoditas => nama]
            'active'      => $active,
            'name'        => $komoditas[$active],
            'wilayahList' => $wilayahList,
            'wilayah'     => $wilayah,
            'wilayahName' => $wilayahList[$wilayah],
            'modelName'   => $modelName,
            'labels'      => $labels,
            'datasets'    => [
                ['label' => 'Aktual',   'values' => $actual,   'color' => '#15803d'],
                ['label' => 'Prediksi', 'values' => $forecast, 'color' => '#10b981', 'dashed' => true],
            ],
            'rows'        => $rows,
            // TAMBAHAN: Kirim variabel insight ke view prediksi.index
            'insight'     => $insightText,
        ]);
    }
    private const WILAYAH_ID = 37;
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

    private const HORIZON = 30;

    private const PILIHAN_HORIZON = [1, 7, 14, 30];

    private const KOMODITAS = [
        1 => 'Cabai Rawit Merah',
        2 => 'Cabai Merah Keriting',
        3 => 'Bawang Merah',
    ];

    private const WARNA = [
        'LSTM'   => '#206bc4',
        'BiLSTM' => '#f76707',
        'GRU'    => '#6741d9',
    ];

    private const GARIS = [
        'LSTM'   => 6,
        'BiLSTM' => 2,
        'GRU'    => 10,
    ];

    private const RIWAYAT = 2; // hari sebelum titik awal yang ikut digambar

    public function prediksi(Request $request)
    {
    $wilayah = (int) $request->query('wilayah', self::WILAYAH_ID);
    if (! isset(self::WILAYAH[$wilayah])) {
        $wilayah = self::WILAYAH_ID;
    }
    $komoditas = (int) $request->query('komoditas', 0);

    if (! isset(self::KOMODITAS[$komoditas])) {
        $komoditas = (int) DB::table('evaluasi_model as e')
            ->where('e.id_wilayah', $wilayah)
            ->where('e.horizon', self::HORIZON)
            ->where('e.status', 'berhasil')
            ->whereExists(function ($q) {
                $q->select(DB::raw(1))
                    ->from('hasil_prediksi as p')
                    ->whereColumn('p.id_evaluasi', 'e.id_evaluasi');
            })
            ->orderByDesc('e.id_evaluasi')
            ->value('e.id_komoditas');

        if (! isset(self::KOMODITAS[$komoditas])) {
            $komoditas = 1;
        }
    }

        $tab        = $request->query('tab') === 'backtest' ? 'backtest' : 'forecast';
        $difilter   = $request->has('f');
        $semuaModel = DB::table('model')->orderBy('id_model')->pluck('nama_model')->all();

        // Sebelum form dikirim: semua model dan naive aktif.
        $modelDipilih = $difilter
            ? array_values(array_intersect($semuaModel, (array) $request->query('model', [])))
            : $semuaModel;
        $tampilNaive = $difilter ? $request->boolean('naive') : true;

        $strategi = in_array($request->query('strategi'), ['ST-1', 'ST-2', 'ST-3'], true)
            ? $request->query('strategi')
            : null;

        $horizon = (int) $request->query('horizon', self::HORIZON);
        if (! in_array($horizon, self::PILIHAN_HORIZON, true)) {
            $horizon = self::HORIZON;
        }

        $runs = $this->pilihRun($komoditas, $wilayah, $modelDipilih, $strategi);

        $data = [
            'grafik'   => null,
            'kolom'    => [],
            'baris'    => [],
            'akurasi'  => [],
            'opsiAwal' => [],
            'awal'     => null,
        ];

                if ($runs) {
            $data = $tab === 'backtest'
                ? $this->dataBacktest($request, $komoditas, $wilayah, $runs, $tampilNaive, $horizon)
                : $this->dataForecast($komoditas, $wilayah, $runs, $tampilNaive, $horizon);

            if ($request->boolean('unduh') && $data['baris']) {
                return $this->unduhCsv($komoditas, $wilayah, $tab, $data['kolom'], $data['baris']);
            }
        }

        return view('prediksi.indexadmin', array_merge($data, [
            'tab'             => $tab,
            'komoditas'       => $komoditas,
            'daftarKomoditas' => self::KOMODITAS,
            'semuaModel'      => $semuaModel,
            'modelDipilih'    => $modelDipilih,
            'tampilNaive'     => $tampilNaive,
            'strategi'        => $strategi,
            'horizon'         => $horizon,
            'pilihanHorizon'  => self::PILIHAN_HORIZON,
            'runs'            => $runs,
            'warna'           => self::WARNA,
            'wilayah'       => $wilayah,
            'daftarWilayah' => self::WILAYAH,
        ]));
    }

    /**
     * Memilih satu run evaluasi per model: horizon 30, status berhasil,
     * punya baris di hasil_prediksi, pada data terbaru (tanggal_berakhir
     * terbaru), lalu RMSE validasi terendah.
     */
    private function pilihRun(int $komoditas, int $wilayah, array $namaModel, ?string $strategi): array
    {
        if (! $namaModel) {
            return [];
        }

        $kandidat = DB::table('evaluasi_model as e')
            ->join('model as m', 'm.id_model', '=', 'e.id_model')
            ->where('e.id_komoditas', $komoditas)
            ->where('e.id_wilayah', $wilayah)
            ->where('e.horizon', self::HORIZON)
            ->where('e.status', 'berhasil')
            ->whereNotNull('e.rmse_validasi')
            ->whereExists(function ($q) {
                $q->select(DB::raw(1))
                    ->from('hasil_prediksi as p')
                    ->whereColumn('p.id_evaluasi', 'e.id_evaluasi');
            })
            ->select('e.*', 'm.nama_model')
            ->get();

        if ($strategi) {
            $kandidat = $kandidat->filter(
                fn ($r) => $this->strategiDariKode((string) $r->kode_skenario) === $strategi
            );
        }

        $terbaruGlobal = $kandidat->max('tanggal_berakhir');
        $hasil = [];

        foreach ($namaModel as $nama) {
            $milikModel = $kandidat->where('nama_model', $nama);
            if ($milikModel->isEmpty()) {
                continue;
            }

            // Utamakan data terbaru yang sama antar model; kalau model ini
            // belum punya run di tanggal itu, pakai data terbarunya sendiri.
            $pakai = $milikModel->where('tanggal_berakhir', $terbaruGlobal);
            if ($pakai->isEmpty()) {
                $pakai = $milikModel->where('tanggal_berakhir', $milikModel->max('tanggal_berakhir'));
            }

            $hasil[$nama] = $pakai->sortBy('rmse_validasi')->first();
        }

        return $hasil;
    }

/** K01-K03 = ST-1, K04-K06 = ST-2, K07-K09 = ST-3 (urut per strategi, lalu model). */
private function strategiDariKode(string $kode): ?string
{
    if (! preg_match('/(\d+)/', $kode, $m)) {
        return null;
    }

    return 'ST-' . (intdiv(((int) $m[1]) - 1, 3) + 1);
}

    private function hargaMap(int $komoditas, int $wilayah, string $dari, string $sampai): array
    {
        return DB::table('data_harga')
            ->where('id_komoditas', $komoditas)
            ->where('id_wilayah', $wilayah)
            ->whereBetween(DB::raw('DATE(tanggal)'), [$dari, $sampai])
            ->selectRaw('DATE(tanggal) as tgl, harga')
            ->pluck('harga', 'tgl')
            ->map(fn ($v) => (float) (round($v / 100) * 100))
            ->all();
    }

    private function hitungMetrik(array $pasangan): array
    {
        $n = count($pasangan);
        if ($n === 0) {
            return ['rmse' => null, 'mae' => null, 'mape' => null, 'r2' => null];
        }

        $sumSq = $sumAbs = $sumPct = $sumA = 0.0;
        $nPct = 0;

        foreach ($pasangan as [$a, $p]) {
            $e = $a - $p;
            $sumSq  += $e * $e;
            $sumAbs += abs($e);
            $sumA   += $a;
            if ($a > 0) {
                $sumPct += abs($e / $a);
                $nPct++;
            }
        }

        $rata = $sumA / $n;
        $ssTot = 0.0;
        foreach ($pasangan as [$a, $p]) {
            $ssTot += ($a - $rata) ** 2;
        }

        return [
            'rmse' => sqrt($sumSq / $n),
            'mae'  => $sumAbs / $n,
            'mape' => $nPct ? $sumPct / $nPct * 100 : null,
            'r2'   => $ssTot > 0 ? 1 - $sumSq / $ssTot : null,
        ];
    }

    private function dataBacktest(Request $request, int $komoditas, int $wilayah, array $runs, bool $tampilNaive, int $horizon): array
    {
        $kosong = ['grafik' => null, 'kolom' => [], 'baris' => [], 'akurasi' => [], 'opsiAwal' => [], 'awal' => null];

        $idRun = collect($runs)->pluck('id_evaluasi')->all();

        $opsiAwal = DB::table('hasil_prediksi')
            ->whereIn('id_evaluasi', $idRun)
            ->where('jenis', 'backtest')
            ->select('tanggal_awal')
            ->distinct()
            ->orderByDesc('tanggal_awal')
            ->pluck('tanggal_awal')
            ->all();

        if (! $opsiAwal) {
            return $kosong;
        }

        $awal = in_array($request->query('awal'), $opsiAwal, true) ? $request->query('awal') : $opsiAwal[0];

        $pasangan  = ['Naive' => ['semua' => []]];
        $barisAwal = [];
        $hargaAwal = null;
        $pertama   = array_key_first($runs);

        foreach ($runs as $nama => $run) {
            $pasangan[$nama]  = ['semua' => []];
            $barisAwal[$nama] = [];

            $rows = DB::table('hasil_prediksi as p')
                ->join('data_harga as h', function ($j) use ($komoditas, $wilayah) {
                    $j->on('h.tanggal', '=', 'p.tanggal_prediksi')
                        ->where('h.id_komoditas', '=', $komoditas)
                        ->where('h.id_wilayah', '=', $wilayah);
                })
                ->join('data_harga as h0', function ($j) use ($komoditas, $wilayah) {
                    $j->on('h0.tanggal', '=', 'p.tanggal_awal')
                        ->where('h0.id_komoditas', '=', $komoditas)
                        ->where('h0.id_wilayah', '=', $wilayah);
                })
                ->where('p.id_evaluasi', $run->id_evaluasi)
                ->where('p.jenis', 'backtest')
                ->get([
                    'p.tanggal_awal', 'p.tanggal_prediksi', 'p.harga_prediksi',
                    'h.harga as aktual', 'h0.harga as harga_awal',
                ]);

            foreach ($rows as $r) {
                // Hari ke-N dari titik awal. Hanya hari 1..horizon yang dipakai.
                $langkah = (int) round((strtotime($r->tanggal_prediksi) - strtotime($r->tanggal_awal)) / 86400);
                if ($langkah > $horizon) {
                    continue;
                }

                $a = (float) $r->aktual;
                $p = (float) $r->harga_prediksi;
                $n = (float) $r->harga_awal;

                $pasangan[$nama]['semua'][] = [$a, $p];

                // Naive dihitung sekali, dari run pertama.
                if ($nama === $pertama) {
                    $pasangan['Naive']['semua'][] = [$a, $n];
                }

                if ($r->tanggal_awal === $awal) {
                    $barisAwal[$nama][$r->tanggal_prediksi] = (float) (round($p / 100) * 100);
                    $hargaAwal = (float) (round($n / 100) * 100);
                }
            }
        }

        // Tabel akurasi: tiap model dibandingkan dengan RMSE naive.
        $rmseNaive = $this->hitungMetrik($pasangan['Naive']['semua'])['rmse'];
        $akurasi = [];

        foreach ($runs as $nama => $run) {
            $m = $this->hitungMetrik($pasangan[$nama]['semua']);

            $akurasi[] = $m + [
                'label'      => $nama,
                'run'        => $run,
                'rmse_naive' => $rmseNaive,
                'selisih'    => ($rmseNaive && $m['rmse'] !== null)
                    ? ($rmseNaive - $m['rmse']) / $rmseNaive * 100
                    : null,
            ];
        }

        // Tanggal grafik: 14 hari sebelum titik awal + $horizon hari prediksi.
        $carbon = Carbon::parse($awal);
        $riwayat = [];
        for ($k = self::RIWAYAT; $k >= 0; $k--) {
            $riwayat[] = $carbon->copy()->subDays($k)->toDateString();
        }
        $keDepan = [];
        for ($k = 1; $k <= $horizon; $k++) {
            $keDepan[] = $carbon->copy()->addDays($k)->toDateString();
        }
        $semua = array_merge($riwayat, $keDepan);

        $aktual = $this->hargaMap($komoditas, $wilayah, $semua[0], end($semua));
        $h0     = $aktual[$awal] ?? $hargaAwal;

        $series = [['name' => 'Aktual', 'data' => array_map(fn ($t) => $aktual[$t] ?? null, $semua)]];
        $warna  = ['#1d273b'];
        $lebar  = [3];
        $putus  = [0];

        if ($tampilNaive) {
            $series[] = ['name' => 'Naive', 'data' => array_map(fn ($t) => $t >= $awal ? $h0 : null, $semua)];
            $warna[]  = '#adb5bd';
            $lebar[]  = 2;
            $putus[]  = 3;
        }

        foreach ($runs as $nama => $run) {
            $series[] = ['name' => $nama, 'data' => array_map(
                fn ($t) => $t === $awal ? $h0 : ($barisAwal[$nama][$t] ?? null),
                $semua
            )];
            $warna[] = self::WARNA[$nama] ?? '#4263eb';
            $lebar[] = 2;
            $putus[] = self::GARIS[$nama] ?? 4;
        }

        // Tabel detail harian.
        $kolom = array_merge(['Tanggal', 'Aktual'], array_keys($runs), ['Paling dekat']);
        $baris = [];

        foreach ($keDepan as $t) {
            $a = $aktual[$t] ?? null;
            $b = [$t, $a];
            $terdekat = null;
            $jarak = null;

            foreach ($runs as $nama => $run) {
                $p = $barisAwal[$nama][$t] ?? null;
                $b[] = $p;

                if ($a !== null && $p !== null && ($jarak === null || abs($p - $a) < $jarak)) {
                    $jarak = abs($p - $a);
                    $terdekat = $nama;
                }
            }

            $b[] = $terdekat;
            $baris[] = $b;
        }

        return [
            'grafik' => [
                'kategori'   => array_map(fn ($t) => Carbon::parse($t)->format('d M'), $semua),
                'series'     => $series,
                'warna'      => $warna,
                'lebar'      => $lebar,
                'putus'      => $putus,
                'awalLabel'  => $carbon->format('d M'),
                'akhirLabel' => Carbon::parse(end($semua))->format('d M'),
                'teks'       => $horizon . ' hari prediksi',
            ],
            'kolom'    => $kolom,
            'baris'    => $baris,
            'akurasi'  => $akurasi,
            'opsiAwal' => $opsiAwal,
            'awal'     => $awal,
        ];
    }

    private function dataForecast(int $komoditas, int $wilayah, array $runs, bool $tampilNaive, int $horizon): array
    {
        $kosong = ['grafik' => null, 'kolom' => [], 'baris' => [], 'akurasi' => [], 'opsiAwal' => [], 'awal' => null];

        $forecast = [];
        $awal = null;

        foreach ($runs as $nama => $run) {
            $rows = DB::table('hasil_prediksi')
                ->where('id_evaluasi', $run->id_evaluasi)
                ->where('jenis', 'forecast')
                ->orderBy('tanggal_prediksi')
                ->get(['tanggal_awal', 'tanggal_prediksi', 'harga_prediksi']);

            foreach ($rows as $r) {
                $forecast[$nama][$r->tanggal_prediksi] = (float) (round($r->harga_prediksi / 100) * 100);
                if ($awal === null || $r->tanggal_awal > $awal) {
                    $awal = $r->tanggal_awal;
                }
            }
        }

        if ($awal === null) {
            return $kosong;
        }

        $carbon = Carbon::parse($awal);
        $riwayat = [];
        for ($k = self::RIWAYAT; $k >= 0; $k--) {
            $riwayat[] = $carbon->copy()->subDays($k)->toDateString();
        }

        $tanggalForecast = [];
        foreach ($forecast as $perModel) {
            $tanggalForecast = array_merge($tanggalForecast, array_keys($perModel));
        }
        $tanggalForecast = array_values(array_unique($tanggalForecast));

        // Hanya ambil tanggal forecast yang setelah titik awal ($awal)
        $tanggalForecast = array_values(array_filter(
            $tanggalForecast,
            fn ($t) => $t > $awal
        ));
        sort($tanggalForecast);

        // Hanya $horizon hari pertama setelah data terakhir.
        $tanggalForecast = array_slice($tanggalForecast, 0, $horizon);

        $semua  = array_merge($riwayat, $tanggalForecast);
        $aktual = $this->hargaMap($komoditas, $wilayah, $riwayat[0], $awal);
        $h0     = $aktual[$awal] ?? null;

        $series = [['name' => 'Aktual', 'data' => array_map(fn ($t) => $aktual[$t] ?? null, $semua)]];
        $warna  = ['#1d273b'];
        $lebar  = [3];
        $putus  = [0];

        if ($tampilNaive && $h0 !== null) {
            $series[] = ['name' => 'Naive', 'data' => array_map(fn ($t) => $t >= $awal ? $h0 : null, $semua)];
            $warna[]  = '#adb5bd';
            $lebar[]  = 2;
            $putus[]  = 3;
        }

        foreach ($runs as $nama => $run) {
            $series[] = ['name' => $nama, 'data' => array_map(
                fn ($t) => $t === $awal ? $h0 : ($t > $awal ? ($forecast[$nama][$t] ?? null) : null),
                $semua
            )];
            $warna[] = self::WARNA[$nama] ?? '#4263eb';
            $lebar[] = 2;
            $putus[] = self::GARIS[$nama] ?? 4;
        }

        $kolom = array_merge(['Tanggal'], array_keys($runs));
        $baris = [];

        foreach ($tanggalForecast as $t) {
            $b = [$t];
            foreach ($runs as $nama => $run) {
                $b[] = $forecast[$nama][$t] ?? null;
            }
            $baris[] = $b;
        }

        return [
            'grafik' => [
                'kategori'   => array_map(fn ($t) => Carbon::parse($t)->format('d M'), $semua),
                'series'     => $series,
                'warna'      => $warna,
                'lebar'      => $lebar,
                'putus'      => $putus,
                'awalLabel'  => $carbon->format('d M'),
                'akhirLabel' => Carbon::parse(end($semua))->format('d M'),
                'teks'       => $horizon . ' hari ke depan',
            ],
            'kolom'    => $kolom,
            'baris'    => $baris,
            'akurasi'  => [],
            'opsiAwal' => [],
            'awal'     => $awal,
        ];
    }

    private function unduhCsv(int $komoditas, int $wilayah, string $tab, array $kolom, array $baris)
    {
        $nama = sprintf('prediksi-%s-k%d-w%d-%s.csv', $tab, $komoditas, $wilayah, now()->format('Ymd-His'));

        return response()->streamDownload(function () use ($kolom, $baris) {
            $out = fopen('php://output', 'w');
            fwrite($out, "\xEF\xBB\xBF"); // BOM agar Excel membaca UTF-8
            fputcsv($out, $kolom);
            foreach ($baris as $b) {
                fputcsv($out, array_map(fn ($v) => $v === null ? '' : (is_numeric($v) ? (int) round($v / 100) * 100 : $v), $b));
            }
            fclose($out);
        }, $nama, ['Content-Type' => 'text/csv; charset=UTF-8']);
    }
}
