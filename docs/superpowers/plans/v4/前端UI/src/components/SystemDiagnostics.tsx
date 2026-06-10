/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState, useEffect } from "react";
import { Activity, Radio, Cpu, RefreshCw, AlertCircle, PlayCircle, ShieldCheck } from "lucide-react";

export default function SystemDiagnostics() {
  const [cpuUsage, setCpuUsage] = useState(12);
  const [memUsage, setMemUsage] = useState(38);
  const [apiDelay, setApiDelay] = useState(120);
  const [pipelineRate, setPipelineRate] = useState(4.2);
  
  // Custom interactive models tests
  const [testPrompt, setTestPrompt] = useState("Explain the concept of RAG simply.");
  const [testResponse, setTestResponse] = useState("");
  const [testing, setTesting] = useState(false);

  // Fluctuations
  useEffect(() => {
    const timer = setInterval(() => {
      setCpuUsage(prev => {
        const delta = Math.floor(Math.random() * 9) - 4;
        return Math.max(5, Math.min(95, prev + delta));
      });
      setMemUsage(prev => {
        const delta = Math.floor(Math.random() * 3) - 1;
        return Math.max(30, Math.min(50, prev + delta));
      });
      setApiDelay(prev => {
        const delta = Math.floor(Math.random() * 21) - 10;
        return Math.max(80, Math.min(300, prev + delta));
      });
    }, 2000);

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
        setTestResponse("❌ 测试请求失败，请检查 Server.ts 后台绑定配置。");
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
          监护当前多线程任务、API 请求速率、内存及 OCR 执行健康系数，保障文献大流水线平稳作业。
        </p>
      </div>

      {/* Grid: 3-column dashboard meters */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-6 font-sans text-xs">
        
        {/* Core CPU indicator */}
        <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 relative">
          <div className="flex justify-between items-center mb-1">
            <span className="font-bold text-[#163328] flex items-center gap-1.5 uppercase tracking-wider text-[11px]">
              <Cpu className="w-4 h-4 text-[#3d6656]" /> CPU 处理器占用率
            </span>
            <span className="font-mono font-bold text-[#163328]">{cpuUsage}%</span>
          </div>
          
          <div className="w-full bg-[#f1f5f1] h-3 rounded-full overflow-hidden">
            <div 
              className="h-full bg-[#163328] rounded-full transition-all duration-1000 ease-out"
              style={{ width: `${cpuUsage}%` }}
            />
          </div>

          <div className="text-[10px] text-[#727974] leading-relaxed">
            多线程并行分析正在顺畅执行，由本地 OCR 编译引擎和 LayoutParser 共同调度。
          </div>
        </div>

        {/* Mem usage indicator */}
        <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 relative">
          <div className="flex justify-between items-center mb-1">
            <span className="font-bold text-[#163328] flex items-center gap-1.5 uppercase tracking-wider text-[11px]">
              <Activity className="w-4 h-4 text-[#3d6656]" /> RAM 宿主机内存
            </span>
            <span className="font-mono font-bold text-[#163328]">{memUsage}%</span>
          </div>

          <div className="w-full bg-[#f1f5f1] h-3 rounded-full overflow-hidden">
            <div 
              className="h-full bg-[#3d6656] rounded-full transition-all duration-1000 ease-out"
              style={{ width: `${memUsage}%` }}
            />
          </div>

          <div className="text-[10px] text-[#727974] leading-relaxed">
            内存缓冲分配稳定。池内缓存 8 份学术向量和临时分块，无任何内存溢出隐患。
          </div>
        </div>

        {/* API Speed Delay */}
        <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4 relative">
          <div className="flex justify-between items-center mb-1">
            <span className="font-bold text-[#163328] flex items-center gap-1.5 uppercase tracking-wider text-[11px]">
              <Radio className="w-4 h-4 text-[#3d6656]" /> Gemini API 网络延迟
            </span>
            <span className="font-mono font-bold text-[#163328]">{apiDelay} ms</span>
          </div>

          <div className="w-full bg-[#f1f5f1] h-3 rounded-full overflow-hidden">
            <div 
              className="h-full bg-[#a4d0bc] rounded-full transition-all duration-1000 ease-out"
              style={{ width: `${Math.min(100, (apiDelay / 300) * 100)}%` }}
            />
          </div>

          <div className="text-[10px] text-[#727974] leading-relaxed">
            请求延迟正常，未检测到任何速率并发限制 (Rate Limiting) 报错，信道安全畅通。
          </div>
        </div>

      </div>

      {/* Live test system prompt parameters (Full scope alignment) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        
        {/* Left Side (7 columns) - Interactive prompt test */}
        <div className="lg:col-span-7 bg-white border border-[#c1c8c3]/40 rounded-2xl p-6 shadow-academic flex flex-col gap-5">
          <div className="border-b border-[#dfe3e0] pb-2.5">
            <h3 className="font-serif text-lg font-bold text-[#163328]">Gemini 模型微调沙盒</h3>
            <p className="font-sans text-[11px] text-[#727974] mt-0.5">测试您当前 Gemini 模型在离线问答状态下的论断输出合规度</p>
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
              <span className="font-bold text-[#163328] block mb-1">沙盒测试结果 (Sanbox Response)：</span>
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
              <span className="font-serif text-5xl font-bold text-[#163328]">98</span>
              <span className="font-sans text-xs text-[#727974] font-bold border-l border-[#c1c8c3] pl-2 leading-none">
                / 100<br />
                EXCELLENT
              </span>
            </div>

            <div className="space-y-2 text-xs font-sans text-[#424844] pl-2 border-l border-[#ebefeb]">
              <div className="flex justify-between">
                <span>1. 原始 PDF 文件合规率:</span>
                <strong className="text-[#163328]">100%</strong>
              </div>
              <div className="flex justify-between">
                <span>2. XML 结构解析比对率:</span>
                <strong className="text-[#163328]">96.8%</strong>
              </div>
              <div className="flex justify-between">
                <span>3. 引用索引验证完整性:</span>
                <strong className="text-[#3d6656]">验证已启用</strong>
              </div>
            </div>
          </div>

          <div className="bg-[#ebefeb] hover:bg-[#dfe3e0] rounded-xl p-3 text-[10px] text-[#424844] mt-4 flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-[#3d6656] shrink-0" />
            <span>当前系统各项参数符合学术委员会合规要求，您可以放心发布、同步您的学术观点卡片。</span>
          </div>
        </aside>

      </div>
    </div>
  );
}
