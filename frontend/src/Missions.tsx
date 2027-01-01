import { useEffect, useState } from "react";
import {
  ArrowDownToLine,
  ChevronDown,
  ChevronRight,
  LoaderCircle,
  Pause,
  Play,
  Square,
  CheckCircle2,
  AlertCircle,
} from "lucide-react";
import { date, fmt, names, statuses, post } from "./types";
import "./missions.css";

type Budget = Record<string, number | null>;
type Package = {
  run_id: string;
  worker: string;
  status: string;
  goal: string;
  error: string;
  summary: string;
  usage: {
    calls: number;
    input_tokens: number;
    output_tokens: number;
    web: number;
    unknown: number;
    unpriced: number;
  };
  deliverables: string[];
  source_ids: string[];
  clarifications?: { question: string; answer: string }[];
  current?: string[];
  artifacts: {
    id: string;
    name: string;
    bytes: number;
    sha256: string;
    created: number;
  }[];
  report?: {
    summary: string;
    method_summary: string[];
    findings: string[];
    counterpoints: string[];
    uncertainties: string[];
    sources: { source_id: string; use: string; status: string }[];
    acceptance: {
      criterion: string;
      state: "pass" | "partial" | "fail" | "unassessed";
    }[];
  };
};
export type Mission = {
  mission_id: string;
  project: string;
  status: string;
  goal: string;
  created: number;
  updated: number;
  profile: string;
  budget: Budget;
  usage: Package["usage"] & { bytes: number };
  sources: number;
  artifacts: number;
  packages: Package[];
};
type Detail = Mission & {
  acceptance: string[];
  constraints: string;
  verdict: string;
  events: {
    seq: number;
    run_id?: string;
    created: number;
    kind: string;
    text: string;
    tool?: string;
    provider?: string;
    state?: string;
    sources?: string[];
    tokens?: Record<string, number> | string;
  }[];
  evidence: { id: string; title: string; url?: string; locator?: string }[];
  roots: { id: string; name: string }[];
};
const acceptanceStates: Record<string, string> = {
  unassessed: "未逐项评估",
  pass: "通过",
  partial: "部分通过",
  fail: "未通过",
};
const budgetAmount = (used: number, cap: number | null | undefined) =>
  cap == null ? `${fmt(used)} / 不限` : `${fmt(used)} / ${fmt(cap)}`;
const glyph = (status: string) =>
  ["running", "queued", "pausing"].includes(status) ? (
    <LoaderCircle className="spin" />
  ) : ["completed", "accepted", "review"].includes(status) ? (
    <CheckCircle2 className="good" />
  ) : (
    <AlertCircle className="bad" />
  );
function requestId() {
  return "task-" + crypto.randomUUID().toLowerCase();
}

type ControlAction =
  "pause" | "cancel" | "approve" | "resume" | "retry" | "revise";

function ReviewRequest({ mission }: { mission: Mission }) {
  const [state, setState] = useState<"ready" | "copied" | "manual">("ready");
  const request = `请用 Agora 核验项目 ${mission.project} 的任务 ${mission.mission_id}（工作包 ${mission.packages.map((p) => p.run_id).join("、")}）。请逐项检查验收条件、关键来源和交付文件，全部通过后再记录验收结论。`;
  async function copy() {
    try {
      await navigator.clipboard.writeText(request);
      setState("copied");
    } catch {
      setState("manual");
    }
  }
  return (
    <>
      <button className="plain" onClick={() => void copy()}>
        复制验收请求
      </button>
      {state === "copied" && (
        <small role="status">已复制，请粘贴到 Codex 对话中验收。</small>
      )}
      {state === "manual" && (
        <label className="missionCopy">
          请手动复制到 Codex 对话中验收
          <textarea
            readOnly
            rows={4}
            value={request}
            onFocus={(e) => e.target.select()}
          />
        </label>
      )}
    </>
  );
}

