import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError } from "./api";
import { rolesErrorMessage, uploadDataset, uploadErrorMessage } from "./datasets";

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

describe("uploadDataset", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("sends one repeated `niches` form field per niche, in order", async () => {
    let sent: FormData | undefined;
    class FakeXhr {
      status = 201;
      responseText = JSON.stringify({ id: "d1" });
      upload = {} as { onprogress?: unknown };
      onload: () => void = () => {};
      onerror: () => void = () => {};
      withCredentials = false;
      open() {}
      setRequestHeader() {}
      send(form: FormData) {
        sent = form;
        this.onload();
      }
    }
    vi.stubGlobal("XMLHttpRequest", FakeXhr);
    await uploadDataset(new File(["a,1"], "a.csv"), ["finance", "marketing"]);
    expect(sent?.getAll("niches")).toEqual(["finance", "marketing"]);
    expect(sent?.has("niche")).toBe(false);
  });
});

describe("uploadErrorMessage", () => {
  it("explains invalid_niches including the Other rule", () => {
    expect(uploadErrorMessage(new ApiError(400, "invalid_niches", "x"))).toBe(
      "Pick between 1 and 3 niches (Other is used on its own)",
    );
  });
});
