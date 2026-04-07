import { formatToolEnumValue, formatToolLiteralValue, summarizeToolSchemaType } from "@/lib/agent-tools";
import type { AgentToolSchemaNode } from "@/lib/types";

import { Badge } from "./ui/badge";

interface ToolParameterListProps {
  toolName: string;
  parameters: AgentToolSchemaNode;
  emptyMessage?: string;
}

function formatParameterValue(toolName: string, parameterName: string, schema: AgentToolSchemaNode, value: unknown): string {
  if (Array.isArray(schema.enum) && schema.enum.includes(value)) {
    return formatToolEnumValue(toolName, parameterName, value);
  }
  return formatToolLiteralValue(value);
}

export function ToolParameterList({
  toolName,
  parameters,
  emptyMessage = "这个工具当前没有显式声明参数。",
}: ToolParameterListProps) {
  const parameterEntries = Object.entries(parameters.properties ?? {});
  const requiredNames = new Set(parameters.required ?? []);

  if (!parameterEntries.length) {
    return (
      <div className="mt-4 rounded-[20px] border border-dashed border-border p-4 text-sm leading-6 text-muted-foreground">
        {emptyMessage}
      </div>
    );
  }

  return (
    <div className="mt-4 space-y-3">
      {parameterEntries.map(([name, schema]) => {
        const enumValues = Array.isArray(schema.enum) ? schema.enum : [];

        return (
          <div key={name} className="rounded-[20px] border border-border bg-accent/12 p-4">
            <div className="flex flex-wrap items-center gap-2">
              <div className="text-sm font-semibold text-foreground">{name}</div>
              <Badge variant="outline">{summarizeToolSchemaType(schema)}</Badge>
              <Badge variant="outline">{requiredNames.has(name) ? "必填" : "可选"}</Badge>
            </div>
            <div className="mt-2 text-sm leading-6 text-muted-foreground">
              {schema.description?.trim() || "当前没有参数说明。"}
            </div>
            <div className="mt-3 flex flex-wrap gap-2 text-xs text-muted-foreground">
              {schema.default !== undefined ? (
                <Badge variant="outline">默认值 {formatParameterValue(toolName, name, schema, schema.default)}</Badge>
              ) : null}
              {schema.type === "object" && schema.properties ? (
                <Badge variant="outline">子字段 {Object.keys(schema.properties).length} 项</Badge>
              ) : null}
              {schema.type === "array" && schema.items ? (
                <Badge variant="outline">
                  元素类型 {Array.isArray(schema.items) ? "联合数组" : summarizeToolSchemaType(schema.items)}
                </Badge>
              ) : null}
            </div>
            {enumValues.length ? (
              <div className="mt-3 rounded-[18px] border border-border/80 bg-white/80 p-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="text-[11px] font-medium uppercase tracking-[0.16em] text-muted-foreground">可选值</div>
                  <div className="text-[11px] text-muted-foreground">实际调用值 / 中文说明</div>
                </div>
                <div className="mt-3 flex flex-wrap gap-2">
                  {enumValues.map((value) => (
                    <div
                      key={`${name}-${String(value)}`}
                      className="rounded-full border border-border bg-background px-3 py-1.5 text-xs text-foreground shadow-sm"
                    >
                      {formatToolEnumValue(toolName, name, value)}
                    </div>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
        );
      })}
    </div>
  );
}
