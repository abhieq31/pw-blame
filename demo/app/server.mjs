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

function page(title, body) {
  return `<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>${title}</title>
  <style>
    body { font-family: system-ui, sans-serif; margin: 0; padding: 24px; color: #1a1a1a; }
    header { display: flex; justify-content: space-between; align-items: center; border-bottom: 1px solid #ddd; padding-bottom: 12px; margin-bottom: 24px; }
    nav a { margin-right: 12px; color: #0b57d0; text-decoration: none; }
    button { padding: 8px 14px; cursor: pointer; }
    .status { margin-top: 12px; font-weight: 600; }
    .archive-list li { padding: 20px 0; border-bottom: 1px solid #eee; }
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
    <button type="button" id="header-checkout" onclick="location.href='/cart'">Checkout</button>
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

function renderHome() {
  return page(
    'Todos',
    `<main>
      <h1>Tasks</h1>
      <form id="todo-form">
        <input id="todo-input" name="todo" placeholder="Add a task" />
        <button type="submit">Submit</button>
      </form>
      <button type="button" class="clear-completed-btn">Clear Done</button>
      <section class="todo-panel">
        <ul class="todo-list">
          <li><button type="button" class="toggle-btn">Mark done</button> Write triage docs</li>
        </ul>
      </section>
      <p id="todo-status" class="status"></p>
    </main>
    <script>
      const form = document.getElementById('todo-form');
      const input = document.getElementById('todo-input');
      const list = document.querySelector('.todo-list');
      const status = document.getElementById('todo-status');
      form.addEventListener('submit', (event) => {
        event.preventDefault();
        const text = input.value.trim();
        if (!text) return;
        const li = document.createElement('li');
        li.textContent = text;
        list.appendChild(li);
        input.value = '';
        status.textContent = 'Added: ' + text;
      });
      document.querySelector('.clear-completed-btn').addEventListener('click', () => {
        status.textContent = 'Cleared completed tasks';
      });
      document.querySelector('.toggle-btn').addEventListener('click', (event) => {
        event.currentTarget.textContent = 'Completed';
        status.textContent = 'Task toggled';
      });
    </script>`
  );
}

function renderBilling() {
  return page(
    'Billing',
    `<main>
      <h1>Billing Summary</h1>
      <p id="due-banner">Plan renews on 2025-06-15 (2 days left)</p>
    </main>`
  );
}

function renderCheckout(mode) {
  if (mode === 'express') {
    return page(
      'Express Checkout',
      `<main>
        <h1>Express Checkout</h1>
        <label for="shipping-address">Shipping address</label>
        <input id="shipping-address" placeholder="123 Main St" />
        <button type="button" id="place-order">Place Express Order</button>
        <p id="order-status" class="status"></p>
      </main>
      <script>
        document.getElementById('place-order').addEventListener('click', () => {
          document.getElementById('order-status').textContent = 'Order confirmed';
        });
      </script>`
    );
  }
  if (mode === 'shipping') {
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
          city.innerHTML = '<option value="">Select city</option>';
          const cities = country.value === 'Canada' ? ['Toronto', 'Guelph'] : ['Seattle', 'Boston'];
          for (const name of cities) {
            const opt = document.createElement('option');
            opt.value = name;
            opt.textContent = name;
            city.appendChild(opt);
          }
          city.disabled = false;
        });
        city.addEventListener('change', () => {
          status.textContent = 'Shipping to ' + city.value;
        });
      </script>`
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
    </script>`
  );
}

function renderArchive() {
  const items = Array.from({ length: 5 }, (_, i) => `<li>Archived item ${i + 1}</li>`).join('\n');
  return page(
    'Archive',
    `<main>
      <h1>Archive</h1>
      <ul class="archive-list">${items}</ul>
      <button type="button" id="export-archive">Export Archive</button>
      <p id="archive-status" class="status"></p>
    </main>
    <script>
      document.getElementById('export-archive').addEventListener('click', () => {
        document.getElementById('archive-status').textContent = 'Archive exported';
      });
    </script>`
  );
}

function renderSettings() {
  return page(
    'Settings',
    `<main>
      <h1>Notification Settings</h1>
      <button type="button" id="save-settings">Save Preferences</button>
      <p id="settings-status" class="status"></p>
    </main>
    <script>
      document.getElementById('save-settings').addEventListener('click', () => {
        document.getElementById('settings-status').textContent = 'Preferences saved';
      });
    </script>`
  );
}

function renderPayment() {
  return page(
    'Payment',
    `<main>
      <h1>Payment Details</h1>
      <iframe id="payment-frame" src="/payment-inner" width="420" height="160"></iframe>
    </main>`
  );
}

function renderPaymentInner() {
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

function renderHelpLauncher() {
  return page(
    'Help Launcher',
    `<main>
      <h1>Support</h1>
      <button type="button" id="help-link">Help</button>
    </main>
    <script>
      document.getElementById('help-link').addEventListener('click', () => {
        window.open('/help', '_blank');
      });
    </script>`
  );
}

function renderHelp() {
  return page('Help Center', `<main><h1>Help Center</h1><p>Documentation and FAQ.</p></main>`);
}

function renderCart(mode) {
  const couponBlock =
    mode === 'coupon'
      ? `<section>
          <input id="coupon-input" value="SAVE10" />
          <button type="button" id="apply-coupon">Apply Coupon</button>
          <p id="coupon-status" class="status"></p>
        </section>
        <script>
          document.getElementById('apply-coupon').addEventListener('click', () => {
            document.getElementById('coupon-status').textContent = 'Coupon applied';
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
      <p>Total: <strong id="cart-total">$40.00</strong></p>
      ${couponBlock}
    </main>`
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
    sendJson(res, { orderId: 'ORD-101' }, 200);
    return;
  }

  if (pathname === '/') return sendHtml(res, renderHome());
  if (pathname === '/billing') return sendHtml(res, renderBilling());
  if (pathname === '/checkout') return sendHtml(res, renderCheckout(url.searchParams.get('mode')));
  if (pathname === '/archive') return sendHtml(res, renderArchive());
  if (pathname === '/settings') return sendHtml(res, renderSettings());
  if (pathname === '/payment') return sendHtml(res, renderPayment());
  if (pathname === '/payment-inner') return sendHtml(res, renderPaymentInner());
  if (pathname === '/help-launcher') return sendHtml(res, renderHelpLauncher());
  if (pathname === '/help') return sendHtml(res, renderHelp());
  if (pathname === '/cart') return sendHtml(res, renderCart(url.searchParams.get('mode')));

  sendHtml(res, page('Not Found', '<h1>404 Not Found</h1>'), 404);
});

server.listen(port, '127.0.0.1', () => {
  console.log(`Todo + Checkout (${version}) listening on http://127.0.0.1:${port}`);
});
