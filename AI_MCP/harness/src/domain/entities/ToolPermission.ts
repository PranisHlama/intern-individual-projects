export class ToolPermission {
  readonly name: string;
  readonly description: string;
  readonly requiredGroups: string[];
  readonly active: boolean;

  constructor(params: {
    name: string;
    description: string;
    requiredGroups?: string[];
    active?: boolean;
  }) {
    this.name = params.name;
    this.description = params.description;
    this.requiredGroups = params.requiredGroups ?? [];
    this.active = params.active ?? true;
  }
}
