export type Config = {
  mission_profile: "standard" | "deep";
  deepseek: string;
  kimi: string;
  observer: string;
  require_approval: boolean;
  limit: number | null;
  idle_limit: number;
  chance: number;
  rates: Record<string, [number, number]>;
  default_workspace?: string;
  soft_budget?: boolean;
};
export type Material = { name: string; text: string };
export type Step = {
  id: string;
  provider: string;
  role: string;
  state: string;
  start: number;
  end?: number;
  model: string;
  tokens: { input?: number; output?: number; cached?: number };
  cost?: number;
  text: string;
  adopted?: boolean;
  error?: string;
};
export type Task = {
  id: string;
  project: string;
  dispatch?: { acceptance: string; max_tokens: number | null; sources: string[] };
  question: string;
  status: string;
  workers: string[];
  reason: string;
  materials: Material[];
  created: number;
  steps: Step[];
  demo: boolean;
  error: string;
  cfg: Config;
  route: string;
  policy: string;
  skill: string;
  confirm: boolean;
};
export type State = {
  missions?: import("./Missions").Mission[];
  projects: { name: string; id: string }[];
  tasks: Task[];
  settings: Config;
  status: { codex: boolean; origin: string; deepseek: boolean; kimi: boolean };
  bridge_last: number | null;
  bridge_status?: "ready" | "missing" | "mismatch" | "unreadable";
  version?: string;
  rev: number;
};
export const names: Record<string, string> = {
  codex: "Codex",
  deepseek: "DeepSeek",
  kimi: "Kimi",
};
export const roles: Record<string, string> = {
  plan: "任务规划",
  deepseek: "机制推演",
  kimi: "证据核对",
  solo: "独立回答",
  final: "综合验收",
  idle: "第欧根尼",
};
export const statuses: Record<string, string> = {
  review: "待验收",
  accepted: "已验收",
  completed: "已提交",
  waiting_approval: "待批准",
  queued: "排队中",
  needs_input: "待补充",
  cached: "缓存命中",
  empty: "无结果",
  running: "执行中",
  planning: "规划中",
  checking: "验收中",
  pausing: "即将暂停",
  paused: "已暂停",
  confirm: "等待确认",
  done: "已完成",
  failed: "未完成",
  cancelled: "已取消",
  interrupted: "已中断",
};
export const active = (s: string) =>
  ["running", "planning", "checking", "pausing"].includes(s);
export const count = (s: Step) =>
  (s.tokens.input || 0) + (s.tokens.output || 0);
export async function post(url: string, body: unknown = {}) {
  const res = await fetch("/api/" + url, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Agora": "1" },
    body: JSON.stringify(body),
  });
  if (!res.ok)
    throw Error((await res.json().catch(() => ({}))).detail || "本地服务异常");
  return res.json();
}
export const fmt = (n: number) => n.toLocaleString("zh-CN");
export const date = (n: number) =>
  new Date(n).toLocaleString("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
export const examples = [
  {
    title: "探索研究问题",
    sub: "从管理现象提出可检验的假设",
    question:
      "生成式 AI 会扩大中层管理者的管理幅度吗？请基于这两份虚构的访谈摘录提出一个可证伪的研究问题、反例及验证方案。",
    materials: [
      {
        name: "访谈 A · 业务主管",
        text: "上线 AI 助手后的半年内，每位经理平均管理人数从 5 人变成 7 人。同期公司也在扩招。",
      },
      {
        name: "访谈 B · 人力资源",
        text: "另一未上线工具的部门在同一时期也增加了招聘，管理层级未调整。",
      },
    ],
  },
  {
    title: "质疑一个观点",
    sub: "检验因果关系，寻找竞争解释",
    question:
      "“金融科技越发达，中小企业就越容易获得融资。”请提出两个能推翻这个说法的具体场景，并说明可以用什么数据检验。",
    materials: [],
  },
  {
    title: "设计验证方案",
    sub: "把初步想法转化为实证路径",
    question:
      "我想研究混合办公对团队创新的影响，只能拿到一个学期内的访谈和问卷数据。请设计一个可实施的方案，指出识别局限。",
    materials: [],
  },
];
export function estimate(
  route: string,
  policy: string,
  q: string,
  n: number,
  status: State["status"],
  demo: boolean,
) {
  if (route !== "auto")
    return route === "solo"
      ? []
      : route === "both"
        ? ["deepseek", "kimi"]
        : [route];
  const evidence = n > 0 || /材料|证据|文献|梳理|综述|比较/.test(q);
  const complex =
    Array.from(q).length >= 160 ||
    n >= 2 ||
    /反例|研究问题|研究设计|识别策略|交叉|对照|验证方案|实证/.test(q);
  if (policy === "economy" || (!complex && !evidence && policy !== "deep"))
    return [];
  const choices = evidence ? ["kimi", "deepseek"] : ["deepseek", "kimi"];
  return choices
    .filter((k) => demo || status[k as "deepseek" | "kimi"])
    .slice(0, policy === "deep" || (complex && evidence) ? 2 : 1);
}
