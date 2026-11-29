import { requestJson } from "./client";
import type {
  CollectionDetail,
  Job,
  LocalModelsResponse,
  Overview,
  Prediction,
  RunDetail,
  Task,
} from "../types/lab";

export async function labApi<T>(path: string, body?: unknown): Promise<T> {
  return requestJson<T>(
    `/v1/lab${path}`,
    body,
    "The research operation failed.",
  );
}

export const labClient = {
  getOverview: () => labApi<Overview>("/overview"),
  getLocalModels: () => labApi<LocalModelsResponse>("/local-models"),
  getTasks: () => labApi<Task[]>("/tasks"),
  createTask: (payload: {
    collection: string;
    participant: string;
    consent_ref: string;
    written_consent: boolean;
    task_index: number;
    seed: number;
  }) => labApi("/tasks", payload),
  finishTask: (collection: string, sessionId: string) =>
    labApi(`/tasks/${collection}/${sessionId}/finish`, {}),
  submitJob: (parameters: Record<string, unknown>) =>
    labApi<Job>("/jobs", parameters),
  getJob: (jobId: string, offset: number) =>
    labApi<Job>(`/jobs/${jobId}?offset=${offset}`),
  cancelJob: (jobId: string) => labApi(`/jobs/${jobId}/cancel`, {}),
  getCollection: (name: string, offset: number) =>
    labApi<CollectionDetail>(`/collections/${name}?offset=${offset}`),
  getSample: (collection: string, sampleId: string) =>
    labApi<Record<string, unknown>>(
      `/collections/${collection}/samples/${sampleId}`,
    ),
  getRun: (name: string) => labApi<RunDetail>(`/runs/${name}`),
  getRunPredictions: (
    name: string,
    params: { offset: number; errorsOnly: boolean; source: string },
  ) =>
    labApi<{ total: number; rows: Prediction[] }>(
      `/runs/${name}/predictions?offset=${params.offset}&errors_only=${params.errorsOnly}&source=${params.source}`,
    ),
  setActiveModel: (run: string | null) =>
    labApi<{ model_version: string; data_scope: string; scope: string }>(
      "/active-model",
      { run },
    ),
  runFileUrl: (name: string, filename: string) =>
    `/v1/lab/runs/${name}/files/${filename}`,
  runExportUrl: (name: string, format: "zip" | "csv") =>
    `/v1/lab/runs/${name}/export?format=${format}`,
};
