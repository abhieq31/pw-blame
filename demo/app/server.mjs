import http from 'node:http';
import { URL } from 'node:url';

function parseArgs(argv) {
  let version = 'v1';
  let port = 3100;
  for (const arg of argv) {
    if (arg.startsWith('--version=')) {
      version = arg.slice('--version='.length);
    } else if (arg.startsWith('--port=')) {
      port = Number(arg.slice('--port='.length));
    }
  }
  return { version, port };
}

function page(title, body, version, { headerCookieOverlay = false } = {}) {
  const isV2 = version === 'v2';
  const checkoutTarget = version === 'v4' ? '/checkout?mode=express' : '/cart';
  const checkoutButtons = isV2
    ? `<div class="header-actions">
        <button type="button" class="checkout-mobile" onclick="location.href='/cart'">Checkout</button>
        <button type="button" class="checkout-desktop" onclick="location.href='/cart'">Checkout</button>
      </div>`
    : `<button type="button" id="header-checkout" onclick="location.href='${checkoutTarget}'">Checkout</button>`;

  const cookieOverlay = headerCookieOverlay
    ? `<div class="cookie-consent-overlay" role="dialog" aria-label="Cookie consent" style="position: absolute; inset: 0; background: rgba(0, 0, 0, 0.75); color: #fff; display: flex; align-items: center; justify-content: center; gap: 12px; z-index: 1000;">
        <span>We use cookies.</span>
        <button type="button" id="accept-cookies">Accept</button>
      </div>`
    : '';

  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>${title}</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; padding: 24px; color: #1a1a1a; }
    header { position: relative; display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #ddd; padding-bottom: 12px; margin-bottom: 24px; }
    nav a { margin-right: 12px; color: #0b57d0; text-decoration: none; }
    button { padding: 8px 14px; cursor: pointer; }
    .header-actions { display: flex; gap: 8px; }
    .status { margin-top: 12px; font-weight: 600; }
    .archive-list li { padding: 24px 0; border-bottom: 1px solid #eee; }
    .lazy-footer { position: fixed; left: 24px; bottom: -200px; background: #fff; border: 1px solid #ccc; padding: 12px; }
    .lazy-footer.revealed { bottom: 16px; }
    .cookie-modal-overlay {
      position: fixed;
      inset: 0;
      background: rgba(0, 0, 0, 0.55);
      display: flex;
      align-items: center;
      justify-content: center;
      z-index: 1000;
    }
    .cookie-modal-card {
      background: #fff;
      padding: 24px;
      border-radius: 8px;
      max-width: 360px;
      box-shadow: 0 8px 30px rgba(0, 0, 0, 0.25);
    }
    .actions-menu { display: inline-block; position: relative; }
    .actions-dropdown { display: none; }
    .actions-menu:hover .actions-dropdown { display: block; }
  </style>
</head>
<body>
  <header>
    <div>
      <strong>Todo + Checkout</strong>
      <nav>
        <a href="/">Todos</a>
        <a href="/billing">Billing</a>
        <a href="/checkout?mode=express">Express</a>
        <a href="/checkout?mode=shipping">Shipping</a>
        <a href="/archive">Archive</a>
        <a href="/settings">Settings</a>
        <a href="/payment">Payment</a>
        <a href="/help-launcher">Help</a>
        <a href="/cart">Cart</a>
      </nav>
    </div>
    ${checkoutButtons}
    ${cookieOverlay}
  </header>
  ${body}
</body>
</html>`;
}

function sendHtml(res, html, status = 200) {
  res.writeHead(status, { 'Content-Type': 'text/html; charset=utf-8' });
  res.end(html);
}

function sendJson(res, payload, status = 200) {
  res.writeHead(status, { 'Content-Type': 'application/json; charset=utf-8' });
  res.end(JSON.stringify(payload));
}

function renderHome(version) {
  const isV2 = version === 'v2';
  const isV3 = version === 'v3';
  const isV4 = version === 'v4';
  const submitLabel = isV2 ? 'Save' : 'Submit';
  const clearClass = isV2 ? 'clear-finished-btn' : 'clear-completed-btn';
  const inputPlaceholder = isV3 ? 'Enter a new item' : 'Add a task';
  const todoItem = isV2
    ? `<li><div class="todo-item-card"><button type="button" class="toggle-btn">Mark done</button> Write triage docs</div></li>`
    : `<li><button type="button" class="toggle-btn">Mark done</button> Write triage docs</li>`;

  const clearButtonHtml = isV4
    ? `<div id="clear-host"></div>`
    : `<button type="button" class="${clearClass}">Clear Done</button>`;

  const listHtml = isV4
    ? `<div class="todo-grid">
          <div class="todo-row"><button type="button" class="toggle-btn">Mark done</button> Write triage docs</div>
        </div>`
    : `<ul class="todo-list">
          ${todoItem}
        </ul>`;

  const submitCheck = isV4 ? `if (!text || text.length < 100) return;` : `if (!text) return;`;
  const clearScript = isV4
    ? `const clearHost = document.getElementById('clear-host');
      const shadowRoot = clearHost.attachShadow({ mode: 'closed' });
      const closedClearBtn = document.createElement('button');
      closedClearBtn.type = 'button';
      closedClearBtn.className = 'clear-completed-btn';
      closedClearBtn.textContent = 'Clear Done';
      closedClearBtn.addEventListener('click', () => {
        status.textContent = 'Cleared completed tasks';
      });
      shadowRoot.appendChild(closedClearBtn);`
    : `document.querySelector('.${clearClass}').addEventListener('click', () => {
        status.textContent = 'Cleared completed tasks';
      });`;

  return page(
    'Todos',
    `<main>
      <h1>Tasks</h1>
      <form id="todo-form">
        <input id="todo-input" name="todo" placeholder="${inputPlaceholder}" />
        <button type="submit">${submitLabel}</button>
      </form>
      ${clearButtonHtml}
      <section class="todo-panel">
        ${listHtml}
      </section>
      <p id="todo-status" class="status"></p>
    </main>
    <script>
      const form = document.getElementById('todo-form');
      const input = document.getElementById('todo-input');
      const list = document.querySelector('.todo-list') || document.querySelector('.todo-grid');
      const status = document.getElementById('todo-status');
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        const text = input.value.trim();
        ${submitCheck}
        const item = document.createElement('li');
        item.textContent = text;
        list.appendChild(item);
        input.value = '';
        status.textContent = 'Added: ' + text;
      });
      ${clearScript}
      document.querySelector('.toggle-btn').addEventListener('click', (event) => {
        event.currentTarget.textContent = 'Completed';
        status.textContent = 'Task toggled';
      });
    </script>`,
    version,
    { headerCookieOverlay: isV3 }
  );
}

function renderBilling(version) {
  let text = 'Plan renews on 2025-06-15 (2 days left)';
  if (version === 'v2') {
    text = 'Plan renews on 2026-01-20 (5 days left)';
  } else if (version === 'v3') {
    text = 'Plan renews on 2025-06-14 (2 days left)';
  }
  return page(
    'Billing',
    `<main>
      <h1>Billing Summary</h1>
      <p id="due-banner">${text}</p>
    </main>`,
    version
  );
}

function renderCheckout(mode, version) {
  const isV2 = version === 'v2';
  const isV4 = version === 'v4';
  if (mode === 'express') {
    const termsBlock = isV2
      ? `<div style="margin: 12px 0;">
          <label><input type="checkbox" id="accept-terms" /> Accept terms and conditions</label>
        </div>`
      : '';
    const chatWidget = isV4
      ? `<div class="third-party chat-widget-overlay" style="position: fixed; inset: 0; background: rgba(0, 0, 0, 0.35); z-index: 1000; display: flex; align-items: center; justify-content: center;">Live Chat Widget</div>`
      : '';
    const submitHandler = isV2
      ? `const accepted = document.getElementById('accept-terms').checked;
          document.getElementById('order-status').textContent = accepted
            ? 'Order confirmed'
            : 'Please accept the terms and conditions before continuing';`
      : `document.getElementById('order-status').textContent = 'Order confirmed';`;
    return page(
      'Express Checkout',
      `<main>
        <h1>Express Checkout</h1>
        <label for="shipping-address">Shipping address</label>
        <input id="shipping-address" placeholder="123 Main St" />
        ${termsBlock}
        <button type="button" id="place-order">Place Express Order</button>
        <p id="order-status" class="status"></p>
      </main>
      ${chatWidget}
      <script>
        document.getElementById('place-order').addEventListener('click', () => {
          ${submitHandler}
        });
      </script>`,
      version
    );
  }
  if (mode === 'shipping') {
    let changeHandler = `city.innerHTML = '<option value="">Select city</option>';
          const cities = country.value === 'Canada' ? ['Toronto', 'Guelph'] : ['Seattle', 'Boston'];
          for (const name of cities) {
            const opt = document.createElement('option');
            opt.value = name;
            opt.textContent = name;
            city.appendChild(opt);
          }
          city.disabled = false;`;
    if (isV2) {
      changeHandler = `city.innerHTML = '<option value="">Loading...</option>';
          city.disabled = true;
          const selected = country.value;
          setTimeout(() => {
            city.innerHTML = '<option value="">Select city</option>';
            const cities = selected === 'Canada' ? ['Toronto', 'Guelph'] : ['Seattle', 'Boston'];
            for (const name of cities) {
              const opt = document.createElement('option');
              opt.value = name;
              opt.textContent = name;
              city.appendChild(opt);
            }
            city.disabled = false;
          }, 800);`;
    } else if (isV4) {
      changeHandler = `loadRegionalCities(country.value);`;
    }
    return page(
      'Shipping',
      `<main>
        <h1>Shipping Destination</h1>
        <label for="country-select">Country</label>
        <select id="country-select">
          <option value="">Select country</option>
          <option value="Canada">Canada</option>
          <option value="USA">USA</option>
        </select>
        <label for="city-select">City</label>
        <select id="city-select">
          <option value="">Select city</option>
        </select>
        <p id="shipping-status" class="status"></p>
      </main>
      <script>
        const country = document.getElementById('country-select');
        const city = document.getElementById('city-select');
        const status = document.getElementById('shipping-status');
        country.addEventListener('change', () => {
          ${changeHandler}
        });
        city.addEventListener('change', () => {
          status.textContent = 'Shipping to ' + city.value;
        });
      </script>`,
      version
    );
  }
  return page(
    'Checkout API',
    `<main>
      <h1>Complete Order</h1>
      <button type="button" id="submit-order">Submit Order</button>
      <p id="checkout-result" class="status"></p>
    </main>
    <script>
      document.getElementById('submit-order').addEventListener('click', async () => {
        const resp = await fetch('/api/checkout', { method: 'POST' });
        const data = await resp.json();
        const el = document.getElementById('checkout-result');
        if (resp.ok) {
          el.textContent = 'Order ' + data.orderId + ' placed';
        } else {
          el.textContent = 'Checkout failed';
        }
      });
    </script>`,
    version
  );
}

function renderArchive(version) {
  const isV2 = version === 'v2';
  const isV3 = version === 'v3';
  const count = isV2 ? 60 : 5;
  const items = Array.from({ length: count }, (_, i) => `<li>Archived item ${i + 1}</li>`).join(
    '\n'
  );
  let footer = `<button type="button" id="export-archive">Export Archive</button>`;
  if (isV2) {
    footer = `<div id="archive-footer" class="lazy-footer">
        <button type="button" id="export-archive">Export Archive</button>
      </div>
      <script>
        window.addEventListener('scroll', () => {
          if (window.scrollY > 1200) {
            document.getElementById('archive-footer').classList.add('revealed');
          }
        });
      </script>`;
  } else if (isV3) {
    footer = `<div class="actions-menu">
        <button type="button" class="actions-trigger">Actions ▾</button>
        <div class="actions-dropdown">
          <button type="button" id="export-archive">Export Archive</button>
        </div>
      </div>`;
  }

  return page(
    'Archive',
    `<main>
      <h1>Archive</h1>
      <ul class="archive-list">${items}</ul>
      ${footer}
      <p id="archive-status" class="status"></p>
    </main>
    <script>
      document.getElementById('export-archive').addEventListener('click', () => {
        document.getElementById('archive-status').textContent = 'Archive exported';
      });
    </script>`,
    version
  );
}

function renderSettings(version) {
  const isV2 = version === 'v2';
  const isV3 = version === 'v3';
  const isV4 = version === 'v4';
  const modal = isV2
    ? `<div class="cookie-modal-overlay" role="dialog" aria-modal="true" aria-label="Cookie Preferences">
        <div class="cookie-modal-card">
          <h2>Cookie Notice</h2>
          <p>We use cookies to improve your experience.</p>
          <button type="button" id="dismiss-cookie">Accept Cookies</button>
        </div>
      </div>`
    : '';
  const loadingCurtain = isV4
    ? `<div class="loading-curtain" style="position: fixed; inset: 0; background: rgba(255, 255, 255, 0.65); z-index: 1000;">Loading preferences...</div>`
    : '';
  const checkbox = isV3
    ? `<div style="margin: 12px 0;">
        <label><input type="checkbox" id="notify-email" checked /> Receive product alerts</label>
      </div>`
    : '';
  return page(
    'Settings',
    `<main>
      <h1>Notification Settings</h1>
      ${checkbox}
      <button type="button" id="save-settings">Save Preferences</button>
      <p id="settings-status" class="status"></p>
    </main>
    ${modal}
    ${loadingCurtain}
    <script>
      document.getElementById('save-settings').addEventListener('click', () => {
        document.getElementById('settings-status').textContent = 'Preferences saved';
      });
      const dismiss = document.getElementById('dismiss-cookie');
      if (dismiss) {
        dismiss.addEventListener('click', () => {
          document.querySelector('.cookie-modal-overlay').remove();
        });
      }
    </script>`,
    version
  );
}

function renderPayment(version) {
  return page(
    'Payment',
    `<main>
      <h1>Payment Details</h1>
      <iframe id="payment-frame" src="/payment-inner" width="460" height="200"></iframe>
    </main>`,
    version
  );
}

function renderPaymentInner(version) {
  if (version === 'v2') {
    return `<!doctype html>
<html>
<head><meta charset="utf-8" /><title>Payment Container</title></head>
<body style="font-family: system-ui, sans-serif; padding: 8px;">
  <p>Secure payment container</p>
  <iframe id="card-secure-frame" src="/payment-card" width="400" height="120"></iframe>
</body>
</html>`;
  }
  return renderPaymentCard();
}

function renderPaymentCard() {
  return `<!doctype html>
<html>
<head><meta charset="utf-8" /><title>Payment Frame</title></head>
<body style="font-family: system-ui, sans-serif; padding: 12px;">
  <label for="card-number">Card number</label>
  <input id="card-number" placeholder="4242" />
  <span id="card-status"></span>
  <script>
    document.getElementById('card-number').addEventListener('input', (e) => {
      document.getElementById('card-status').textContent = e.target.value ? 'Entered' : '';
    });
  </script>
</body>
</html>`;
}

function renderHelpLauncher(version) {
  let openScript = `window.open('/help', '_blank');`;
  if (version === 'v2') {
    openScript = `setTimeout(() => { window.open('/help', '_blank'); }, 1200);`;
  } else if (version === 'v3') {
    openScript = `window.open('https://help.nonexistent-pw-blame-domain.invalid/docs', '_blank');`;
  }
  return page(
    'Help Launcher',
    `<main>
      <h1>Support</h1>
      <button type="button" id="help-link">Help</button>
    </main>
    <script>
      document.getElementById('help-link').addEventListener('click', () => {
        ${openScript}
      });
    </script>`,
    version
  );
}

function renderHelp(version) {
  return page(
    'Help Center',
    `<main><h1>Help Center</h1><p>Documentation and FAQ.</p></main>`,
    version
  );
}

function renderCart(mode, version) {
  let total = '$40.00';
  if (version === 'v2') {
    total = '$55.00';
  } else if (version === 'v3') {
    // Tax (10%) applied twice to the $40.00 subtotal: 40 * 1.1 * 1.1 = $48.40.
    total = '$48.40';
  } else if (version === 'v4') {
    // Currency formatting bug displays cents without dividing by 100.
    total = '$4000';
  }

  let couponHandler = `document.getElementById('coupon-status').textContent = 'Coupon applied';`;
  if (version === 'v2') {
    couponHandler = `const raw = undefined;
          raw.toUpperCase();
          document.getElementById('coupon-status').textContent = 'Coupon applied';`;
  } else if (version === 'v4') {
    couponHandler = `const resp = await fetch('/api/coupon', { method: 'POST' });
          document.getElementById('coupon-status').textContent = resp.ok
            ? 'Coupon applied'
            : 'Coupon rejected';`;
  }

  const couponBlock =
    mode === 'coupon'
      ? `<section>
          <input id="coupon-input" value="SAVE10" />
          <button type="button" id="apply-coupon">Apply Coupon</button>
          <p id="coupon-status" class="status"></p>
        </section>
        <script>
          document.getElementById('apply-coupon').addEventListener('click', async () => {
            ${couponHandler}
          });
        </script>`
      : '';
  return page(
    'Cart',
    `<main>
      <h1>Shopping Cart</h1>
      <ul>
        <li>Notebook - $15.00</li>
        <li>Pen Set - $25.00</li>
      </ul>
      <p>Total: <strong id="cart-total">${total}</strong></p>
      ${couponBlock}
    </main>`,
    version
  );
}

const { version, port } = parseArgs(process.argv.slice(2));

const server = http.createServer((req, res) => {
  const url = new URL(req.url || '/', `http://127.0.0.1:${port}`);
  const pathname = url.pathname;

  if (pathname === '/health') {
    res.writeHead(200, { 'Content-Type': 'text/plain; charset=utf-8' });
    res.end('ok');
    return;
  }

  if (pathname === '/api/checkout' && req.method === 'POST') {
    if (version === 'v2') {
      sendJson(res, { error: 'Database connection lost' }, 500);
    } else if (version === 'v3') {
      sendJson(res, { error: 'Unprocessable Entity: cart validation failed' }, 422);
    } else if (version === 'v4') {
      sendJson(res, { error: 'Payment gateway unavailable' }, 503);
    } else {
      sendJson(res, { orderId: 'ORD-101' }, 200);
    }
    return;
  }

  if (pathname === '/api/coupon' && req.method === 'POST') {
    if (version === 'v4') {
      sendJson(res, { error: 'Coupon conflict' }, 409);
    } else {
      sendJson(res, { applied: true }, 200);
    }
    return;
  }

  if (pathname === '/') return sendHtml(res, renderHome(version));
  if (pathname === '/billing') return sendHtml(res, renderBilling(version));
  if (pathname === '/checkout') {
    return sendHtml(res, renderCheckout(url.searchParams.get('mode'), version));
  }
  if (pathname === '/archive') return sendHtml(res, renderArchive(version));
  if (pathname === '/settings') return sendHtml(res, renderSettings(version));
  if (pathname === '/payment') return sendHtml(res, renderPayment(version));
  if (pathname === '/payment-inner') return sendHtml(res, renderPaymentInner(version));
  if (pathname === '/payment-card') return sendHtml(res, renderPaymentCard());
  if (pathname === '/help-launcher') return sendHtml(res, renderHelpLauncher(version));
  if (pathname === '/help') return sendHtml(res, renderHelp(version));
  if (pathname === '/cart') return sendHtml(res, renderCart(url.searchParams.get('mode'), version));

  sendHtml(res, page('Not Found', '<h1>404 Not Found</h1>', version), 404);
});

server.listen(port, '127.0.0.1', () => {
  console.log(`Todo + Checkout (${version}) listening on http://127.0.0.1:${port}`);
});
