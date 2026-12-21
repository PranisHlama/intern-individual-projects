import { StructuredErrorData, ErrorCode } from "@shared/types/errors.js";

export interface FormattedErrorResponse {
  error: {
    code: ErrorCode;
    message: string;
    details: StructuredErrorData;
  };
  correlationId: string;
}

export class ErrorFormatter {
  static format(structuredError: StructuredErrorData): FormattedErrorResponse {
    return {
      error: {
        code: structuredError.errorCode,
        message: structuredError.message,
        details: structuredError,
      },
      correlationId: structuredError.correlationId,
    };
  }

  static formatPermissionDenied(
    toolName: string,
    requiredGroups: string[],
    correlationId: string
  ): FormattedErrorResponse {
    const groupsText = requiredGroups.length === 1
      ? requiredGroups[0]
      : requiredGroups.join(", ");

    return {
      error: {
        code: ErrorCode.PERMISSION_DENIED,
        message: `You don't have permission to use '${toolName}'. This requires the ${requiredGroups.length === 1 ? "group" : "groups"}: ${groupsText}.`,
        details: {
          errorCode: ErrorCode.PERMISSION_DENIED,
          message: `You don't have permission to use '${toolName}'. This requires the ${requiredGroups.length === 1 ? "group" : "groups"}: ${groupsText}.`,
          requiredPermission: requiredGroups,
          suggestedAction: "Contact your Odoo administrator to request access.",
          correlationId,
          toolName,
        },
      },
      correlationId,
    };
  }
}