/* Client trao doi JSON Lines qua stdin/stdout; stderr dung de chan doan loi. */
import { createInterface } from 'node:readline';

let baseUrl;
let validateRegistration;
const timeoutMs = 10_000;

async function initialize(command) {
  if (validateRegistration) throw new Error('Client already initialized');
  const url = new URL(command.base_url);
  if (url.protocol !== 'http:' || url.hostname !== '127.0.0.1') {
    throw new Error('This lab loads validation only from its local HTTP service');
  }
  baseUrl = url.origin;
  const moduleUrl = `${baseUrl}/shared/validation.mjs`;
  const response = await fetch(moduleUrl, {
    signal: AbortSignal.timeout(timeoutMs), redirect: 'error'
  });
  if (!response.ok) throw new Error(`Validation module: HTTP ${response.status}`);
  const source = Buffer.from(await response.arrayBuffer());
  // Thuc thi module nhan qua HTTP de minh hoa phan phoi ma xuong client.
  const module = await import(`data:text/javascript;base64,${source.toString('base64')}`);
  if (typeof module.validateRegistration !== 'function') {
    throw new Error('Downloaded module does not export validateRegistration');
  }
  validateRegistration = module.validateRegistration;
  return { type: 'ready', module_url: moduleUrl, module_bytes: source.length };
}

async function submit({ payload, mode, rtt }) {
  if (!validateRegistration) throw new Error('Initialize the client first');
  if (!['server', 'client'].includes(mode)) throw new Error('Unknown validation mode');
  if (!Number.isFinite(rtt) || rtt < 0) throw new Error('RTT must be finite and non-negative');
  const started = performance.now();
  const result = {
    outcome: null, http_status: null, code: null, http_request_count: 0,
    request_body_bytes: 0, response_body_bytes: 0, errors: {}
  };
  const finish = () => ({ ...result, feedback_ms: performance.now() - started });

  if (mode === 'client') {
    const checked = validateRegistration(payload);
    if (!checked.valid) {
      result.outcome = 'client-validation-error';
      result.code = 'LOCAL_VALIDATION_ERROR';
      result.errors = checked.errors;
      return finish();
    }
  }

  const body = Buffer.from(JSON.stringify(payload), 'utf8');
  try {
    result.http_request_count += 1;
    const response = await fetch(`${baseUrl}/api/register`, {
      method: 'POST', redirect: 'error',
      headers: { 'content-type': 'application/json', 'x-lab-rtt': String(rtt) },
      body, signal: AbortSignal.timeout(timeoutMs)
    });
    result.http_status = response.status;
    result.request_body_bytes = body.length;
    const bytes = Buffer.from(await response.arrayBuffer());
    result.response_body_bytes = bytes.length;
    const data = JSON.parse(bytes.toString('utf8'));
    result.code = data.code ?? null;
    result.errors = data.errors ?? {};
    result.outcome = response.ok ? 'success' : 'server-error';
    return finish();
  } catch (error) {
    result.outcome = 'network-error';
    result.code = 'NETWORK_ERROR';
    // Khong tu retry POST dang ky: server co the da xu ly truoc khi mat phan hoi.
    console.error(`Node client: ${error.message}`);
    return finish();
  }
}

const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
for await (const line of input) {
  try {
    const command = JSON.parse(line);
    let result;
    if (command.operation === 'init') result = await initialize(command);
    else if (command.operation === 'submit') result = await submit(command);
    else throw new Error('Unknown client operation');
    process.stdout.write(`${JSON.stringify(result)}\n`);
  } catch (error) {
    console.error(`Node client: ${error.message}`);
    process.stdout.write(`${JSON.stringify({ type: 'fatal', message: error.message })}\n`);
    process.exitCode = 1;
    break;
  }
}
