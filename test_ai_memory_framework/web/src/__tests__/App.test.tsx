import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import { App } from "../App";
import type { LoadedViewModel } from "../types/ui-view-model";
import mockViewModel from "../data/mock-ui-view-model.json";

const generatedResult: LoadedViewModel = {
  source: "generated",
  state: "ready",
  path: "/ui_view_model.json",
  viewModel: mockViewModel as LoadedViewModel["viewModel"],
};

describe("App", () => {
  it("renders the control bar, context panel, and eight experiment slots", async () => {
    render(<App />);

    expect(await screen.findByRole("heading", { name: /memory comparison workbench/i })).toBeInTheDocument();
    expect(screen.getByLabelText(/conversation/i)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: /recent context/i })).toBeInTheDocument();
    expect(screen.getAllByRole("article")).toHaveLength(8);
  });

  it("updates the comparison view when role filter and strategy selection change", async () => {
    render(<App loadViewModelFn={async () => generatedResult} />);

    expect(await screen.findByText(/我们下周还去爬山吗/, { selector: ".query-text" })).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/strategy/i), {
      target: { value: "s2_ctx_plus_query" },
    });

    expect(await screen.findByText(/最佳结果，路线与装备都命中/)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/role/i), {
      target: { value: "assistant" },
    });

    expect(
      await screen.findByText(/如果这周天气稳定，我们可以换一条轻松一点的路线/, { selector: ".query-text" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/assistant turn/i, { selector: ".panel-badges .role-chip" })).toBeInTheDocument();
  });
});
