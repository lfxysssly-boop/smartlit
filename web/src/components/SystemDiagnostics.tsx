/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect } from "react";
import { Activity, Radio, Cpu, RefreshCw, AlertCircle, PlayCircle, ShieldCheck, Clock, Zap } from "lucide-react";

export default function SystemDiagnostics() {
  // Real health data from /api/health
  const [healthVersion, setHealthVersion] = useState("--");
  const [healthUptime, setHealthUptime] = useState("--");
  const [apiLatency, setApiLatency] = useState<number | null>(null);
  const [healthStatus, setHealthStatus] = useState<"ok" | "error" | "loading">("loading");

  // Real stats from /api/stats
  const [stats, setStats] = useState<any>(null);

  // Custom interactive models tests
  const [testPrompt, setTestPrompt] = useState("Explain the concept of RAG simply.");
  const [testResponse, setTestResponse] = useState("");
  const [testing, setTesting] = useState(false);

  // Fetch real health data and stats
  useEffect(() => {
    const fetchHealthAndStats = async () => {
      // Measure actual API latency via /api/health
      const start = performance.now();
      try {
        const res = await fetch("/api/health");
        const elapsed = performance.now() - start;
        setApiLatency(Math.round(elapsed));
        const data = await res.json();
        if (data.success || res.ok) {
          setHealthStatus("ok");
          const info = data.data ?? data;
          setHealthVersion(info.version || "0.0.1");
          setHealthUptime(info.uptime || "运行中");
        } else {
          setHealthStatus("error");
        }
      } catch (e) {
        setHealthStatus("error");
        setApiLatency(null);
      }

      // Fetch real statistics
      try {
        const res = await fetch("/api/stats");
        const data = await res.json();
        if (data.success) {
          setStats(data.data);
        }
      } catch (e) {
        // silent fail
      }
    };

    fetchHealthAndStats();
    const timer = setInterval(fetchHealthAndStats, 30000);
    return () => clearInterval(timer);
  }, []);

  const triggerModelTest = async (e: React.FormEvent) => {
    e.preventDefault();
    setTesting(true);
    setTestResponse("");
    try {
      const res = await fetch("/api/rag/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ question: testPrompt, top_k: 1 })
      });
      const data = await res.json();
      if (data.success) {
        setTestResponse(data.data.answer);
      } else {
        setTestResponse("❌ 测试请求失败，请检查后台服务配置。");
      }
    } catch (e) {
      setTestResponse("❌ 无法连接到服务，请确认 API Key 并重连端口。");
    } finally {
      setTesting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      {/* Page Title */}
      <div>
        <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">系统诊断与性能探针</h1>
        <p className="font-sans text-sm text-[#424844]">
          实时监控后端健康状态、API 响应延迟及文献处理统计，保障流水线平稳运行。
        </p>
      </div>

      {/* Grid: 3-column dashboard meters */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 font-sans text-xs">

        {/* System Health Status */}
        <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 relative">
          <div className="flex justify-between items-center mb-1">
            <span className="font-bold text-[#163328] flex items-center gap-1.5 uppercase tracking-wider text-[11px]">
              <Cpu className="w-4 h-4 text-[#3d6656]" /> 系统运行状态
            </span>
            <span className={`font-mono font-bold text-[11px] px-2 py-0.5 rounded-full ${
              healthStatus === "ok" ? "bg-[#c9ead9] text-[#163328]" : healthStatus === "error" ? "bg-[#ffdad6] text-[#ba1a1a]" : "bg-[#ebefeb] text-[#727974]"
            }`}>
              {healthStatus === "ok" ? "正常" : healthStatus === "error" ? "异常" : "检测中"}
            </span>
          </div>

          <div className="space-y-2 text-[11px]">
            <div className="flex justify-between items-center">
              <span className="text-[#727974] flex items-center gap-1"><Clock className="w-3 h-3" /> 版本</span>
              <strong className="text-[#163328] font-mono">{healthVersion}</strong>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-[#727974] flex items-center gap-1"><Activity className="w-3 h-3" /> 运行时间</span>
              <strong className="text-[#163328] font-mono">{healthUptime}</strong>
            </div>
          </div>

          <div className="text-[10px] text-[#727974] leading-relaxed">
            数据来自 GET /api/health 接口，每 30 秒自动刷新。
          </div>
        </div>

        {/* Literature Stats */}
        <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 relative">
          <div className="flex justify-between items-center mb-1">
            <span className="font-bold text-[#163328] flex items-center gap-1.5 uppercase tracking-wider text-[11px]">
              <Activity className="w-4 h-4 text-[#3d6656]" /> 文献处理统计
            </span>
            <span className="font-mono font-bold text-[#163328]">
              {stats ? `${stats.completed ?? 0}/${stats.total ?? 0}` : "--"}
            </span>
          </div>

          <div className="space-y-2 text-[11px]">
            <div className="flex justify-between items-center">
              <span className="text-[#727974]">已完成</span>
              <strong className="text-[#163328]">{stats?.completed ?? "--"}</strong>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-[#727974]">待处理</span>
              <strong className="text-[#163328]">{stats?.pending ?? "--"}</strong>
            </div>
            <div className="flex justify-between items-center">
              <span className="text-[#727974]">失败</span>
              <strong className="text-[#ba1a1a]">{stats?.failed ?? "--"}</strong>
            </div>
          </div>

          <div className="text-[10px] text-[#727974] leading-relaxed">
            数据来自 GET /api/stats 接口，反映文献库真实处理进度。
          </div>
        </div>

        {/* API Latency (measured) */}
        <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 relative">
          <div className="flex justify-between items-center mb-1">
            <span className="font-bold text-[#163328] flex items-center gap-1.5 uppercase tracking-wider text-[11px]">
              <Zap className="w-4 h-4 text-[#3d6656]" /> API 响应延迟
            </span>
            <span className="font-mono font-bold text-[#163328]">
              {apiLatency !== null ? `${apiLatency} ms` : "-- ms"}
            </span>
          </div>

          <div className="w-full bg-[#f1f5f1] h-3 rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-1000 ease-out ${
                apiLatency !== null && apiLatency < 500 ? "bg-[#3d6656]" : apiLatency !== null && apiLatency < 1000 ? "bg-[#a4d0bc]" : "bg-[#ba1a1a]"
              }`}
              style={{ width: apiLatency !== null ? `${Math.min(100, (apiLatency / 2000) * 100)}%` : "0%" }}
            />
          </div>

          <div className="text-[10px] text-[#727974] leading-relaxed">
            通过 performance.now() 测量 GET /api/health 的实际往返延迟，非模拟数据。
          </div>
        </div>

      </div>

      {/* Live test system prompt parameters (Full scope alignment) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">

        {/* Left Side (7 columns) - Interactive prompt test */}
        <div className="lg:col-span-7 bg-white border border-[#c1c8c3]/40 rounded-2xl p-6 shadow-academic flex flex-col gap-5">
          <div className="border-b border-[#dfe3e0] pb-2.5">
            <h3 className="font-serif text-lg font-bold text-[#163328]">AI 模型沙盒测试</h3>
            <p className="font-sans text-[11px] text-[#727974] mt-0.5">测试当前 AI 模型在问答状态下的响应质量</p>
          </div>

          <form onSubmit={triggerModelTest} className="space-y-4 font-sans text-xs">
            <div>
              <label className="block text-[#424844] font-semibold mb-1">测试 Prompt / 问题</label>
              <textarea
                rows={3}
                required
                value={testPrompt}
                onChange={(e) => setTestPrompt(e.target.value)}
                placeholder="在此键入想要检验的指令..."
                className="w-full bg-[#f1f5f1] border border-[#c1c8c3] rounded-xl px-3 py-2 focus:ring-1 focus:ring-[#163328] focus:outline-none"
              />
            </div>

            <button
              type="submit"
              disabled={testing}
              className="bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl px-5 py-2 flex items-center gap-1.5 font-sans text-xs font-semibold cursor-pointer disabled:opacity-50"
            >
              <PlayCircle className="w-4 h-4" />
              {testing ? "模型推理对齐中..." : "触发测试响应"}
            </button>
          </form>

          {testResponse && (
            <div className="bg-[#f1f5f1] border border-[#c1c8c3]/40 rounded-xl p-4 font-sans text-xs leading-relaxed max-h-48 overflow-y-auto">
              <span className="font-bold text-[#163328] block mb-1">沙盒测试结果 (Sandbox Response)：</span>
              <p className="text-[#424844]">{testResponse}</p>
            </div>
          )}
        </div>

        {/* Right Side (5 columns) - Health Score cards */}
        <aside className="lg:col-span-5 bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 justify-between h-full">
          <div>
            <div className="flex items-center gap-2 border-b border-[#dfe3e0] pb-2.5 mb-4">
              <ShieldCheck className="w-5 h-5 text-[#3d6656]" />
              <h3 className="font-serif text-[#163328] font-bold text-md">学术安全健康系数</h3>
            </div>

            <div className="flex items-end gap-2.5 mb-4 justify-center">
              <span className="font-serif text-5xl font-bold text-[#163328]">
                {stats ? Math.round(((stats.completed ?? 0) / Math.max(stats.total ?? 1, 1)) * 100) : "--"}
              </span>
              <span className="font-sans text-xs text-[#727974] font-bold border-l border-[#c1c8c3] pl-2 leading-none">
                / 100<br />
                {stats && stats.total > 0 ? (stats.completed / stats.total >= 0.9 ? "EXCELLENT" : stats.completed / stats.total >= 0.7 ? "GOOD" : "IN PROGRESS") : "LOADING"}
              </span>
            </div>

            <div className="space-y-2 text-xs font-sans text-[#424844] pl-2 border-l border-[#ebefeb]">
              <div className="flex justify-between">
                <span>1. 已完成文献处理:</span>
                <strong className="text-[#163328]">{stats?.completed ?? "--"} 篇</strong>
              </div>
              <div className="flex justify-between">
                <span>2. 待处理队列:</span>
                <strong className="text-[#163328]">{stats?.pending ?? "--"} 篇</strong>
              </div>
              <div className="flex justify-between">
                <span>3. 处理失败:</span>
                <strong className="text-[#ba1a1a]">{stats?.failed ?? "--"} 篇</strong>
              </div>
            </div>
          </div>

          <div className="bg-[#ebefeb] hover:bg-[#dfe3e0] rounded-xl p-3 text-[10px] text-[#424844] mt-4 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-[#3d6656] shrink-0" />
            <span>健康系数基于 GET /api/stats 真实数据计算，非模拟值。</span>
          </div>
        </aside>

      </div>
    </div>
  );
}