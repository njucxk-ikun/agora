import { useEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import {
  Plus,
  Settings,
  Layers3,
  ChevronRight,
  Menu,
  PanelRight,
  MessageSquare,
  ArrowUp,
  Paperclip,
  FileText,
  X,
  Scale,
  BookOpen,
  FlaskConical,
  Compass,
  FolderOpen,
  ArrowUpRight,
  Network,
  SlidersHorizontal,
  Copy,
  Check,
  Pause,
  Play,
  Square,
  RotateCcw,
  ChevronsUpDown,
  History,
  ChevronDown,
  Download,
  FilePlus2,
} from "lucide-react";
import { Dialog, Inspector, Rich, RecordRow, SettingsPanel } from "./Panels";
import { Landscape, Mark } from "./Art";
import {
  active,
  date,
  estimate,
  examples,
  names,
  post,
  statuses,
} from "./types";
import type { Material, State, Task } from "./types";
import "./style.css";
import trial from "./trial.json";

import { Dashboard } from "./Dashboard";
function App() {
  const [emergency, setEmergency] = useState(false);
  const [state, set] = useState<State>(),
    [pid, project] = useState(""),
    [id, pick] = useState("");
  const [query, write] = useState(""),
    [materials, files] = useState<Material[]>([]),
    [title, name] = useState(""),
    [content, body] = useState("");
  const [dialog, open] = useState(""),
    [error, fail] = useState(""),
    [online, connect] = useState(true),
    [busy, wait] = useState(false);
  const [demo, simulate] = useState(
      sessionStorage.getItem("agoraDemo") !== "0",
    ),
    [route, dispatch] = useState("auto"),
    [policy, level] = useState("balanced"),
    [skill, choose] = useState("research"),
    [confirm, manual] = useState(false);
  const [left, nav] = useState(false),
    [right, inspect] = useState(false),
    [copied, copy] = useState(false);
  const area = useRef<HTMLTextAreaElement>(null);
  const rev = useRef(-1);
  async function refresh() {
    try {
      const res = await fetch("/api/state");
      if (!res.ok) throw Error();
      const data: State = await res.json();
      if (data.rev >= rev.current) {
        set(data);
        rev.current = data.rev;
      }
      connect(true);
    } catch {
      connect(false);
    }
  }
  useEffect(() => {
    refresh();
    const es = new EventSource("/api/events");
    es.onmessage = (e) => {
      if (+e.data !== rev.current) refresh();
    };
    es.onopen = () => {
      rev.current = -1;
      refresh();
    };
    es.onerror = () => connect(false);
    const key = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        open("");
        inspect(false);
        nav(false);
      }
    };
    window.addEventListener("keydown", key);
    return () => {
      es.close();
      window.removeEventListener("keydown", key);
    };
  }, []);
  useEffect(() => {
    sessionStorage.setItem("agoraDemo", demo ? "1" : "0");
  }, [demo]);
  useEffect(() => {
    if (!error) return;
    const tm = setTimeout(() => fail(""), 6200);
    return () => clearTimeout(tm);
  }, [error]);
  const selected =
    state?.projects.find((p) => p.id === pid) || state?.projects[0];
  if (!state || !selected)
    return (
      <div className="connecting">
        {online
          ? "正在打开工作台…"
          : "未连接到本机服务，请确认 Agora 正在运行。"}
      </div>
    );
  const history = state.tasks.filter((t) => t.project === selected.id);
  const task = history.find((t) => t.id === id);
  const planned = estimate(
    route,
    policy,
    query.trim(),
    materials.length,
    state.status,
    demo,
  );
  const close = () => open("");
  const reset = () => {
    setEmergency(false);
    pick("");
    write("");
    files([]);
    nav(false);
    inspect(false);
    open("");
    fail("");
  };
  function draft(text: string, docs: Material[] = []) {
    reset();
    setEmergency(true);
    write(text);
    files(docs);
    setTimeout(() => {
      area.current?.focus();
      window.scrollTo(0, 0);
    }, 50);
  }
  async function run(
    url: string,
    data: unknown = {},
    then?: (id: string) => void,
  ) {
    if (busy) return;
    wait(true);
    fail("");
    try {
      const r = await post(url, data);
      await refresh();
      then?.(r.id);
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  function submit() {
    if (!query.trim() || busy) return;
    if (materials.reduce((sum, m) => sum + m.text.length, 0) > 24000)
      return fail("短文合计请控制在 24,000 字内。");
    run(
      "tasks",
      {
        project: selected!.id,
        question: query,
        materials,
        policy,
        route,
        skill,
        demo,
        confirm,
      },
      (k) => {
        pick(k);
        write("");
        files([]);
        window.scrollTo(0, 0);
      },
    );
  }
  function loadTask(t: Task) {
    draft(t.question, t.materials);
    dispatch(t.route);
    level(t.policy);
    choose(t.skill);
    simulate(t.demo);
    manual(t.confirm);
  }
  const settings = () => open("settings");
  const side = (
    <aside className={"left " + (left ? "opened" : "")}>
      <div className="brand">
        <Mark />
        Agora <span>v{state.version || "1.0"}</span>
      </div>
      <button className="new" onClick={reset}>
        <Layers3 />
        项目概览
      </button>
      <div className="navtitle">
        我的项目
        <button
          className="icon"
          title="新建项目"
          aria-label="新建项目"
          onClick={() => {
            name("");
            open("project");
          }}
        >
          <Plus />
        </button>
      </div>
      <div className="projects">
        {state.projects.map((p) => (
          <button
            key={p.id}
            className={"navbtn " + (p.id === selected.id ? "sel" : "")}
            onClick={() => {
              reset();
              project(p.id);
            }}
          >
            <FolderOpen />
            <span>{p.name}</span>
          </button>
        ))}
      </div>
      <div className="navtitle">
        任务历史
        <History size={15} />
      </div>
      <div className="hist">
        {history.map((t) => (
          <button
            title={t.question}
            key={t.id}
            className={"navbtn " + (t.id === id ? "sel" : "")}
            onClick={() => {
              reset();
              pick(t.id);
              window.scrollTo(0, 0);
            }}
          >
            <MessageSquare />
            <span>
              {t.demo ? "[演示] " : ""}
              {t.question}
            </span>
            {active(t.status) && <i />}
          </button>
        ))}
        {!history.length && <p>本项目还没有任务</p>}
      </div>
      <div className="navbottom">
        <button className="navbtn" onClick={() => draft("")}>
          <FlaskConical />
          应急任务
        </button>
        <button className="navbtn" onClick={settings}>
          <Settings />
          模型与设置
        </button>
        <div className="local">
          <i className={online ? "" : "bad"} />
          {online ? "本机服务已连接" : "连接已断开"}
        </div>
      </div>
    </aside>
  );
  const panel = (
    <aside className={"right " + (right ? "opened" : "")}>
      <Inspector
        task={task}
        state={state}
        settings={settings}
        adopt={(note) =>
          task &&
          run("dashboard/adopt", { project: selected.id, task: task.id, note })
        }
      />
    </aside>
  );
  const control = (act: string) => {
    if (
      ["retry", "resume"].includes(act) &&
      !task?.demo &&
      !window.confirm(
        "已发出的请求可能已计费。确认继续并允许再次调用缺失步骤？",
      )
    )
      return;
    run("tasks/" + id + "/" + act);
  };
  return (
    <div className="layout">
      {side}
      {(left || right) && (
        <button
          aria-label="收起侧栏"
          onClick={() => {
            nav(false);
            inspect(false);
          }}
          className="backdrop"
        />
      )}
      <div className="body">
        <header>
          <button
            aria-label="项目列表"
            onClick={() => nav(true)}
            className="icon menu"
          >
            <Menu />
          </button>
          <Layers3 className="crumbIcon" />
          <span className="crumbName">{selected.name}</span>
          <ChevronRight />
          <b>{task ? "任务详情" : emergency ? "应急任务" : "项目概览"}</b>
          <span className="stretch" />
          {task ? (
            <span className={"status " + task.status}>
              {task.demo ? "演示 · " : ""}
              {statuses[task.status]}
            </span>
          ) : !emergency ? (
            <span
              className={
                state.bridge_status === "ready" && online
                  ? "status"
                  : "status paused"
              }
            >
              {!online
                ? "MCP 服务未连接"
                : state.bridge_status !== "ready"
                  ? "MCP 桥接待检查"
                  : state.bridge_last
                    ? "MCP 最近成功 · " + date(state.bridge_last)
                    : "MCP 等待首次调用"}
            </span>
          ) : (
            <button
              className={"toggle " + (demo ? "test" : "")}
              aria-label="切换演示模式"
              onClick={() => simulate(!demo)}
            >
              <i />
              {demo ? "离线演示" : "真实调用"}
              <ChevronsUpDown />
            </button>
          )}
          <button
            className="icon showright"
            aria-label="协作成员"
            onClick={() => inspect(true)}
          >
            <PanelRight />
          </button>
        </header>
        <div className="split">
          <main key={task?.id || "compose"}>
            {!task && !emergency ? (
              <Dashboard
                key={selected.id}
                state={state}
                project={selected.id}
                jobs={history}
                show={(k) => {
                  reset();
                  pick(k);
                  window.scrollTo(0, 0);
                }}
                fail={fail}
                refresh={refresh}
                settings={settings}
              />
            ) : !task ? (
              <div className="home">
                <div className="hero">
                  <Landscape />
                  <div className="heroinner">
                    <div className="eyebrow">
                      <span />
                      AGORA &nbsp; / &nbsp; WORKSPACE
                    </div>
                    <h1>应急任务</h1>
                    <p>独立流程会另启 Codex CLI。结果保留在这里。</p>
                  </div>
                </div>
                <section className="compose">
                  <div className="toolbar">
                    <label>
                      <BookOpen />
                      <select
                        aria-label="任务类型"
                        value={skill}
                        onChange={(e) => choose(e.target.value)}
                      >
                        <option value="research">研究探索</option>
                        <option value="general">通用任务</option>
                      </select>
                      <ChevronDown />
                    </label>
                    <label>
                      <Scale />
                      <select
                        aria-label="资源策略"
                        value={policy}
                        onChange={(e) => level(e.target.value)}
                      >
                        <option value="economy">经济</option>
                        <option value="balanced">均衡</option>
                        <option value="deep">深入</option>
                      </select>
                      <ChevronDown />
                    </label>
                    <span className="stretch" />
                    <button className="adjust" onClick={() => open("route")}>
                      <SlidersHorizontal />
                      {route === "auto"
                        ? "自动路由"
                        : route === "solo"
                          ? "仅 Codex"
                          : route === "both"
                            ? "双路委派"
                            : names[route]}
                    </button>
                  </div>
                  <textarea
                    aria-label="研究问题"
                    ref={area}
                    value={query}
                    maxLength={6000}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && (e.ctrlKey || e.metaKey))
                        submit();
                    }}
                    onChange={(e) => write(e.target.value)}
                    placeholder="输入研究问题、背景或想验证的假设…"
                  />
                  {materials.length > 0 && (
                    <div className="chips">
                      {materials.map((m, i) => (
                        <span key={i}>
                          <button
                            title="查看材料"
                            onClick={() => {
                              name(m.name);
                              body(m.text);
                              open("read");
                            }}
                          >
                            <FileText />
                            {m.name}
                          </button>
                          <button
                            aria-label="移除"
                            onClick={() =>
                              files(materials.filter((_, idx) => idx !== i))
                            }
                          >
                            <X />
                          </button>
                        </span>
                      ))}
                    </div>
                  )}
                  <div className="bottom">
                    <button
                      disabled={materials.length >= 8}
                      className="attach"
                      onClick={() => {
                        name("");
                        body("");
                        open("material");
                      }}
                    >
                      <Paperclip />
                      添加资料
                    </button>
                    <span className="stretch" />
                    <small className="hint">Ctrl + Enter</small>
                    <button
                      aria-label="开始任务"
                      className="send"
                      disabled={busy || !query.trim() || !online}
                      onClick={submit}
                    >
                      <ArrowUp />
                    </button>
                  </div>
                </section>
                <div className="estimate">
                  <Network size={15} />
                  {demo
                    ? "固定示例 · 不联网"
                    : query.trim()
                      ? "Codex" +
                        (planned.length
                          ? " → " +
                            planned.map((k) => names[k]).join(" + ") +
                            " → Codex"
                          : "") +
                        " · 预计 " +
                        (planned.length ? planned.length + 2 : 1) +
                        " 次主调用"
                      : "Codex 负责规划与验收"}
                  <span className="stretch" />
                  <button onClick={() => open("route")}>
                    {confirm ? "委派前确认" : "自主执行"}
                    <ChevronDown />
                  </button>
                </div>
                {!demo && (
                  <div className="disclose">
                    资料将发送给所选服务。Codex 通过 {state.status.origin}{" "}
                    运行，<button onClick={settings}>查看设置</button>。
                  </div>
                )}
                <div className="examples">
                  <h3 className="row">
                    试试这些研究方向
                    <span className="stretch" />
                    <button className="caseLink" onClick={() => open("trial")}>
                      <History />
                      回看三方实测
                    </button>
                  </h3>
                  {examples.map((ex, i) => {
                    const Icon = [Compass, Scale, FlaskConical][i];
                    return (
                      <button
                        key={i}
                        className="example"
                        onClick={() => {
                          choose("research");
                          draft(ex.question, ex.materials);
                        }}
                      >
                        <span className={"glyph g" + i}>
                          <Icon />
                        </span>
                        <span>
                          <b>{ex.title}</b>
                          <small>{ex.sub}</small>
                        </span>
                        <ArrowUpRight />
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : (
              <div className="work">
                <div className="row">
                  <small>
                    {date(task.created)} ·{" "}
                    {task.skill === "research" ? "研究探索" : "通用任务"}
                  </small>
                  <span className="stretch" />
                  {!task.dispatch && (
                    <button className="plain" onClick={() => loadTask(task)}>
                      <RotateCcw />
                      编辑为新任务
                    </button>
                  )}
                </div>
                <h2 className="question">{task.question}</h2>
                {task.dispatch && (
                  <div className="notice">
                    Codex 委派 · {task.id}
                    <br />
                    验收要求 · {task.dispatch.acceptance}
                    <br />
                    {task.dispatch.max_tokens == null
                      ? "按 provider 原生输出能力"
                      : `单次输出上限 ${task.dispatch.max_tokens} tokens`}
                    。请回到原对话复核候选稿。
                  </div>
                )}
                {task.demo && (
                  <div className="notice">
                    离线演示 · 以下为固定示例，未使用你的内容进行真实分析。
                  </div>
                )}
                {task.materials.map((m, i) => (
                  <details className="doc" key={i}>
                    <summary>
                      材料 {i + 1} · {m.name}
                    </summary>
                    <p>{m.text}</p>
                  </details>
                ))}
                <h3>执行记录</h3>
                <div className="track">
                  {task.reason} ·{" "}
                  {task.workers.length
                    ? task.workers.map((k) => names[k]).join(" + ")
                    : "Codex"}
                </div>
                {task.steps
                  .filter((s) => s.role !== "idle")
                  .map((s) => (
                    <RecordRow
                      key={s.id}
                      step={s}
                      delegated={!!task.dispatch}
                    />
                  ))}
                {task.error && <p className="error">{task.error}</p>}
                {task.status === "confirm" && (
                  <div className="notice">
                    {task.dispatch
                      ? "请核对目标和所选摘录。"
                      : "请展开上方规划查看分工。"}
                    确认后将发送给{" "}
                    {task.workers.map((k) => names[k]).join("、")}。
                  </div>
                )}
                <div className="actions">
                  {task.status === "confirm" && (
                    <button
                      className="primary"
                      onClick={() => control("approve")}
                    >
                      <Check />
                      批准委派
                    </button>
                  )}
                  {active(task.status) && task.status !== "pausing" && (
                    <button className="plain" onClick={() => control("pause")}>
                      <Pause />
                      本步骤后暂停
                    </button>
                  )}
                  {task.status === "paused" && (
                    <button
                      className="primary"
                      onClick={() => control("resume")}
                    >
                      <Play />
                      继续执行
                    </button>
                  )}
                  {task.status === "failed" && (
                    <button
                      className="primary"
                      onClick={() => control("retry")}
                    >
                      <RotateCcw />
                      重试缺失步骤
                    </button>
                  )}
                  {!["done", "cancelled"].includes(task.status) && (
                    <button className="plain" onClick={() => control("cancel")}>
                      <Square />
                      取消任务
                    </button>
                  )}
                </div>
                {task.status === "done" &&
                  task.steps
                    .filter(
                      (s) =>
                        ["solo", "final"].includes(s.role) &&
                        s.state === "done",
                    )
                    .map((s) => (
                      <section key={s.id} className="answer">
                        <div className="row">
                          <b>Codex · 研究结论</b>
                          <span className="stretch" />
                          <button
                            className="icon"
                            title="复制"
                            onClick={async () => {
                              await navigator.clipboard.writeText(s.text);
                              copy(true);
                              setTimeout(() => copy(false), 1500);
                            }}
                          >
                            {copied ? <Check /> : <Copy />}
                          </button>
                          <button
                            className="icon"
                            title="保存为 Markdown"
                            onClick={() => {
                              const a = document.createElement("a");
                              a.download = "Agora-" + task.id + ".md";
                              a.href = URL.createObjectURL(
                                new Blob([task.question + "\n\n" + s.text], {
                                  type: "text/markdown",
                                }),
                              );
                              a.click();
                              setTimeout(
                                () => URL.revokeObjectURL(a.href),
                                2000,
                              );
                            }}
                          >
                            <Download />
                          </button>
                        </div>
                        <Rich text={s.text} />
                        <button
                          className="plain"
                          onClick={() =>
                            draft(
                              "针对以下结论继续研究：\n" +
                                s.text.slice(0, 4000) +
                                "\n\n我的追问：",
                              task.materials,
                            )
                          }
                        >
                          继续追问 <ArrowUpRight />
                        </button>
                      </section>
                    ))}
              </div>
            )}
          </main>
          {panel}
        </div>
      </div>
      {dialog === "trial" && (
        <Dialog title="三方实测 · 管理幅度" close={close}>
          <div className="caseStudy">
            <p>虚构样本，实际模型回复。回看不会调用模型。</p>
            <p className="notice">
              模型用量仅为离线演示字段，不代表实际供应商账单。
            </p>
            <b>原始问题</b>
            <p>{trial.question}</p>
            {trial.materials.map((m) => (
              <p key={m.name}>
                {m.name} · {m.text}
              </p>
            ))}
            <h3>四次调用</h3>
            {trial.steps.map((s) => (
              <RecordRow key={s.id} step={s} />
            ))}
            <h3>复核时值得注意</h3>
            <p>
              乙部门扩招不能证明每位经理的下属也增加了。这个细节改变了对“反例”的判断。候选稿中的数值门槛未得到材料支持，应另行论证。
            </p>
          </div>
        </Dialog>
      )}
      {dialog === "project" && (
        <Dialog title="新建项目" close={close}>
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              run("projects", { name: title }, (k) => {
                reset();
                project(k);
              });
            }}
          >
            <input
              autoFocus
              aria-label="项目名称"
              placeholder="例如：数字化与组织变革"
              required
              maxLength={50}
              value={title}
              onChange={(e) => name(e.target.value)}
            />
            <button className="primary">创建项目</button>
          </form>
        </Dialog>
      )}
      {dialog === "material" && (
        <Dialog title="添加短文资料" close={close}>
          <form
            className="form"
            onSubmit={(e) => {
              e.preventDefault();
              if (!content.trim() || content.length > 12000)
                return fail("每份资料需要 1 到 12,000 字。");
              files([
                ...materials,
                {
                  name: title.trim() || "材料 " + (materials.length + 1),
                  text: content,
                },
              ]);
              close();
            }}
          >
            <label className="upload">
              <FilePlus2 />
              选择 TXT 或 Markdown 文件
              <input
                hidden
                type="file"
                accept=".txt,.md"
                onChange={async (e) => {
                  const f = e.target.files?.[0];
                  if (f) {
                    if (f.size > 80000 || !/[.](md|txt)$/i.test(f.name))
                      return fail("请选择短文 TXT 或 MD 文件");
                    name(f.name.slice(0, 100));
                    body(await f.text());
                  }
                }}
              />
            </label>
            <input
              placeholder="资料标题（可选）"
              maxLength={100}
              value={title}
              onChange={(e) => name(e.target.value)}
            />
            <textarea
              placeholder="或直接粘贴原文…"
              required
              rows={8}
              value={content}
              onChange={(e) => body(e.target.value)}
            />
            <small>
              {content.length} / 12,000 字 · 最多 8 份，共 24,000 字
            </small>
            <button className="primary">加入任务</button>
          </form>
        </Dialog>
      )}
      {dialog === "read" && (
        <Dialog title={title} close={close}>
          <p className="question">{content}</p>
        </Dialog>
      )}
      {dialog === "route" && (
        <Dialog title="任务分工" close={close}>
          <div className="form">
            <label>
              执行方式
              <select
                aria-label="执行方式"
                value={confirm ? "ask" : "auto"}
                onChange={(e) => manual(e.target.value === "ask")}
              >
                <option value="auto">自主执行</option>
                <option value="ask">指令模式 · 委派前确认</option>
              </select>
            </label>
            <label>
              模型路由
              <select
                aria-label="模型路由"
                value={route}
                onChange={(e) => dispatch(e.target.value)}
              >
                <option value="auto">自动路由</option>
                <option value="solo">仅 Codex</option>
                <option value="deepseek">委派 DeepSeek</option>
                <option value="kimi">委派 Kimi</option>
                <option value="both">双路委派 · DeepSeek 和 Kimi</option>
              </select>
            </label>
            <small>
              自动路由中，经济策略由 Codex
              独立完成。均衡策略依据问题和材料分配，深入策略优先双路委派。手动指定的模型优先。第欧根尼使用单独的旁观预算。
            </small>
            <button className="primary" onClick={close}>
              确定
            </button>
          </div>
        </Dialog>
      )}
      {dialog === "settings" && (
        <Dialog title="模型与设置" close={close}>
          <SettingsPanel
            state={state}
            save={() => {
              refresh();
              close();
            }}
          />
        </Dialog>
      )}
      {error && (
        <div role="alert" className="toast">
          {error}
          <button onClick={() => fail("")}>
            <X />
          </button>
        </div>
      )}
    </div>
  );
}

createRoot(document.getElementById("agora-app")!).render(<App />);
