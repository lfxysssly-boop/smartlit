/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useEffect, useRef, useState } from "react";
import { Cpu, FileText, FolderOpen, Pause, Play, Square } from "lucide-react";
import { errorText, postJson, requestJson } from "../api";
import type { PipelineProgress } from "../types";

type PipelineState = "idle" | "running" | "pausing" | "paused" | "stopping";
type Control = "pause" | "resume" | "stop";
type Submission = "file" | "directory" | "pending";

interface PipelineStatus {
  state: PipelineState;
  current_file?: string | null;
  progress: Partial<PipelineProgress>;
}

interface ProcessingStats {
  scanned: number;
  processed: number;
  failed: number;
  skipped_duplicates: number;
}

interface PipelineLog {
  message?: string;
}

const stateLabels: Record<PipelineState, string> = {
  idle: "当前无活动任务",
  running: "处理中",
  pausing: "正在暂停：先完成进行中的文献",
  paused: "已暂停",
  stopping: "正在停止：先完成进行中的文献",
};

const stages: Record<string, string> = {
  started: "开始处理",
  format_conversion: "转换文件格式",
  pdf_parsing: "解析 PDF",
  ai_extraction: "提取文献信息",
  obsidian_save: "写入本地笔记",
  vector_indexing: "更新向量索引",
};

const card = "bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic";
const input = "w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 font-mono text-xs";
const action = "bg-[#163328] hover:bg-[#2d4a3e] text-white px-4 py-2 rounded-xl text-xs font-semibold disabled:opacity-50";

