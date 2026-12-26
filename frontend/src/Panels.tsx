import { useState } from "react";
import {
  CheckCircle2,
  AlertCircle,
  ChevronDown,
  Copy,
  Feather,
  CornerDownLeft,
  LoaderCircle,
  X,
  Settings2,
} from "lucide-react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { Barrel } from "./Art";
import { names, roles, statuses, fmt, count, date, post } from "./types";
import type { State, Step, Task, Config } from "./types";

export function Badge({ name }: { name: string }) {
  const letter: Record<string, string> = {
    kimi: "K",
    deepseek: "D",
    codex: "C",
  };
  return <span className={"badge " + name}>{letter[name]}</span>;
}
export function Rich({ text }: { text: string }) {
  return (
    <div className="rich">
      <Markdown
        remarkPlugins={[remarkGfm]}
        components={{
          img: () => null,
          a: ({ href, children }) =>
            href && /^https?:/.test(href) ? (
              <a href={href} rel="noreferrer" target="_blank">
                {children}
              </a>
            ) : (
              <span>{children}</span>
            ),
        }}
      >
        {text}
      </Markdown>
    </div>
  );
}
export function RecordRow({
  step: s,
  delegated = false,
}: {
  step: Step;
  delegated?: boolean;
}) {
  const stateIcon =
    s.state === "running" ? (
      <LoaderCircle className="spin" />
    ) : s.state === "done" ? (
      <CheckCircle2 className="good" />
    ) : (
      <AlertCircle className="bad" />
    );
  return (
    <details className="record">
      <summary>
        {stateIcon}
        <strong>{names[s.provider]}</strong>{" "}
        {delegated ? "候选稿" : roles[s.role]}
        <span className="stretch" />
        <small>
          {s.end
            ? ((s.end - s.start) / 1000).toFixed(1) + " s"
            : statuses[s.state]}
        </small>
        <ChevronDown />
      </summary>
      <div className="inner">
        <small>
          {s.model} · {date(s.start)}
          <br />
          输入 {s.tokens.input ?? "—"} · 输出 {s.tokens.output ?? "—"} tokens{" "}
          {s.tokens.cached != null ? " · 含缓存 " + s.tokens.cached : ""}
          {s.cost != null ? " · 约 ¥" + s.cost : ""}
        </small>
        <Rich
          text={
            s.error ||
            s.text ||
            (s.state === "running" ? "等待服务返回…" : "无正文")
          }
        />
      </div>
    </details>
  );
}

