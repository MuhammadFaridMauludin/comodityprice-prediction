<?php

namespace App\Http\Controllers;

use App\Models\Harga;
use App\Models\Komoditas;
use Carbon\Carbon;
use Illuminate\Http\Request;

class HistorisController extends Controller
{
    private const PER_PAGE = 15;

    private const WILAYAH = [
        37 => 'Kota Surabaya',
        32 => 'Kota Malang',
    ];

    public function index(Request $request)
    {
        // --- Wilayah ---
        $wilayah = (int) $request->query('wilayah', 37);
        if (! array_key_exists($wilayah, self::WILAYAH)) {
            $wilayah = 37;
        }
        $wilayahName = self::WILAYAH[$wilayah];

        // --- Komoditas ---
        $komoditas = Komoditas::orderBy('id_komoditas')->get();
        $tabs      = $komoditas->pluck('nama_komoditas', 'id_komoditas')->all();

        $activeId = (int) $request->query('komoditas', $komoditas->first()->id_komoditas);
        if (! array_key_exists($activeId, $tabs)) {
            $activeId = array_key_first($tabs);
        }

        // --- Rentang tanggal ---
        $batasMin = Harga::where('id_komoditas', $activeId)
            ->where('id_wilayah', $wilayah)
            ->min('tanggal');
        $batasMax = Harga::where('id_komoditas', $activeId)
            ->where('id_wilayah', $wilayah)
            ->max('tanggal');

        // Fallback jika belum ada data
        if (! $batasMin || ! $batasMax) {
            return view('data.index', [
                'wilayahList' => self::WILAYAH,
                'wilayah'     => $wilayah,
                'wilayahName' => $wilayahName,
                'tabs'        => $tabs,
                'active'      => $activeId,
                'rows'        => collect(),
                'total'       => 0,
                'average'     => 0,
                'dari'        => now()->subDays(29)->toDateString(),
                'sampai'      => now()->toDateString(),
                'min'         => now()->subDays(29)->toDateString(),
                'max'         => now()->toDateString(),
            ]);
        }

        $minDate = Carbon::parse($batasMin)->startOfDay();
        $maxDate = Carbon::parse($batasMax)->startOfDay();

        $sampai = $this->parseDate($request->query('sampai'), $maxDate, $minDate, $maxDate);
        $dari   = $this->parseDate(
            $request->query('dari'),
            $maxDate->copy()->subDays(29),
            $minDate,
            $maxDate
        );
        if ($dari->gt($sampai)) {
            [$dari, $sampai] = [$sampai, $dari];
        }

        // --- Query database (paginate langsung di DB) ---
        $query = Harga::where('id_komoditas', $activeId)
            ->where('id_wilayah', $wilayah)
            ->whereBetween('tanggal', [$dari->toDateString(), $sampai->toDateString()])
            ->orderBy('tanggal', 'desc');

        $total   = $query->count();
        $average = (int) round($query->avg('harga') ?? 0);

        $paginator = $query->paginate(self::PER_PAGE)->withQueryString();

        // Hitung selisih hari-ke-hari (bandingkan dengan tanggal sebelumnya)
        $rows = $paginator->through(function ($r) use ($activeId, $wilayah) {
            $prev = Harga::where('id_komoditas', $activeId)
                ->where('id_wilayah', $wilayah)
                ->where('tanggal', '<', $r->tanggal)
                ->orderBy('tanggal', 'desc')
                ->value('harga');

            return [
                'date'  => Carbon::parse($r->tanggal)->translatedFormat('d M Y'),
                'price' => $r->harga,
                'diff'  => $prev ? ($r->harga - $prev) / $prev * 100 : 0,
            ];
        });

        return view('data.index', [
            'wilayahList' => self::WILAYAH,
            'wilayah'     => $wilayah,
            'wilayahName' => $wilayahName,
            'tabs'        => $tabs,
            'active'      => $activeId,
            'rows'        => $rows,
            'total'       => $total,
            'average'     => $average,
            'dari'        => $dari->toDateString(),
            'sampai'      => $sampai->toDateString(),
            'min'         => $minDate->toDateString(),
            'max'         => $maxDate->toDateString(),
        ]);
    }

    private function parseDate(?string $value, Carbon $fallback, Carbon $min, Carbon $max): Carbon
    {
        try {
            $date = $value
                ? Carbon::createFromFormat('Y-m-d', $value)->startOfDay()
                : $fallback->copy();
        } catch (\Throwable $e) {
            $date = $fallback->copy();
        }

        return $date->lt($min) ? $min->copy() : ($date->gt($max) ? $max->copy() : $date);
    }
}