function PackageFeedback({
  pkg,
  busy,
  send,
}: {
  pkg: Package;
  busy: boolean;
  send: (
    action: ControlAction,
    runId: string,
    feedback: string,
  ) => Promise<boolean>;
}) {
  const answer = pkg.status === "needs_input";
  const [editing, edit] = useState(false);
  const [draft, write] = useState("");
  if (!answer && !editing) {
    return (
      <button className="plain" disabled={busy} onClick={() => edit(true)}>
        要求返工
      </button>
    );
  }
  return (
    <form
      className="missionFeedback"
      onSubmit={async (e) => {
        e.preventDefault();
        if (
          draft.trim() &&
          (await send(answer ? "resume" : "revise", pkg.run_id, draft.trim()))
        ) {
          edit(false);
          write("");
        }
      }}
    >
      <label htmlFor={"feedback-" + pkg.run_id}>
        {answer ? "答复工作包" : "返工要求"}
      </label>
      <textarea
        id={"feedback-" + pkg.run_id}
        value={draft}
        rows={3}
        required
        maxLength={1500}
        disabled={busy}
        onChange={(e) => write(e.target.value)}
        placeholder={
          answer
            ? "回答上方问题，帮助执行者继续工作"
            : "请说明需要补充或修改的内容"
        }
      />
      <div className="row">
        <button
          className="plain"
          disabled={busy || !draft.trim()}
          type="submit"
        >
          {answer ? "发送答复并继续" : "提交返工要求"}
        </button>
        {!answer && (
          <button disabled={busy} type="button" onClick={() => edit(false)}>
            收起
          </button>
        )}
      </div>
    </form>
  );
}

