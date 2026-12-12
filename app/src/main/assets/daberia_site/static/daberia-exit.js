(() => {
  'use strict';
  let exitPending = false;

  function addExitOverlay(message) {
    let panel = document.getElementById('daberiaExitOverlay');
    if (!panel) {
      panel = document.createElement('div');
      panel.id = 'daberiaExitOverlay';
      panel.setAttribute('role', 'status');
      panel.setAttribute('aria-live', 'polite');
      panel.style.cssText = [
        'position:fixed','inset:0','z-index:2147483000','display:grid','place-items:center',
        'padding:24px','background:rgba(5,12,18,.88)','backdrop-filter:blur(8px)',
        'color:#edf4f7','font:14px/2 Tahoma,"Segoe UI",sans-serif','direction:rtl','text-align:center'
      ].join(';');
      const card = document.createElement('div');
      card.style.cssText = 'width:min(480px,100%);padding:28px 24px;border:1px solid rgba(215,155,91,.35);border-radius:18px;background:linear-gradient(145deg,#172936,#0c1821);box-shadow:0 24px 80px #0009';
      const title = document.createElement('div');
      title.textContent = 'DABERIA';
      title.style.cssText = 'font-size:23px;font-weight:900;letter-spacing:3px;color:#efbd82;margin-bottom:9px';
      const text = document.createElement('div');
      text.id = 'daberiaExitMessage';
      text.textContent = message;
      text.style.cssText = 'color:#c4d0d7;font-size:13px';
      card.append(title, text);
      panel.appendChild(card);
      document.body.appendChild(panel);
    } else {
      const text = panel.querySelector('#daberiaExitMessage');
      if (text) text.textContent = message;
    }
    return panel;
  }

  async function fetchWithTimeout(url, options, timeoutMs) {
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try { return await fetch(url, { ...options, signal: controller.signal }); }
    finally { clearTimeout(timer); }
  }

  async function requestExit(button, beforeRequest) {
    if (exitPending) return;
    const approved = window.confirm(
      'از DABERIA خارج می‌شوید؟\n\nدرخواست‌های جاری فرصت پایان می‌گیرند؛ سپس سرور محلی متوقف و فقط پنجره اختصاصی DABERIA بسته می‌شود.'
    );
    if (!approved) return;

    exitPending = true;
    const oldText = button ? button.textContent : '';
    if (button) { button.disabled = true; button.textContent = 'در حال خروج…'; }
    addExitOverlay('در حال بررسی سرور و ثبت درخواست خروج امن…');

    try {
      const capabilityResponse = await fetchWithTimeout('/api/exit-capability', {
        method: 'GET', credentials: 'same-origin', cache: 'no-store'
      }, 4500);
      if (!capabilityResponse.ok) {
        if (capabilityResponse.status === 404) {
          throw new Error('سرور قدیمی است و خروج امن سریع را پشتیبانی نمی‌کند. پس از ذخیره اطلاعات، ویندوز را یک‌بار راه‌اندازی مجدد کنید و با همان آیکون DABERIA وارد شوید.');
        }
        throw new Error('بررسی نسخه سرور ناموفق بود (HTTP ' + capabilityResponse.status + ').');
      }
      const capability = await capabilityResponse.json().catch(() => ({}));
      if (!capability.ok || capability.feature !== 'graceful-exit' || capability.api_version !== 2) {
        throw new Error('نسخه سرور با خروج امن سریع سازگار نیست. پس از ذخیره اطلاعات، ویندوز را یک‌بار راه‌اندازی مجدد کنید و دوباره برنامه را باز کنید.');
      }
      if (typeof beforeRequest === 'function') beforeRequest();
      const response = await fetchWithTimeout('/api/shutdown', {
        method: 'POST', credentials: 'same-origin', cache: 'no-store',
        headers: { 'Content-Type': 'application/json' }, body: '{}'
      }, 8000);
      const payload = await response.json().catch(() => ({}));
      if (!response.ok || !payload.ok) throw new Error(payload.error || 'سرور درخواست خروج را نپذیرفت.');

      addExitOverlay('درخواست خروج ثبت شد. سرور در حال توقف است و پنجره DABERIA به‌زودی بسته می‌شود…');
      // Do not poll /api/status while shutting down: those repeated HTTP requests
      // can keep the server's active-handler counter nonzero. The external Windows
      // watcher closes the dedicated app window after the port is released.
      window.setTimeout(() => {
        const panel = document.getElementById('daberiaExitOverlay');
        if (panel && document.visibilityState !== 'hidden') {
          addExitOverlay('سرور درخواست خروج را پذیرفته است. اگر این پنجره پس از چند ثانیه بسته نشد، لطفاً با ضربدر پنجره آن را ببندید؛ هیچ فرایندی به‌زور متوقف نمی‌شود.');
        }
      }, 12000);
    } catch (error) {
      exitPending = false;
      const panel = document.getElementById('daberiaExitOverlay');
      if (panel) panel.remove();
      if (button) { button.disabled = false; button.textContent = oldText || 'خروج امن از برنامه'; }
      window.alert(error && error.message ? error.message : 'خروج از برنامه انجام نشد.');
    }
  }

  window.DABERIA_EXIT = Object.freeze({ request: requestExit });
  function bindButtons() {
    document.querySelectorAll('[data-daberia-exit]').forEach(button => {
      if (button.dataset.daberiaExitBound === '1') return;
      button.dataset.daberiaExitBound = '1';
      button.addEventListener('click', () => requestExit(button));
    });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', bindButtons, { once: true });
  else bindButtons();
})();
