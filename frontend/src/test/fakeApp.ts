import { vi } from 'vitest'

type Handler = (options: Record<string, unknown>) => unknown

/** App điện thoại giả: trả lời theo bảng `Plugin.method`, ghi lại các lời gọi. */
export function installFakeApp(
  handlers: Record<string, Handler>,
  platform: 'android' | 'ios' = 'android',
) {
  const calls: Array<[string, Record<string, unknown>]> = []
  vi.stubGlobal('Capacitor', {
    isNativePlatform: () => true,
    getPlatform: () => platform,
    nativePromise: async (
      plugin: string,
      method: string,
      options: Record<string, unknown> = {},
    ) => {
      const name = `${plugin}.${method}`
      calls.push([name, options])
      const handler = handlers[name]
      if (!handler) throw new Error(`thiếu ${name}`)
      return handler(options)
    },
  })
  return calls
}
