import { ErrorCode, StructuredErrorData, isPermissionDeniedError } from "@shared/types/errors.js";

export interface McpErrorResponse {
  jsonrpc: string;
  id: string | null;
  error?: {
    code: number;
    message: string;
    data?: unknown;
  };
  result?: unknown;
}

export class McpErrorMapper {
  static map(error: McpErrorResponse | Error | unknown, correlationId: string): StructuredErrorData {
    if (isPermissionDeniedError(error)) {
      return {
        errorCode: ErrorCode.PERMISSION_DENIED,
        message: error.message,
        requiredPermission: error.requiredGroups,
        suggestedAction: "Contact your Odoo administrator to request access.",
        correlationId,
        toolName: error.toolName,
      };
    }

    if (error && typeof error === "object" && "error" in error) {
      const mcpError = error as McpErrorResponse;
      if (mcpError.error?.data && typeof mcpError.error.data === "object") {
        const data = mcpError.error.data as Record<string, unknown>;
        if (data.errorCode && typeof data.errorCode === "string") {
          const mapped = this.mapFromStructured(data, correlationId);
          if (mapped) return mapped;
        }
      }
    }

    if (error instanceof Error) {
      const msg = error.message;

      if (msg.includes("timeout") || msg.includes("ETIMEDOUT") || msg.includes("AbortError")) {
        return {
          errorCode: ErrorCode.TOOL_TIMEOUT,
          message: "The request timed out while processing. Please try again.",
          suggestedAction: "Retry the request. If the problem persists, contact support.",
          correlationId,
          retryAfterMs: 5000,
        };
      }

      if (msg.includes("ECONNREFUSED") || msg.includes("ENOTFOUND") || msg.includes("fetch failed") || msg.includes("network")) {
        return {
          errorCode: ErrorCode.SERVICE_UNAVAILABLE,
          message: "The AI service is temporarily unavailable. Please try again later.",
          suggestedAction: "Wait a moment and retry. Contact support if this continues.",
          correlationId,
        };
      }

      if (msg.includes("ValidationError") || msg.includes("Invalid input") || msg.includes("Invalid params")) {
        return {
          errorCode: ErrorCode.INVALID_INPUT,
          message: "Invalid parameters provided for the request.",
          suggestedAction: "Check your request and try again.",
          correlationId,
        };
      }
    }

    return {
      errorCode: ErrorCode.TOOL_ERROR,
      message: "An error occurred while processing your request. Please try again.",
      suggestedAction: "Retry the request. If the problem persists, contact support.",
      correlationId,
    };
  }

  private static mapFromStructured(data: Record<string, unknown>, correlationId: string): StructuredErrorData | null {
    const errorCode = data.errorCode as string;
    const message = data.message as string;
    const requiredPermission = data.requiredPermission as string | string[] | undefined;
    const suggestedAction = data.suggestedAction as string | undefined;
    const toolName = data.toolName as string | undefined;
    const retryAfterMs = data.retryAfterMs as number | undefined;

    if (!Object.values(ErrorCode).includes(errorCode as ErrorCode)) {
      return null;
    }

    const result: StructuredErrorData = {
      errorCode: errorCode as ErrorCode,
      message: message ?? "Unknown error",
      suggestedAction: suggestedAction ?? "Contact your Odoo administrator for assistance.",
      correlationId,
    };

    if (requiredPermission !== undefined) {
      result.requiredPermission = requiredPermission;
    }
    if (retryAfterMs !== undefined) {
      result.retryAfterMs = retryAfterMs;
    }
    if (toolName !== undefined) {
      result.toolName = toolName;
    }

    return result;
  }
}