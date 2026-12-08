import { useCallback, useEffect, useState } from "react";
import { ErrorState } from "../../components/feedback/ErrorState";
import { LoadingState } from "../../components/feedback/LoadingState";
import { RunDetail } from "./RunDetail";
import { runDetailApi } from "./api";
import type { RunDetail as RunDetailModel } from "./models";

export function RunDetailPage({ runId, onBack, onMarket, onCompetitors, onHistory }: { runId: string; onBack: () => void; onMarket: () => void; onCompetitors: () => void; onHistory: () => void }) {
  const [detail, setDetail] = useState<RunDetailModel>();
  const [error, setError] = useState("");
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const load = useCallback(async () => {
    try {
      const next = await runDetailApi.getRun(runId);
      setDetail(next);
      setError("");
    } catch {
      setError("We could not load this run. The run may have been removed or the API is unavailable.");
    }
  }, [runId]);

  useEffect(() => {
    let active = true;
    runDetailApi.getRun(runId).then((next) => {
      if (!active) return;
      setDetail(next);
      setError("");
    }).catch(() => {
      if (!active) return;
      setError("We could not load this run. The run may have been removed or the API is unavailable.");
    });
    return () => { active = false; };
  }, [runId]);

  useEffect(() => {
    if (!detail || !["queued", "running"].includes(detail.status)) return;
    const timer = window.setInterval(() => { void load(); }, 3000);
    return () => window.clearInterval(timer);
  }, [detail, load]);

  const retryRun = useCallback(async () => {
    setActionBusy(true);
    setActionError("");
    try {
      await runDetailApi.retryRun(runId);
      await load();
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "The run could not be retried.");
    } finally {
      setActionBusy(false);
    }
  }, [runId, load]);

  const exportReport = useCallback(async () => {
    setActionBusy(true);
    setActionError("");
    try {
      const blob = await runDetailApi.exportReport(runId);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `market-feasibility-report-${runId}.pdf`;
      anchor.click();
      URL.revokeObjectURL(url);
    } catch (caught) {
      setActionError(caught instanceof Error ? caught.message : "The report could not be exported.");
    } finally {
      setActionBusy(false);
    }
  }, [runId]);

  if (error && !detail) return <main className="run-detail-page"><ErrorState message={error} onRetry={() => void load()} /></main>;
  if (!detail) return <main className="run-detail-page"><LoadingState /></main>;
return (
    <RunDetail
      run={detail}
      onBack={onBack}
      retryable={["partial", "failed"].includes(detail.status)}
      actionBusy={actionBusy}
      actionError={actionError}
      onRetry={() => void retryRun()}
      onExport={() => void exportReport()}
      onMarket={onMarket}
      onCompetitors={onCompetitors}
      onHistory={onHistory}
    />
  );
}
