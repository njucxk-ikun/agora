import { useState, useEffect } from "react";
import {
  BookOpen,
  ChevronRight,
  FolderLock,
  Globe2,
  History,
  Trash2,
  Settings2,
  Activity,
  ArrowUpRight,
  Plug,
  Feather,
} from "lucide-react";
import { Landscape } from "./Art";
import { MissionPanel } from "./Missions";
import { date, post, statuses, names, active, fmt } from "./types";
import type { State, Task } from "./types";
import "./dashboard.css";

type Info = {
  project: string;
  brief: string;
  total: number;
  web_remaining: number;
  roots: { id: string; path: string }[];
  sources: {
    id: string;
    kind: string;
    title: string;
    excerpt: string;
    created: number;
    date?: string;
    locator?: string;
    origin?: string;
    site?: string;
    url?: string;
    sha256?: string;
    root?: string;
  }[];
  activity: {
    id: string;
    created: number;
    tool: string;
    state: string;
    provider?: string;
  }[];
  memory?: {
    root: string;
    files: { key: string; name: string; bytes: number }[];
  };
  workspace?: { path: string; folders: string[]; root_id?: string };
};
const tools: Record<string, string> = {
  project_list: "列出项目",
  context_get: "查看背景",
  files_search: "查找资料",
  files_read: "读取片段",
  web_search: "查询来源",
  web_fetch: "抓取网页",
  source_add: "登记网页来源",
  source_import: "登记工作区摘录",
  source_get: "回查来源",
  agent_dispatch: "委派任务",
  agent_status: "查询进度",
  agent_result: "取回候选稿",
  job_control: "控制任务",
  note_get: "读取已采纳评论",
  mission_start: "下达多步任务",
  mission_status: "查看任务状态",
  mission_result: "读取任务结果",
  mission_control: "控制多步任务",
  work_order: "自然语言工作令",
  memory_get: "读取共享记忆",
  workspace_get: "查看默认工作区",
};
const kinds: Record<string, string> = {
  text: "原文",
  pdf: "PDF",
  codex: "Codex 登记",
  workspace_excerpt: "Codex 工作区摘录",
  crossref: "Crossref 元数据",
  basic: "Kimi Basic",
  pro: "Kimi Pro",
  fetch: "Kimi 抓取",
};
export function Dashboard({
  state,
  project,
  jobs,
  show,
  fail,
  refresh,
  settings,
}: {
  state: State;
  project: string;
  jobs: Task[];
  show: (k: string) => void;
  fail: (v: string) => void;
  refresh: () => Promise<void>;
  settings: () => void;
}) {
  const [info, set] = useState<Info>(),
    [path, folder] = useState(""),
    [draft, write] = useState<string>(),
    [busy, lock] = useState(false),
    [allow, setAllow] = useState<number>(),
    [offset, page] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    fetch("/api/dashboard/" + project + "?offset=" + offset, {
      signal: controller.signal,
    })
      .then((r) => {
        if (!r.ok) throw Error();
        return r.json();
      })
      .then((d) => {
        if (!controller.signal.aborted) set(d);
      })
      .catch(() => {
        if (!controller.signal.aborted)
          fail("项目资料加载失败，请检查后台版本。");
      });
    return () => controller.abort();
  }, [project, state.rev, offset, fail]);
  async function update(route: string, data: object, after?: () => void) {
    if (busy) return;
    lock(true);
    try {
      await post("dashboard/" + route, { project, ...data });
      after?.();
      await refresh();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      lock(false);
    }
  }
  const urgent = jobs.filter(
    (t) =>
      active(t.status) || ["confirm", "paused", "failed"].includes(t.status),
  );
  const rows = [...urgent, ...jobs.filter((t) => !urgent.includes(t))].slice(
    0,
    Math.max(urgent.length, 4),
  );
  const comments = jobs.flatMap((t) =>
    t.steps
      .filter(
        (s) => s.role === "idle" && s.state === "done" && s.text && !s.adopted,
      )
      .map((s) => ({ t, s })),
  );
  if (!info) return <div className="connecting">正在加载项目…</div>;
  const web = allow ?? info.web_remaining;
  return (
    <div className="home dash">
      <div className="hero">
        <Landscape />
        <div className="heroinner">
          <div className="eyebrow">
            <span /> AGORA &nbsp; / &nbsp; CONSOLE
          </div>
          <h1>研究后台</h1>
          <p>在 Codex 里提问和审阅，在这里管理资料与任务。</p>
        </div>
      </div>
      <div className="metrics">
        {[
          [Activity, "进行中", jobs.filter((t) => active(t.status)).length],
          [
            History,
            "待批准",
            jobs.filter((t) => t.status === "confirm").length,
          ],
          [FolderLock, "只读目录", info.roots.length],
          [BookOpen, "已存来源", info.total],
        ].map(([Icon, label, n]) => {
          const Glyph = Icon as typeof Activity;
          return (
            <div key={String(label)}>
              <span>
                <Glyph />
                {String(label)}
              </span>
              <b>{String(n)}</b>
            </div>
          );
        })}
      </div>
      <section>
        <MissionPanel
          project={project}
          items={state.missions || []}
          rev={state.rev}
          fail={fail}
          refresh={refresh}
        />
      </section>
      {info.workspace && (
        <section>
          <h3 className="row">
            <FolderLock />
            Agora v1 默认工作区
            <span className="stretch" />
            <small>主控工作现场</small>
          </h3>
          <div className="droot">
            <code>{info.workspace.path}</code>
          </div>
          <small>
            {info.workspace.folders.join(" · ")}
            。执行者只继承工作令明确需要的目录和工具权限。
          </small>
        </section>
      )}
      {info.memory && (
        <section>
          <h3 className="row">
            <BookOpen />
            共享记忆
            <span className="stretch" />
            <small>主控按需读取</small>
          </h3>
          <div className="droot">
            <span>{info.memory.files.map((f) => f.name).join(" · ")}</span>
          </div>
          <small>
            个人和项目记忆不会自动附在工作包里。请在工作令中明确需要交给执行者的背景和材料。
          </small>
        </section>
      )}
      <section>
        <h3 className="row">
          <Activity />
          快速流程任务
          <span className="stretch" />
          <button onClick={settings}>
            <Settings2 />
            预算与模型
          </button>
        </h3>
        {!rows.length && (
          <p className="dempty">
            暂无任务。Codex 发起委派后，可以在这里查看摘录、批准发送或取消任务。
          </p>
        )}
        {rows.map((t) => (
          <button className="djob" key={t.id} onClick={() => show(t.id)}>
            <span className={"status " + t.status}>{statuses[t.status]}</span>
            <span>
              <b>{t.question}</b>
              <small>
                {t.demo
                  ? "离线演示"
                  : t.dispatch
                    ? "Codex → " + names[t.route]
                    : "应急任务"}{" "}
                · {date(t.created)} · {fmt(t.steps.length)} 次调用
              </small>
            </span>
            <ChevronRight />
          </button>
        ))}
        {comments.length > 0 && (
          <button className="asideLink" onClick={() => show(comments[0].t.id)}>
            <Feather />
            第欧根尼留下了 {comments.length} 条私评，进入任务查看
            <ChevronRight />
          </button>
        )}
      </section>
      <section>
        <h3 className="row">
          <FolderLock />
          研究目录
          <span className="stretch" />
          <small>只读授权</small>
        </h3>
        {info.roots.map((r) => (
          <div key={r.id} className="droot">
            <code>{r.path}</code>
            <button
              aria-label="撤销目录"
              title="撤销目录"
              disabled={busy}
              onClick={() => {
                if (
                  window.confirm(
                    "撤销后无法再通过工具读取此目录。已保存的历史记录仍保留在本机。",
                  )
                )
                  void update("revoke", { root: r.id });
              }}
            >
              <Trash2 />
            </button>
          </div>
        ))}
        <form
          className="drow"
          onSubmit={(e) => {
            e.preventDefault();
            void update("bind", { path }, () => folder(""));
          }}
        >
          <input
            aria-label="研究目录路径"
            placeholder={"例如 F:\\研究\\组织变革"}
            value={path}
            onChange={(e) => folder(e.target.value)}
            maxLength={480}
          />
          <button className="primary" disabled={busy || !path.trim()}>
            授权只读目录
          </button>
        </form>
        <small>
          仅添加已脱敏的研究文件夹。Codex 可读取所选片段。
          {state.settings.observer !== "off" &&
          state.settings.chance > 0 &&
          state.settings.idle_limit > 0
            ? "第欧根尼偶尔会从任一授权目录抽取最多 300 字发给 " +
              names[state.settings.observer] +
              "，可在模型设置中关闭。"
            : "旁观已关闭。"}
        </small>
        <details>
          <summary>
            项目简介{info.brief ? " · 已保存" : " · 添加长期背景"}
          </summary>
          <textarea
            aria-label="项目简介"
            placeholder="研究目标、主要变量和约束"
            rows={3}
            maxLength={1000}
            value={draft ?? info.brief}
            onChange={(e) => write(e.target.value)}
          />
          <button
            disabled={busy || draft === undefined || draft === info.brief}
            className="plain"
            onClick={() =>
              void update("brief", { text: draft }, () => write(undefined))
            }
          >
            保存简介
          </button>
        </details>
      </section>
      <section>
        <h3 className="row">
          <BookOpen />
          来源与摘录
          <span className="stretch" />
          <small>{info.total} 条</small>
        </h3>
        {info.sources.length === 0 && (
          <p className="dempty">
            读取文件、登记工作区摘录或检索后，这里会保存来源定位和原文片段。
          </p>
        )}
        {info.sources.map((s) => (
          <details key={s.id}>
            <summary>
              {kinds[s.kind] || s.kind} · {s.title} {s.locator}{" "}
            </summary>
            <small>
              {date(s.created)} 记录 · {s.id} {s.date}{" "}
              {s.origin ? " · " + s.origin : ""}
              {s.root && !info.roots.find((r) => r.id === s.root)
                ? " · 目录已撤销"
                : ""}
            </small>
            <p className="excerpt">{s.excerpt}</p>
            {s.url && s.url.startsWith("https://") && (
              <a target="_blank" rel="noreferrer" href={s.url}>
                {s.site} <ArrowUpRight />
              </a>
            )}
            {s.sha256 && <small className="digest">SHA-256 · {s.sha256}</small>}
          </details>
        ))}
        {info.total > 20 && (
          <div className="row">
            <button disabled={!offset} onClick={() => page(offset - 20)}>
              上一页
            </button>
            <button
              disabled={offset + 20 >= info.total}
              onClick={() => page(offset + 20)}
            >
              下一页
            </button>
          </div>
        )}
      </section>
      <section>
        <details>
          <summary>
            <Globe2 /> 联网服务 · Kimi 剩余 {info.web_remaining} 次
          </summary>
          <p>
            学术检索默认向 Crossref 发送公开关键词，仅返回元数据。Kimi
            Basic、Pro 和抓取分别向 api.moonshot.cn
            发送关键词或网址，成功返回内容按次计费。
            <a
              href="https://platform.kimi.com/docs/pricing/websearch"
              rel="noreferrer"
              target="_blank"
            >
              查看官方单价
            </a>
          </p>
          <div className="drow">
            <input
              type="number"
              aria-label="搜索额度上限"
              min={0}
              max={30}
              value={web}
              onChange={(e) => setAllow(+e.target.value)}
            />
            <button
              className="plain"
              disabled={
                busy ||
                web === info.web_remaining ||
                web < 0 ||
                web > 30 ||
                !Number.isInteger(web)
              }
              onClick={() =>
                void update("allow-web", { calls: web }, () =>
                  setAllow(undefined),
                )
              }
            >
              设置额度
            </button>
          </div>
          <small>
            设置本项目剩余付费请求次数，最多 30 次。每次付费请求尝试扣 1
            次，额度会保存在本机。按平台实际账单结算。
          </small>
        </details>
        <details>
          <summary>
            <Plug /> Codex 接入与调用记录
          </summary>
          <p>
            项目内运行 codex-agora.cmd 会启动本机服务和带 Agora 工具的 Codex
            CLI。当前桌面对话未自动连接时，可让 Codex 按 AGENTS.md
            使用本地命令。下方仅展示实际收到的工具调用。
          </p>
          {info.activity.map((a) => (
            <div className="droot" key={a.id}>
              <span>
                {tools[a.tool] || a.tool} {a.provider || ""}
              </span>
              <small>
                {date(a.created)} ·{" "}
                {statuses[a.state] ||
                  (
                    { cached: "缓存", empty: "无结果" } as Record<
                      string,
                      string
                    >
                  )[a.state] ||
                  a.state}
              </small>
            </div>
          ))}
          {!info.activity.length && <small>本项目尚无工具记录</small>}
        </details>
      </section>
    </div>
  );
}
