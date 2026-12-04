@extends('layouts.admin.tabler')

@section('content')
    <x-admin.page-header pretitle="Overview" title="Model" />

    <div class="page-body">
        <div class="container-xl">
            <div class="row row-cards">

                {{-- Model aktif --}}
                <div class="col-12">
                    <x-admin.card title="Model Aktif">
                        <div class="row g-4">
                            <div class="col-lg-7">
                                <x-admin.table :columns="[
                                    'Komoditas',
                                    'Wilayah',
                                    'Model',
                                    ['label' => 'RMSE', 'align' => 'right'],
                                    ['label' => 'MAPE', 'align' => 'right'],
                                    ['label' => 'R²', 'align' => 'right'],
                                    'Terakhir dilatih',
                                ]">
                                    @forelse ($active as $m)
                                        <tr>
                                            <td>{{ $m['commodity'] }}</td>
                                            <td>{{ $m['region'] }}</td>
                                            <td><span class="badge bg-primary-lt">{{ $m['model'] }}</span></td>
                                            <td class="text-end">{{ number_format($m['rmse'], 1, ',', '.') }}</td>
                                            <td class="text-end">{{ number_format($m['mape'], 2, ',', '.') }}%</td>
                                            <td class="text-end">
                                                {{ isset($m['r2']) ? number_format($m['r2'], 3, ',', '.') : '-' }}</td>
                                            <td class="text-secondary">
                                                {{ $m['trained']?->translatedFormat('d M Y') ?? '-' }}</td>
                                        </tr>
                                    @empty
                                        <tr>
                                            <td colspan="7" class="text-center text-secondary py-3">
                                                Belum ada model aktif untuk horizon {{ $horizonAktif }} hari.
                                            </td>
                                        </tr>
                                    @endforelse
                                </x-admin.table>
                            </div>
                            <div class="col-lg-5">
                                <h4>Keterangan Model Terbaik</h4>
                                <p class="text-secondary mb-2">
                                    Model aktif adalah model terbaik hasil riset multi-seed untuk prediksi horizon {{ $horizonAktif }} hari. Setiap komoditas menggunakan arsitektur terpilih:
                                </p>
                                <ul class="text-secondary ps-3 mb-2" style="font-size: 13.5px;">
                                    <li><strong>Kota Surabaya:</strong> Cabai Rawit (LSTM, lag suhu 60h), Cabai Merah Keriting (LSTM, lag suhu 28h), dan Bawang Merah (BiLSTM, lag suhu 60h).</li>
                                    <li><strong>Kota Malang:</strong> Cabai Rawit (LSTM, lag kelembapan 60h), Cabai Merah Keriting (LSTM, lag curah hujan 21h), dan Bawang Merah (BiLSTM, lag suhu 60h).</li>
                                </ul>
                                <p class="text-secondary mb-3">
                                    Pemicu ini akan menjalankan inferensi 30 hari ke depan menggunakan bobot model terbaik pada data harga historis terbaru.
                                </p>
                                <button type="button" class="btn btn-primary" id="btn-predict-daily">
                                    <svg xmlns="http://www.w3.org/2000/svg" class="icon icon-tabler icon-tabler-player-play" width="24" height="24" viewBox="0 0 24 24" stroke-width="2" stroke="currentColor" fill="none" stroke-linecap="round" stroke-linejoin="round"><path stroke="none" d="M0 0h24v24H0z" fill="none"/><path d="M7 4v16l13 -8z" /></svg>
                                    Jalankan Prediksi Harian Sekarang
                                </button>
                            </div>
                        </div>
                    </x-admin.card>
                </div>

                {{-- Retraining --}}
                <div class="col-12">
                    <x-admin.card title="Retraining Model">
                        <div class="row g-3">
                            <div class="col-lg-4">
                                <form id="train-form" class="border rounded-3 p-3 h-100" novalidate>
                                    <div class="mb-3">
                                        <label class="form-label">Komoditas</label>
                                        <select class="form-select" name="komoditas" id="select-komoditas" required>
                                            @foreach ($commodities as $id => $nama)
                                                <option value="{{ $id }}">{{ $nama }}</option>
                                            @endforeach
                                        </select>
                                    </div>

                                    <div class="mb-3">
                                        <label class="form-label">Periode data</label>
                                        <div class="row g-2">
                                            <div class="col-6"><input type="date" name="dari" class="form-control"
                                                    value="2022-01-01" aria-label="Dari tanggal"></div>
                                            <div class="col-6"><input type="date" name="sampai" class="form-control"
                                                    value="{{ now()->toDateString() }}" aria-label="Sampai tanggal"></div>
                                        </div>
                                    </div>

                                    <div class="mb-3">
                                        @csrf
                                        <label class="form-label">Model</label>
                                        <select class="form-select" name="model" id="select-model" required>
                                            {{-- Arsitektur champion ditampilkan via hint JS di bawah --}}
                                            <option value="LSTM">LSTM</option>
                                            <option value="BiLSTM">BiLSTM</option>
                                            <option value="GRU">GRU</option>
                                        </select>
                                        <div class="form-text" id="arch-hint"></div>
                                    </div>

                                    <div class="mb-3">
                                        <label class="form-label">Horizon Prediksi</label>
                                        <select class="form-select" name="horizon" required>
                                            <option value="30" selected>30 hari</option>
                                            <option value="7">7 hari</option>
                                            <option value="1">1 hari</option>
                                        </select>
                                    </div>

                                    <div class="mb-3">
                                        <label class="form-label">Strategi Training</label>
                                        <select class="form-select" name="strategi" required>
                                            <option value="ST-1" selected>ST-1 — 50 epoch</option>
                                            <option value="ST-2">ST-2 — 100 epoch</option>
                                            <option value="ST-3">ST-3 — 100 epoch, patience 5</option>
                                        </select>
                                    </div>

                                    <div class="mb-3">
                                        <label class="form-label">Wilayah Target Harga</label>
                                        <select class="form-select" name="wilayah" id="select-wilayah" required>
                                            @foreach ($wilayahList as $id => $nama)
                                                <option value="{{ $id }}">{{ $nama }}</option>
                                            @endforeach
                                        </select>
                                    </div>
                                    <div class="mb-3">
                                        <label class="form-label">Target Prediksi</label>
                                        <select class="form-select" name="target_mode" required>
                                            <option value="price">Harga langsung</option>
                                            <option value="difference" selected>Selisih harga (Differencing)</option>
                                        </select>
                                    </div>
                                    <button type="submit" id="btn-train" class="btn btn-primary w-100">
                                        <i class="ti ti-player-play"></i> Training
                                    </button>
                                </form>
                            </div>

                            <div class="col-lg-4">
                                <div class="border rounded-3 p-3 h-100">
                                    <h4 class="text-center mb-3">Tahapan Training</h4>
                                    <ol id="train-steps" class="list-unstyled m-0">
                                        @foreach ($steps as $step)
                                            <li class="d-flex align-items-center gap-2 py-2 text-secondary">
                                                <span class="step-icon"><i class="ti ti-circle"></i></span>
                                                <span>{{ $step }}</span>
                                            </li>
                                        @endforeach
                                    </ol>
                                </div>
                            </div>

                            <div class="col-lg-4">
                                <div class="border rounded-3 p-3 h-100">
                                    <h4 class="text-center mb-3">Hasil Training</h4>
                                    <div id="train-result">
                                        <div class="text-center text-secondary py-4">
                                            <i class="ti ti-chart-dots fs-1 d-block mb-2"></i>
                                            Belum ada hasil. Pilih model lalu klik Training.
                                        </div>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </x-admin.card>
                </div>

                {{-- Riwayat training --}}
                <div class="col-12">
                    <x-admin.card title="Riwayat Training" :flush="true">
                        <x-admin.table :columns="[
                            'No',
                            'Nama Model',
                            'Komoditas',
                            'Wilayah',
                            'Horizon',
                            'Tanggal Train',
                            'Dataset (periode)',
                            ['label' => 'RMSE', 'align' => 'right'],
                            ['label' => 'MAE', 'align' => 'right'],
                            ['label' => 'MAPE', 'align' => 'right'],
                            ['label' => 'R²', 'align' => 'right'],
                            'Status',
                        ]">
                            @forelse ($history as $row)
                                <tr>
                                    <td>{{ $history->firstItem() + $loop->index }}</td>
                                    <td class="fw-bold">{{ $row['model'] }}</td>
                                    <td>{{ $row['commodity'] }}</td>
                                    <td>{{ $row['region'] }}</td>
                                    <td>{{ $row['horizon'] ? $row['horizon'] . ' hari' : '-' }}</td>
                                    <td>{{ $row['trained']?->translatedFormat('d M Y') ?? '-' }}</td>
                                    <td class="text-secondary">{{ $row['period'] }}</td>
                                    <td class="text-end">
                                        {{ $row['rmse'] ? number_format($row['rmse'], 1, ',', '.') : '-' }}</td>
                                    <td class="text-end">
                                        {{ $row['mae'] ? number_format($row['mae'], 1, ',', '.') : '-' }}</td>
                                    <td class="text-end">
                                        {{ $row['mape'] ? number_format($row['mape'], 2, ',', '.') . '%' : '-' }}</td>
                                    <td class="text-end">
                                        {{ isset($row['r2']) ? number_format($row['r2'], 3, ',', '.') : '-' }}</td>
                                    <td><x-admin.badge :status="$row['status']" /></td>
                                </tr>
                            @empty
                                <tr>
                                    <td colspan="12" class="text-center text-secondary py-3">
                                        Belum ada riwayat training.
                                    </td>
                                </tr>
                            @endforelse
                        </x-admin.table>

                        <x-slot name="footer">
                            {{ $history->links('vendor.pagination.tabler') }}
                        </x-slot>
                    </x-admin.card>
                </div>

            </div>
        </div>
    </div>
