/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { useState } from "react";
import { CloudSync, RefreshCw, Radio, Link2, CheckCircle2, AlertTriangle, Play, HelpCircle } from "lucide-react";
import { useToast } from "./Toast";

export default function SyncManager() {
  const { addToast } = useToast();
  const [obsidianStatus, setObsidianStatus] = useState<"idle" | "testing" | "success" | "error">("idle");
  const [notionStatus, setNotionStatus] = useState<"idle" | "testing" | "success" | "error">("idle");
  const [feishuStatus, setFeishuStatus] = useState<"idle" | "testing" | "success" | "error">("idle");
  
  const [notionToken, setNotionToken] = useState("secret_pt9X78QnS0Mdjm03LpOp...");
  const [feishuAppId, setFeishuAppId] = useState("cli_a189f7db38ff02a9");

  const [graphBuilding, setGraphBuilding] = useState(false);
  const [graphResult, setGraphResult] = useState("");

  const testPing = async (target: "obsidian" | "notion" | "feishu") => {
    if (target === "obsidian") setObsidianStatus("testing");
    if (target === "notion") setNotionStatus("testing");
    if (target === "feishu") setFeishuStatus("testing");

    try {
      const res = await fetch("/api/sync/test", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target })
      });
      const data = await res.json();
      
      setTimeout(() => {
        if (data.status === "ok") {
          if (target === "obsidian") setObsidianStatus("success");
          if (target === "notion") setNotionStatus("success");
          if (target === "feishu") setFeishuStatus("success");
        } else {
          if (target === "obsidian") setObsidianStatus("error");
          if (target === "notion") setNotionStatus("error");
          if (target === "feishu") setFeishuStatus("error");
        }
      }, 1000);
    } catch (e) {
      if (target === "obsidian") setObsidianStatus("error");
      if (target === "notion") setNotionStatus("error");
      if (target === "feishu") setFeishuStatus("error");
    }
  };

  const handleBuildGraph = async () => {
    setGraphBuilding(true);
    setGraphResult("");
    try {
      const res = await fetch("/api/obsidian/build-graph", { method: "POST" });
      const data = await res.json();
      if (data.success) {
        const details = data.data;
        const summary = Object.entries(details).map(([k, v]) => `${k}: ${Array.isArray(v) ? v.length : v}`).join(", ");
        setGraphResult(`知识图谱构建完成。${summary}`);
      } else {
        setGraphResult("构建失败：" + (data.detail || "未知错误"));
      }
    } catch (e) {
      setGraphResult("网络错误，请检查后端服务。");
    } finally {
      setGraphBuilding(false);
    }
  };

  return (
    <div className="flex flex-col gap-6 w-full max-w-5xl mx-auto py-2">
      {/* Page Title */}
      <div>
        <h1 className="font-serif text-3xl font-bold text-[#163328] mb-1">多源云端与双链知识同步</h1>
        <p className="font-sans text-sm text-[#424844]">
          通过本地 Obsidian 双链图谱、Notion 会员卡片或者是飞书在线电子表，保持学术研究论点与外置数据库一致。
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
        
        {/* Sync targets cards (8 columns) */}
        <div className="lg:col-span-8 flex flex-col gap-5">
          
          {/* Obsidian Vault */}
          <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="flex gap-4 items-start">
              <div className="w-12 h-12 bg-purple-50 rounded-xl flex items-center justify-center text-purple-700 shrink-0 shadow-sm font-bold border border-purple-200">
                Ob
              </div>
              <div className="space-y-1 font-sans">
                <h3 className="text-sm font-bold text-[#163328] flex items-center gap-2">
                  Obsidian 本地双链库同步
                  <span className="bg-purple-100 text-purple-800 text-[10px] font-bold px-2 py-0.5 rounded">LOCAL</span>
                </h3>
                <p className="text-xs text-[#727974] leading-relaxed max-w-md">
                  自动将提取出的学术事实输出为标准 Obsidian Markdown 双链文章，并连接学术观点构成学术实体网络。
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <span className={`text-[10px] uppercase font-bold tracking-wider px-2.5 py-1 rounded-full ${
                obsidianStatus === "success" 
                  ? "bg-[#c9ead9] text-[#163328]" 
                  : obsidianStatus === "error" 
                  ? "bg-[#ffdad6] text-[#ba1a1a]" 
                  : "bg-[#ebefeb] text-[#727974]"
              }`}>
                {obsidianStatus === "success" ? "✓ 端口连通" : obsidianStatus === "error" ? "❌ 拒绝连接" : "未测试"}
              </span>
              <button
                onClick={() => testPing("obsidian")}
                disabled={obsidianStatus === "testing"}
                className="bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl px-4 py-2 font-sans text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {obsidianStatus === "testing" ? "测试中..." : "测试 ping 通"}
              </button>
            </div>
          </div>

          {/* Notion Integration */}
          <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="flex gap-4 items-start">
              <div className="w-12 h-12 bg-neutral-50 rounded-xl flex items-center justify-center text-neutral-900 shrink-0 shadow-sm font-bold border border-neutral-200">
                N
              </div>
              <div className="space-y-1.5 font-sans flex-grow">
                <h3 className="text-sm font-bold text-[#163328] flex items-center gap-2">
                  Notion 智能卡片数据库 
                  <span className="bg-neutral-100 text-neutral-800 text-[10px] font-bold px-2 py-0.5 rounded">CLOUD API</span>
                </h3>
                <div className="flex items-center gap-2 max-w-md">
                  <span className="text-[10px] text-[#727974] shrink-0 font-bold uppercase">接入 Token:</span>
                  <input
                    type="password"
                    value={notionToken}
                    onChange={(e) => setNotionToken(e.target.value)}
                    className="flex-grow bg-[#f1f5f1] border border-[#c1c8c3] rounded px-2 py-0.5 font-mono text-[11px] text-[#181d1a]"
                  />
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <span className={`text-[10px] uppercase font-bold tracking-wider px-2.5 py-1 rounded-full ${
                notionStatus === "success" 
                  ? "bg-[#c9ead9] text-[#163328]" 
                  : notionStatus === "error" 
                  ? "bg-[#ffdad6] text-[#ba1a1a]" 
                  : "bg-[#ebefeb] text-[#727974]"
              }`}>
                {notionStatus === "success" ? "✓ 认证成功" : notionStatus === "error" ? "❌ 密钥有误" : "未测试"}
              </span>
              <button
                onClick={() => testPing("notion")}
                disabled={notionStatus === "testing"}
                className="bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl px-4 py-2 font-sans text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {notionStatus === "testing" ? "测试中..." : "测试 ping 通"}
              </button>
            </div>
          </div>

          {/* Feishu syncer */}
          <div className="bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col md:flex-row md:items-center justify-between gap-4">
            <div className="flex gap-4 items-start">
              <div className="w-12 h-12 bg-blue-50 bg-opacity-70 rounded-xl flex items-center justify-center text-blue-600 shrink-0 shadow-sm font-bold border border-blue-200">
                飞
              </div>
              <div className="space-y-1.5 font-sans flex-grow">
                <h3 className="text-sm font-bold text-[#163328] flex items-center gap-2">
                  飞书多维数据表 (Feishu Bitable API)
                  <span className="bg-blue-100 text-blue-800 text-[10px] font-bold px-2 py-0.5 rounded">ENTERPRISE</span>
                </h3>
                <div className="flex items-center gap-2 max-w-md">
                  <span className="text-[10px] text-[#727974] shrink-0 font-bold uppercase">飞书 AppID:</span>
                  <input
                    type="text"
                    value={feishuAppId}
                    onChange={(e) => setFeishuAppId(e.target.value)}
                    className="flex-grow bg-[#f1f5f1] border border-[#c1c8c3] rounded px-2 py-0.5 font-mono text-[11px] text-[#181d1a]"
                  />
                </div>
              </div>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <span className={`text-[10px] uppercase font-bold tracking-wider px-2.5 py-1 rounded-full ${
                feishuStatus === "success" 
                  ? "bg-[#c9ead9] text-[#163328]" 
                  : feishuStatus === "error" 
                  ? "bg-[#ffdad6] text-[#ba1a1a]" 
                  : "bg-[#ebefeb] text-[#727974]"
              }`}>
                {feishuStatus === "success" ? "✓ 认证成功" : feishuStatus === "error" ? "❌ 授权超时" : "未测试"}
              </span>
              <button
                onClick={() => testPing("feishu")}
                disabled={feishuStatus === "testing"}
                className="bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl px-4 py-2 font-sans text-xs font-semibold cursor-pointer disabled:opacity-50"
              >
                {feishuStatus === "testing" ? "测试中..." : "测试 ping 通"}
              </button>
            </div>
          </div>

        </div>

        {/* Right column (4 columns) - Graph generator trigger with feedback */}
        <aside className="lg:col-span-4 bg-white border border-[#c1c8c3]/40 rounded-2xl p-5 shadow-academic flex flex-col gap-4">
          <div className="flex items-center gap-2 border-b border-[#dfe3e0] pb-2">
            <Radio className="w-5 h-5 text-[#163328]" />
            <h3 className="font-serif text-[#163328] font-bold text-md">学术研究关联图生成器</h3>
          </div>

          <p className="font-sans text-xs text-[#424844] leading-relaxed">
            此引擎扫描当前的文献元数据和结论实体，提炼出论文中提及的 [Causal relationships] （因果关联），在本地 Obsidian 环境下构建并绑定可视化的学术脑图。
          </p>

          <button
            onClick={handleBuildGraph}
            disabled={graphBuilding}
            className="w-full bg-[#163328] hover:bg-[#2d4a3e] text-white rounded-xl py-2.5 font-sans text-xs font-semibold cursor-pointer shadow-sm flex items-center justify-center gap-1.5 transition-colors disabled:opacity-50"
          >
            <Link2 className="w-4 h-4" />
            {graphBuilding ? "学术观点交叉溯源中..." : "极速构建多文献关联双链"}
          </button>

          {graphResult && (
            <div className="bg-[#f0f9f4] border border-[#bdead5] p-4 rounded-xl text-[#254e3f] font-sans text-xs leading-relaxed animate-in fade-in duration-200">
              <p>{graphResult}</p>
            </div>
          )}
        </aside>

      </div>
    </div>
  );
}
