import type { PermissionChecker, PermissionCheckResult } from "@domain/ports/PermissionChecker.js";
import type { MCPClient } from "@domain/ports/MCPClient.js";
import type { MCPTool } from "@shared/types/mcp.js";

export class OdooPermissionChecker implements PermissionChecker {
  private readonly mcpClient: MCPClient;

  constructor(mcpClient: MCPClient) {
    this.mcpClient = mcpClient;
  }

  async checkPermission(userId: string, toolName: string): Promise<PermissionCheckResult> {
    const tools = await this.mcpClient.listTools(userId);
    const tool = tools.find((item) => item.name === toolName);

    return {
      allowed: Boolean(tool),
      toolName,
      requiredGroups: tool?.requiredGroups ?? [],
      checkedAt: Date.now(),
      cacheHit: false,
    };
  }

  async getPermittedTools(userId: string): Promise<MCPTool[]> {
    return this.mcpClient.listTools(userId);
  }

  async invalidateCache(_userId?: string): Promise<void> {
    return Promise.resolve();
  }
}
