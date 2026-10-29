import { describe, expect, it } from "vitest";
import {
  answerSentence, answerTitle, driverSentences, engineNote, rangeCheckText, rangeWarning, reliability, skippedText, tieText, nextBestText, timeAssumption, validationSentence,
  verdict, isWideRange, WIDE_RANGE_RATIO,
} from "./answer";
import { prediction } from "./predictionFixtures";
import type { PredictionPayload } from "./predictions";

const fit = (label: NonNullable<PredictionPayload["fit_summary"]>["fit"], unstable = false): PredictionPayload["fit_summary"] => ({
  fit: label, train: 0.7, gap: 0.05, gap_reliable: true, unstable,
});

/** A number target whose best model is typically 33 off, with a 90% range of 61. */
const good = (over: Partial<PredictionPayload> = {}) =>
  prediction({
    target: "shipping_cost",
    leaderboard: [
      { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 90, std: 2 } } },
      { model: "gradient_boosting", metrics: { r2: { mean: 0.8, std: 0.02 }, mae: { mean: 33, std: 1 } }, tied: false },
    ],
    interval: { level: 0.9, kind: "symmetric", q: 61, holdout_coverage: 0.89, holdout_avg_width: 122 },
    fit_summary: fit("good"),
    ...over,
  });

describe("answer verdict and sentence", () => {
  it("says yes with the typical error and the 90% range for a good number model", () => {
    const p = good();
    expect(answerTitle(p)).toBe("Can we predict shipping_cost?");
    expect(verdict(p)).toBe("yes");
    expect(answerSentence(p)).toBe("Yes: typically within ±33, and the real value fell within ±61 for 89% of unseen rows.");
  });

  it("explains the range with a worked example when the backend supplies one", () => {
    const p = good({ interval: { level: 0.9, kind: "symmetric", q: 61, holdout_coverage: 0.91, example_estimate: 10000, example_low: 3400, example_high: 29400 } });
    expect(answerSentence(p)).toBe(
      "Yes, as a rough guide: typically off by about 33. For an estimate of 10,000, the real value is usually between 3,400 and 29,400 (held for 91% of unseen rows).",
    );
    expect(verdict(p)).toBe("yes"); // the verdict itself (colours, dots) is unchanged
  });

  it("keeps a plain Yes when the range is no wider than the estimate, and flips just past the threshold", () => {
    const at = (high: number) => good({ interval: { level: 0.9, kind: "symmetric", q: 61, holdout_coverage: 0.9, example_estimate: 1000, example_low: 0, example_high: high } });
    expect(answerSentence(at(1000))).toMatch(/^Yes: typically off by about 33\./); // ratio exactly 1.0 is not wide
    expect(isWideRange(at(1000))).toBe(false);
    expect(answerSentence(at(1001))).toMatch(/^Yes, as a rough guide: /);
    expect(WIDE_RANGE_RATIO).toBe(1.0);
  });

  it("does not soften a caution or a no, and old results keep the plain wording", () => {
    const wide = { level: 0.9, kind: "symmetric" as const, q: 61, holdout_coverage: 0.9, example_estimate: 100, example_low: 0, example_high: 500 };
    expect(answerSentence(good({ interval: wide, fit_summary: fit("good", true) }))).toMatch(/^Yes, with caution: /);
    expect(answerSentence(good({ interval: { level: 0.9, kind: "symmetric", q: 61, holdout_coverage: 0.9 } }))).toMatch(/^Yes: typically within ±33/);
  });

  it("falls back to the aim only when the holdout coverage was not measured", () => {
    const p = good({ interval: { level: 0.9, kind: "symmetric", q: 61 } });
    expect(answerSentence(p)).toBe("Yes: typically within ±33, and it aims for 9 in 10 predictions to fall within ±61.");
  });

  it("words a multiplicative range as percentages of the estimate", () => {
    const p = good({ interval: { level: 0.9, kind: "log", q: 0.4, holdout_coverage: 0.9 } });
    expect(answerSentence(p)).toContain("between 33% below and 49% above the estimate");
  });

  it("leaves the range out when it could not be estimated, and says the typical error only", () => {
    const p = good({ interval: null, range_unavailable_reason: "Not enough data to estimate a reliable range" });
    expect(answerSentence(p)).toBe("Yes: typically within ±33.");
    expect(rangeCheckText(p)).toBe("Not enough data to estimate a reliable range");
  });

  it("says not reliably for a weak model and compares with the simple guess", () => {
    const p = good({ weak_model: true });
    expect(verdict(p)).toBe("no");
    expect(answerSentence(p)).toBe("Not reliably: typical error is barely better than a simple guess (typical error 33, against 90 for always guessing the average).");
  });

  it("asks for caution when results look too good, overfit or unstable", () => {
    expect(verdict(good({ suspiciously_good: true }))).toBe("caution");
    expect(verdict(good({ fit_summary: fit("overfitting") }))).toBe("caution");
    expect(verdict(good({ fit_summary: fit("good", true) }))).toBe("caution");
    expect(answerSentence(good({ fit_summary: fit("good", true) }))).toMatch(/^Yes, with caution: typically within ±33/);
  });

  it("treats a model with no signal as a no", () => {
    expect(verdict(good({ fit_summary: fit("no_signal") }))).toBe("no");
  });

  const classification = (over: Partial<PredictionPayload> = {}) =>
    prediction({
      task: "classification", target: "late_delivery", primary_metric: "f1_macro",
      leaderboard: [
        { model: "baseline", metrics: { accuracy: { mean: 0.6, std: 0.01 }, f1_macro: { mean: 0.37, std: 0.01 }, balanced_accuracy: { mean: 0.5, std: 0 } } },
        { model: "random_forest", metrics: { accuracy: { mean: 0.85, std: 0.02 }, f1_macro: { mean: 0.78, std: 0.02 }, balanced_accuracy: { mean: 0.7, std: 0.02 } } },
      ],
      best_model: "random_forest",
      fit_summary: fit("good"),
      prediction_set: { level: 0.9, threshold: 0.7, holdout_coverage: 0.91, avg_set_size: 1.3 },
      ...over,
    });

  it("leads with the balanced measure against the simple guess, not plain accuracy", () => {
    const sentence = answerSentence(classification());
    expect(sentence).toBe(
      "Yes: counting every outcome equally it scores 78% (Macro F1) against 37% for a simple guess; its shortlist of likely outcomes (averaging 1.3) held the right one for 91% of unseen rows.",
    );
    expect(sentence).not.toContain("85%");
  });

  it("is a no, with one dot, when the model does not beat the simple guess on the ranking metric", () => {
    const worse = classification({
      leaderboard: [
        { model: "baseline", metrics: { accuracy: { mean: 0.96, std: 0.01 }, f1_macro: { mean: 0.49, std: 0 } } },
        { model: "random_forest", metrics: { accuracy: { mean: 0.86, std: 0.02 }, f1_macro: { mean: 0.45, std: 0.02 } } },
      ],
      weak_model: false,
    });
    expect(verdict(worse)).toBe("no");
    expect(reliability(worse).dots).toBe(1);
    expect(reliability(worse).label).toBe("Low");
    expect(answerSentence(worse)).toBe("Not reliably: counting every outcome equally it scores 45% (Macro F1) against 49% for a simple guess.");
  });
});

