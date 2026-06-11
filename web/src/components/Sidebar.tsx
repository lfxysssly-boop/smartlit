/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import { 
  Cpu, 
  Layers, 
  Sliders, 
  RefreshCw, 
  Heart,
  Settings,
  BookOpen,
  GitBranch,
  Activity,
  Tags,
  Brain
} from "lucide-react";

interface SidebarProps {
  activeTab: number;
  setActiveTab: (tab: number) => void;
}

export default function Sidebar({ activeTab, setActiveTab }: SidebarProps) {
  const navItems = [
    { id: 0, label: "文献处理", icon: Cpu, desc: "Pipeline Extractions" },
    { id: 1, label: "我的书库", icon: BookOpen, desc: "Academic Library" },
    { id: 2, label: "分类管理", icon: Tags, desc: "Smart Classification" },
    { id: 3, label: "智库问答", icon: Brain, desc: "RAG Assistant" },
    { id: 4, label: "知识合成", icon: Layers, desc: "Literature Synthesis" },
    { id: 5, label: "系统设置", icon: Settings, desc: "Preferences Config" },
    { id: 6, label: "同步数据", icon: RefreshCw, desc: "Graph Synchronization" },
    { id: 7, label: "运行状态", icon: Activity, desc: "System Diagnostics" },
  ];

  return (
    <aside className="hidden md:flex flex-col h-screen w-64 flex-shrink-0 bg-[#ebefeb] border-r border-[#c1c8c3] py-6 transition-all duration-200 z-20">
      {/* Brand Header */}
      <div className="px-6 mb-8 flex items-center gap-3">
        <div className="w-10 h-10 bg-[#163328] rounded-full flex items-center justify-center text-white text-xl shadow-sm">
          🐑
        </div>
        <div>
          <h2 className="font-serif text-xl font-bold text-[#163328] tracking-tight leading-none">
            SmartLit <span className="text-sm font-sans font-medium text-[#3d6656]">v0.0.1</span>
          </h2>
          <p className="font-sans text-[11px] text-[#424844] mt-1 font-semibold uppercase tracking-wider">
            智者学术导师版
          </p>
        </div>
      </div>

      {/* Navigation Tabs */}
      <nav className="flex-1 flex flex-col gap-1 overflow-y-auto px-2">
        {navItems.map((item) => {
          const IconComponent = item.icon;
          const isActive = activeTab === item.id;
          return (
            <button
              id={`tab-btn-${item.id}`}
              key={item.id}
              onClick={() => setActiveTab(item.id)}
              className={`group w-full pl-4 py-3 rounded-xl flex items-center gap-3 cursor-pointer text-left transition-all duration-200 ${
                isActive
                  ? "bg-[#163328] text-white font-semibold shadow-sm"
                  : "text-[#424844] hover:bg-[#dfe3e0] hover:text-[#163328]"
              }`}
            >
              <IconComponent 
                className={`w-5 h-5 transition-transform duration-200 group-hover:scale-105 ${
                  isActive ? "text-white" : "text-[#727974] group-hover:text-[#163328]"
                }`} 
              />
              <div className="flex flex-col">
                <span className="font-sans text-[14px] leading-tight">{item.label}</span>
                <span className={`font-sans text-[10px] uppercase font-medium tracking-wider opacity-70 ${
                  isActive ? "text-[#99b9a9]" : "text-[#727974]"
                }`}>
                  {item.desc}
                </span>
              </div>
            </button>
          );
        })}
      </nav>

      {/* Decorative Brand Watermark */}
      <div className="px-6 mt-auto pt-6 border-t border-[#c1c8c3]/60">
        <div className="bg-[#f1f5f1] border border-[#c1c8c3]/40 rounded-xl p-3 text-center">
          <p className="font-serif text-xs text-[#163328] italic">"Documenting Insights,</p>
          <p className="font-serif text-xs text-[#163328] italic">Synthesizing Truth."</p>
        </div>
      </div>
    </aside>
  );
}
