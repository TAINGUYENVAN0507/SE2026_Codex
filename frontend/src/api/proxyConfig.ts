export function createDevProxy(env: Record<string, string | undefined>) {
  return {
    '/api': {
      target: env.VITE_API_PROXY_TARGET || 'http://localhost:8000',
      changeOrigin: true,
      // Vite chỉ so phần đầu của đường dẫn, còn proxy rút gọn ".." rồi mới gửi: thiếu bước này thì
      // /api/%2e%2e/metrics tới được /metrics của backend (PRIV-10). false = trả 404.
      bypass({ url = '' }: { url?: string }): false | undefined {
        const { pathname } = new URL(url, 'http://localhost')
        return pathname.startsWith('/api/') ? undefined : false
      },
    },
  }
}
