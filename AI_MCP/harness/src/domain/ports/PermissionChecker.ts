import type { MCPTool } from "@shared/types/mcp.js";

export interface PermissionCheckResult {
  allowed: boolean;
  toolName: string;
  requiredGroups: string[];
  userGroups?: string[];
  checkedAt: number;
  cacheHit: boolean;
}

export interface PermissionChecker {
  checkPermission(userId: string, toolName: string): Promise<PermissionCheckResult>;
  getPermittedTools(userId: string): Promise<MCPTool[]>;
  invalidateCache(userId?: string): Promise<void>;
}
