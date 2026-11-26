{{-- Tampil di mobile/tablet (< 1024px). --}}
<header class="topbar glass">
    <x-brand />
    <div class="topbar__actions">
        <a href="{{ auth()->check() ? route('dashboardadmin') : route('login') }}" 
           class="topbar__btn-circle" 
           aria-label="Login Admin" 
           title="Login Admin">
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>
                <polyline points="10 17 15 12 10 7"/>
                <line x1="15" y1="12" x2="3" y2="12"/>
            </svg>
        </a>
    </div>
</header>



