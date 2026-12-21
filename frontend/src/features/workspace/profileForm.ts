import { emptyProductProfile, type ProductProfile } from "./api";

export type ProfileFormSubmission = {
  name: string;
  productProfile: ProductProfile;
};

export type ProfileFormValues = {
  projectName: string;
  productName: string;
  productDescription: string;
  targetCustomer: string;
  region: string;
  priceMinimum: string;
  priceMaximum: string;
  priceCurrency: string;
  competitors: string;
  additionalContext: string;
};

export function profileFormValues(name = "", profile: ProductProfile = emptyProductProfile): ProfileFormValues {
  return {
    projectName: name,
    productName: profile.productName ?? "",
    productDescription: profile.productDescription,
    targetCustomer: profile.targetCustomer,
    region: profile.region,
    priceMinimum: profile.priceRange ? String(profile.priceRange.minimum) : "",
    priceMaximum: profile.priceRange ? String(profile.priceRange.maximum) : "",
    priceCurrency: profile.priceRange?.currency ?? "INR",
    competitors: profile.competitors.join(", "),
    additionalContext: profile.additionalContext ?? "",
  };
}

export type ParsedProfile = { ok: true; value: ProfileFormSubmission } | { ok: false; error: string };

export function parseProfileForm(values: ProfileFormValues): ParsedProfile {
  const name = values.projectName.trim();
  if (!name) return { ok: false, error: "Project name is required." };

  const minimumRaw = values.priceMinimum.trim();
  const maximumRaw = values.priceMaximum.trim();
  let priceRange: ProductProfile["priceRange"] = null;
  if (minimumRaw || maximumRaw) {
    if (!minimumRaw || !maximumRaw) {
      return { ok: false, error: "Enter both a minimum and maximum price, or leave both blank." };
    }
    const minimum = Number(minimumRaw);
    const maximum = Number(maximumRaw);
    if (!Number.isFinite(minimum) || !Number.isFinite(maximum) || minimum < 0 || maximum < 0) {
      return { ok: false, error: "Prices must be non-negative numbers." };
    }
    if (minimum > maximum) {
      return { ok: false, error: "Minimum price cannot be greater than maximum price." };
    }
    const currency = values.priceCurrency.trim().toUpperCase() || "INR";
    if (!/^[A-Z]{3}$/.test(currency)) {
      return { ok: false, error: "Currency must be a three-letter code such as INR or USD." };
    }
    priceRange = { minimum, maximum, currency };
  }

  const seen = new Set<string>();
  const competitors = values.competitors
    .split(",")
    .map((item) => item.trim())
    .filter((item) => {
      if (!item) return false;
      const key = item.toLocaleLowerCase();
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    });

  if (competitors.length > 20) {
    return { ok: false, error: "Add up to 20 competitors." };
  }

  return {
    ok: true,
    value: {
      name,
      productProfile: {
        productName: values.productName.trim() || null,
        productDescription: values.productDescription.trim(),
        targetCustomer: values.targetCustomer.trim(),
        region: values.region.trim(),
        priceRange,
        competitors,
        additionalContext: values.additionalContext.trim() || null,
      },
    },
  };
}
