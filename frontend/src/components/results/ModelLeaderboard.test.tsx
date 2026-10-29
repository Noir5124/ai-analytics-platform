import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { prediction } from "../../lib/predictionFixtures";
import type { PredictionPayload } from "../../lib/predictions";
import { ModelLeaderboard } from "./ModelLeaderboard";

const board = (over: Partial<PredictionPayload> = {}) =>
  prediction({
    diagnostic_metric: "mae",
    skewed_target: true,
    best_model: "gradient_boosting",
    best_scoring_model: "gradient_boosting",
    tied_with: ["catboost"],
    leaderboard: [
      { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 15000, std: 400 } } },
      { model: "catboost", metrics: { r2: { mean: 0.9, std: 0.01 }, mae: { mean: 9801, std: 750 } }, train_mae: 5000, tied: true, fit: "overfitting_severe" },
      { model: "gradient_boosting", metrics: { r2: { mean: 0.89, std: 0.01 }, mae: { mean: 10000, std: 700 } }, train_mae: 9000, tied: true, fit: "good" },
    ],
    ...over,
  });

describe("ModelLeaderboard labels", () => {
  it("marks the model in use 'In use' and the lowest-error model 'Lowest error' when they differ", () => {
    render(<ModelLeaderboard prediction={board()} />);
    expect(within(screen.getByTestId("model-row-gradient_boosting")).getByText("In use")).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-gradient_boosting")).queryByText("Lowest error")).not.toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-catboost")).getByText("Lowest error")).toBeInTheDocument();
    expect(screen.queryByText("Best")).not.toBeInTheDocument();
  });

  it("says 'Top score' for models ranked by a score, and nothing extra when the model in use is the top", () => {
    const p = prediction({
      best_model: "linear",
      leaderboard: [
        { model: "baseline", metrics: { r2: { mean: 0, std: 0 } } },
        { model: "gradient_boosting", metrics: { r2: { mean: 0.62, std: 0.05 } }, tied: true },
        { model: "linear", metrics: { r2: { mean: 0.61, std: 0.05 } }, tied: true },
      ],
    });
    const { unmount } = render(<ModelLeaderboard prediction={p} />);
    expect(within(screen.getByTestId("model-row-gradient_boosting")).getByText("Top score")).toBeInTheDocument();
    unmount();
    render(<ModelLeaderboard prediction={prediction()} />);
    expect(screen.queryByText("Top score")).not.toBeInTheDocument();
    expect(screen.queryByText("Lowest error")).not.toBeInTheDocument();
  });

  it("renames the training column and keeps fit badges on one line", () => {
    render(<ModelLeaderboard prediction={board()} />);
    const head = screen.getByText("Error on training rows");
    expect(head).toHaveAttribute("title", expect.stringMatching(/memoris.*not used for ranking/i));
    expect(screen.getByText("Severe overfitting")).toHaveClass("whitespace-nowrap");
    expect(screen.getByText("Good fit")).toHaveClass("whitespace-nowrap");
  });

  it("shows more digits when two models' errors would print the same", () => {
    const p = board({
      tied_with: [],
      leaderboard: [
        { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 2.19, std: 0.1 } } },
        { model: "catboost", metrics: { r2: { mean: 0.99, std: 0 }, mae: { mean: 0.0812, std: 0.005 } }, tied: false },
        { model: "gradient_boosting", metrics: { r2: { mean: 0.99, std: 0 }, mae: { mean: 0.0835, std: 0.005 } }, tied: false },
      ],
    });
    render(<ModelLeaderboard prediction={p} />);
    expect(within(screen.getByTestId("model-row-catboost")).getByText(/^0\.0812 \(±/)).toBeInTheDocument();
    expect(within(screen.getByTestId("model-row-gradient_boosting")).getByText(/^0\.0835 \(±/)).toBeInTheDocument();
  });
});