describe("reliability dots", () => {
  it("is full for a clean, untied fit", () => {
    expect(reliability(good())).toMatchObject({ dots: 5, label: "High", reasons: [] });
  });

  it("loses a dot each for overfitting, unstable scores and a tie, and names why", () => {
    const r = reliability(good({ fit_summary: fit("overfitting", true), tied_with: ["random_forest"] }));
    expect(r.dots).toBe(2);
    expect(r.label).toBe("Low");
    expect(r.reasons.map((x) => x.text)).toEqual(["May be overfitting", "Scores vary between test rounds", "Several models scored the same"]);
    expect(r.reasons.every((x) => x.tone === "neutral")).toBe(true);
  });

  it("drops two for severe overfitting", () => {
    expect(reliability(good({ fit_summary: fit("overfitting_severe") })).dots).toBe(3);
  });

  it("is one dot for a weak model and capped at two when results look too good, in danger and warning tones", () => {
    expect(reliability(good({ weak_model: true })).dots).toBe(1);
    expect(reliability(good({ weak_model: true })).reasons).toEqual([{ text: "Barely beats a simple guess", tone: "danger" }]);
    const leaky = reliability(good({ suspiciously_good: true, leakage_warning: { features: ["distance"], reason: "x" } }));
    expect(leaky.dots).toBe(2);
    expect(leaky.reasons).toEqual([{ text: "Too good to be true: distance may leak the answer", tone: "warning" }]);
  });

  it("never goes below one", () => {
    expect(reliability(good({ weak_model: true, fit_summary: fit("overfitting_severe", true), tied_with: ["linear"] })).dots).toBe(1);
  });

  it("counts the best model's own tied flag, not only the list", () => {
    const base = good();
    const p = { ...base, leaderboard: base.leaderboard.map((r) => (r.model === "gradient_boosting" ? { ...r, tied: true } : r)) };
    expect(reliability(p).dots).toBe(4);
  });
});