export function MissionPanel({
  project,
  items,
  rev,
  fail,
  refresh,
}: {
  project: string;
  items: Mission[];
  rev: number;
  fail: (e: string) => void;
  refresh: () => Promise<void>;
}) {
  const [selected, pick] = useState(""),
    [info, setInfo] = useState<Detail>(),
    [busy, lock] = useState(false);
  const visible = items.filter((x) => x.project === project);
  useEffect(() => {
    if (!visible.some((x) => x.mission_id === selected)) {
      pick(visible[0]?.mission_id || "");
    }
  }, [project, visible.length, selected]);
  useEffect(() => {
    if (!selected) return;
    let live = true;
    const load = async () => {
      try {
        const res = await fetch("/api/missions/" + project + "/" + selected);
        if (!res.ok) throw Error("任务详情读取失败");
        const data = await res.json();
        if (live) setInfo(data);
      } catch (e) {
        if (live) fail((e as Error).message);
      }
    };
    void load();
    const interval = setInterval(() => {
      if (
        ["running", "queued", "pausing"].includes(
          visible.find((x) => x.mission_id === selected)?.status || "",
        )
      )
        void load();
    }, 1800);
    return () => {
      live = false;
      clearInterval(interval);
    };
  }, [project, selected, rev]);
  async function control(
    action: ControlAction,
    run_id?: string,
    feedback?: string,
  ) {
    if (busy) return false;
    let request_id: string | undefined;
    if (["resume", "retry", "revise"].includes(action)) {
      if (!window.confirm("继续可能产生额外模型或联网费用。确认继续？"))
        return false;
      request_id = requestId();
    }
    lock(true);
    try {
      await post("missions/control", {
        project,
        mission_id: selected,
        action,
        run_id,
        feedback,
        request_id,
        acknowledge_extra_cost: !!request_id,
      });
      await refresh();
      return true;
    } catch (e) {
      fail((e as Error).message);
      return false;
    } finally {
      lock(false);
    }
  }
  const current = visible.find((x) => x.mission_id === selected);
  const hasCancellation = info?.packages.some((p) => p.status === "cancelled");
  if (!visible.length) return null;
  return (
    <section className="missionSection">
      <h3>
        多步研究任务 <span>{visible.length} 项</span>
      </h3>
      <div className="missionLayout">
        <nav className="missionList">
          {visible.map((m) => (
            <button
              key={m.mission_id}
              className={
                "missionChoice " + (m.mission_id === selected ? "selected" : "")
              }
              title={m.goal}
              onClick={() => pick(m.mission_id)}
            >
              <span className={"status " + m.status}>
                {statuses[m.status] || m.status}
              </span>
              <b>{m.goal}</b>
              <small>
                {m.packages.map((p) => names[p.worker]).join(" + ")} ·{" "}
                {date(m.updated)}
              </small>
            </button>
          ))}
        </nav>
        {current && info && info.mission_id === selected ? (
          <article className="missionDetail">
            <div className="missionHeader">
              <span className={"status " + info.status}>
                {statuses[info.status] || info.status}
              </span>
              <span className="stretch" />
              {["queued", "running"].includes(info.status) && (
                <button
                  title="暂停"
                  disabled={busy}
                  onClick={() => void control("pause")}
                >
                  <Pause />
                </button>
              )}
              {info.packages.some(
                (p) => !["completed", "cancelled"].includes(p.status),
              ) && (
                <button
                  title="取消"
                  disabled={busy}
                  onClick={() => void control("cancel")}
                >
                  <Square />
                </button>
              )}
              {info.status === "waiting_approval" && (
                <button
                  className="plain"
                  disabled={busy}
                  onClick={() => void control("approve")}
                >
                  批准发送
                </button>
              )}
              {["paused", "failed"].includes(info.status) && (
                <button
                  className="plain"
                  disabled={busy}
                  onClick={() =>
                    void control(info.status === "failed" ? "retry" : "resume")
                  }
                >
                  {info.status === "failed" ? "检查后重试" : "检查后继续"}
                </button>
              )}
              {info.status === "review" && (
                <ReviewRequest key={info.mission_id} mission={info} />
              )}
            </div>
            <div
              className="missionGoal"
              role="region"
              aria-label="完整任务主题"
              tabIndex={0}
            >
              {info.goal}
            </div>
            <small>
              模型轮次 {budgetAmount(info.usage.calls, info.budget.calls)} ·{" "}
              {info.usage.unknown ? "输出（含预占）" : "输出"}{" "}
              {budgetAmount(
                info.usage.output_tokens,
                info.budget.output_tokens,
              )}{" "}
              tokens · 付费检索 {budgetAmount(info.usage.web, info.budget.web)}{" "}
              · 来源 {info.sources} · 产物 {info.artifacts}
            </small>
            {info.usage.unknown > 0 && (
              <p className="missionError" role="status">
                {info.usage.unknown}{" "}
                次调用用量未知，预占额度仍保留。继续前请核对服务商账单。
              </p>
            )}
            {info.verdict && (
              <p className="verdict">验收记录 · {info.verdict}</p>
            )}
            {hasCancellation && (
              <p className="missionError" role="status">
                已有工作包取消，不能整体验收或返工。已有产物仍可下载，后续修改请新建任务。
              </p>
            )}
            <div className="missionPackages">
              {info.packages.map((pkg) => (
                <details
                  key={pkg.run_id}
                  open={[
                    "running",
                    "waiting_approval",
                    "needs_input",
                    "failed",
                    "completed",
                  ].includes(pkg.status)}
                >
                  <summary>
                    {glyph(pkg.status)}
                    <b>{names[pkg.worker]}</b>
                    <span>{statuses[pkg.status] || pkg.status}</span>
                    <small>
                      {fmt(pkg.usage.calls)} 轮 · {fmt(pkg.usage.output_tokens)}{" "}
                      {pkg.usage.unknown ? "输出（含预占）" : "输出"}
                    </small>
                    <ChevronDown />
                  </summary>
                  <div className="packageBody">
                    <p className="missionPackageGoal">{pkg.goal}</p>
                    {pkg.error && <p className="missionError">{pkg.error}</p>}
                    {!!pkg.clarifications?.length && (
                      <details className="packageAnswers">
                        <summary>
                          补充问答 · {pkg.clarifications.length} 轮{" "}
                          <ChevronDown />
                        </summary>
                        <div>
                          {pkg.clarifications.map((entry, i) => (
                            <div key={i}>
                              <p>
                                <b>第 {i + 1} 问</b> · {entry.question}
                              </p>
                              <p>
                                <b>答复</b> · {entry.answer}
                              </p>
                            </div>
                          ))}
                        </div>
                      </details>
                    )}
                    {pkg.report && (
                      <>
                        <p>
                          <b>摘要</b> · {pkg.report.summary}
                        </p>
                        <p>
                          <b>方法概要</b> ·{" "}
                          {pkg.report.method_summary.join("；")}
                        </p>
                        <p>
                          <b>发现</b> · {pkg.report.findings.join("；")}
                        </p>
                        <p>
                          <b>反例与不确定性</b> ·{" "}
                          {[
                            ...pkg.report.counterpoints,
                            ...pkg.report.uncertainties,
                          ].join("；")}
                        </p>
                        <p>
                          <b>执行者自评</b> ·{" "}
                          {pkg.report.acceptance
                            .map(
                              (item) =>
                                item.criterion +
                                " · " +
                                (acceptanceStates[item.state] || item.state),
                            )
                            .join(" / ")}
                        </p>
                        <p>
                          <b>来源核验</b> ·{" "}
                          {pkg.report.sources
                            .map((s) => s.source_id + " " + s.status)
                            .join(" · ") || "未引用"}
                        </p>
                      </>
                    )}
                    {pkg.artifacts.map((a) => (
                      <a
                        className="artifactLink"
                        key={a.id}
                        href={
                          "/api/missions/" +
                          project +
                          "/" +
                          selected +
                          "/files/" +
                          a.id
                        }
                        download={a.name}
                      >
                        <ArrowDownToLine />
                        {a.name} · {fmt(a.bytes)} bytes
                        {pkg.current && !pkg.current.includes(a.id) && (
                          <small>历史版本 · {date(a.created)}</small>
                        )}
                      </a>
                    ))}
                    {info.status !== "accepted" &&
                      (pkg.status === "needs_input" ||
                        (pkg.status === "completed" && !hasCancellation)) && (
                        <PackageFeedback
                          key={pkg.status + (pkg.clarifications?.length ?? 0)}
                          pkg={pkg}
                          busy={busy}
                          send={control}
                        />
                      )}
                  </div>
                </details>
              ))}
            </div>
            <details className="missionEvents">
              <summary>
                执行时间线 · {info.events.length} 条 <ChevronRight />
              </summary>
              {info.events.map((e) => (
                <div key={e.seq}>
                  <time>{date(e.created)}</time>
                  <b>{e.tool || e.kind}</b>
                  <span>
                    {e.provider || ""} {e.text}
                  </span>
                  {e.sources?.map((s) => (
                    <code key={s}>{s}</code>
                  ))}
                </div>
              ))}
            </details>
            {info.evidence.length > 0 && (
              <details className="missionEvents">
                <summary>
                  来源定位 · {info.evidence.length} 条 <ChevronRight />
                </summary>
                {info.evidence.map((s) => (
                  <div key={s.id}>
                    <code>{s.id}</code>
                    <b>{s.title}</b>
                    <span>{s.locator || ""}</span>
                    {s.url && (
                      <a href={s.url} target="_blank" rel="noreferrer">
                        原始页面
                      </a>
                    )}
                  </div>
                ))}
              </details>
            )}
          </article>
        ) : (
          <article className="missionDetail emptyMission">
            选择一项任务查看状态与结果。
          </article>
        )}
      </div>
    </section>
  );
}
