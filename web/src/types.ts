/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

export interface AcademicRecord {
  file_id: string;
  title: string;
  authors: string[];
  year: number;
  status: "completed" | "processing" | "failed" | "pending" | "converting" | "parsing" | "extracting" | "classifying";
  category?: string;
  error_message?: string;
  // Optional fields for extended display
  journal?: string;
  abstract?: string;
  keyFindings?: string[];
  url?: string;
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
  success?: boolean;
  data?: {
    scan?: { scan_dir?: string; watch_mode?: boolean };
    ai?: { model?: string; api_key_env?: string; api_base?: string };
    obsidian?: { vault_path?: string; output_folder?: string };
    database?: { path?: string };
    api?: { port?: number; host?: string; auth_token?: string | null };
    logging?: { level?: string };
    [key: string]: any;
  };
  // Legacy flat fields for backward compat
  scanPath?: string;
  autoClassify?: boolean;
  granularity?: string;
  aiModelName?: string;
  obsidianVault?: string;
}
