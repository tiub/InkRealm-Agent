// @vitest-environment jsdom

import "@/test/setup";

import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { createProject, deleteProject, fetchHealth, listProjects } from "@/lib/api";

import Index from "./Index";

vi.mock("@/lib/api", () => ({
  createProject: vi.fn(),
  deleteProject: vi.fn(),
  fetchHealth: vi.fn(),
  listProjects: vi.fn(),
}));

vi.mock("sonner", () => ({
  toast: {
    success: vi.fn(),
    error: vi.fn(),
  },
}));

vi.mock("./WorksLibrary", () => ({
  default: ({
    onCreateProject,
  }: {
    onCreateProject: (input: { title: string; genre: string; premise: string }) => Promise<unknown>;
  }) => (
    <button
      type="button"
      onClick={() =>
        void onCreateProject({
          title: "新作品",
          genre: "历史",
          premise: "测试 premise",
        })
      }
    >
      create-project
    </button>
  ),
}));

vi.mock("./WorkDetail", () => ({
  default: ({ projectId }: { projectId: string }) => <div data-testid="work-detail">{projectId}</div>,
}));

function renderIndex() {
  const queryClient = new QueryClient({
    defaultOptions: {
      queries: {
        retry: false,
      },
    },
  });

  return render(
    <MemoryRouter initialEntries={["/"]}>
      <QueryClientProvider client={queryClient}>
        <Index />
      </QueryClientProvider>
    </MemoryRouter>
  );
}

describe("Index", () => {
  beforeEach(() => {
    vi.clearAllMocks();
    window.history.replaceState({}, "", "/");
    vi.mocked(fetchHealth).mockResolvedValue({
      status: "ok",
      provider: "openai",
      model: "kimi-k2",
      provider_source: "test",
      config_valid: true,
      error: null,
      env_path: null,
      env_exists: true,
      data_dir: "D:/V2/tmp",
    });
    vi.mocked(listProjects).mockResolvedValue({
      projects: [],
    });
    vi.mocked(deleteProject).mockResolvedValue({
      project_id: "project-old",
      title: "旧作品",
      deleted: true,
    });
  });

  it("keeps the newly created project selected while the projects query refetches", async () => {
    const user = userEvent.setup();

    vi.mocked(createProject).mockResolvedValue({
      project: {
        project_id: "project-new",
        title: "新作品",
        genre: "历史",
        premise: "测试 premise",
        status: "active",
        created_at: "2026-04-08T14:00:00",
        updated_at: "2026-04-08T14:00:00",
      },
      chain_id: "chain-new",
      current_post: null,
      current_room: null,
      provider: "openai",
      model: "kimi-k2",
      provider_source: "test",
      conversation: [],
      summary: {
        project: {
          project_id: "project-new",
          title: "新作品",
          genre: "历史",
          premise: "测试 premise",
          status: "active",
          created_at: "2026-04-08T14:00:00",
          updated_at: "2026-04-08T14:00:00",
        },
        canon: { approved: 0, proposed: 0, total: 0 },
        artifacts: [],
        chapters: [],
        characters: [],
        foreshadows: [],
        agents: [],
        agent_health: [],
      },
      workflow: {
        current_stage: "stage1_world",
        active_room_stage: "stage1_world",
        stages: [],
        review_policy: {
          trigger: "manual",
          granularity: "per_item",
        },
      },
      rooms: [],
      room_members: [],
      available_agents: [],
      project_agents: [],
      acceptance_items_by_room: {},
      acceptance_summary_by_room: {},
      room_reviews_by_stage: {},
      current_room_review: null,
      room_review_summary_by_stage: {},
      activity: [],
      stream_preview: [],
      posts_by_room: {},
      channel_posts_by_room: {},
      public_materials: [],
      material_impacts: [],
      content_documents: [],
      content_blocks: [],
      content_relations: [],
      content_scope_index: [],
      canon_entries: [],
      artifacts: [],
      chapters: [],
      characters: [],
      foreshadows: [],
      trace: "",
      jobs: [],
      rollback_requests: [],
      rollback_summary: null,
      project_acceptance_summary: {
        total_pending: 0,
        total_review_pending: 0,
        total_completed: 0,
        total_archived: 0,
        open_by_room: {},
      },
      invitable_agents: [],
    } as any);

    renderIndex();

    await user.click(screen.getByRole("button", { name: "create-project" }));

    await waitFor(() => {
      expect(screen.getByTestId("work-detail").textContent).toContain("project-new");
    });
  });
});
