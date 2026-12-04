// The macOS button links to the /mac short link (the Worker counts the click and follows releases.json).
// The page only fills in the version label: from releases.json, or from GitHub's latest release when that fails.
// The Windows button is the Microsoft Store listing and is never rewritten here (see tests/test_store_link.py).
async function fetchJson(url, headers) {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch(url, {
      headers,
      signal: controller.signal,
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
    });
    return response.ok ? await response.json() : null;
  } catch {
    return null;
  } finally {
    clearTimeout(timeout);
  }
}

(async () => {
  const label = document.querySelector('[data-version="macos"]');
  if (!label) return;
  const manifest = await fetchJson('/releases.json', { Accept: 'application/json' });
  const entry = manifest && manifest.apps && manifest.apps['blackboard-sync'] && manifest.apps['blackboard-sync'].macos;
  if (entry && entry.distribution === 'dmg' && /^\d+\.\d+\.\d+$/.test(entry.version || '')) {
    label.textContent = `.dmg · v${entry.version}`;
    return;
  }
  const release = await fetchJson('https://api.github.com/repos/UmutYLCN/blackboard-sync/releases/latest', {
    Accept: 'application/vnd.github+json',
  });
  if (release && typeof release.tag_name === 'string' && /^v?\d+\.\d+\.\d+$/.test(release.tag_name) &&
      Array.isArray(release.assets) && release.assets.some(item => typeof item.name === 'string' && item.name.endsWith('.dmg'))) {
    label.textContent = `.dmg · ${release.tag_name}`;
  }
})();

const MIN_TO_SHOW = 100;

(async () => {
  const statsElement = document.getElementById('download-stats');
  const countElement = statsElement && statsElement.querySelector('[data-download-count]');
  if (!statsElement || !countElement) return;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8000);
  try {
    const response = await fetch('/stats.json', {
      headers: { Accept: 'application/json' },
      signal: controller.signal,
      credentials: 'omit',
      referrerPolicy: 'no-referrer',
    });
    if (!response.ok) return;
    const stats = await response.json();
    if (!stats || typeof stats.total !== 'number' || !Number.isFinite(stats.total) || stats.total < MIN_TO_SHOW) return;
    const rounded = Math.floor(stats.total / 100) * 100;
    const locale = document.documentElement.lang === 'tr' ? 'tr-TR' : 'en-US';
    countElement.textContent = `${new Intl.NumberFormat(locale).format(rounded)}+`;
    statsElement.dataset.total = String(stats.total);
    if (typeof stats.mac === 'number' && Number.isFinite(stats.mac)) {
      statsElement.dataset.mac = String(stats.mac);
    }
    if (typeof stats.windows === 'number' && Number.isFinite(stats.windows)) {
      statsElement.dataset.windows = String(stats.windows);
    }
    statsElement.hidden = false;
  } catch {
    // Keep the download counter hidden when stats are unavailable.
  } finally {
    clearTimeout(timeout);
  }
})();

const video = document.getElementById('promo-video');
const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
function applyMotionPreference() {
  video.autoplay = !reducedMotion.matches;
  if (reducedMotion.matches) {
    video.pause();
  } else {
    video.play().catch(() => {}); // Native controls remain available if autoplay is blocked.
  }
}
applyMotionPreference();
reducedMotion.addEventListener('change', applyMotionPreference);
