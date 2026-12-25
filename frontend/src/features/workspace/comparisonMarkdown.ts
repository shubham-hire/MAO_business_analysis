import type { ClaimDiffItem, RunComparison } from "./api";

export function formatComparisonMarkdown(comparison: RunComparison): string {
  const lines = [
    `# Run Comparison: ${comparison.baseRunId} vs ${comparison.targetRunId}`,
    "",
    comparison.summary,
    "",
    `- Overall rating: ${comparison.baseOverallRating ?? "none"} -> ${comparison.targetOverallRating ?? "none"}`,
    `- Base status: ${comparison.baseStatus}`,
    `- Target status: ${comparison.targetStatus}`,
    "",
  ];
  if (comparison.warnings.length > 0) {
    lines.push("## Warnings", "", ...comparison.warnings.map((w) => `- ${w}`), "");
  }
  if (comparison.dimensionDiffs.length > 0) {
    lines.push(
      "## Feasibility Dimensions",
      "",
      "| Dimension | Base | Target | Status |",
      "| --- | --- | --- | --- |",
      ...comparison.dimensionDiffs.map(
        (d) => `| ${d.dimension.replace(/_/g, " ")} | ${d.baseRating ?? "—"} | ${d.targetRating ?? "—"} | ${d.changed ? "changed" : "unchanged"} |`,
      ),
      "",
    );
  }
  const addSection = (title: string, items: ClaimDiffItem[]) => {
    if (items.length === 0) return;
    lines.push(`## ${title}`, "");
    for (const item of items) {
      lines.push(`### ${item.subject} · ${item.attribute}${item.numericConflict ? " (numeric delta)" : ""}`);
      if (item.baseText) lines.push(`- Base: ${item.baseText}${item.baseSourceUrl ? ` (${item.baseSourceUrl})` : ""}`);
      if (item.targetText) lines.push(`- Target: ${item.targetText}${item.targetSourceUrl ? ` (${item.targetSourceUrl})` : ""}`);
      lines.push("");
    }
  };
  addSection("Changed Claims", comparison.changedClaims);
  addSection("Added Claims", comparison.addedClaims);
  addSection("Removed Claims", comparison.removedClaims);
  return lines.join("\n").trimEnd() + "\n";
}
