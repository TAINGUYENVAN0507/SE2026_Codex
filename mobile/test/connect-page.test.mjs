import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { test } from 'node:test'

const read = (name) => readFileSync(new URL(`../${name}`, import.meta.url), 'utf8')
const page = read('www/index.html')
// Khi máy chủ không mở được, Android chỉ phục vụ đúng một file index.html, nên mã nằm trong trang.
const script = page.split('<script>')[1].split('</script>')[0]

/** Chạy mã của trang với DOM và app giả, trả về các phần tử và lời gọi đã nhận. */
async function open({ info = { server_url: null }, request, setServer, platform = 'ios', ensureLocalNetwork } = {}) {
  const element = () => ({ value: '', textContent: '', hidden: true, disabled: false, listeners: {},
    addEventListener(name, listener) { this.listeners[name] = listener }, focus() {} })
  const nodes = { address: element(), form: element(), message: element(), submit: element() }
  const calls = []
  const handlers = {
    'MeetingApp.info': () => info,
    'MeetingApp.ensureLocalNetwork': ensureLocalNetwork ?? (() => undefined),
    'MeetingApp.setServer': setServer ?? (() => undefined),
    'CapacitorHttp.request': request ?? (() => ({ status: 200, data: { max_upload_mb: 200 } })),
  }
  const scope = {
    document: { getElementById: (id) => nodes[id] },
    Capacitor: { getPlatform: () => platform, nativePromise: async (plugin, method, options) => {
      calls.push([`${plugin}.${method}`, options])
      return handlers[`${plugin}.${method}`](options)
    } },
  }
  scope.window = scope
  const names = Object.keys(scope)
  const normalize = new Function(...names, `${script}\nreturn normalizeServer`)(...names.map((n) => scope[n]))
  await new Promise(setImmediate)
  return { nodes, calls, normalize, async connect(value) {
    nodes.address.value = value
    await nodes.form.listeners.submit({ preventDefault() {} })
  } }
}

test('địa chỉ máy chủ: nhận https, chỉ nhận http trong mạng nội bộ', async () => {
  const { normalize } = await open()
  const lines = read('server-address-cases.tsv').split(/\r?\n/).filter((l) => l && !l.startsWith('#'))
  assert.ok(lines.length > 20)
  for (const line of lines) {
    const [typed, expected] = line.split('\t')
    assert.equal(normalize(typed) ?? '', expected, `gõ "${typed}"`)
  }
})

test('kiểm tra máy chủ rồi mới lưu', async () => {
  const page = await open()
  await page.connect('192.168.1.20:5173')
  assert.deepEqual(page.calls.slice(1).map(([name, options]) => [name, options.url]), [
    ['CapacitorHttp.request', 'http://192.168.1.20:5173/api/v1/config'],
    ['MeetingApp.setServer', 'http://192.168.1.20:5173'],
  ])
})

test('Android kiểm tra quyền mạng nội bộ trước khi kết nối máy chủ Wi-Fi', async () => {
  const page = await open({ platform: 'android' })
  await page.connect('192.168.1.20:5173')
  assert.deepEqual(page.calls.slice(1).map(([name]) => name), [
    'MeetingApp.ensureLocalNetwork', 'CapacitorHttp.request', 'MeetingApp.setServer',
  ])
})

test('Android không hỏi quyền mạng nội bộ cho máy chủ công khai hoặc chính thiết bị', async () => {
  for (const server of ['https://hop.example.vn', 'localhost:5173', '127.0.0.1']) {
    const page = await open({ platform: 'android' })
    await page.connect(server)
    assert.deepEqual(page.calls.slice(1).map(([name]) => name), ['CapacitorHttp.request', 'MeetingApp.setServer'])
  }
})

test('Android từ chối quyền mạng nội bộ thì không gửi yêu cầu và cho thử lại', async () => {
  const page = await open({ platform: 'android', ensureLocalNetwork() {
    throw Object.assign(new Error(), { code: 'LOCAL_NETWORK_DENIED' })
  } })
  await page.connect('may-chu.local')
  assert.equal(page.calls.at(-1)[0], 'MeetingApp.ensureLocalNetwork')
  assert.match(page.nodes.message.textContent, /Cài đặt/)
  assert.equal(page.nodes.submit.disabled, false)
})

test('địa chỉ sai thì giải thích, không gọi mạng', async () => {
  const page = await open()
  await page.connect('http://hop.example.vn')
  assert.match(page.nodes.message.textContent, /https/)
  assert.equal(page.calls.length, 1)
})

for (const [name, request] of [
  ['không kết nối được', () => { throw new Error('timeout') }],
  ['trang web khác trả lời', () => ({ status: 200, data: '<html>' })],
  ['máy chủ lỗi', () => ({ status: 502, data: {} })],
]) {
  test(`${name} thì không lưu và cho thử lại`, async () => {
    const page = await open({ request })
    await page.connect('192.168.1.20')
    assert.equal(page.nodes.message.hidden, false)
    assert.equal(page.nodes.submit.disabled, false)
    assert.ok(!page.calls.some(([call]) => call === 'MeetingApp.setServer'))
  })
}

test('mở lại vì mất kết nối thì điền sẵn địa chỉ cũ và nói rõ', async () => {
  const page = await open({ info: { server_url: 'http://192.168.1.20:5173' } })
  assert.equal(page.nodes.address.value, 'http://192.168.1.20:5173')
  assert.match(page.nodes.message.textContent, /192\.168\.1\.20:5173/)
})

test('mở lần đầu thì không báo lỗi', async () => {
  const page = await open()
  assert.equal(page.nodes.message.hidden, true)
})
