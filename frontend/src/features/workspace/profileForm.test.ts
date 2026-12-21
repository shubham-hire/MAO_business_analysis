import { describe, expect, it } from "vitest";
import { emptyProductProfile } from "./api";
import {
  parseProfileForm,
  profileFormValues,
  type ProfileFormValues,
} from "./profileForm";

function formValues(overrides: Partial<ProfileFormValues> = {}): ProfileFormValues {
  return {
    projectName: "TrailMate",
    productName: "TrailMate Go",
    productDescription: "Offline trail maps for weekend hikers.",
    targetCustomer: "Weekend hikers",
    region: "India",
    priceMinimum: "1000",
    priceMaximum: "5000",
    priceCurrency: "inr",
    competitors: "AllTrails, Komoot, alltrails",
    additionalContext: "  Focus on weekend trips.  ",
    ...overrides,
  };
}

describe("profileFormValues", () => {
  it("maps a saved profile and project name into editable strings", () => {
    const values = profileFormValues("TrailMate", {
      productName: "TrailMate Go",
      productDescription: "Offline trail maps.",
      targetCustomer: "Weekend hikers",
      region: "India",
      priceRange: { minimum: 1000, maximum: 5000, currency: "INR" },
      competitors: ["AllTrails", "Komoot"],
      additionalContext: "Focus on tier-2 cities.",
    });

    expect(values).toEqual({
      projectName: "TrailMate",
      productName: "TrailMate Go",
      productDescription: "Offline trail maps.",
      targetCustomer: "Weekend hikers",
      region: "India",
      priceMinimum: "1000",
      priceMaximum: "5000",
      priceCurrency: "INR",
      competitors: "AllTrails, Komoot",
      additionalContext: "Focus on tier-2 cities.",
    });
  });

  it("provides safe empty defaults for a new project", () => {
    expect(profileFormValues()).toEqual({
      projectName: "",
      productName: "",
      productDescription: "",
      targetCustomer: "",
      region: "",
      priceMinimum: "",
      priceMaximum: "",
      priceCurrency: "INR",
      competitors: "",
      additionalContext: "",
    });
    expect(profileFormValues("", emptyProductProfile).priceCurrency).toBe("INR");
  });
});

describe("parseProfileForm", () => {
  it("normalizes valid input and deduplicates competitors case-insensitively", () => {
    const parsed = parseProfileForm(formValues());

    expect(parsed).toEqual({
      ok: true,
      value: {
        name: "TrailMate",
        productProfile: {
          productName: "TrailMate Go",
          productDescription: "Offline trail maps for weekend hikers.",
          targetCustomer: "Weekend hikers",
          region: "India",
          priceRange: { minimum: 1000, maximum: 5000, currency: "INR" },
          competitors: ["AllTrails", "Komoot"],
          additionalContext: "Focus on weekend trips.",
        },
      },
    });
  });

  it("allows blank optional fields and normalizes them", () => {
    const parsed = parseProfileForm(
      formValues({
        projectName: "  TrailMate  ",
        productName: "   ",
        productDescription: "   ",
        targetCustomer: "  ",
        region: " ",
        priceMinimum: "",
        priceMaximum: "",
        priceCurrency: "not-a-currency",
        competitors: " , AllTrails, , alltrails , ",
        additionalContext: "   ",
      }),
    );

    expect(parsed).toEqual({
      ok: true,
      value: {
        name: "TrailMate",
        productProfile: {
          productName: null,
          productDescription: "",
          targetCustomer: "",
          region: "",
          priceRange: null,
          competitors: ["AllTrails"],
          additionalContext: null,
        },
      },
    });
  });

  it("accepts a zero price range and defaults the currency to INR", () => {
    const parsed = parseProfileForm(
      formValues({
        priceMinimum: "0",
        priceMaximum: "0",
        priceCurrency: "   ",
      }),
    );

    expect(parsed.ok).toBe(true);
    if (parsed.ok) {
      expect(parsed.value.productProfile.priceRange).toEqual({
        minimum: 0,
        maximum: 0,
        currency: "INR",
      });
    }
  });

  it.each([
    ["blank project name", { projectName: "   " }, "Project name is required."],
    [
      "missing maximum price",
      { priceMinimum: "100", priceMaximum: "" },
      "Enter both a minimum and maximum price, or leave both blank.",
    ],
    [
      "missing minimum price",
      { priceMinimum: "", priceMaximum: "500" },
      "Enter both a minimum and maximum price, or leave both blank.",
    ],
    [
      "negative minimum",
      { priceMinimum: "-1", priceMaximum: "500" },
      "Prices must be non-negative numbers.",
    ],
    [
      "non-numeric maximum",
      { priceMinimum: "100", priceMaximum: "abc" },
      "Prices must be non-negative numbers.",
    ],
    [
      "inverted range",
      { priceMinimum: "5000", priceMaximum: "1000" },
      "Minimum price cannot be greater than maximum price.",
    ],
    [
      "short currency code",
      { priceCurrency: "US" },
      "Currency must be a three-letter code such as INR or USD.",
    ],
    [
      "alphanumeric currency code",
      { priceCurrency: "US1" },
      "Currency must be a three-letter code such as INR or USD.",
    ],
    [
      "too many competitors",
      {
        competitors: Array.from({ length: 21 }, (_, index) => `Competitor ${index}`).join(", "),
      },
      "Add up to 20 competitors.",
    ],
  ])("rejects %s", (_label, overrides, expectedError) => {
    const parsed = parseProfileForm(formValues(overrides));

    expect(parsed).toEqual({ ok: false, error: expectedError });
  });

  it("counts only unique competitors toward the limit", () => {
    const competitors = Array.from({ length: 20 }, (_, index) => `Competitor ${index}`)
      .concat(["competitor 0", "COMPETITOR 1"])
      .join(", ");

    const parsed = parseProfileForm(formValues({ competitors }));

    expect(parsed.ok).toBe(true);
    if (parsed.ok) {
      expect(parsed.value.productProfile.competitors).toHaveLength(20);
    }
  });
});
