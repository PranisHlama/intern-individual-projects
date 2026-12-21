export interface PermissionCacheValue {
  allowed: boolean;
  requiredGroups: string[];
  expiresAt: number;
}

export class InMemoryPermissionCache {
  private readonly values = new Map<string, PermissionCacheValue>();

  get(userId: string, toolName: string): PermissionCacheValue | null {
    const key = `${userId}:${toolName}`;
    const value = this.values.get(key);

    if (!value) {
      return null;
    }

    if (Date.now() > value.expiresAt) {
      this.values.delete(key);
      return null;
    }

    return value;
  }

  set(userId: string, toolName: string, value: PermissionCacheValue): void {
    this.values.set(`${userId}:${toolName}`, value);
  }

  invalidate(userId?: string): void {
    if (!userId) {
      this.values.clear();
      return;
    }

    for (const key of this.values.keys()) {
      if (key.startsWith(`${userId}:`)) {
        this.values.delete(key);
      }
    }
  }
}
