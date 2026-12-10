/**
 * Frontend dùng API mô phỏng (MSW) khi chạy dev và chưa đặt `VITE_API_MOCK=0`.
 * Bản build production luôn gọi API thật. `main.tsx` dựa vào hàm này để bật MSW, `AppShell`
 * dựa vào nó để hiện dải "Bản xem thử", nên hai chỗ không lệch nhau.
 *
 * Hàm không được Vite tính sẵn lúc build, nên chỗ import code chỉ dùng cho dev (MSW) phải
 * kiểm thêm `import.meta.env.DEV` trực tiếp để code đó bị loại khỏi bản production.
 */
export function usesMockApi(
  env: { DEV: boolean; VITE_API_MOCK?: string } = import.meta.env,
): boolean {
  return env.DEV && env.VITE_API_MOCK !== '0'
}
