{{-- Tampil di desktop (>= 1024px). Disembunyikan di mobile lewat CSS. --}}
<aside class="sidebar glass">
    <x-brand />

    <nav class="sidebar__nav" aria-label="Menu utama">
        @foreach (config('menu') as $item)
            <a href="{{ route($item['route']) }}"
                class="sidebar__link {{ request()->routeIs($item['route']) ? 'is-active' : '' }}"
                @if (request()->routeIs($item['route'])) aria-current="page" @endif>
                <x-icon :name="$item['icon']" />
                <span>{{ $item['label'] }}</span>
            </a>
        @endforeach
    </nav>

    {{-- <div class="sidebar__user">
        <x-avatar :name="auth()->user()->name ?? 'Muhammad Farid'" :src="asset('images/avatar.jpg')" />
        <div class="sidebar__user-text">
            <strong>{{ auth()->user()->name ?? 'Muhammad Farid' }}</strong>
            <small>Analis Komoditas</small>
        </div> --}}
    <div class="sidebar__user">
        @auth
            <a href="{{ route('dashboardadmin') }}" class="sidebar__login-btn">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/>
                    <rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>
                </svg>
                <span>Dashboard Admin</span>
            </a>
        @else
            <a href="{{ route('login') }}" class="sidebar__login-btn">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>
                    <polyline points="10 17 15 12 10 7"/>
                    <line x1="15" y1="12" x2="3" y2="12"/>
                </svg>
                <span>Login Admin</span>
            </a>
        @endauth
    </div>
    {{-- <a href="{{ route('notif') }}" class="icon-btn" aria-label="Notifikasi"><x-icon name="bell" :size="18" /></a> --}}
    {{-- </div> --}}
</aside>
