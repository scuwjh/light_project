import { describe, expect, it, vi } from "vitest";

import { loadViewModel } from "../data/loadViewModel";

describe("loadViewModel", () => {
  it("falls back to mock data when the generated file is missing", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      status: 404,
      json: async () => {
        throw new Error("should not parse");
      },
    });

    const result = await loadViewModel({
      fetchImpl: fetchMock,
      path: "/missing/ui_view_model.json",
    });

    expect(result.source).toBe("mock");
    expect(result.state).toBe("missing");
    expect(result.viewModel.conversations).toHaveLength(1);
  });

  it("marks invalid schema responses and still serves mock data", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ broken: true }),
    });

    const result = await loadViewModel({
      fetchImpl: fetchMock,
      path: "/broken/ui_view_model.json",
    });

    expect(result.source).toBe("mock");
    expect(result.state).toBe("invalid");
    expect(result.message).toMatch(/不符合当前前端协议/);
  });
});
