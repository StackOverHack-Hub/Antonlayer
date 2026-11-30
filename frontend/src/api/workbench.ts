import { requestJson } from "./client";
import type {
  BankEvent,
  Decision,
  HealthStatus,
  MerchantCategory,
  Receipt,
  Scenario,
  SessionMode,
  Snapshot,
  Transaction,
} from "../types/bank";

export async function api<T>(path: string, body?: unknown): Promise<T> {
  return requestJson<T>(
    `/v1${path}`,
    body,
    "Check the payment fields and try again.",
  );
}

export const workbenchApi = {
  getHealth: () => api<HealthStatus>("/health"),

  createSession: (mode: SessionMode = "human") =>
    api<Snapshot>("/sessions", { mode }),

  getSession: (sessionId: string) =>
    api<Snapshot>(`/sessions/${encodeURIComponent(sessionId)}`),

  runDemo: (scenario: Scenario) => api<Snapshot>(`/demo/${scenario}`, {}),

  recordTelemetry: (
    sessionId: string,
    payload: {
      event_type: "page_view" | "click" | "keystroke" | "form_submit";
      page: "overview" | "payments" | "mandate";
      interaction_count: number;
    },
  ) => api<BankEvent>(`/sessions/${sessionId}/events`, payload),

  addPayee: (
    sessionId: string,
    payload: { name: string; merchant_category: MerchantCategory },
  ) => api<{ payee_id: string }>(`/sessions/${sessionId}/payees`, payload),

  approveMandate: (
    sessionId: string,
    payload: {
      payee_ids: string[];
      max_amount_minor: number;
      budget_minor: number;
      max_transactions: number;
      valid_for_seconds: number;
    },
  ) => api(`/sessions/${sessionId}/mandates`, payload),

  revokeMandate: (sessionId: string, mandateId: string) =>
    api(`/sessions/${sessionId}/mandates/${mandateId}/revoke`, {}),

  approveTaskIntent: (
    sessionId: string,
    payload: { payee_id: string; amount_minor: number },
  ) => api(`/sessions/${sessionId}/task-intents`, payload),

  approveAndProposeTask: (
    sessionId: string,
    payload: { payee_id: string; amount_minor: number },
  ) =>
    api<Transaction>(`/sessions/${sessionId}/approved-task-payments`, payload),

  confirmReviewedPayment: (
    sessionId: string,
    transactionId: string,
    payload: { decision_id: string; idempotency_key: string },
  ) =>
    api<Receipt>(`/sessions/${sessionId}/payments/${transactionId}/confirm`, {
      ...payload,
      confirm_reviewed_payment: true,
    }),

  proposePayment: (
    sessionId: string,
    payload: { amount_minor: number; payee_id: string },
  ) => api<Transaction>(`/sessions/${sessionId}/payments`, payload),

  scorePayment: (sessionId: string, transactionId: string) =>
    api<Decision>(`/sessions/${sessionId}/payments/${transactionId}/score`, {}),

  approveStepUp: (
    sessionId: string,
    transactionId: string,
    decisionId: string,
  ) =>
    api<{ approved: boolean; transaction_digest: string }>(
      `/sessions/${sessionId}/payments/${transactionId}/approve-step-up`,
      { decision_id: decisionId },
    ),

  executePayment: (
    sessionId: string,
    transactionId: string,
    payload: { decision_id: string; idempotency_key: string },
  ) =>
    api<Receipt>(
      `/sessions/${sessionId}/payments/${transactionId}/execute`,
      payload,
    ),
};
