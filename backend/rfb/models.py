"""Pydantic models for Rootless Fake Book API and internal data structures."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


class ChordTrack(BaseModel):
    """A chord progression block parsed from a ``\\chordmode`` voice."""

    label: str = "Main Chords"
    is_alternate: bool = False
    sections: list[dict[str, Any]] = Field(default_factory=list)


class VoicingMeasure(BaseModel):
    """A notated voicing stack and optional voice-leading cue."""

    section: str = ""
    notes: str
    cue: str = ""


class ViewInfo(BaseModel):
    """A logical view corresponding to a ``\\bookpart`` (or PDF page)."""

    index: int
    title: str
    short_title: str
    subtitle: str = ""
    composer: str = ""
    key: str = ""
    time_signature: str = ""
    tempo: str = ""
    rehearsal_marks: list[str] = Field(default_factory=list)
    chord_tracks: list[ChordTrack] = Field(default_factory=list)
    voicings: list[VoicingMeasure] = Field(default_factory=list)
    practice_notes: list[str] = Field(default_factory=list)
    page_numbers: list[int] = Field(default_factory=list)
    estimated_pages: int = 1


class PieceSummary(BaseModel):
    """Catalog summary entry for a song, practice sheet, or PDF."""

    id: str
    title: str
    subtitle: str = ""
    composer: str = ""
    chapter: str
    chapter_label: str
    source_type: Literal["lilypond", "pdf"]
    key: str = ""
    time_signature: str = ""
    tempo: str = ""
    view_count: int = 1
    views: list[str] = Field(default_factory=list)
    has_fallback_pdf: bool = False
    has_annotation: bool = False
    relative_path: str


class PieceDetail(BaseModel):
    """Full parsed piece metadata, views, notes, and render state."""

    id: str
    title: str
    subtitle: str = ""
    composer: str = ""
    chapter: str
    chapter_label: str
    source_type: Literal["lilypond", "pdf"]
    key: str = ""
    time_signature: str = ""
    tempo: str = ""
    views: list[ViewInfo] = Field(default_factory=list)
    annotation_text: str = ""
    has_fallback_pdf: bool = False
    relative_path: str
    rendered_pages: list[int] = Field(default_factory=list)
    render_sha256: str = ""


class ChapterGroup(BaseModel):
    """Pieces grouped under a real-book chapter."""

    id: str
    label: str
    pieces: list[PieceSummary] = Field(default_factory=list)


class CatalogResponse(BaseModel):
    """Catalog API payload."""

    chapters: list[ChapterGroup] = Field(default_factory=list)
    pieces: list[PieceSummary] = Field(default_factory=list)
    total_pieces: int = 0


class RenderResult(BaseModel):
    """Result of compiling or loading cached Cairo-SVG pages for a piece."""

    piece_id: str
    sha256: str
    cached: bool
    page_count: int
    page_urls: list[str]
    bookpart_pages: list[list[int]]
    views: list[ViewInfo] = Field(default_factory=list)
    regions_url: str = ""


class BarRegion(BaseModel):
    """Normalized [0..1] bounding box and musical metadata for a measure."""

    bar: int
    section: str = ""
    chords: str = ""
    bbox: list[float]


class SystemRegion(BaseModel):
    """Normalized system bounding box containing ordered measure regions."""

    index: int
    section: str = ""
    has_mark: bool = False
    bbox: list[float]
    bars: list[BarRegion] = Field(default_factory=list)


class PageRegions(BaseModel):
    """All systems and bars detected on one score page."""

    page: int
    view_index: int = 0
    systems: list[SystemRegion] = Field(default_factory=list)


class RegionsDocument(BaseModel):
    """Measure/system geometry sidecar served alongside rendered score SVGs."""

    pages: list[PageRegions] = Field(default_factory=list)


class ScoreSelection(BaseModel):
    """User-selected bar/section/freehand region attached to AI Tutor chat."""

    piece_id: str | None = None
    generated_sheet_id: str | None = None
    view_index: int = 0
    view_title: str = ""
    page: int = 1
    bar_start: int | None = None
    bar_end: int | None = None
    section: str = ""
    bbox: list[float] | None = None
    label: str = ""


class MusicalContextResponse(BaseModel):
    """Structured musical context sent to the AI tutor on opt-in."""

    piece_id: str
    mode: Literal["off", "chords", "full"]
    context_text: str


class ChatMessage(BaseModel):
    """A single chat turn."""

    role: Literal["user", "assistant"]
    content: str


class ChatStreamRequest(BaseModel):
    """Request body for ``POST /api/chat/stream``."""

    messages: list[ChatMessage] = Field(min_length=1)
    piece_id: str | None = None
    active_view_index: int | None = None
    active_generated_sheet_id: str | None = None
    context_mode: Literal["off", "chords", "full"] = "off"
    response_style: Literal["brief", "detailed", "spoken"] = "brief"
    provider: str | None = None
    agent: str | None = None
    model: str | None = None
    selections: list[ScoreSelection] = Field(default_factory=list)

    @field_validator("response_style", mode="before")
    @classmethod
    def _normalize_response_style(cls, value: Any) -> str:
        val = str(value or "brief").strip().lower()
        if val in ("detailed", "standard"):
            return "detailed"
        if val in ("spoken", "concise_spoken"):
            return "spoken"
        return "brief"


class ProviderHealth(BaseModel):
    """Health snapshot for an LLM tutor backend."""

    available: bool
    status: str
    detail: str = ""


class ModelInfo(BaseModel):
    """Model advertised by an LLM tutor provider."""

    id: str
    label: str


class ProviderEntry(BaseModel):
    """Provider descriptor returned by ``GET /api/providers``."""

    id: str
    label: str
    active: bool
    health: ProviderHealth
    current_model: str = ""
    current_agent: str = ""
    supported_agents: list[str] = Field(default_factory=list)
    models: list[ModelInfo] = Field(default_factory=list)
    config: dict[str, Any] = Field(default_factory=dict)


class ProvidersResponse(BaseModel):
    """All configured tutor providers and the currently active choice."""

    active_provider: str
    providers: list[ProviderEntry]


class ProviderSelectRequest(BaseModel):
    """Request body for ``POST /api/providers/select``."""

    provider: Literal["agy", "oauthpy", "openai_compat"]
    model: str | None = None
    agent: str | None = None
    auth_source: str | None = None
    base_url: str | None = None
    api_key: str | None = None
    persist: bool = True


class VoiceCapabilities(BaseModel):
    """Voice-to-text capability metadata for v2 readiness."""

    voice_enabled: bool = False
    providers_supported: list[str] = Field(
        default_factory=lambda: ["faster-whisper", "whisper.cpp", "openai-whisper", "web-speech-api"]
    )
    requires_secure_context: bool = True
    message: str = (
        "Voice-to-text is scaffolded for v2. Configure LAN HTTPS (mkcert or Tailscale) "
        "and a SpeechToTextProvider to enable microphone input."
    )


class TranscriptResult(BaseModel):
    """Normalized speech-to-text output contract for v2."""

    text: str
    language: str | None = None
    confidence: float | None = None
    duration_seconds: float | None = None


class GeneratedSheetInfo(BaseModel):
    """Metadata and rendered SVG URLs for an agent-generated scratch sheet."""

    sheet_id: str
    title: str
    subtitle: str = ""
    base_piece_id: str | None = None
    open_in_pane: int = 2
    created_at: str
    pages: int
    urls: list[str] = Field(default_factory=list)
    saved_to: str | None = None
    regions_url: str = ""
    source_image_url: str = ""
    chapter: str = "practice"
    version: int = 1
    warnings: list[str] = Field(default_factory=list)


class GeneratedSheetPatchRequest(BaseModel):
    """Request body for updating an existing generated ``.ily`` sheet in place."""

    updated_lilypond_body: str
    title: str | None = None
    subtitle: str | None = None


class GeneratedSheetSaveRequest(BaseModel):
    """Request body for saving a generated scratch sheet into ``library/``."""

    destination: str = "practice"
    filename: str | None = None
    append_to_piece_id: str | None = None


class GeneratedSheetSaveResponse(BaseModel):
    """Result of saving a generated sheet into the persistent library."""

    ok: bool = True
    saved_path: str
    piece_id: str
    appended: bool = False
