/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

export interface AcademicRecord {
  id: string;
  title: string;
  authors: string;
  year: number;
  journal: string;
  category: string;
  status: "completed" | "processing" | "failed" | "pending";
  url?: string;
  abstract: string;
  keyFindings: string[];
  relevance: number; // 0-100
  size?: string;
  errorMessage?: string;
}

export interface PipelineProgress {
  total: number;
  completed: number;
  failed: number;
  pending: number;
  current_file?: string;
  current_stage?: "ocr" | "layout_parsing" | "ai_extraction" | "indexing" | "idle";
  stage_started_at?: number;
  started_at?: number;
}

export interface QuestionHistoryItem {
  id: string;
  question: string;
  answer: string;
  confidence: number;
  timestamp: string;
  sources: {
    title: string;
    excerpt: string;
    relevance: number;
  }[];
}

export interface SynthesisOutput {
  title: string;
  content: string;
  citations: {
    index: number;
    title: string;
    authors: string;
    year: number;
  }[];
  modelUsed: string;
  tokensUsed: number;
  verified: boolean;
}

export interface SystemConfig {
  scanPath: string;
  autoClassify: boolean;
  granularity: "deep" | "standard" | "light";
  aiModelName: string;
  obsidianVault: string;
  syncedServices: {
    obsidian: boolean;
    notion: boolean;
    feishu: boolean;
    webhook: boolean;
  };
}
