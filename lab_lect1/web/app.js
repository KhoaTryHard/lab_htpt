const form = document.querySelector('#registration');
const controls = document.querySelector('#controls');
const clientMode = document.querySelector('#client-mode');
const status = document.querySelector('#status');
const moduleStatus = document.querySelector('#module-status');
const submit = document.querySelector('#submit');
const history = document.querySelector('#history');
const fieldNames = ['fullName', 'email', 'password', 'confirmPassword'];
const presets = {
  invalid_format: 'broken',
  valid: 'bench-valid@example.test',
  duplicate: 'taken@example.test'
};
const timeoutMs = 10_000;
let validateRegistration;
let busy = false;
let sequence = 0;

function showStatus(message, kind = '') {
  status.textContent = message;
  status.className = `notice ${kind}`;
}

function showErrors(errors = {}) {
  for (const name of fieldNames) {
    const message = typeof errors[name] === 'string' ? errors[name] : '';
    document.getElementById(`${name}-error`).textContent = message;
    document.getElementById(name).setAttribute('aria-invalid', String(Boolean(message)));
  }
}

function setBusy(value) {
  busy = value;
  controls.disabled = value;
  form.setAttribute('aria-busy', String(value));
  clientMode.disabled = !validateRegistration;
  submit.textContent = value ? 'Đang xử lý…' : 'Đăng ký tài khoản →';
}

function recordResult({ mode, rtt, email, started, requests, http, message, kind }) {
  const feedback = performance.now() - started;
  const modeLabel = mode === 'server' ? 'A/server' : 'B/client';
  document.querySelector('#feedback').textContent = `${feedback.toFixed(3)} ms`;
  document.querySelector('#requests').textContent = String(requests);
  document.querySelector('#http-status').textContent = http;
  document.querySelector('#result-mode').textContent = `${modeLabel} / ${rtt} ms`;
  showStatus(message, kind);
  const row = document.createElement('tr');
  const values = [++sequence, email, modeLabel, `${rtt} ms`, `${feedback.toFixed(3)} ms`, requests, http];
  for (const value of values) {
    const cell = document.createElement('td');
    cell.textContent = String(value);
    row.append(cell);
  }
  history.prepend(row);
  while (history.children.length > 12) history.lastElementChild.remove();
  document.querySelector('#history-empty').hidden = true;
}

for (const button of document.querySelectorAll('[data-preset]')) {
  button.addEventListener('click', () => {
    if (busy) return;
    form.elements.fullName.value = 'Nguyễn Văn A';
    form.elements.email.value = presets[button.dataset.preset];
    form.elements.password.value = 'password1';
    form.elements.confirmPassword.value = 'password1';
    showErrors();
    showStatus(`Đã điền mẫu ${button.textContent.toLowerCase()}. Nhấn Đăng ký để thử.`);
  });
}

form.addEventListener('submit', async (event) => {
  event.preventDefault();
  if (busy) return;
  const payload = Object.fromEntries(fieldNames.map(name => [name, form.elements[name].value]));
  const mode = form.elements.mode.value;
  const rtt = Number(form.elements.rtt.value);
  if (mode === 'client' && !validateRegistration) {
    showStatus('Bộ kiểm tra tại client chưa sẵn sàng. Hãy tải lại trang.', 'error');
    return;
  }
  showErrors();
  setBusy(true);
  const started = performance.now();
  const result = { mode, rtt, email: payload.email, started, requests: 0 };
  let errors = {};
  try {
    if (mode === 'client') {
      const checked = validateRegistration(payload);
      if (!checked.valid) {
        errors = checked.errors;
        recordResult({ ...result, http: 'Local', kind: 'error',
          message: 'Dữ liệu sai định dạng. Client phản hồi ngay; không gửi request đăng ký.' });
        return;
      }
    }
    showStatus(`Đang chờ server phản hồi với RTT mô phỏng ${rtt} ms…`);
    result.requests = 1;
    const response = await fetch('/api/register', {
      method: 'POST',
      headers: { 'content-type': 'application/json', 'x-lab-rtt': String(rtt) },
      body: JSON.stringify(payload), signal: AbortSignal.timeout(timeoutMs), redirect: 'error'
    });
    const data = await response.json();
    errors = data.errors ?? {};
    const message = response.ok ? data.message ?? 'Đăng ký thành công.'
      : response.status === 422 ? 'Server từ chối dữ liệu sai định dạng sau một round-trip.'
      : response.status === 409 ? 'Email này đã được đăng ký. Hãy dùng email khác hoặc đặt lại dữ liệu demo.'
      : `Server trả lỗi HTTP ${response.status}. Vui lòng thử lại.`;
    recordResult({ ...result, http: String(response.status), message,
      kind: response.ok ? 'success' : 'error' });
  } catch (error) {
    const timedOut = error.name === 'TimeoutError' || error.name === 'AbortError';
    recordResult({ ...result, http: timedOut ? 'Timeout' : 'Lỗi mạng', kind: 'error',
      message: `${timedOut ? 'Quá thời gian chờ phản hồi (10 giây).' : 'Không nhận được phản hồi hợp lệ từ server.'} Kiểm tra dịch vụ và kết nối. Server có thể đã xử lý đăng ký; hãy kiểm tra trước khi gửi lại.` });
  } finally {
    showErrors(errors);
    setBusy(false);
    const firstInvalid = fieldNames.find(name => typeof errors[name] === 'string' && errors[name]);
    if (firstInvalid) document.getElementById(firstInvalid).focus();
  }
});

document.querySelector('#reset-data').addEventListener('click', async () => {
  if (busy) return;
  setBusy(true);
  showStatus('Đang đặt lại kho đăng ký…');
  try {
    const response = await fetch('/api/test/reset', {
      method: 'POST', signal: AbortSignal.timeout(timeoutMs), redirect: 'error'
    });
    if (!response.ok || (await response.json()).ok !== true) throw new Error('Reset failed');
    showErrors();
    showStatus('Đã đặt lại dữ liệu. Email taken@example.test luôn có sẵn; các email khác có thể đăng ký lại.', 'success');
  } catch {
    showStatus('Không đặt lại được dữ liệu demo. Kiểm tra dịch vụ rồi thử lại.', 'error');
  } finally {
    setBusy(false);
  }
});

setBusy(false);
try {
  const response = await fetch('/shared/validation.mjs', {
    signal: AbortSignal.timeout(timeoutMs), redirect: 'error'
  });
  if (!response.ok) throw new Error('Module unavailable');
  const source = await response.text();
  const moduleUrl = URL.createObjectURL(new Blob([source], { type: 'text/javascript' }));
  try {
    const module = await import(moduleUrl);
    if (typeof module.validateRegistration !== 'function') throw new Error('Invalid module');
    validateRegistration = module.validateRegistration;
  } finally {
    URL.revokeObjectURL(moduleUrl);
  }
  moduleStatus.textContent = '✓ Đã tải JavaScript từ server. Hai chế độ A/B đã sẵn sàng.';
  clientMode.disabled = false;
} catch {
  moduleStatus.textContent = 'Không tải được bộ kiểm tra JavaScript. A/server vẫn dùng được; tải lại trang để bật B/client.';
  moduleStatus.className = 'module-status notice error';
}
