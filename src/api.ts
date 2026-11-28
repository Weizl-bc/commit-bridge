let expectedDevice: string | undefined;

export function setExpectedDevice(device?: string) {
  expectedDevice = device;
}

export async function api<T>(
  path: string,
  method = "GET",
  body?: unknown,
  role?: "A" | "B",
): Promise<T> {
  const response = await fetch("/api" + path, {
    method,
    headers: {
      ...(body instanceof FormData
        ? {}
        : { "Content-Type": "application/json" }),
      ...(role ? { "X-Bridge-Role": role } : {}),
      ...(expectedDevice ? { "X-Bridge-Expected-Device": expectedDevice } : {}),
    },
    body:
      body === undefined
        ? undefined
        : body instanceof FormData
          ? body
          : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    throw new Error(
      Array.isArray(error.detail)
        ? error.detail.map((item: { msg: string }) => item.msg).join("；")
        : error.detail || "操作失败",
    );
  }
  return response.json();
}