export function Inspector({
  state,
  task,
  adopt,
  settings,
}: {
  state: State;
  task?: Task;
  adopt: (text: string) => void;
  settings: () => void;
}) {
  const steps = task?.steps || [];
  const idle = steps.filter((s) => s.role === "idle");
  const chat = steps.filter((s) => s.role !== "idle");
  const tokens = steps.reduce((n, s) => n + count(s), 0);
  const cfg = task?.cfg || state.settings;
  return (
    <>
      <div className="section-title">
        协作成员 <span className="counter">3</span>
        <button aria-label="成员设置" onClick={settings} className="icon">
          <Settings2 />
        </button>
      </div>
      {Object.keys(names).map((k, i) => {
        const list = chat.filter((s) => s.provider === k),
          last = list[list.length - 1];
        const ready = !!state.status[k as "codex"];
        return (
          <div className="person" key={k}>
            <Badge name={k} />
            <div>
              <b>{names[k]}</b>
              <span>{["指挥与最终判断", "按需委派", "按需委派"][i]}</span>
            </div>
            <small className={last?.state || (!ready ? "absent" : "")}>
              <i />
              {last ? statuses[last.state] : ready ? "待命" : "未配置"}
            </small>
          </div>
        );
      })}
      <hr />
      <div className="observer">
        <div className="row">
          <Feather size={17} />
          <b>第欧根尼</b>
          <span className="stretch" />
          <small>采纳前仅你可见</small>
        </div>
        {idle
          .filter((s) => s.state === "done" && s.text)
          .map((s) => (
            <div key={s.id} className="comment">
              {s.text}
              <button disabled={s.adopted} onClick={() => adopt(s.id)}>
                {s.adopted ? "已采纳，Codex 可读" : "采纳并允许 Codex 读取"}{" "}
                <CornerDownLeft />
              </button>
            </div>
          ))}
        {!idle.some((s) => s.text) && (
          <div className="barrel">
            <span>
              {cfg.observer === "off" || !cfg.idle_limit || !cfg.chance
                ? "今天休息"
                : idle.some((s) => s.state === "running")
                  ? "刚醒了一下…"
                  : "正在晒太阳"}
            </span>
            <Barrel />
          </div>
        )}
        {idle.length > 0 && (
          <details className="idledetails">
            <summary>旁观用量 · {idle.length} 次</summary>
            {idle.map((s) => (
              <RecordRow key={s.id} step={s} />
            ))}
          </details>
        )}
      </div>
      <hr />
      <div className="section-title">本次用量</div>
      <div className="metric">
        <label>模型调用</label>
        <b>
          {chat.length} <small>/ {cfg.limit ?? "不限"}</small>
        </b>
      </div>
      <div className="meter">
        <div
          style={{
            width:
              cfg.limit == null
                ? "0%"
                : Math.min(100, (chat.length / cfg.limit) * 100) + "%",
          }}
        />
      </div>
      <div className="metric">
        <label>旁观调用</label>
        <b>
          {idle.length} <small>/ {cfg.idle_limit}</small>
        </b>
      </div>
      <div className="metric">
        <label>已知 tokens</label>
        <b>{tokens ? fmt(tokens) : "—"}</b>
      </div>
      <div className="metric">
        <label>估算费用</label>
        <b>
          {steps.some((s) => s.cost != null)
            ? "¥ " +
              steps.reduce((sum, s) => sum + (s.cost || 0), 0).toFixed(4) +
              (steps.some((s) => s.cost == null) ? "（部分）" : "")
            : "—"}
        </b>
      </div>
      <p className="muted note">
        {task?.demo
          ? "本地演示不产生用量。"
          : "委派不重复启动 CLI。仅统计后台已上报的用量。"}
      </p>
    </>
  );
}

