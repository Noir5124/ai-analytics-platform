import { describe, expect, it } from "vitest";
import { ApiError } from "./api";
import { rolesErrorMessage } from "./datasets";

describe("rolesErrorMessage", () => {
  it("explains a role/type mismatch", () => {
    const err = new ApiError(400, "role_type_mismatch", "x", {
      column: "region",
      role: "delivery_time",
      expected_type: "numeric",
      actual_type: "categorical",
    });
    expect(rolesErrorMessage(err)).toBe("region is categorical; delivery time needs a numeric column.");
  });

  it("falls back to a generic message", () => {
    expect(rolesErrorMessage(new ApiError(500, "internal_error", "x"))).toBe(
      "Couldn't save roles. Please try again.",
    );
    expect(rolesErrorMessage(new Error("boom"))).toBe("Couldn't save roles. Please try again.");
  });
});
