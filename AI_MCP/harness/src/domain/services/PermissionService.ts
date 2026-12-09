import type { Logger } from "@domain/ports/Logger.js";
import type { MCPTool } from "@shared/types/mcp.js";
import type { PermissionChecker, PermissionCheckResult } from "@domain/ports/PermissionChecker.js";
import { getConfig } from "@infrastructure/config/EnvConfig.js";
import { InMemoryPermissionCache } from "@infrastructure/adapters/secondary/permission/InMemoryPermissionCache.js";
import { ErrorCode } from "@shared/types/errors.js";

export class PermissionService {
  private readonly checker: PermissionChecker;
  private readonly cache: InMemoryPermissionCache;
  private readonly logger: Logger;
  private readonly ttlMs: number;

  constructor(params: {
    checker: PermissionChecker;
    cache: InMemoryPermissionCache;
    logger: Logger;
  }) {
    this.checker = params.checker;
    this.cache = params.cache;
    this.logger = params.logger;
    this.ttlMs = getConfig().MCP_PERMISSION_CACHE_TTL_MS;
  }

  async check(userId: string, toolName: string, correlationId?: string): Promise<PermissionCheckResult> {
    const cached = this.cache.get(userId, toolName);
    if (cached) {
      this.logger.debug("Permission cache hit", {
        ...(correlationId ? { correlationId } : {}),
        userId,
        toolName,
        allowed: cached.allowed,
      });
      return {
        allowed: cached.allowed,
        toolName,
        requiredGroups: cached.requiredGroups,
        checkedAt: Date.now(),
        cacheHit: true,
      };
    }

    this.logger.debug("Permission cache miss", {
      ...(correlationId ? { correlationId } : {}),
      userId,
      toolName,
    });

    const result = await this.checker.checkPermission(userId, toolName);

    this.cache.set(userId, toolName, {
      allowed: result.allowed,
      requiredGroups: result.requiredGroups,
      expiresAt: Date.now() + this.ttlMs,
    });

    this.logger.info("Permission checked", {
      ...(correlationId ? { correlationId } : {}),
      userId,
      toolName,
      allowed: result.allowed,
      requiredGroups: result.requiredGroups,
    });

    return result;
  }

  async getPermittedTools(userId: string, correlationId?: string): Promise<MCPTool[]> {
    const tools = await this.checker.getPermittedTools(userId);
    this.logger.debug("Permitted tools fetched", {
      ...(correlationId ? { correlationId } : {}),
      userId,
      toolCount: tools.length,
    });
    return tools;
  }

  async invalidate(userId?: string): Promise<void> {
    this.cache.invalidate(userId);
    await this.checker.invalidateCache(userId);
  }

  /**
   * Generate a user-friendly permission denied message.
   * Uses group XML IDs since group labels would require additional MCP calls.
   */
  formatPermissionDeniedMessage(toolName: string, requiredGroups: string[]): string {
    if (requiredGroups.length === 0) {
      return `You don't have permission to use '${toolName}'. Please contact your Odoo administrator.`;
    }

    const groupsText = requiredGroups.length === 1
      ? requiredGroups[0]
      : requiredGroups.slice(0, -1).join(', ') + ' or ' + requiredGroups[requiredGroups.length - 1];

    return (
      `You don't have permission to use '${toolName}'. ` +
      `This requires the ${requiredGroups.length === 1 ? 'group' : 'groups'}: ${groupsText}. ` +
      `Contact your Odoo administrator to request access.`
    );
  }

  /**
   * Create structured error data for a permission denial.
   */
  createPermissionDeniedError(
    toolName: string,
    requiredGroups: string[],
    correlationId: string
  ): {
    errorCode: ErrorCode;
    message: string;
    requiredPermission: string | string[];
    suggestedAction: string;
    correlationId: string;
    toolName: string;
  } {
    const message = this.formatPermissionDeniedMessage(toolName, requiredGroups);
    return {
      errorCode: ErrorCode.PERMISSION_DENIED,
      message,
      requiredPermission: requiredGroups,
      suggestedAction: 'Contact your Odoo administrator to request access.',
      correlationId,
      toolName,
    };
  }
}
