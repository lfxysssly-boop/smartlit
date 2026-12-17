import { useEffect, useState } from "react";
import { errorText, postJson, requestJson } from "../api";

const labels = { obsidian: "Obsidian 本地库", notion: "Notion", feishu: "飞书", webhook: "Webhook" } as const;
type Target = keyof typeof labels;
type ExternalTarget = Exclude<Target, "obsidian">;
type TargetStatus = { enabled: boolean; configured: boolean };
type Row = { file_id: string; title?: string | null };

export default function SyncManager() {
  const [status, setStatus] = useState<Partial<Record<Target, TargetStatus>>>({});
  const [records, setRecords] = useState<Row[]>([]);
  const [record, setRecord] = useState("");
  const [target, setTarget] = useState<ExternalTarget>("notion");
  const [confirmed, setConfirmed] = useState(false);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);

  function load(signal?: AbortSignal) {
    return Promise.all([
      requestJson<Record<Target, TargetStatus>>("/api/sync/status", { signal }).then(setStatus),
      requestJson<{ records: Row[] }>("/api/records?status=completed&page_size=100", { signal })
        .then((result) => setRecords(result.records)),
    ]).catch((error) => { if (!signal?.aborted) setMessage(errorText(error)); });
  }

  useEffect(() => {
    const abort = new AbortController();
    void load(abort.signal);
    return () => abort.abort();
  }, []);

  async function run(action: () => Promise<string>) {
    setBusy(true);
    setMessage("");
    try { setMessage(await action()); }
    catch (error) { setMessage(errorText(error)); }
    finally { setBusy(false); }
  }

  function testConnection(name: Target) {
    void run(async () => {
      const result = await postJson<{ data: { ok: boolean; check: string } }>(
        "/api/sync/test", { target: name, send_webhook_ping: false },
      );
      const check = { local_path: "本地目录检查", connection: "连通性测试", configuration: "本地配置检查" }
        [result.data.check] ?? "检查";
      return labels[name] + "：" + check + (result.data.ok ? "通过" : "未通过");
    });
  }

  function syncRecord() {
    if (!record || !confirmed) return;
    void run(async () => {
      await postJson("/api/sync/records/" + encodeURIComponent(record), {
        target, confirm_metadata_send: true,
      });
      setConfirmed(false);
      return "目标已确认接收这条记录的同步。";
    });
  }

  return (
    <div className="mx-auto flex w-full max-w-5xl flex-col gap-5 py-2">
      <h1 className="font-serif text-3xl font-bold text-[#163328]">同步与知识图谱</h1>
      <p className="text-sm text-[#424844]">外部目标由本机配置提供。页面不读取或保存密钥，也不会自动发送文献。</p>
      <section aria-label="同步目标" className="rounded-xl border bg-white p-4">
        <div className="mb-3 flex justify-between"><h2 className="font-semibold">同步目标</h2>
          <button onClick={() => void load()} disabled={busy}>刷新状态</button></div>
        {(Object.keys(labels) as Target[]).map((name) => (
          <div key={name} className="flex items-center justify-between border-t py-3">
            <div>
              <strong>{labels[name]}</strong>
              <p className="text-sm">
                {status[name] === undefined ? "未获取状态" : status[name]?.configured ? "已配置" :
                  status[name]?.enabled ? "配置不完整" : "未启用"}
              </p>
            </div>
            <button className="rounded-lg border px-3 py-1" disabled={busy || !status[name]?.configured}
              onClick={() => testConnection(name)}>
              {name === "webhook" || name === "obsidian" ? "检查本机配置" : "测试连通性（不发送文献）"}
            </button>
          </div>
        ))}
      </section>
      <section aria-label="发送单篇记录" className="flex flex-col gap-3 rounded-xl border bg-white p-4">
        <h2 className="font-semibold">发送一篇已完成文献的元数据</h2>
        <label>文献（最近一页）
          <select value={record} onChange={(e) => { setRecord(e.target.value); setConfirmed(false); }} className="ml-2 border">
            <option value="">选择文献</option>
            {records.map((row) => <option key={row.file_id} value={row.file_id}>{row.title || row.file_id}</option>)}
          </select>
        </label>
        <label>目标
          <select value={target} onChange={(e) => { setTarget(e.target.value as ExternalTarget); setConfirmed(false); }} className="ml-2 border">
            {(["notion", "feishu", "webhook"] as const).map((name) => (
              <option value={name} key={name}>{labels[name]}</option>
            ))}
          </select>
        </label>
        <label><input type="checkbox" checked={confirmed} onChange={(e) => setConfirmed(e.target.checked)} /> 我确认将该记录的元数据发送给所选外部目标（不发送文件）。</label>
        <button className="self-start rounded-lg border px-3 py-1" disabled={busy || !record || !confirmed || !status[target]?.configured}
          onClick={syncRecord}>发送元数据</button>
      </section>
      <div className="rounded-xl border bg-white p-4">
        <button disabled={busy || !status.obsidian?.configured} onClick={() => void run(async () => {
          const result = await postJson<{ data: Record<string, number> }>("/api/obsidian/build-graph", {});
          const count = Object.values(result.data).reduce((sum, current) => sum + current, 0);
          return "已更新本地知识图谱（" + count + " 个输出）。";
        })}>更新 Obsidian 知识图谱</button>
      </div>
      <p aria-live="polite" role="status">{busy ? "处理中…" : message}</p>
    </div>
  );
}
