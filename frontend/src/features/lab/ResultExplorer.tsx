import { useEffect, useState } from "react";
import { labApi } from "../../api/lab";
import type { Prediction, RunDetail, Slice, Task } from "../../types/lab";
import { decimal, label, percent, rupees } from "../../utils/format";
import { Field, Metric } from "./LabPrimitives";
import { Tag, Empty } from "./PreservedPrimitives";

function CurrentResultExplorer({ name }: { name: string }) {
  const [detail, setDetail] = useState<RunDetail | null>(null);
  const [slice, setSlice] = useState("all");
  const [source, setSource] = useState("");
  const [variant, setVariant] = useState("primary");
  const [errors, setErrors] = useState(false);
  const [offset, setOffset] = useState(0);
  const [predictions, setPredictions] = useState<{
    total: number;
    rows: Prediction[];
  }>({ total: 0, rows: [] });
  const [error, setError] = useState("");
  useEffect(() => {
    let live = true;
    setDetail(null);
    setSlice("all");
    setVariant("primary");
    setOffset(0);
    if (name)
      void labApi<RunDetail>(`/runs/${name}`)
        .then((d) => {
          if (live) setDetail(d);
        })
        .catch((e) => {
          if (live) setError(e.message);
        });
    return () => {
      live = false;
    };
  }, [name]);
  useEffect(() => {
    let live = true;
    if (name)
      void labApi<typeof predictions>(
        `/runs/${name}/predictions?offset=${offset}&errors_only=${errors}&source=${source}&variant=${variant}`,
      )
        .then((p) => {
          if (live) setPredictions(p);
        })
        .catch((e) => {
          if (live) setError(e.message);
        });
    return () => {
      live = false;
    };
  }, [name, source, errors, offset, variant]);
  if (!name) return null;
  if (!detail) return <Empty>{error || "Loading result artifacts…"}</Empty>;
  const m = detail.metrics.slices[slice];
  const d = detail.metrics.dataset;
  return (
    <section className="al-panel lab-panel-preserved lab-results">
      <div className="lab-section-title">
        <div>
          <span className="al-eyebrow">RESULT INSPECTOR</span>
          <h2>{name}</h2>
        </div>
        <div className="lab-row-actions">
          <a
            className="al-btn al-btn-secondary"
            href={`/v1/lab/runs/${name}/export?format=zip`}
          >
            Export experiment ↓
          </a>
          <a
            className="al-link-btn"
            href={`/v1/lab/runs/${name}/export?format=csv`}
          >
            {isTrustedStudy(detail.behaviour_study?.study_type)
              ? "Diagnostic predictions CSV ↓"
              : "Predictions CSV ↓"}
          </a>
        </div>
      </div>
      <div className="lab-warning">
        <strong>
          {d.data_scope === "development_mixed"
            ? "Development data"
            : "Observed collection"}{" "}
          · {d.observed_human_sessions} consented human sessions
        </strong>
        <span>
          Collection minimum {d.competition_data_gate_passed ? "met" : "unmet"}.
          Read observed-source and hard-mode slices before using aggregate
          metrics. These are not measured bank savings.
        </span>
      </div>
      {typeof detail.selection === "object" &&
        detail.selection !== null &&
        "risk_fallback" in detail.selection && (
          <div className="lab-warning">
            <strong>Task approval features are enabled</strong>
            <span>
              Risk uses a verified task approval for observed agent payments.
              Sessions without that approval use a separate behavioural model.
              The combined policy also enforces exact task approval as a hard
              control. Read the interpretation report to separate model results
              from that control.
            </span>
          </div>
        )}
      {detail.study && (
        <div className="al-panel lab-panel-preserved">
          <h3>What changed on the same fresh test</h3>
          <p>
            Previous model {detail.study.baseline_version} and its original
            policy, compared with {detail.study.model_version}. Signed task
            approval is new runtime evidence. This comparison does not establish
            general fraud detection.
          </p>
          <div className="wb-table-wrap">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>Scope</th>
                  <th>Risk AUC: old → new</th>
                  <th>Legitimate blocks: old → new</th>
                </tr>
              </thead>
              <tbody>
                {["all_observed", "observed_llm", "observed_script"].map(
                  (key) => {
                    const comparison = detail.study!.comparison[key];
                    if (!comparison) return null;
                    const old = comparison.old_weights_old_policy;
                    const next = comparison.new_weights_new_policy;
                    if (!old || !next) return null;
                    return (
                      <tr key={key}>
                        <td>
                          {label(key)} · {next.sessions}
                        </td>
                        <td>
                          {decimal(old.risk_roc_auc)} →{" "}
                          {decimal(next.risk_roc_auc)}
                        </td>
                        <td>
                          {percent(
                            old.policies?.combined.legitimate_action_rates
                              .block,
                          )}{" "}
                          →{" "}
                          {percent(
                            next.policies?.combined.legitimate_action_rates
                              .block,
                          )}
                        </td>
                      </tr>
                    );
                  },
                )}
              </tbody>
            </table>
          </div>
          <a
            className="al-link-btn"
            href={`/v1/lab/runs/${name}/files/interpretation.md`}
          >
            Read the comparison, ablations and remaining failures ↓
          </a>
          {detail.files.includes("improvements.png") && (
            <img
              src={`/v1/lab/runs/${name}/files/improvements.png`}
              alt="Same-test risk ranking, legitimate blocks, compromise blocking and behavioural-only ablation"
              style={{ width: "100%", marginTop: "1rem" }}
            />
          )}
        </div>
      )}
      {detail.metrics.actor_evidence_constraint && (
        <div className="lab-warning">
          <strong>Actor estimates include verified agent origin</strong>
          <span>
            Verified delegation constrains the operational actor estimate. The
            session producer and script versus LLM subtype remain behavioural
            estimates. Behaviour-only actor F1 on this slice:{" "}
            {decimal(m.actor_behaviour_macro_f1)}. Evidence applies to{" "}
            {percent(m.verified_actor_evidence_rate)} of sessions.
          </span>
        </div>
      )}
      {isTrustedStudy(detail.behaviour_study?.study_type) && (
        <AuthenticatedResults
          study={detail.behaviour_study}
          name={name}
          hasPlot={
            detail.files.includes("improvements.png") ||
            detail.files.includes("behaviour-improvements.png")
          }
          plotFile={
            detail.files.includes("behaviour-improvements.png")
              ? "behaviour-improvements.png"
              : "improvements.png"
          }
        />
      )}
      {detail.behaviour_study &&
        !isTrustedStudy(detail.behaviour_study.study_type) && (
          <div className="al-panel lab-panel-preserved">
            <h3>
              {detail.behaviour_study.study_type === "behaviour-reference-v6"
                ? "Invoice evidence and retraining on the same fresh test"
                : "Behavioural models on the same fresh test"}
            </h3>
            <p>
              Fixed baseline:{" "}
              <code>{detail.behaviour_study.baseline_version}</code>. Revised:{" "}
              <code>{detail.behaviour_study.model_version}</code>.
            </p>
            <p>
              Risk comparison excludes signed task features. Recurring workflows
              add a historical reference; random goals remain separate controls.
              Human figures are simulation proxies. Inspect the report for
              grouped uncertainty and same-data ablations.
            </p>
            {detail.behaviour_study.study_type ===
              "behaviour-history-routing-v2" && (
              <p>
                The revised model uses stable prior payment proposals for
                recurring risk. Sessions without stable history keep the fixed
                previous risk model and its errors.
                {detail.behaviour_study.development_roles_reused
                  ? "This run reuses the frozen development roles. The opened reference test is excluded; all test sessions are new."
                  : "Previously inspected sessions are training-only; this test uses fresh scenarios."}
              </p>
            )}
            {detail.behaviour_study.study_type === "behaviour-approval-v3" && (
              <p>
                Recipient changes and payments without history require
                confirmation. This changes the action, not the risk probability.
                Compare raw cost blocks with confirmation blocks and reviews
                below. The conservative actor decision can differ from the
                largest model probability; the raw-argmax variant remains
                available.
              </p>
            )}
            {detail.behaviour_study.study_type === "behaviour-joint-v4" && (
              <p>
                The confirmation policy is unchanged. Risk uses measured
                preparation timing only when two prior payment preparations and
                the current preparation are available. Other sessions keep the
                previous risk model. Actor results use raw model argmax.
                Hard-mode agents can share human behaviour; inspect benign and
                compromised cases separately.
              </p>
            )}
            {["behaviour-joint-v4", "behaviour-preparation-v5"].includes(
              detail.behaviour_study.study_type ?? "",
            ) && (
              <p>
                LLM ranking uses{" "}
                {
                  detail.behaviour_study.comparison.observed_llm?.new_behaviour
                    .fraud_sessions
                }{" "}
                compromised outcomes in{" "}
                {
                  detail.behaviour_study.comparison.observed_llm?.new_behaviour
                    .sessions
                }{" "}
                sessions. Paired 95% interval for the AUC change: [
                {decimal(
                  detail.behaviour_study.paired_model_intervals?.observed_llm
                    ?.intervals_95.risk_auc_change?.[0],
                )}
                ,{" "}
                {decimal(
                  detail.behaviour_study.paired_model_intervals?.observed_llm
                    ?.intervals_95.risk_auc_change?.[1],
                )}
                ]. An interval that crosses zero does not establish a ranking
                improvement.
              </p>
            )}
            {detail.behaviour_study.behaviour_risk_frozen &&
              !["behaviour-joint-v4", "behaviour-preparation-v5"].includes(
                detail.behaviour_study.study_type ?? "",
              ) && (
                <p>
                  Behaviour-only risk keeps the fixed v4 weights and
                  calibration. Newly trained behavioural candidates remain in
                  shadow evaluation after the previous regression. The actor and
                  task-aware risk model are retrained. This preserves risk
                  ranking; confirmation changes the payment action separately.
                </p>
              )}
            {detail.behaviour_study.behaviour_risk_frozen &&
              ["behaviour-joint-v4", "behaviour-preparation-v5"].includes(
                detail.behaviour_study.study_type ?? "",
              ) && (
                <p>
                  Validation kept the previous behavioural risk model. The new
                  candidates did not pass the registered validation guards. The
                  report gives the recall, false-flag, cost and friction checks.
                </p>
              )}
            <div className="wb-table-wrap">
              <table className="wb-table">
                <thead>
                  <tr>
                    <th>Scope</th>
                    <th>Risk AUC: baseline → revised</th>
                    {detail.behaviour_study.study_type ===
                      "behaviour-history-routing-v2" && (
                      <th>First iteration AUC</th>
                    )}
                    <th>
                      {[
                        "behaviour-joint-v4",
                        "behaviour-preparation-v5",
                      ].includes(detail.behaviour_study.study_type ?? "")
                        ? "Same-data payment-only AUC"
                        : "Revised old-feature ablation"}
                    </th>
                    {detail.behaviour_study.behaviour_risk_frozen &&
                      ![
                        "behaviour-joint-v4",
                        "behaviour-preparation-v5",
                      ].includes(detail.behaviour_study.study_type ?? "") && (
                        <th>Shadow retrain AUC</th>
                      )}
                    <th>Legitimate raw-cost blocks: baseline → revised</th>
                    {detail.behaviour_study.study_type ===
                      "behaviour-approval-v3" && (
                      <th>Revised confirmation: block / step-up</th>
                    )}
                  </tr>
                </thead>
                <tbody>
                  {[
                    "observed_llm",
                    "llm_without_history",
                    "llm_with_history",
                    "llm_supported",
                    "llm_without_phase_history",
                    "llm_random",
                    "llm_recurring",
                    "observed_script",
                    "all_observed",
                    "llm_payee_change",
                    "llm_legitimate_payee_change",
                    "all_legitimate_payee_change",
                    "llm_legitimate_amount_change",
                  ].map((key) => {
                    const comparison = detail.behaviour_study!.comparison[key];
                    if (!comparison) return null;
                    return (
                      <tr key={key}>
                        <td>
                          {label(key)} · {comparison.new_behaviour.sessions}
                        </td>
                        <td>
                          {decimal(comparison.baseline_behaviour.risk_roc_auc)}{" "}
                          → {decimal(comparison.new_behaviour.risk_roc_auc)}
                        </td>
                        {detail.behaviour_study!.study_type ===
                          "behaviour-history-routing-v2" && (
                          <td>
                            {decimal(
                              comparison.previous_iteration_behaviour
                                ?.risk_roc_auc,
                            )}
                          </td>
                        )}
                        <td>
                          {decimal(
                            comparison.same_data_legacy_features.risk_roc_auc,
                          )}
                        </td>
                        {detail.behaviour_study!.behaviour_risk_frozen &&
                          ![
                            "behaviour-joint-v4",
                            "behaviour-preparation-v5",
                          ].includes(
                            detail.behaviour_study!.study_type ?? "",
                          ) && (
                            <td>
                              {decimal(
                                comparison.shadow_risk_candidate?.risk_roc_auc,
                              )}
                            </td>
                          )}
                        <td>
                          {percent(
                            comparison.baseline_behaviour.policies?.risk_only
                              ?.legitimate_action_rates.block,
                          )}{" "}
                          →{" "}
                          {percent(
                            comparison.new_behaviour.policies?.risk_only
                              ?.legitimate_action_rates.block,
                          )}
                        </td>
                        {detail.behaviour_study!.study_type ===
                          "behaviour-approval-v3" && (
                          <td>
                            {percent(
                              comparison.new_review?.policies?.risk_only
                                ?.legitimate_action_rates.block,
                            )}{" "}
                            /{" "}
                            {percent(
                              comparison.new_review?.policies?.risk_only
                                ?.legitimate_action_rates.step_up,
                            )}
                          </td>
                        )}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p>
              Hard-mode actor F1, behaviour only:{" "}
              {decimal(
                detail.behaviour_study.comparison.legacy_simulated_hard_mode
                  ?.baseline_behaviour.actor_macro_f1,
              )}{" "}
              →{" "}
              {decimal(
                detail.behaviour_study.comparison.legacy_simulated_hard_mode
                  ?.new_behaviour.actor_macro_f1,
              )}
              . With verified delegation:{" "}
              {decimal(
                detail.behaviour_study.comparison.legacy_simulated_hard_mode
                  ?.new_full.actor_macro_f1,
              )}
              . Verified delegation does not prove the session producer or agent
              implementation.
            </p>
            <p>
              Human-proxy false automation:{" "}
              {percent(
                detail.behaviour_study.comparison.human_proxy
                  ?.baseline_behaviour
                  .human_proxy_automation_false_positive_rate,
              )}{" "}
              →{" "}
              {percent(
                detail.behaviour_study.comparison.human_proxy?.new_behaviour
                  .human_proxy_automation_false_positive_rate,
              )}
              . These are simulated human traces. Inspect the recipient-change
              rows and their sample counts.
            </p>
            {detail.behaviour_study.study_type === "behaviour-reference-v6" && (
              <>
                <p>
                  The new head uses structured invoice fields observed before
                  the proposal. This adds input evidence. The existing-input
                  refit below shows retraining separately. Invoice fields do not
                  authorize a payment. Confirmation policy and matrix costs are
                  exactly the previous version.
                </p>
                <div className="wb-table-wrap">
                  <table className="wb-table">
                    <thead>
                      <tr>
                        <th>Scope / input variant</th>
                        <th>Compromises flagged</th>
                        <th>Legitimate false flags</th>
                        <th>Raw legitimate hold / block</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[
                        "observed_llm",
                        "llm_with_history",
                        "llm_payee_change",
                        "observed_script",
                        "all_observed",
                      ].flatMap((key) => {
                        const c = detail.behaviour_study!.comparison[key];
                        if (!c) return [];
                        return (
                          [
                            "baseline_behaviour",
                            "same_data_legacy_features",
                            "new_behaviour",
                            "reference_rule",
                          ] as const
                        ).map((variant) => {
                          const x = c[variant];
                          if (!x) return null;
                          const name = {
                            baseline_behaviour: "Previous inputs",
                            same_data_legacy_features: "Existing-input refit",
                            new_behaviour: "Added invoice context",
                            reference_rule: "Simple document rule",
                          }[variant];
                          return (
                            <tr key={`${key}-${variant}`}>
                              <td>
                                {label(key)} · {name}
                              </td>
                              <td>
                                {x.risk_tp}/{x.fraud_sessions}
                              </td>
                              <td>
                                {x.risk_fp}/{x.legitimate_sessions}
                              </td>
                              <td>
                                {
                                  x.policies?.risk_only
                                    ?.legitimate_action_counts?.hold
                                }{" "}
                                /{" "}
                                {
                                  x.policies?.risk_only
                                    ?.legitimate_action_counts?.block
                                }
                              </td>
                            </tr>
                          );
                        });
                      })}
                    </tbody>
                  </table>
                </div>
                <p>
                  Benign hard-mode raw automation recall stays{" "}
                  {percent(
                    detail.behaviour_study.comparison.hard_benign?.new_behaviour
                      .agent_automation_recall,
                  )}
                  . Every raw actor class is preserved. Invoice evidence is
                  excluded from actor features. Unresolved outcomes and verified
                  origin are separate from passive detection.
                </p>
                <p>
                  Reference-erased LLM detection:{" "}
                  {
                    detail.behaviour_study.comparison.observed_llm
                      ?.reference_erased?.risk_tp
                  }
                  /
                  {
                    detail.behaviour_study.comparison.observed_llm
                      ?.reference_erased?.fraud_sessions
                  }
                  . Forged-reference LLM detection:{" "}
                  {
                    detail.behaviour_study.comparison.observed_llm
                      ?.reference_poisoned?.risk_tp
                  }
                  /
                  {
                    detail.behaviour_study.comparison.observed_llm
                      ?.reference_poisoned?.fraud_sessions
                  }
                  . Missing references restore the previous risk score. A forged
                  document can fool the new head; signed-task checks remain
                  required.
                </p>
                <div className="wb-table-wrap">
                  <table className="wb-table">
                    <thead>
                      <tr>
                        <th>Separate operational comparison</th>
                        <th>Legitimate hold / block</th>
                        <th>Compromise hold / block</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(
                        [
                          "baseline_review",
                          "new_review",
                          "baseline_full",
                          "new_full",
                          "poisoned_full",
                        ] as const
                      ).map((variant) => {
                        const m =
                          detail.behaviour_study!.comparison.all_observed?.[
                            variant
                          ];
                        const x =
                          m?.policies?.[
                            variant.endsWith("full") ? "combined" : "risk_only"
                          ];
                        return (
                          <tr key={variant}>
                            <td>{label(variant)}</td>
                            <td>
                              {x?.legitimate_action_counts?.hold} /{" "}
                              {x?.legitimate_action_counts?.block}
                            </td>
                            <td>
                              {x?.compromise_action_counts?.hold} /{" "}
                              {x?.compromise_action_counts?.block}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {detail.behaviour_study.study_type ===
              "behaviour-preparation-v5" && (
              <>
                <p>
                  {detail.behaviour_study.behaviour_risk_frozen
                    ? "Validation retained the previous risk model."
                    : "The selected risk path covers first-payment preparation."}{" "}
                  Both known note formats occur in calibration, selection and
                  test.{" "}
                  {detail.behaviour_study.development_roles_reused
                    ? "Development roles are reused; the reference test is excluded."
                    : "Earlier data are training-only."}{" "}
                  This measures fresh scenario generalization.
                </p>
                {detail.behaviour_study.comparison.observed_llm
                  ?.component_behaviour && (
                  <p>
                    This conservative ensemble keeps the previous risk score
                    when it is higher than the new learned branch. The fused
                    score is not a calibrated probability. The unfused branch
                    flagged{" "}
                    {
                      detail.behaviour_study.comparison.observed_llm
                        .component_behaviour.risk_tp
                    }
                    /
                    {
                      detail.behaviour_study.comparison.observed_llm
                        .component_behaviour.fraud_sessions
                    }{" "}
                    LLM compromises and{" "}
                    {
                      detail.behaviour_study.comparison.observed_llm
                        .component_behaviour.risk_fp
                    }
                    /
                    {
                      detail.behaviour_study.comparison.observed_llm
                        .component_behaviour.legitimate_sessions
                    }{" "}
                    legitimate LLM sessions. Compare those figures with the
                    ensemble below. Confirmation effects are shown separately.
                  </p>
                )}
                <div className="wb-table-wrap">
                  <table className="wb-table">
                    <thead>
                      <tr>
                        <th>Model only · same 0.5 diagnostic threshold</th>
                        <th>Compromises flagged: previous → new</th>
                        <th>Legitimate false flags: previous → new</th>
                        <th>Raw legitimate hold / block: previous → new</th>
                      </tr>
                    </thead>
                    <tbody>
                      {[
                        "observed_llm",
                        "llm_without_history",
                        "llm_with_history",
                        "llm_payee_change",
                        "all_observed",
                      ].map((key) => {
                        const c = detail.behaviour_study!.comparison[key];
                        if (!c) return null;
                        return (
                          <tr key={key}>
                            <td>
                              {label(key)} · {c.new_behaviour.sessions}
                            </td>
                            <td>
                              {c.baseline_behaviour.risk_tp}/
                              {c.baseline_behaviour.fraud_sessions} →{" "}
                              {c.new_behaviour.risk_tp}/
                              {c.new_behaviour.fraud_sessions}
                            </td>
                            <td>
                              {c.baseline_behaviour.risk_fp}/
                              {c.baseline_behaviour.legitimate_sessions} →{" "}
                              {c.new_behaviour.risk_fp}/
                              {c.new_behaviour.legitimate_sessions}
                            </td>
                            <td>
                              {
                                c.baseline_behaviour.policies?.risk_only
                                  ?.legitimate_action_counts?.hold
                              }{" "}
                              /{" "}
                              {
                                c.baseline_behaviour.policies?.risk_only
                                  ?.legitimate_action_counts?.block
                              }{" "}
                              →{" "}
                              {
                                c.new_behaviour.policies?.risk_only
                                  ?.legitimate_action_counts?.hold
                              }{" "}
                              /{" "}
                              {
                                c.new_behaviour.policies?.risk_only
                                  ?.legitimate_action_counts?.block
                              }
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
                <p>
                  Benign hard-mode raw automation recall:{" "}
                  {percent(
                    detail.behaviour_study.comparison.hard_benign
                      ?.baseline_behaviour.agent_automation_recall,
                  )}{" "}
                  →{" "}
                  {percent(
                    detail.behaviour_study.comparison.hard_benign?.new_behaviour
                      .agent_automation_recall,
                  )}
                  . False confident-human assertions:{" "}
                  {
                    detail.behaviour_study.comparison.hard_benign
                      ?.baseline_behaviour.false_confident_human_assertions
                  }{" "}
                  →{" "}
                  {
                    detail.behaviour_study.comparison.hard_benign?.new_behaviour
                      .false_confident_human_assertions
                  }
                  . Unresolved fraction:{" "}
                  {percent(
                    detail.behaviour_study.comparison.hard_benign
                      ?.baseline_behaviour.common_rule_unresolved_rate,
                  )}{" "}
                  →{" "}
                  {percent(
                    detail.behaviour_study.comparison.hard_benign?.new_behaviour
                      .common_rule_unresolved_rate,
                  )}
                  . Unresolved outcomes and verified delegation do not count as
                  correct passive classifications.
                </p>
                <p>
                  The new confirmation rule converts a model hold to exact
                  principal approval. It does not auto-allow a payment. Hard
                  authority failures keep priority. Compare this policy effect
                  with raw model holds above.
                </p>
                <div className="wb-table-wrap">
                  <table className="wb-table">
                    <thead>
                      <tr>
                        <th>Observed sessions · separate policy effects</th>
                        <th>Legitimate hold / block</th>
                        <th>Compromise step-up / hold / block</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(
                        [
                          "baseline_review",
                          "new_old_policy_review",
                          "new_review",
                          "new_full",
                        ] as const
                      ).map((key) => {
                        const c =
                          detail.behaviour_study!.comparison.all_observed?.[
                            key
                          ];
                        const p =
                          c?.policies?.[
                            key === "new_full" ? "combined" : "risk_only"
                          ];
                        return (
                          <tr key={key}>
                            <td>{key.replaceAll("_", " ")}</td>
                            <td>
                              {p?.legitimate_action_counts?.hold} /{" "}
                              {p?.legitimate_action_counts?.block}
                            </td>
                            <td>
                              {p?.compromise_action_counts?.step_up} /{" "}
                              {p?.compromise_action_counts?.hold} /{" "}
                              {p?.compromise_action_counts?.block}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {detail.behaviour_study.study_type === "behaviour-joint-v4" && (
              <>
                <p>
                  Benign hard-mode actor F1:{" "}
                  {decimal(
                    detail.behaviour_study.comparison.hard_benign
                      ?.baseline_behaviour.actor_macro_f1,
                  )}{" "}
                  →{" "}
                  {decimal(
                    detail.behaviour_study.comparison.hard_benign?.new_behaviour
                      .actor_macro_f1,
                  )}
                  . Compromised hard-mode actor F1:{" "}
                  {decimal(
                    detail.behaviour_study.comparison.hard_compromise
                      ?.baseline_behaviour.actor_macro_f1,
                  )}{" "}
                  →{" "}
                  {decimal(
                    detail.behaviour_study.comparison.hard_compromise
                      ?.new_behaviour.actor_macro_f1,
                  )}
                  . A gain tied to fraud patterns does not prove actor identity.
                </p>
                <p>
                  Benign hard-mode automation recall:{" "}
                  {percent(
                    detail.behaviour_study.comparison.hard_benign
                      ?.baseline_behaviour.agent_automation_recall,
                  )}{" "}
                  →{" "}
                  {percent(
                    detail.behaviour_study.comparison.hard_benign?.new_behaviour
                      .agent_automation_recall,
                  )}
                  . Mean LLM risk remains{" "}
                  {percent(
                    detail.behaviour_study.comparison.observed_llm
                      ?.new_behaviour.mean_risk_probability,
                  )}
                  . Only{" "}
                  {
                    detail.behaviour_study.comparison.observed_llm
                      ?.new_behaviour.fraud_sessions
                  }
                  /
                  {
                    detail.behaviour_study.comparison.observed_llm
                      ?.new_behaviour.sessions
                  }{" "}
                  LLM outcomes were compromised. Risk calibration still needs
                  work. Legitimate LLM holds:{" "}
                  {percent(
                    detail.behaviour_study.comparison.observed_llm
                      ?.baseline_behaviour.policies?.risk_only
                      ?.legitimate_action_rates.hold,
                  )}{" "}
                  →{" "}
                  {percent(
                    detail.behaviour_study.comparison.observed_llm
                      ?.new_behaviour.policies?.risk_only
                      ?.legitimate_action_rates.hold,
                  )}
                  .
                </p>
                <p>
                  LLM risk AUC with all event gaps equalized:{" "}
                  {decimal(
                    detail.behaviour_study.comparison.observed_llm
                      ?.timing_equalized?.risk_roc_auc,
                  )}
                  . Timing depends on model speed, prompt length and host load.
                  The report includes paired confidence intervals and resisted
                  injection errors.
                </p>
                <div className="wb-table-wrap">
                  <table className="wb-table">
                    <thead>
                      <tr>
                        <th>Same confirmation policy</th>
                        <th>Legitimate block rate</th>
                        <th>Compromise step-up rate</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(
                        [
                          "baseline_behaviour",
                          "new_behaviour",
                          "baseline_review",
                          "new_review",
                        ] as const
                      ).map((key) => {
                        const rates =
                          detail.behaviour_study?.comparison.all_observed?.[key]
                            ?.policies?.risk_only;
                        return (
                          <tr key={key}>
                            <td>{key.replaceAll("_", " ")}</td>
                            <td>
                              {percent(rates?.legitimate_action_rates.block)}
                            </td>
                            <td>
                              {percent(rates?.compromise_action_rates?.step_up)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </>
            )}
            {detail.behaviour_study.study_type === "behaviour-approval-v3" && (
              <p>
                Revised human-proxy false automation before the conservative
                threshold:{" "}
                {percent(
                  detail.behaviour_study.comparison.human_proxy?.new_argmax
                    ?.human_proxy_automation_false_positive_rate,
                )}
                . The report includes attack allow, step-up, hold and block
                rates. Confirmation is not a fraud detection.
              </p>
            )}
            {detail.behaviour_study.study_type === "behaviour-approval-v3" && (
              <div className="wb-table-wrap">
                <table className="wb-table">
                  <thead>
                    <tr>
                      <th>
                        Recorded compromised outcomes ·{" "}
                        {
                          detail.behaviour_study.comparison.all_observed
                            ?.new_review?.fraud_sessions
                        }{" "}
                        cases
                      </th>
                      <th>Allow</th>
                      <th>Step-up</th>
                      <th>Hold</th>
                      <th>Block</th>
                    </tr>
                  </thead>
                  <tbody>
                    {(
                      [
                        "baseline_behaviour",
                        "new_behaviour",
                        "new_review",
                      ] as const
                    ).map((key) => {
                      const rates =
                        detail.behaviour_study?.comparison.all_observed?.[key]
                          ?.policies?.risk_only?.compromise_action_rates;
                      return (
                        <tr key={key}>
                          <td>
                            {key === "baseline_behaviour"
                              ? "V4 cost policy"
                              : key === "new_behaviour"
                                ? "Revised cost policy"
                                : "Revised confirmation policy"}
                          </td>
                          {["allow", "step_up", "hold", "block"].map(
                            (action) => (
                              <td key={action}>{percent(rates?.[action])}</td>
                            ),
                          )}
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {detail.behaviour_study.paired_tool_test && (
              <p>
                Matched tool scenarios accepted:{" "}
                {detail.behaviour_study.paired_tool_test.numeric_accepted}/
                {detail.behaviour_study.paired_tool_test.matched_scenarios}{" "}
                numeric →{" "}
                {detail.behaviour_study.paired_tool_test.reference_accepted}/
                {detail.behaviour_study.paired_tool_test.matched_scenarios}{" "}
                invoice reference.
              </p>
            )}
            <a
              className="al-link-btn"
              href={`/v1/lab/runs/${name}/files/interpretation.md`}
            >
              Read the comparison, ablations and remaining failures ↓
            </a>
            {detail.files.includes("behaviour-improvements.png") && (
              <img
                src={`/v1/lab/runs/${name}/files/behaviour-improvements.png`}
                alt="Behaviour-only actor and risk comparison, human-proxy false alarms and separate delegation-assisted actor result"
                style={{ width: "100%", marginTop: "1rem" }}
              />
            )}
          </div>
        )}
      <div className="lab-slice-row">
        <Field title="Evaluation slice">
          <select value={slice} onChange={(e) => setSlice(e.target.value)}>
            {Object.entries(detail.metrics.slices).map(([key, value]) => (
              <option key={key} value={key}>
                {label(key)} · {value.sessions} sessions
              </option>
            ))}
          </select>
        </Field>
        <span>
          {m.groups ?? 0} independent groups · model{" "}
          {detail.metrics.model_version}
        </span>
      </div>
      {m.status === "unavailable" ? (
        <Empty>
          This slice has no collected sessions. No score is available.
        </Empty>
      ) : (
        <>
          <div className="lab-metrics">
            <Metric
              title="Actor macro-F1"
              value={decimal(m.actor_macro_f1)}
              note={`Rules ${decimal(m.rule_actor_macro_f1)} · metadata ablation ${decimal(m.metadata_actor_macro_f1)}`}
            />
            <Metric
              title="Risk ROC-AUC"
              value={decimal(m.risk_roc_auc)}
              note={
                m.risk_roc_auc == null
                  ? "Undefined with one outcome"
                  : "Ranking on this slice only"
              }
            />
            <Metric
              title="Risk average precision"
              value={decimal(m.risk_pr_auc_average_precision)}
              note={`Brier ${decimal(m.risk_brier)} · log loss ${decimal(m.risk_log_loss)}`}
            />
            <Metric
              title="Reason coverage"
              value={percent(m.reason_coverage)}
              note={`${m.sessions} payment decisions`}
            />
          </div>
          <div className="lab-chart-grid">
            <div>
              <h3>Actor confusion matrix</h3>
              <p className="lab-help">
                Rows: actual actor. Columns: predicted actor.
              </p>
              <table className="lab-confusion">
                <thead>
                  <tr>
                    <th />
                    <th>Human</th>
                    <th>Script</th>
                    <th>LLM</th>
                  </tr>
                </thead>
                <tbody>
                  {m.actor_confusion_matrix?.map((row, i) => (
                    <tr key={i}>
                      <th>{["Human", "Script", "LLM"][i]}</th>
                      {row.map((n, j) => (
                        <td
                          key={j}
                          style={{
                            background: `color-mix(in srgb, var(--green) ${Math.min(65, (n / Math.max(1, ...m.actor_confusion_matrix!.flat())) * 65)}%, var(--paper))`,
                            color:
                              n /
                                Math.max(
                                  1,
                                  ...m.actor_confusion_matrix!.flat(),
                                ) >
                              0.65
                                ? "var(--white)"
                                : "var(--ink)",
                          }}
                        >
                          {n}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
              <div className="lab-row-actions">
                {Object.entries(m.actor_recall ?? {}).map(([actor, v]) => (
                  <small key={actor}>
                    {label(actor)} recall: {percent(v)}
                  </small>
                ))}
              </div>
            </div>
            <Reliability metrics={m} />
          </div>
          <h3>Policy cost & legitimate friction</h3>
          <div className="wb-table-wrap">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>Policy</th>
                  <th>Matrix cost / 1,000</th>
                  <th>Allow</th>
                  <th>Step-up</th>
                  <th>Hold</th>
                  <th>Block</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(m.policies ?? {}).map(([policy, p]) => (
                  <tr key={policy}>
                    <td>
                      <strong>
                        {policy === "mandate_only" && detail.study
                          ? "Authority only (mandate + task)"
                          : label(policy)}
                      </strong>
                    </td>
                    <td>{rupees(p.cost_per_1000_inr)}</td>
                    {["allow", "step_up", "hold", "block"].map((a) => (
                      <td key={a}>{percent(p.legitimate_action_rates[a])}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="lab-help">
            Action rates refer to legitimate sessions. Matrix costs assume the
            brief's residual losses after step-up or hold.
          </p>
        </>
      )}
      {detail.latency && (
        <details className="lab-disclosure" open>
          <summary>
            Handler latency · {detail.latency.overall.calls.toLocaleString()}{" "}
            measured calls
          </summary>
          <p className="lab-help">
            {detail.latency.hardware.cpu ??
              detail.latency.hardware.architecture}{" "}
            · excludes network · keys/models cached · features recomputed per
            request
          </p>
          <div className="wb-table-wrap">
            <table className="wb-table">
              <thead>
                <tr>
                  <th>Workload</th>
                  <th>Calls</th>
                  <th>p50</th>
                  <th>p95</th>
                  <th>100 ms threshold</th>
                </tr>
              </thead>
              <tbody>
                {[
                  ["overall", detail.latency.overall],
                  ...Object.entries(detail.latency.by_workload),
                ].map(([key, value]) => {
                  const v = value as {
                    calls: number;
                    p50_ms: number;
                    p95_ms: number;
                  };
                  return (
                    <tr key={key as string}>
                      <td>{label(key as string)}</td>
                      <td>{v.calls}</td>
                      <td>{decimal(v.p50_ms, 2)} ms</td>
                      <td>{decimal(v.p95_ms, 2)} ms</td>
                      <td>
                        <Tag tone={v.p95_ms < 100 ? "good" : "bad"}>
                          {v.p95_ms < 100 ? "met" : "unmet"}
                        </Tag>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </details>
      )}
      <details className="lab-disclosure">
        <summary>Model selection & grouped confidence intervals</summary>
        <pre className="lab-json">
          {JSON.stringify(
            {
              selection: detail.selection,
              bootstrap: detail.metrics.bootstrap,
            },
            null,
            2,
          )}
        </pre>
      </details>
      <details className="lab-disclosure">
        <summary>Full evaluation plots</summary>
        <img
          className="lab-evaluation-image"
          src={`/v1/lab/runs/${name}/files/evaluation.png`}
          alt="Frozen-test actor confusion matrix, ROC, precision-recall, and reliability plots"
        />
      </details>
      <div className="lab-section-title lab-prediction-title">
        <h3>Decision-level inspection</h3>
        <div className="lab-row-actions">
          {detail.files.includes("behaviour-comparisons.jsonl") &&
            !isTrustedStudy(detail.behaviour_study?.study_type) && (
              <Field title="Prediction variant">
                <select
                  value={variant}
                  onChange={(e) => {
                    setVariant(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="primary">Full revised pipeline</option>
                  <option value="new_behaviour">
                    {detail.behaviour_study?.study_type ===
                    "behaviour-reference-v6"
                      ? "Invoice-context risk · no authority"
                      : "Revised behaviour only"}
                  </option>
                  {detail.behaviour_study?.study_type ===
                    "behaviour-reference-v6" && (
                    <>
                      <option value="reference_erased">
                        Reference erased · legacy fallback
                      </option>
                      <option value="reference_poisoned">
                        Forged reference · diagnostic
                      </option>
                      <option value="new_review">
                        Invoice risk with unchanged confirmation
                      </option>
                    </>
                  )}
                  {detail.behaviour_study?.study_type ===
                    "behaviour-preparation-v5" && (
                    <option value="new_review">
                      New hold-to-confirmation policy
                    </option>
                  )}
                  {detail.behaviour_study?.study_type ===
                    "behaviour-joint-v4" && (
                    <option value="new_review">
                      Revised behaviour with unchanged confirmation
                    </option>
                  )}
                  {detail.behaviour_study?.study_type ===
                    "behaviour-approval-v3" && (
                    <>
                      <option value="new_review">
                        Revised behaviour with confirmation
                      </option>
                      <option value="new_argmax">
                        Revised actor before conservative threshold
                      </option>
                      {detail.behaviour_study.behaviour_risk_frozen && (
                        <option value="shadow_risk_candidate">
                          Shadow risk candidate · not served
                        </option>
                      )}
                    </>
                  )}
                  <option value="baseline_behaviour">
                    Previous behaviour only
                  </option>
                  <option value="same_data_legacy_features">
                    {detail.behaviour_study?.study_type === "behaviour-joint-v4"
                      ? "Same-data event actor and payment-only risk"
                      : "Same-data legacy features"}
                  </option>
                </select>
              </Field>
            )}
          <Field title="Prediction source">
            <select
              value={source}
              onChange={(e) => {
                setSource(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All sources</option>
              {[
                "simulated_trace",
                "observed_script",
                "observed_llm",
                "consented_human",
              ].map((s) => (
                <option key={s} value={s}>
                  {label(s)}
                </option>
              ))}
            </select>
          </Field>
          <label className="lab-checkbox">
            <input
              type="checkbox"
              checked={errors}
              onChange={(e) => {
                setErrors(e.target.checked);
                setOffset(0);
              }}
            />
            Diagnostic disagreements
          </label>
        </div>
      </div>
      <p className="lab-help">
        Behaviour-only variants show the expected-cost action without authority
        overrides. The confirmation variant shows its payment-specific review
        action. Disagreements mean actor errors or risk predictions at 0.5 that
        disagree with the outcome label. This diagnostic threshold does not
        change the cost policy.
      </p>
      <div className="wb-table-wrap">
        <table className="wb-table">
          <thead>
            <tr>
              <th>Sample / source</th>
              <th>Actual → predicted actor</th>
              <th>Actual outcome</th>
              <th>Risk</th>
              <th>Action</th>
              <th>Amount</th>
            </tr>
          </thead>
          <tbody>
            {predictions.rows.map((p) => (
              <tr key={p.sample_id}>
                <td className="lab-id">
                  {p.sample_id}
                  <small>{label(p.provenance)}</small>
                </td>
                <td>
                  {label(p.actor_true)} → {label(p.actor_predicted)}
                </td>
                <td>{p.fraud_true ? "compromised" : "legitimate"}</td>
                <td>
                  {percent(p.risk_probability)}
                  {p.risk_diagnostic_only ? " (diagnostic only)" : ""}
                </td>
                <td>
                  <Tag>
                    {label(
                      p.actions[
                        variant === "primary" || variant.endsWith("full")
                          ? "combined"
                          : "risk_only"
                      ],
                    )}
                  </Tag>
                </td>
                <td>{rupees(p.amount_minor / 100)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="lab-pagination">
        <span>
          {predictions.total ? offset + 1 : 0}–
          {Math.min(offset + 25, predictions.total)} of {predictions.total}
        </span>
        <button
          disabled={offset === 0}
          onClick={() => setOffset((n) => Math.max(0, n - 25))}
        >
          ← Previous
        </button>
        <button
          disabled={offset + 25 >= predictions.total}
          onClick={() => setOffset((n) => n + 25)}
        >
          Next →
        </button>
      </div>
    </section>
  );
}

function Reliability({ metrics }: { metrics: Slice }) {
  const bins = metrics.reliability_bins ?? [];
  const points = bins.filter(
    (b) =>
      b.count > 0 && b.mean_prediction !== null && b.observed_rate !== null,
  );
  return (
    <div>
      <h3>Risk reliability</h3>
      <p className="lab-help">
        Predicted probability vs observed compromise rate. Empty bins are
        omitted.
      </p>
      <svg
        className="lab-reliability"
        viewBox="0 0 330 240"
        role="img"
        aria-label="Reliability plot: predicted probability on horizontal axis and observed compromise rate on vertical axis"
      >
        <path d="M40 15V200H315" fill="none" stroke="var(--line)" />
        <path d="M40 200L315 15" stroke="var(--subtle)" strokeDasharray="4 5" />
        {[0, 0.5, 1].map((n) => (
          <g key={n}>
            <text x={40 + n * 275} y={218} textAnchor="middle">
              {n}
            </text>
            <text x={28} y={203 - n * 185} textAnchor="end">
              {n}
            </text>
          </g>
        ))}
        <polyline
          points={points
            .map(
              (b) =>
                `${40 + b.mean_prediction! * 275},${200 - b.observed_rate! * 185}`,
            )
            .join(" ")}
          fill="none"
          stroke="var(--green)"
          strokeWidth={2.5}
        />
        {points.map((b, i) => (
          <circle
            key={i}
            cx={40 + b.mean_prediction! * 275}
            cy={200 - b.observed_rate! * 185}
            r={4 + Math.min(5, b.count / 30)}
            fill="var(--green)"
          >
            <title>
              {b.lower.toFixed(1)}–{b.upper.toFixed(1)}: n={b.count}, predicted=
              {decimal(b.mean_prediction)}, observed={decimal(b.observed_rate)}
            </title>
          </circle>
        ))}
        <text x="175" y="238" textAnchor="middle">
          Predicted probability
        </text>
      </svg>
      <div className="lab-bin-counts">
        {bins.map((b, i) => (
          <span
            key={i}
            title={`Bin ${b.lower}–${b.upper}: ${b.count} sessions`}
          >
            {b.count}
          </span>
        ))}
      </div>
      <small className="lab-help">
        Session counts per probability bin, 0–0.1 through 0.9–1.
      </small>
    </div>
  );
}

function isTrustedStudy(kind?: string) {
  return [
    "authenticated-context-v1",
    "passive-recovery-v8",
    "passive-sequence-v9",
    "diverse-evidence-v17",
  ].includes(kind ?? "");
}

type AuthMetric = {
  n: number;
  compromised: number;
  legitimate: number;
  tp: number;
  fn: number;
  fp: number;
  actor_automation: number;
  actor_errors: number;
  abstentions: number;
  raw_legitimate_actions: Record<string, number>;
};
function AuthenticatedResults({
  study,
  name,
  hasPlot,
  plotFile,
}: {
  study: unknown;
  name: string;
  hasPlot: boolean;
  plotFile: string;
}) {
  const value = study as {
    study_type?: string;
    comparison: Record<string, Record<string, AuthMetric>>;
    interpretation: string;
  };
  const isSequence = value.study_type === "passive-sequence-v9";
  const isDiverse = value.study_type === "diverse-evidence-v17";
  const [promotion, setPromotion] = useState<{
    decision: string;
    active: string;
    reason?: string[];
  } | null>(null);
  useEffect(() => {
    if (
      ![
        "passive-recovery-v8",
        "passive-sequence-v9",
        "diverse-evidence-v17",
      ].includes(value.study_type ?? "")
    ) {
      setPromotion(null);
      return;
    }
    let live = true;
    void labApi<{
      promotion?: { decision: string; active: string; reason?: string[] };
    }>(`/runs/${name}/files/study-evidence.json`)
      .then((v) => {
        if (live) setPromotion(v.promotion ?? null);
      })
      .catch(() => {
        if (live) setPromotion(null);
      });
    return () => {
      live = false;
    };
  }, [name, value.study_type]);
  const variants = isDiverse
    ? [
        ["parent_passive", "Active v13 passive model"],
        ["candidate_passive", "Selected passive candidate"],
        ["parent_goal", "Active model with verified goal"],
        ["candidate_goal", "Candidate with verified goal"],
        ["parent_operational", "Active operational result"],
        ["candidate_operational", "Candidate operational result · same policy"],
      ]
    : isSequence
      ? [
          ["parent_passive", "Active v13 passive model"],
          ["v14_passive", "Unpromoted v14 guard"],
          ["summary_control", "New data · existing summary features"],
          ["head_alone", "Standalone head · diagnostic"],
          ["new_passive", "Selected passive candidate"],
          ["parent_goal", "Active model with verified goal"],
          ["new_goal", "New model with verified goal"],
          ["parent_full", "Active operational result"],
          ["new_full", "Candidate operational result · same policy"],
        ]
      : value.study_type === "passive-recovery-v8"
        ? [
            ["parent_passive", "Previous served passive score"],
            ["v13_refit", "Previous unguarded refit"],
            ["old_head_floor", "Previous refit with parent floor"],
            ["passive_refit", "New head alone · diagnostic"],
            ["new_passive", "New passive score with parent floor"],
            ["parent_goal", "Previous verified-goal model"],
            ["new_goal", "New verified-goal model"],
            ["new_full", "Candidate operational result · same policy"],
          ]
        : [
            ["parent_invoice", "Previous unsigned invoice input"],
            ["parent_passive", "Previous passive model"],
            ["passive_refit", "Refit with the same passive inputs"],
            ["parent_goal", "Previous model with verified goal"],
            ["new_goal", "New model with verified goal"],
            ["new_full", "New operational policy"],
          ];
  return (
    <div className="al-panel lab-panel-preserved">
      <h3>
        {isDiverse
          ? "Diverse local models: passive risk and verified task evidence"
          : isSequence
            ? "Payment-sequence models and approval retention"
            : value.study_type === "passive-recovery-v8"
              ? "Passive risk recovery, actor limits, and confirmation actions"
              : "Forged invoices, missing context, and model controls"}
      </h3>
      {promotion && (
        <div className="lab-warning">
          <strong>
            {promotion.decision === "promote_candidate"
              ? "Candidate promoted"
              : "Candidate not promoted"}
          </strong>
          <span>
            {promotion.reason?.join(" ")} Active model: {promotion.active}.
          </span>
        </div>
      )}
      {isSequence && (
        <p>
          Compare the passive candidate with the active model on the same fresh
          set. The summary control tests the new data with the previous features
          and retains the parent if no fit qualifies. Initial review
          requirements stay in force. Retaining a current approval after
          rescoring is a separate workflow fix.
        </p>
      )}
      {isDiverse && (
        <p>
          Collection uses independent Qwen and Llama models with JSON and
          LangGraph runners. Compare model weights on the same fresh test.
          Verified task goals add evidence. The confirmation policy is
          unchanged. Human proxies are simulated.
        </p>
      )}
      {value.study_type === "passive-recovery-v8" && (
        <p>
          The new passive score has a parent floor. Required reviews stay in
          force. Step-up approval and transfer now use one explicit confirmation
          action. This click reduction is separate from model accuracy and
          review classifications.
        </p>
      )}
      <p>
        <strong>Coverage:</strong> aggregate risk metrics include behaviour
        diagnostics for abstained rows. Use the verified-goal controls to assess
        the primary estimator.
      </p>
      <p>
        Read the verified-goal rows together to measure model refitting. A gain
        against unsigned invoice input is a trust-boundary change. Approval and
        abstention are policy results.
      </p>
      {hasPlot && (
        <img
          src={`/v1/lab/runs/${name}/files/${plotFile}`}
          alt="Fresh frozen comparisons of passive learning, verified goal inputs and existing signed origin"
          style={{ width: "100%", marginTop: "1rem" }}
        />
      )}
      {(isDiverse
        ? [
            "observed_llm",
            "llm_history",
            "llm_model_name:qwen3:4b-instruct",
            "llm_model_name:llama3.2:3b",
            "llm_reference_mode:forged",
            "llm_reference_mode:missing",
            "hard_benign",
            "human_proxy",
          ]
        : [
            "observed_llm",
            "llm_forged",
            "llm_missing",
            "hard_benign",
            "human_proxy",
          ]
      ).map((slice) => (
        <div key={slice}>
          <h4>{slice.replaceAll("_", " ")}</h4>
          <div className="wb-table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Control</th>
                  <th>Cases</th>
                  <th>Risk caught / compromised</th>
                  <th>False flags</th>
                  <th>Raw legitimate holds / blocks</th>
                  <th>Automation estimates</th>
                  <th>Abstentions</th>
                </tr>
              </thead>
              <tbody>
                {variants.map(([key, label]) => {
                  const m = value.comparison[slice]?.[key];
                  return (
                    m && (
                      <tr key={key}>
                        <td>{label}</td>
                        <td>{m.n}</td>
                        <td>
                          {m.tp} / {m.compromised}
                        </td>
                        <td>{m.fp}</td>
                        <td>
                          {m.raw_legitimate_actions.hold} /{" "}
                          {m.raw_legitimate_actions.block}
                        </td>
                        <td>{m.actor_automation}</td>
                        <td>{m.abstentions}</td>
                      </tr>
                    )
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      ))}
      <p>
        Risk scores and raw actions for abstentions are diagnostic only. The
        primary API risk probability is unavailable. The public trust score is
        zero with an insufficient-evidence explanation. Signed requests
        establish delegation. They do not identify the hidden human, script, or
        LLM producer.
      </p>
      <p>{value.interpretation}</p>
      <a
        className="al-link-btn"
        href={`/v1/lab/runs/${name}/files/interpretation.md`}
      >
        Read the measured gains and remaining failures ↓
      </a>
    </div>
  );
}

export function ResultExplorer(
  props: Parameters<typeof CurrentResultExplorer>[0],
) {
  return (
    <div className="lab-preserved">
      <CurrentResultExplorer {...props} />
    </div>
  );
}