export default function LiteratureProcessing() {
  const [filePath, setFilePath] = useState("");
  const [directory, setDirectory] = useState("");
  const [busy, setBusy] = useState<Submission | null>(null);
  const [controlBusy, setControlBusy] = useState<Control | null>(null);
  const statusRevision = useRef(0);
  const [result, setResult] = useState<ProcessingStats | null>(null);
  const [failure, setFailure] = useState("");
  const [status, setStatus] = useState<PipelineStatus | null>(null);
  const [logs, setLogs] = useState<string[]>([]);

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout>;
    async function refresh() {
      const options = { signal: controller.signal };
      const revision = statusRevision.current;
      function keep(snapshot: PipelineStatus | null) {
        if (!controller.signal.aborted && revision === statusRevision.current) setStatus(snapshot);
      }
      await Promise.allSettled([
        requestJson<{ data: PipelineStatus }>("/api/pipeline/status", options)
          .then((payload) => keep(payload.data ?? null))
          .catch(() => keep(null)),
        requestJson<{ data: { logs: (PipelineLog | string)[] } }>("/api/logs", options)
          .then(({ data }) => setLogs((data?.logs ?? []).map((log) =>
            typeof log === "string" ? log : log.message ?? "").filter(Boolean)))
          .catch(() => { /* Logs are optional. */ }),
      ]);
      if (!controller.signal.aborted) timer = setTimeout(refresh, 1500);
    }
    void refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, []);

  const state = status?.state;
  const canStart = state === "idle" && busy === null && controlBusy === null;

  async function submit(kind: Submission) {
    const value = (kind === "file" ? filePath : directory).trim();
    if (!canStart || (kind !== "pending" && !value)) return;
    setBusy(kind);
    setFailure("");
    setResult(null);
    try {
      const stats = kind === "file"
        ? (await postJson<{ stats: ProcessingStats }>("/api/process", { file_path: value })).stats
        : kind === "directory"
          ? (await postJson<{ data: ProcessingStats }>("/api/import/scan", { scan_dir: value })).data
          : (await requestJson<{ data: ProcessingStats }>("/api/pipeline/run?resume=true", { method: "POST" })).data;
      if (!stats || ![stats.scanned, stats.processed, stats.failed, stats.skipped_duplicates].every(Number.isFinite)) {
        throw new Error("后端没有返回可核对的处理结果");
      }
      setResult(stats);
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      setBusy(null);
    }
  }

  async function control(command: Control) {
    if (controlBusy) return;
    setControlBusy(command);
    setFailure("");
    statusRevision.current++;
    try {
      const { data } = await requestJson<{ data: PipelineStatus }>("/api/pipeline/" + command, { method: "POST" });
      if (!data || !stateLabels[data.state]) throw new Error("后端未确认任务状态");
      setStatus(data);
    } catch (error) {
      setFailure(errorText(error));
    } finally {
      // Do not let an older poll overwrite a newer command acknowledgment.
      statusRevision.current++;
      setControlBusy(null);
    }
  }

  const active = state !== undefined && state !== "idle";
  const progress = status?.progress;
  const total = progress?.total ?? 0;
  const completed = progress?.completed ?? 0;
  const failed = progress?.failed ?? 0;
  const pending = progress?.pending ?? Math.max(0, total - completed - failed);
  const percent = total ? Math.min(100, Math.round((completed + failed) / total * 100)) : 0;

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      <header>
        <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">文献处理流水线</h1>
        <p className="text-sm text-[#424844]">输入运行 SmartLit 的电脑上的文件或目录路径。此页面不接收浏览器上传。</p>
      </header>
      {failure && <p role="alert" className={card + " text-sm text-[#ba1a1a]"}>{failure}</p>}
      {(busy || result) && (
        <p role="status" className={card + " text-sm"}>
          {busy ? "已提交，等待后端返回处理结果。" :
            "扫描 " + result!.scanned + " 份，完成 " + result!.processed + " 份，失败 " +
            result!.failed + " 份，重复跳过 " + result!.skipped_duplicates + " 份"}
          {result?.scanned === 0 && "。没有找到可处理的文件。"}
          {!!result?.failed && "。可在书库查看失败条目。"}
        </p>
      )}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-7 flex flex-col gap-4">
          <form onSubmit={(event) => { event.preventDefault(); void submit("file"); }} className={card + " space-y-3"}>
            <h2 className="flex gap-2 items-center font-serif text-lg font-bold text-[#163328]">
              <FileText className="size-5" /> 处理单篇文献
            </h2>
            <label className="text-xs font-semibold block" htmlFor="paper-path">单篇文件路径</label>
            <input id="paper-path" required value={filePath} onChange={(event) => setFilePath(event.target.value)}
              placeholder="例如 C:/Papers/示例.pdf" className={input} />
            <button type="submit" className={action} disabled={!canStart}>处理该文件</button>
          </form>
          <form onSubmit={(event) => { event.preventDefault(); void submit("directory"); }} className={card + " space-y-3"}>
            <h2 className="flex gap-2 items-center font-serif text-lg font-bold text-[#163328]">
              <FolderOpen className="size-5" /> 批量处理目录
            </h2>
            <label className="text-xs font-semibold block" htmlFor="paper-directory">批量目录路径</label>
            <input id="paper-directory" required value={directory}
              onChange={(event) => setDirectory(event.target.value)}
              placeholder="例如 C:/Papers" className={input} />
            <p className="text-xs text-[#727974]">只填写要处理的目录。此操作是一次扫描，不会开启持续监听。</p>
            <button type="submit" className={action} disabled={!canStart}>扫描并处理目录</button>
          </form>
          <p className="text-xs text-[#424844]">解析方式和 AI 服务依后端配置。处理真实文献前，请确认是否允许内容发送给外部模型。</p>
        </div>
        <div className="lg:col-span-5 flex flex-col gap-4">
          <section className={card} aria-label="处理状态">
            <h2 className="flex gap-2 items-center font-serif text-lg font-bold text-[#163328]">
              <Cpu className="size-5" /> 处理状态
            </h2>
            <p aria-live="polite" className="text-sm mt-3">
              {active ? stateLabels[state] : busy ? "等待处理结果" : state ? stateLabels[state] : "尚未收到后端状态"}
            </p>
            {active && status?.current_file && (
              <p className="text-xs font-mono break-all mt-2">{status.current_file}</p>
            )}
            {active && progress?.current_stage && <p className="text-xs mt-1">
              {stages[progress.current_stage] ?? progress.current_stage}
            </p>}
            {total > 0 && <div className="space-y-3 mt-3">
              <div className="flex justify-between text-xs">
                <span>已完成 {completed} / {total}</span>
                <span>{percent}% 已处理</span>
              </div>
              <div className="w-full bg-[#ebefeb] h-3 rounded-full overflow-hidden p-[2px]"
                role="progressbar" aria-label="当前批次处理进度" aria-valuenow={percent}>
                <div className="h-full bg-[#163328] rounded-full" style={{ width: percent + "%" }} />
              </div>
              <div className="grid grid-cols-3 gap-2 border-t border-[#ebefeb] pt-2 text-center text-xs">
                <span><strong className="block text-lg">{completed}</strong>已完成</span>
                <span><strong className="block text-lg">{pending}</strong>待处理</span>
                <span className="text-[#ba1a1a]"><strong className="block text-lg">{failed}</strong>失败</span>
              </div>
            </div>}
            <div className="flex flex-wrap gap-2 mt-4 pt-3 border-t border-[#ebefeb]" aria-label="处理控制">
              <button type="button" className={action + " flex items-center gap-1"} disabled={controlBusy !== null || state !== "running"}
                onClick={() => void control("pause")}>
                <Pause className="size-3.5" /> 暂停分析
              </button>
              <button type="button" className={action + " flex items-center gap-1"} disabled={controlBusy !== null || (state !== "pausing" && state !== "paused")}
                onClick={() => void control("resume")}>
                <Play className="size-3.5" /> 恢复分析
              </button>
              <button type="button" className={action + " flex items-center gap-1"} disabled={controlBusy !== null || !active || state === "stopping"}
                onClick={() => void control("stop")}>
                <Square className="size-3.5" /> 停止分析
              </button>
              {state === "idle" && pending > 0 && (
                <button type="button" className={action} disabled={!canStart} onClick={() => void submit("pending")}>
                  继续待处理
                </button>
              )}
            </div>
            <p className="text-xs mt-2 text-[#727974]">暂停或停止时，正在处理的文献会先完成。停止后，未开始的文献仍可继续处理。</p>
          </section>
          <section className="bg-[#181d1a] text-[#c1c8c3] rounded-2xl p-4 shadow-academic" aria-label="后端日志">
            <h2 className="text-xs font-semibold text-[#a4d0bc] mb-2">后端日志</h2>
            {logs.length ? <ul className="max-h-52 overflow-y-auto space-y-1 font-mono text-xs">
              {logs.map((line, index) => <li key={index} className="break-all">{line}</li>)}
            </ul> : <p className="text-xs">暂无后端日志。</p>}
          </section>
        </div>
      </div>
    </div>
  );
}
