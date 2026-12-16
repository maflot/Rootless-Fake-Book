export interface ChordTrack {
  label: string;
  is_alternate: boolean;
  sections: Array<{
    section: string;
    bars: string[];
  }>;
}

export interface VoicingMeasure {
  section: string;
  notes: string;
  cue: string;
}

export interface ViewInfo {
  index: number;
  title: string;
  short_title: string;
  subtitle: string;
  composer: string;
  key: string;
  time_signature: string;
  tempo: string;
  rehearsal_marks: string[];
  chord_tracks: ChordTrack[];
  voicings: VoicingMeasure[];
  practice_notes: string[];
  page_numbers: number[];
  estimated_pages: number;
}

export interface PieceSummary {
  id: string;
  title: string;
  subtitle: string;
  composer: string;
  chapter: string;
  chapter_label: string;
  source_type: "lilypond" | "pdf";
  key: string;
  time_signature: string;
  tempo: string;
  view_count: number;
  views: string[];
  has_fallback_pdf: boolean;
  has_annotation: boolean;
  relative_path: string;
}

export interface PieceDetail extends PieceSummary {
  views_detail?: ViewInfo[];
  views: never;
}

export interface PieceFullDetail {
  id: string;
  title: string;
  subtitle: string;
  composer: string;
  chapter: string;
  chapter_label: string;
  source_type: "lilypond" | "pdf";
  key: string;
  time_signature: string;
  tempo: string;
  views: ViewInfo[];
  annotation_text: string;
  has_fallback_pdf: boolean;
  relative_path: string;
  rendered_pages: number[];
  render_sha256: string;
}

export interface ChapterGroup {
  id: string;
  label: string;
  pieces: PieceSummary[];
}

export interface CatalogResponse {
  chapters: ChapterGroup[];
  pieces: PieceSummary[];
  total_pieces: number;
}

export interface RenderResult {
  piece_id: string;
  sha256: string;
  cached: boolean;
  page_count: number;
  page_urls: string[];
  bookpart_pages: number[][];
  views: ViewInfo[];
  regions_url?: string;
}

export interface BarRegion {
  bar: number;
  section: string;
  chords: string;
  bbox: [number, number, number, number];
}

export interface SystemRegion {
  index: number;
  section: string;
  has_mark?: boolean;
  bbox: [number, number, number, number];
  bars: BarRegion[];
}

export interface PageRegions {
  page: number;
  view_index: number;
  systems: SystemRegion[];
}

export interface RegionsDocument {
  pages: PageRegions[];
}

export interface ScoreSelection {
  id?: string;
  piece_id: string | null;
  generated_sheet_id: string | null;
  piece_title?: string;
  view_index: number;
  view_title: string;
  page: number;
  bar_start: number | null;
  bar_end: number | null;
  section: string;
  bbox: [number, number, number, number] | null;
  label?: string;
}

export type ContextMode = "off" | "chords" | "full";
export type ResponseStyle = "brief" | "detailed" | "spoken";

export interface GeneratedSheetInfo {
  sheet_id: string;
  title: string;
  subtitle: string;
  base_piece_id: string | null;
  open_in_pane: number;
  created_at: string;
  pages: number;
  urls: string[];
  saved_to: string | null;
  regions_url?: string;
  source_image_url?: string;
  chapter?: string;
  version?: number;
  warnings?: string[];
}

export interface ChatMessage {
  id: string;
  role: "user" | "assistant";
  content: string;
  sheetCards?: GeneratedSheetInfo[];
  selections?: ScoreSelection[];
}

export interface ProviderHealth {
  available: boolean;
  status: string;
  detail: string;
}

export interface ModelInfo {
  id: string;
  label: string;
}

export interface ProviderEntry {
  id: "agy" | "oauthpy" | "openai_compat" | string;
  label: string;
  active: boolean;
  health: ProviderHealth;
  current_model: string;
  current_agent: string;
  supported_agents: string[];
  models: ModelInfo[];
  config: Record<string, unknown>;
}

export interface ProvidersResponse {
  active_provider: string;
  providers: ProviderEntry[];
}

export interface VoiceCapabilities {
  voice_enabled: boolean;
  providers_supported: string[];
  requires_secure_context: boolean;
  message: string;
}

export interface VoiceInputAdapter {
  isSupported: boolean;
  isRecording: boolean;
  startRecording: () => Promise<void>;
  stopRecording: () => Promise<string>;
}
