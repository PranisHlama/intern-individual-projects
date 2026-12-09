export enum ErrorCode {
  PERMISSION_DENIED = "PERMISSION_DENIED",
  TOOL_TIMEOUT = "TOOL_TIMEOUT",
  TOOL_ERROR = "TOOL_ERROR",
  SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE",
  INVALID_INPUT = "INVALID_INPUT",
  AI_BACKEND_UNAVAILABLE = "AI_BACKEND_UNAVAILABLE",
  INVALID_RESPONSE = "INVALID_RESPONSE",
}

export interface StructuredErrorData {
  errorCode: ErrorCode;
  message: string;
  requiredPermission?: string | string[];
  suggestedAction: string;
  correlationId: string;
  retryAfterMs?: number;
  toolName?: string;
}

export class PermissionDeniedError extends Error {
  readonly toolName: string;
  readonly requiredGroups: string[];

  constructor(toolName: string, requiredGroups: string[]) {
    super(`Permission denied for tool '${toolName}'`);
    this.name = "PermissionDeniedError";
    this.toolName = toolName;
    this.requiredGroups = requiredGroups;
  }
}

export function isPermissionDeniedError(value: unknown): value is PermissionDeniedError {
  return value instanceof PermissionDeniedError;
}
