/**
 * Security note: Auth tokens are stored in-memory only (never persisted
 * to localStorage/sessionStorage) to prevent XSS-based token theft.
 * If server-side sessions are needed, use HttpOnly cookies instead.
 */
/**
 * Fetch wrapper with automatic toast error handling.
 */
import type { ToastType } from "./Toast";

type AddToast = (type: ToastType, message: string, duration?: number) => void;

export async function fetchWithToast<T = any>(
  url: string,
  options: RequestInit = {},
  addToast?: AddToast
): Promise<T | null> {
  try {
    const res = await fetch(url, options);
    if (!res.ok) {
      const text = await res.text().catch(() => "");
      let msg = `请求失败: ${res.status}`;
      try {
        const json = JSON.parse(text);
        msg = json.detail || json.message || msg;
      } catch {}
      addToast?.("error", msg);
      return null;
    }
    return await res.json();
  } catch (e: any) {
    addToast?.("error", `网络错误: ${e.message || "无法连接服务�?}`);
    return null;
  }
}
