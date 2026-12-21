export type BriefMode = "quick" | "deep";

export type BriefValues = {
  productName: string;
  description: string;
  targetCustomer: string;
  region: string;
  minimumPrice: string;
  maximumPrice: string;
  currency: string;
  competitors: string;
};

export type BriefExample = {
  id: string;
  kind: "sample" | "fill";
  title: string;
  category: string;
  meta: string;
  tone: "blue" | "sand" | "green" | "plum";
  prompt: string;
  values: BriefValues;
};

export type TabId = "market" | "report" | "demand" | "competitors" | "evidence" | "risks";

export const emptyBriefValues: BriefValues = {
  productName: "",
  description: "",
  targetCustomer: "",
  region: "",
  minimumPrice: "",
  maximumPrice: "",
  currency: "INR",
  competitors: "",
};

export const briefExamples: BriefExample[] = [
  {
    id: "sample-trailmate",
    kind: "sample",
    title: "TrailMate Go",
    category: "Consumer hardware",
    meta: "Sample run · India · INR 49–149",
    tone: "blue",
    prompt: "TrailMate Go is a lightweight handheld charger for hikers and campers. It charges phones and headlamps in the field. Test whether weekend hikers in India will pay INR 49–149 for it.",
    values: {
      productName: "TrailMate Go",
      description: "A lightweight handheld charger for hikers and campers that charges phones and headlamps in the field.",
      targetCustomer: "weekend hikers and outdoor hobbyists",
      region: "India",
      minimumPrice: "49",
      maximumPrice: "149",
      currency: "INR",
      competitors: "Anker, Goal Zero",
    },
  },
  {
    id: "kirana-inventory",
    kind: "fill",
    title: "Inventory for kirana stores",
    category: "B2B software",
    meta: "India · Independent retailers",
    tone: "sand",
    prompt: "We are testing a lightweight inventory assistant for independent kirana stores. The store owner should be able to see low-stock items and re-order from a phone. Test whether independent retailers in India will pay for it.",
    values: {
      productName: "Kirana Stock",
      description: "A lightweight inventory assistant for independent kirana stores, focused on low-stock alerts and phone re-orders.",
      targetCustomer: "independent kirana store owners",
      region: "India",
      minimumPrice: "200",
      maximumPrice: "900",
      currency: "INR",
      competitors: "Vyom, Marg",
    },
  },
  {
    id: "modular-furniture",
    kind: "fill",
    title: "Modular rental furniture",
    category: "Consumer",
    meta: "India · Urban renters",
    tone: "green",
    prompt: "We are testing flat-pack modular furniture for people renting small urban apartments. The promise is furniture that can be reconfigured when the tenant moves. Test whether urban renters in India will buy it.",
    values: {
      productName: "Nest Frame",
      description: "Flat-pack modular furniture designed for small urban apartments and moving tenants.",
      targetCustomer: "renting urban professionals",
      region: "India",
      minimumPrice: "8000",
      maximumPrice: "25000",
      currency: "INR",
      competitors: "Hometeq, Livspace",
    },
  },
  {
    id: "remote-coffee",
    kind: "fill",
    title: "Coffee for remote teams",
    category: "Subscription",
    meta: "India · Remote-first teams",
    tone: "plum",
    prompt: "We are testing a monthly coffee subscription for remote-first teams. The offer includes a curated blend and a shared delivery schedule. Test whether remote teams in India will pay for it.",
    values: {
      productName: "Team Brew",
      description: "A monthly coffee subscription for remote-first teams, with a curated blend and shared delivery schedule.",
      targetCustomer: "remote-first team managers",
      region: "India",
      minimumPrice: "1500",
      maximumPrice: "3500",
      currency: "INR",
      competitors: "Deora, Blue Bottle",
    },
  },
];

export function statusLabel(status: string) {
  const labels: Record<string, string> = {
    draft: "Draft",
    awaiting_market_confirmation: "Awaiting confirmation",
    queued: "Queued",
    running: "Researching",
    partial: "Partial results",
    completed: "Completed",
    failed: "Failed",
    cancelled: "Cancelled",
  };
  return labels[status] ?? status;
}