type ErrorPayload = {
  success?: boolean;
  error?: { message?: unknown };
  detail?: unknown;
  message?: unknown;
};

export async function requestJson<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(path, options);
  const payload = (await response.json().catch(() => null)) as ErrorPayload | null;
  if (!response.ok || payload?.success === false) {
    const message = payload?.error?.message ?? payload?.detail ?? payload?.message;
    throw new Error(typeof message === "string" ? message : "请求失败（HTTP " + response.status + "）");
  }
  if (payload === null || typeof payload !== "object") {
    throw new Error("后端未返回有效数据");
  }
  return payload as T;
}

export function postJson<T>(path: string, data: object): Promise<T> {
  return requestJson<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
}

export function errorText(error: unknown): string {
  return error instanceof Error ? error.message : "请检查本机 SmartLit 服务";
}
