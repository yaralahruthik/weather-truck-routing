import type { ApiError } from "@/api/generated/model";

/** A failure with a message that is fit to show the driver. */
export class RequestError extends Error {
  override readonly name = "RequestError";
  readonly details: ApiError | null;

  constructor(message: string, details: ApiError | null) {
    super(message);
    this.details = details;
  }
}

/** Every generated hook calls the API through this function. */
export async function request<T>(url: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(url, options);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new RequestError("Could not reach the server. Check your connection.", null);
  }
  if (response.ok) return (await response.json()) as T;

  const body: unknown = await response.json().catch(() => null);
  const details = isApiError(body) ? body : null;
  throw new RequestError(details?.message ?? "Something went wrong. Try again.", details);
}

/** Makes the generated hooks report failures as RequestError. */
export type ErrorType<_Declared> = RequestError;

function isApiError(body: unknown): body is ApiError {
  return typeof body === "object" && body !== null && "code" in body && "message" in body;
}