@endsection

@push('myscript')
    <script>
        (function() {
            const form = document.getElementById('train-form');
            if (!form) return;

            const result = document.getElementById('train-result');
            const button = document.getElementById('btn-train');
            const steps = Array.from(
                document.querySelectorAll('#train-steps li')
            );

            const startUrl = @json(route('model.train'));
            const statusUrl = @json(route('model.train.status'));
            const csrf = form.querySelector('[name="_token"]').value;

            const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

            function formatNumber(value, digits = 2) {
                return Number(value).toLocaleString('id-ID', {
                    minimumFractionDigits: digits,
                    maximumFractionDigits: digits
                });
            }

            function updateTrainingSteps(stageIndex, status) {
                const ICONS = {
                    wait: '<i class="ti ti-circle"></i>',
                    run: '<span class="spinner-border spinner-border-sm text-primary" role="status"></span>',
                    done: '<i class="ti ti-circle-check text-green"></i>',
                    error: '<i class="ti ti-alert-circle text-danger"></i>'
                };

                steps.forEach((step, index) => {
                    let state = 'wait';

                    if (status === 'completed') {
                        state = 'done';
                    } else if (status === 'failed' && index === stageIndex) {
                        state = 'error';
                    } else if (index < stageIndex) {
                        state = 'done';
                    } else if (index === stageIndex) {
                        state = 'run';
                    }

                    step.querySelector('.step-icon').innerHTML = ICONS[state];

                    step.classList.toggle('text-secondary', state === 'wait');
                    step.classList.toggle('fw-bold', state === 'run');
                });
            }

            function showError(message) {
                result.replaceChildren();

                const box = document.createElement('div');
                box.className = 'alert alert-danger mb-0';
                box.textContent = message || 'Training gagal.';
                result.appendChild(box);
            }

            function showProgress(message) {
                result.innerHTML = `
            <div class="text-center py-4">
                <div class="spinner-border text-primary"
                     role="status"></div>
                <div class="text-secondary small mt-3"></div>
            </div>`;

                result.querySelector('.text-secondary').textContent = message;
            }

            function showResult(data) {
                const metrics = data.metrik || {};
                const naive = data.metrik_naive || {};
                const fmt3 = v => v == null ? '-' : formatNumber(v, 3);

                result.innerHTML = `
            <div class="alert alert-success">
                Training selesai. Hasil berasal dari ML service.
            </div>

            <div class="small text-secondary mb-3">
                Skenario: <strong class="scenario"></strong>
            </div>

            <div class="table-responsive">
                <table class="table table-sm table-vcenter">
                    <tbody>
                        <tr><th>Model</th><td class="model"></td></tr>
                        <tr><th>Horizon</th><td class="horizon"></td></tr>
                        <tr><th>Konfigurasi</th><td class="config"></td></tr>
                        <tr><th>Strategi</th><td class="strategy"></td></tr>
                        <tr><th>Epoch aktual</th><td class="epoch"></td></tr>
                        <tr><th>Parameter model</th><td class="parameters"></td></tr>
                        <tr><th>RMSE</th><td>${formatNumber(metrics.rmse)}</td></tr>
                        <tr><th>MAE</th><td>${formatNumber(metrics.mae)}</td></tr>
                        <tr><th>MAPE</th><td>${formatNumber(metrics.mape)}%</td></tr>
                        <tr><th>R²</th><td>${fmt3(metrics.r2)}</td></tr>
                        <tr><th>RMSE naive</th><td>${formatNumber(naive.rmse)}</td></tr>
                        <tr><th>MAE naive</th><td>${formatNumber(naive.mae)}</td></tr>
                        <tr><th>MAPE naive</th><td>${formatNumber(naive.mape)}%</td></tr>
                        <tr><th>R² naive</th><td>${fmt3(naive.r2)}</td></tr>
                        <tr><th>Durasi</th><td>${formatNumber(data.durasi_detik, 1)} detik</td></tr>
                    </tbody>
                </table>
            </div>`;

                result.querySelector('.scenario').textContent =
                    data.kode_skenario ?? '-';
                result.querySelector('.model').textContent = data.model ?? '-';
                result.querySelector('.horizon').textContent =
                    data.horizon ? `${data.horizon} hari` : '-';
                result.querySelector('.config').textContent =
                    `${data.units ?? '-'} unit · dropout ${data.dropout ?? '-'} · LR ${data.learning_rate ?? '-'}`;
                result.querySelector('.strategy').textContent =
                    data.strategi ?? '-';
                result.querySelector('.epoch').textContent =
                    data.epoch_aktual ?? '-';
                result.querySelector('.parameters').textContent =
                    Number(data.jumlah_parameter ?? 0).toLocaleString('id-ID');
            }

            async function fetchJson(url, options = {}) {
                const response = await fetch(url, options);
                const payload = await response.json();

                if (!response.ok) {
                    const validationErrors = payload.errors ?
                        Object.values(payload.errors).flat().join(' ') :
                        '';

                    let detail = payload.detail;
                    if (Array.isArray(detail)) {
                        detail = detail
                            .map(e => `${(e.loc || []).slice(1).join('.')}: ${e.msg}`)
                            .join('; ');
                    } else if (detail && typeof detail === 'object') {
                        detail = JSON.stringify(detail);
                    }

                    throw new Error(
                        validationErrors ||
                        detail ||
                        payload.message ||
                        `Request gagal (${response.status}).`
                    );
                }

                return payload;
            }

            form.addEventListener('submit', async function(event) {
                event.preventDefault();

                if (!form.reportValidity()) return;

                if (form.dari.value > form.sampai.value) {
                    showError('Tanggal awal tidak boleh melewati tanggal akhir.');
                    return;
                }

                button.disabled = true;

                // Reset seluruh indikator tahapan.
                updateTrainingSteps(-1, 'running');
                showProgress('Mengirim permintaan ke ML service...');

                try {
                    await fetchJson(startUrl, {
                        method: 'POST',
                        headers: {
                            'Accept': 'application/json',
                            'X-CSRF-TOKEN': csrf
                        },
                        body: new FormData(form)
                    });

                    while (true) {
                        await sleep(2000);

                        const status = await fetchJson(statusUrl, {
                            method: 'GET',
                            headers: {
                                'Accept': 'application/json'
                            }
                        });

                        // Perbarui ikon berdasarkan progres dari FastAPI.
                        updateTrainingSteps(
                            status.stage_index,
                            status.status
                        );

                        if (status.status === 'completed') {
                            showResult(status.result);

                            if (window.Swal) {
                                Swal.fire({
                                    icon: 'success',
                                    title: 'Training selesai',
                                    text: `Skenario ${status.result.kode_skenario} berhasil dijalankan.`
                                });
                            }

                            break;
                        }

                        if (status.status === 'failed') {
                            throw new Error(
                                status.error || 'Training gagal.'
                            );
                        }

                        showProgress(
                            'Training berjalan di ML service. Menunggu hasil...'
                        );
                    }
                } catch (error) {
                    updateTrainingSteps(-1, 'failed');
                    showError(error.message);

                    if (window.Swal) {
                        Swal.fire({
                            icon: 'error',
                            title: 'Training gagal',
                            text: error.message
                        });
                    }
                } finally {
                    button.disabled = false;
                }
            });

        })();
    </script>
    <script>
        // Konfigurasi champion per wilayah × komoditas (ST-1 50 epoch + lag cuaca optimal + best seed)
        // Sesuai model_registry.json dan hasil eksperimen 3 model ST-1
        const CHAMPION_INFO = {
            // Kota Surabaya (w37)
            '37-1': { model: 'LSTM',   info: 'LSTM · ST-1 (50 ep) · window 28 · LR 0.01 · dropout 0.3 · harga+kalender+lag (suhu 60h) · seed 24' },
            '37-2': { model: 'LSTM',   info: 'LSTM · ST-1 (50 ep) · window 28 · LR 0.01 · dropout 0.3 · harga+kalender+lag (suhu 28h) · seed 10' },
            '37-3': { model: 'BiLSTM', info: 'BiLSTM · ST-1 (50 ep) · window 28 · LR 0.01 · dropout 0.3 · harga+cuaca+lag (suhu 60h) · seed 42' },
            // Kota Malang (w32)
            '32-1': { model: 'LSTM',   info: 'LSTM · ST-1 (50 ep) · window 28 · LR 0.01 · dropout 0.3 · harga+kalender+lag (kelembapan 60h) · seed 6' },
            '32-2': { model: 'LSTM',   info: 'LSTM · ST-1 (50 ep) · window 28 · LR 0.01 · dropout 0.3 · harga+kalender+lag (curah_hujan 21h) · seed 42' },
            '32-3': { model: 'BiLSTM', info: 'BiLSTM · ST-1 (50 ep) · window 28 · LR 0.01 · dropout 0.3 · harga+cuaca+lag (suhu 60h) · seed 6' },
        };

        const ARCH_INFO = {
            LSTM:   '2 lapisan LSTM (100,100) · window 28 · LR 0.01 · dropout 0.3',
            BiLSTM: '2 lapisan BiLSTM (100,100) · window 28 · LR 0.01 · dropout 0.3',
            GRU:    '2 lapisan GRU (100,100) · window 28 · LR 0.01 · dropout 0.3',
        };

        const modelSel    = document.getElementById('select-model');
        const wilayahSel  = document.getElementById('select-wilayah');
        const komoditasSel = document.getElementById('select-komoditas');
        const hint = document.getElementById('arch-hint');

        function syncHint() {
            const w = wilayahSel ? wilayahSel.value : '';
            const k = komoditasSel ? komoditasSel.value : '';
            const key = `${w}-${k}`;
            const champion = CHAMPION_INFO[key];

            if (champion) {
                const isChampion = modelSel.value === champion.model;
                hint.innerHTML = isChampion
                    ? `<span class="text-green"><i class="ti ti-award me-1"></i>Model champion riset: ${champion.info}</span>`
                    : `<span class="text-warning"><i class="ti ti-info-circle me-1"></i>${ARCH_INFO[modelSel.value]} · Model champion untuk kombinasi ini: <strong>${champion.model}</strong></span>`;
            } else {
                hint.textContent = ARCH_INFO[modelSel.value] || '';
            }
        }

        modelSel.addEventListener('change', syncHint);
        if (wilayahSel)  wilayahSel.addEventListener('change', syncHint);
        if (komoditasSel) komoditasSel.addEventListener('change', syncHint);
        syncHint();

        // Handler Jalankan Prediksi Harian
        const btnPredictDaily = document.getElementById('btn-predict-daily');
        if (btnPredictDaily) {
            btnPredictDaily.addEventListener('click', async function () {
                const confirmed = window.Swal ? (await Swal.fire({
                    title: 'Jalankan Prediksi Harian?',
                    text: 'Sistem akan memprediksi harga 30 hari ke depan untuk ketiga komoditas menggunakan model terbaik.',
                    icon: 'question',
                    showCancelButton: true,
                    confirmButtonText: 'Ya, Jalankan',
                    cancelButtonText: 'Batal'
                })).isConfirmed : confirm('Jalankan prediksi harian?');

                if (!confirmed) return;

                const origHtml = btnPredictDaily.innerHTML;
                btnPredictDaily.disabled = true;
                btnPredictDaily.innerHTML = '<span class="spinner-border spinner-border-sm me-2"></span>Menjalankan prediksi...';

                try {
                    const res = await fetch("{{ route('model.predict-daily') }}", {
                        method: 'POST',
                        headers: {
                            'Content-Type': 'application/json',
                            'X-CSRF-TOKEN': '{{ csrf_token() }}'
                        }
                    });
                    const data = await res.json();
                    if (!res.ok) throw new Error(data.detail || data.message || 'Gagal menjalankan prediksi harian.');

                    if (window.Swal) {
                        await Swal.fire({
                            icon: 'success',
                            title: 'Prediksi Berhasil!',
                            text: 'Hasil prediksi 30 hari ke depan telah diperbarui di sistem.',
                            timer: 2000
                        });
                    } else {
                        alert('Prediksi harian berhasil dijalankan.');
                    }
                    window.location.reload();
                } catch (err) {
                    if (window.Swal) {
                        Swal.fire({
                            icon: 'error',
                            title: 'Prediksi Gagal',
                            text: err.message
                        });
                    } else {
                        alert('Error: ' + err.message);
                    }
                } finally {
                    btnPredictDaily.disabled = false;
                    btnPredictDaily.innerHTML = origHtml;
                }
            });
        }
    </script>
@endpush
