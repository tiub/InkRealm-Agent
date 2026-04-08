// @vitest-environment jsdom

import { afterEach, describe, expect, it, vi } from "vitest";

import { streamChat } from "./api";

function buildReader(chunks: string[]) {
  const encoder = new TextEncoder();
  const read = vi.fn();

  for (const chunk of chunks) {
    read.mockResolvedValueOnce({
      done: false,
      value: encoder.encode(chunk),
    });
  }
  read.mockResolvedValueOnce({
    done: true,
    value: undefined,
  });

  return {
    read,
    cancel: vi.fn().mockResolvedValue(undefined),
  };
}

function buildEventPayload(overrides: Record<string, unknown> = {}) {
  return {
    job_id: "job-1",
    project_id: "project-1",
    chain_id: "chain-1",
    message: "hello",
    status: "running",
    error: null,
    created_at: "2026-04-08T12:00:00",
    updated_at: "2026-04-08T12:00:00",
    result: null,
    ...overrides,
  };
}

describe("streamChat", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    vi.restoreAllMocks();
  });

  it("throws when the stream ends without a terminal event", async () => {
    const reader = buildReader([
      `event: update\ndata: ${JSON.stringify(buildEventPayload())}\n\n`,
    ]);
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => reader,
      },
    });
    vi.stubGlobal("fetch", fetchMock);

    const onUpdate = vi.fn();

    await expect(
      streamChat(
        "project-1",
        {
          message: "hello",
          chain_id: "chain-1",
        },
        { onUpdate }
      )
    ).rejects.toThrow("Stream ended without terminal event.");

    expect(onUpdate).toHaveBeenCalledTimes(1);
  });

  it("accepts a trailing terminal event even when the stream closes immediately after it", async () => {
    const reader = buildReader([
      `event: complete\ndata: ${JSON.stringify(buildEventPayload({ status: "completed" }))}`,
    ]);
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      body: {
        getReader: () => reader,
      },
    });
    vi.stubGlobal("fetch", fetchMock);

    const onComplete = vi.fn();

    await expect(
      streamChat(
        "project-1",
        {
          message: "hello",
          chain_id: "chain-1",
        },
        { onComplete }
      )
    ).resolves.toBeUndefined();

    expect(onComplete).toHaveBeenCalledTimes(1);
  });
});
