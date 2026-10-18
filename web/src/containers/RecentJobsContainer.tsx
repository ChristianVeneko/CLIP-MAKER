import { api } from "../api/client";
import type { JobSummary } from "../api/types";
import { RecentJobs } from "../components/job/RecentJobs";
import { useRecentJobs } from "../hooks/useRecentJobs";

interface Props {
  onOpen: (id: string) => void;
  load?: () => Promise<JobSummary[]>;
  noun?: string;
  emptyText?: string;
}

export function RecentJobsContainer({ onOpen, load, noun, emptyText }: Props) {
  const { jobs, reload } = useRecentJobs(load);
  const retry = async (id: string) => {
    try {
      await api.retryJob(id);
    } catch {
      /* the job stays failed; opening it shows the error */
    }
    reload();
  };
  return <RecentJobs jobs={jobs} onOpen={onOpen} onRetry={retry} noun={noun} emptyText={emptyText} />;
}
