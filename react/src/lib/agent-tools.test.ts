import { describe, expect, it } from "vitest";

import type { AgentPermissionProfile } from "@/lib/types";

import { formatToolEnumValue, resolveAgentToolDetails, summarizeToolSchemaType } from "./agent-tools";

describe("agent-tools localization", () => {
  it("localizes tool descriptions and parameter descriptions into Chinese", () => {
    const permissions: AgentPermissionProfile = {
      tool_permissions: ["ensure_specialist_agent", "query_canon"],
      tool_details: [
        {
          name: "ensure_specialist_agent",
          description: "Estimate complexity and staff specialists when needed.",
          parameters: {
            type: "object",
            properties: {
              room_stage: {
                type: "string",
                description: "Target room stage.",
                enum: ["stage1_world", "stage2_outline", "stage3_director"],
              },
              request: {
                type: "string",
                description: "The actual task request or discussion prompt.",
              },
              expected_output_chars: {
                type: "integer",
                description: "Estimated output size.",
              },
              force: {
                type: "boolean",
                description: "Force staffing below threshold.",
              },
            },
            required: ["room_stage", "request"],
          },
        },
        {
          name: "query_canon",
          description: "Query canon entries for the current novel project.",
          parameters: {
            type: "object",
            properties: {
              status: {
                type: "string",
                description: "Optional status filter.",
                enum: ["proposed", "approved"],
              },
              category: {
                type: "string",
                description: "Optional category filter.",
                enum: ["world", "rule", "character"],
              },
              limit: {
                type: "integer",
                description: "Maximum number of canon entries to return.",
              },
            },
            required: [],
          },
        },
      ],
      delegation_permissions: [],
      readable_resources: [],
      writable_resources: [],
      file_access_scope: [],
    };

    const toolDetails = resolveAgentToolDetails(permissions);
    const specialistTool = toolDetails.find((item) => item.name === "ensure_specialist_agent");
    const canonTool = toolDetails.find((item) => item.name === "query_canon");

    expect(specialistTool?.description).toBe("根据任务复杂度评估是否需要专项协作者，并在需要时自动补齐。");
    expect(specialistTool?.parameters.properties?.room_stage?.description).toBe("目标频道阶段。");
    expect(specialistTool?.parameters.properties?.request?.description).toBe(
      "实际任务请求或讨论提示，会作为是否需要补充专项 agent 的判断依据。"
    );
    expect(specialistTool?.parameters.properties?.expected_output_chars?.description).toBe(
      "预估输出长度，用于评估是否值得补充专项 agent。"
    );
    expect(specialistTool?.parameters.properties?.force?.description).toBe(
      "即使未达到复杂度阈值，也强制补充专项 agent。"
    );

    expect(canonTool?.description).toBe("查询项目中的设定条目，适合先核对世界观、规则、人物或历史共识。");
    expect(canonTool?.parameters.properties?.status?.description).toBe("可选的设定状态筛选条件。");
    expect(canonTool?.parameters.properties?.category?.description).toBe("可选的设定分类筛选条件。");
    expect(canonTool?.parameters.properties?.limit?.description).toBe("最多返回多少条设定条目。");
    expect(formatToolEnumValue("ensure_specialist_agent", "room_stage", "stage3_director")).toBe(
      "stage3_director / 阶段三·章节导演"
    );
    expect(formatToolEnumValue("query_canon", "status", "approved")).toBe("approved / 已确认");
    expect(formatToolEnumValue("query_canon", "category", "world")).toBe("world / 世界");
  });

  it("summarizes schema types with Chinese labels", () => {
    expect(summarizeToolSchemaType(undefined)).toBe("未声明");
    expect(
      summarizeToolSchemaType({
        type: "array",
        items: { type: "string" },
      })
    ).toBe("数组<string>");
    expect(
      summarizeToolSchemaType({
        type: "object",
        properties: {
          value: { type: "string" },
        },
      })
    ).toBe("对象");
  });
});