export function Dialog({
  title,
  close,
  children,
}: {
  title: string;
  close: () => void;
  children: React.ReactNode;
}) {
  return (
    <div
      className="shade"
      onMouseDown={(e) => e.target === e.currentTarget && close()}
    >
      <div role="dialog" aria-modal="true" aria-label={title} className="modal">
        <div className="modalhead">
          <h2>{title}</h2>
          <button className="icon" aria-label="关闭" onClick={close}>
            <X />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function SettingsPanel({
  state,
  save,
}: {
  state: State;
  save: () => void;
}) {
  const [cfg, set] = useState<Config>(state.settings),
    [keys, key] = useState<Record<string, string>>({}),
    [error, err] = useState("");
  const update = (v: Partial<Config>) => set({ ...cfg, ...v });
  return (
    <form
      className="form"
      onSubmit={async (e) => {
        e.preventDefault();
        try {
          for (const [provider, value] of Object.entries(keys))
            if (value) await post("credential", { provider, value });
          await post("settings", cfg);
          save();
        } catch (ex) {
          err((ex as Error).message);
        }
      }}
    >
      <p>
        Codex CLI · {state.status.codex ? "已检测到" : "未安装"} ·{" "}
        {state.status.origin}
      </p>
      <small>
        真实任务将发送到上述 CLI
        提供方及选中的模型。检测到配置不代表认证成功。密钥输入仅本次服务有效，留空沿用现有配置。
      </small>
      {(["deepseek", "kimi"] as const).map((k) => (
        <div key={k}>
          <label>
            {names[k]} · {k === "kimi" ? "api.moonshot.cn" : "api.deepseek.com"}{" "}
            · {state.status[k] ? "已配置" : "未配置"}
          </label>
          <div className="pair">
            <input
              aria-label={k + " 模型"}
              value={cfg[k]}
              onChange={(e) => update({ [k]: e.target.value })}
              required
            />
            <input
              type="password"
              autoComplete="new-password"
              placeholder="临时 API Key"
              onChange={(e) => key({ ...keys, [k]: e.target.value })}
            />
          </div>
        </div>
      ))}
      <div className="pair">
        <label>
          每项旧版任务调用上限（留空表示不设 Agora 额度）
          <input
            type="number"
            min="1"
            value={cfg.limit ?? ""}
            onChange={(e) =>
              update({ limit: e.target.value ? +e.target.value : null })
            }
          />
        </label>
        <label>
          第欧根尼的模型
          <select
            value={cfg.observer}
            onChange={(e) => update({ observer: e.target.value })}
          >
            <option value="deepseek">DeepSeek</option>
            <option value="kimi">Kimi</option>
            <option value="off">关闭旁观</option>
          </select>
        </label>
      </div>
      <div className="pair">
        <label>
          唤醒概率（每节点 %）
          <input
            type="number"
            min="0"
            max="50"
            value={cfg.chance}
            onChange={(e) => update({ chance: +e.target.value })}
          />
        </label>
        <label>
          每项任务旁观上限
          <input
            type="number"
            min="0"
            max="3"
            value={cfg.idle_limit}
            onChange={(e) => update({ idle_limit: +e.target.value })}
          />
        </label>
      </div>
      <label>
          默认任务档位
        <select
          value={cfg.mission_profile}
          onChange={(e) =>
            update({
              mission_profile: e.target.value as Config["mission_profile"],
            })
          }
        >
          <option value="standard">标准 · 不预设 Agora 用量额度</option>
          <option value="deep">深度 · 不预设 Agora 用量额度</option>
        </select>
      </label>
      <small>
        多步工作包共享任务中明确设置的额度。留空时 Agora 不设模型轮数、输入输出 token、任务时长或产物大小上限。
        provider 原生能力和账户限额仍然生效。付费网页请求受项目许可额度限制。
      </small>
      <small>
        旁观者可能将任务片段或任一已授权研究目录的少量摘录发送给所选模型。发呆或沉默不影响研究进度。修改对新任务生效，失败重试同步主预算与模型名。
      </small>
      <label className="row">
        <input
          type="checkbox"
          style={{ width: "auto" }}
          checked={cfg.require_approval}
          onChange={(e) => update({ require_approval: e.target.checked })}
        />
        每次 Codex 委派都先在后台批准
      </label>
      <details>
        <summary>费用估算 · 人民币 / 百万 tokens</summary>
        <small>
          按输入和输出单价粗估，未单独核算缓存或套餐。留空不估价，两项均需填写。
        </small>
        {Object.keys(names).map((k) => (
          <div key={k}>
            <label>{names[k]}</label>
            <div className="pair">
              {[0, 1].map((i) => (
                <input
                  type="number"
                  min="0"
                  step="any"
                  key={i}
                  placeholder={i ? "输出单价" : "输入单价"}
                  defaultValue={cfg.rates[k]?.[i]}
                  onChange={(e) => {
                    const rates = { ...cfg.rates };
                    const fields =
                      e.currentTarget.parentElement!.querySelectorAll("input");
                    if (fields[0].value && fields[1].value)
                      rates[k] = [+fields[0].value, +fields[1].value];
                    else delete rates[k];
                    update({ rates });
                  }}
                />
              ))}
            </div>
          </div>
        ))}
      </details>
      {error && <div className="error">{error}</div>}
      <button className="primary">保存设置</button>
    </form>
  );
}