describe("how it was checked", () => {
  it("uses the backend's validation reason and flags time-ordered testing", () => {
    const p = good({ validation: { kind: "time", column: "order_date", reason: "Rows are ordered by order_date, so models are tested on later periods than they learn from" } });
    expect(validationSentence(p)).toBe("Rows are ordered by order_date, so models are tested on later periods than they learn from");
    expect(timeAssumption(p)).toBe("Assumes future data behaves like the past");
    expect(timeAssumption(good({ validation: { kind: "kfold", reason: "x" } }))).toBeNull();
    expect(timeAssumption(good())).toBeNull();
  });

  it("reports how often the range held on unseen rows and warns when it fell well short", () => {
    expect(rangeCheckText(good())).toBe("The 90% range held the true value on 89% of rows the model never saw (aiming for 90%).");
    expect(rangeWarning(good())).toBeNull();
    const low = good({ interval: { level: 0.9, kind: "symmetric", q: 61, holdout_coverage: 0.7 } });
    expect(rangeWarning(low)).toBe("The range held on only 70% of test rows, so treat it as a rough guide.");
  });

  it("names the tied models and the engine", () => {
    expect(tieText(good({ tied_with: ["random_forest", "catboost"] }))).toContain("Random forest and CatBoost scored the same as Gradient boosting");
    expect(tieText(good())).toBeNull();
    expect(engineNote(good({ engine: { gpu: false, device: null } }))).toContain("CPU");
    expect(engineNote(good({ engine: { gpu: true, device: "RTX 3050" } }))).toBe("Models ran on the GPU (RTX 3050).");
    expect(engineNote(good())).toBeNull();
  });

  describe("model choice notes with real numbers", () => {
    const skewedBoard = (over: Partial<PredictionPayload> = {}) =>
      prediction({
        diagnostic_metric: "mae",
        skewed_target: true,
        best_model: "gradient_boosting",
        tied_with: ["catboost"],
        leaderboard: [
          { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 15000, std: 400 } } },
          { model: "catboost", metrics: { r2: { mean: 0.9, std: 0.01 }, mae: { mean: 9801, std: 750 } }, tied: true },
          { model: "gradient_boosting", metrics: { r2: { mean: 0.89, std: 0.01 }, mae: { mean: 10000, std: 700 } }, tied: true },
          { model: "random_forest", metrics: { r2: { mean: 0.8, std: 0.02 }, mae: { mean: 11540, std: 500 } }, tied: false },
          { model: "linear", metrics: { r2: { mean: 0.5, std: 0.02 }, mae: { mean: 13000, std: 300 } }, tied: false },
        ],
        ...over,
      });

    it("gives the size of the gap, the swing and the model used", () => {
      expect(tieText(skewedBoard())).toBe(
        "CatBoost's error was 199 lower, but that's within the normal swing between test rounds (±750), so the simpler Gradient boosting is used.",
      );
    });

    it("says the gap is too small to call when it is bigger than the swing but still a tie", () => {
      const p = skewedBoard();
      p.leaderboard[1].metrics.mae.std = 50;
      expect(tieText(p)).toContain("too small to call (under 3% of its error)");
    });

    it("names the next-best model that was not chosen with its error", () => {
      expect(nextBestText(skewedBoard())).toBe("Random forest wasn't chosen: its error on unseen rows was higher (11,540 vs 10,000).");
    });

    it("never shows two different errors as the same number", () => {
      const p = skewedBoard({
        tied_with: [],
        leaderboard: [
          { model: "baseline", metrics: { r2: { mean: 0, std: 0 }, mae: { mean: 2.19, std: 0.1 } } },
          { model: "random_forest", metrics: { r2: { mean: 0.99, std: 0 }, mae: { mean: 0.0812, std: 0.005 } }, tied: false },
          { model: "gradient_boosting", metrics: { r2: { mean: 0.99, std: 0 }, mae: { mean: 0.0835, std: 0.005 } }, tied: false },
        ],
      });
      p.best_model = "random_forest";
      expect(nextBestText(p)).toBe("Gradient boosting wasn't chosen: its error on unseen rows was higher (0.0835 vs 0.0812).");
    });

    it("does not call a tied model 'not chosen'", () => {
      const p = skewedBoard({ tied_with: ["catboost"] });
      p.leaderboard = p.leaderboard.map((r) => (r.model === "random_forest" ? { ...r, tied: false } : r.model === "linear" ? { ...r, tied: true } : r));
      p.tied_with = ["catboost", "random_forest"]; // listed as tied even though a row flag is missing
      expect(nextBestText(p)).toBeNull(); // every other real model is tied
    });

    it("uses scores for class and symmetric number targets, and nothing when there is no other model", () => {
      const p = prediction({
        best_model: "linear",
        tied_with: ["gradient_boosting"],
        leaderboard: [
          { model: "baseline", metrics: { r2: { mean: 0, std: 0 } } },
          { model: "gradient_boosting", metrics: { r2: { mean: 0.62, std: 0.05 } }, tied: true },
          { model: "linear", metrics: { r2: { mean: 0.61, std: 0.05 } }, tied: true },
          { model: "random_forest", metrics: { r2: { mean: 0.4, std: 0.05 } }, tied: false },
        ],
      });
      expect(tieText(p)).toBe("Gradient boosting scored 0.01 higher on R², but that's within the normal swing between test rounds (±0.05), so the simpler Linear model is used.");
      expect(nextBestText(p)).toBe("Random forest wasn't chosen: its R² on unseen rows was lower (0.40 vs 0.61).");
      expect(nextBestText(good())).toBeNull();
    });
  });

  it("explains a skipped deep-learning model plainly", () => {
    expect(skippedText({ model: "tabicl", reason: "GPU not available" })).toBe("Deep-learning model skipped — no GPU available");
    expect(skippedText({ model: "tabicl", reason: "Dataset too large for the GPU model" })).toBe("TabICL (deep learning) skipped — dataset too large for the GPU model");
  });
});

describe("driver sentences", () => {
  const p = good({ importance: [{ feature: "distance", share: 0.62 }, { feature: "weight", share: 0.23 }, { feature: "region", share: 0.1 }, { feature: "noise", share: 0.02 }] });

  it("ranks the top inputs with their share, in neutral wording without a direction", () => {
    expect(driverSentences(p)).toEqual([
      "distance is the biggest factor (62%) — the model relies on it most when predicting shipping_cost",
      "weight is the next biggest (23%) — it also helps the model predict shipping_cost",
      "region also matters (10%) — it also helps the model predict shipping_cost",
    ]);
  });

  it("names a direction only when the payload gives one", () => {
    const withDirection = good({ importance: [{ feature: "distance", share: 0.62, direction: "up" }, { feature: "weight", share: 0.3, direction: "down" }] });
    expect(driverSentences(withDirection)).toEqual([
      "distance is the biggest factor (62%) — higher distance goes with higher shipping_cost",
      "weight is the next biggest (30%) — higher weight goes with lower shipping_cost",
    ]);
  });

  it("is empty when nothing carries weight", () => {
    expect(driverSentences(good({ importance: [{ feature: "a", share: 0.01 }] }))).toEqual([]);
  });
});
