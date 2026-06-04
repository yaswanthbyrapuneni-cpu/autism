import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Loader } from "@/components/ui/loader";
import {
  Users,
  Repeat,
  Brain,
  MessageSquare,
  ChevronDown,
  ChevronUp,
  Info,
  Calendar,
  ArrowRight,
  FileText,
  TrendingUp,
  Minus,
  AlertCircle,
  Star,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";

// ---------------------------------------------------------------------------
// PDF generator — opens a print-ready window with full explanation
// ---------------------------------------------------------------------------

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface DomainScores {
  social_communication: number;
  rrb:                  number;
  sensory_regulation:   number;
  language_pragmatics:  number;
}

interface DomainStatuses {
  social_communication: string;
  language_pragmatics:  string;
  rrb:                  string;
  sensory_regulation:   string;
}

interface Evidence {
  social_communication: string[];
  rrb:                  string[];
  sensory_regulation:   string[];
  language_pragmatics:  string[];
}

interface AutismResult {
  session_id:          string;
  status:              string;
  child_id:            string;
  age_months:          number;
  screening_date:      string;
  overall_direction:   "Progressing" | "Stable" | "Needs Attention";
  overall_score:       number;
  domain_scores:       DomainScores;
  domain_statuses:     DomainStatuses;
  evidence:            Evidence;
  next_steps:          string;
  strengths:           string[];
  uncertainty:         number;
  next_screening_date: string;
  activity_plan:       any;
}

// ---------------------------------------------------------------------------
// Growth direction config — replaces risk tier entirely
// ---------------------------------------------------------------------------
const DIRECTION_CONFIG = {
  "Progressing": {
    icon:       TrendingUp,
    bg:         "bg-emerald-50",
    border:     "border-emerald-200",
    badgeBg:    "bg-emerald-100",
    badgeText:  "text-emerald-800",
    barColor:   "bg-emerald-500",
    summary:    "This child is showing good developmental progress. Keep up the enrichment activities!",
  },
  "Stable": {
    icon:       Minus,
    bg:         "bg-sky-50",
    border:     "border-sky-200",
    badgeBg:    "bg-sky-100",
    badgeText:  "text-sky-800",
    barColor:   "bg-sky-500",
    summary:    "Development is stable. The activity plan below will help support continued growth.",
  },
  "Needs Attention": {
    icon:       AlertCircle,
    bg:         "bg-amber-50",
    border:     "border-amber-200",
    badgeBg:    "bg-amber-100",
    badgeText:  "text-amber-800",
    barColor:   "bg-amber-500",
    summary:    "Some areas need additional support. The activity plan below provides structured activities to help.",
  },
};

// ---------------------------------------------------------------------------
// Domain status style — Emerging / Developing / Needs Support
// ---------------------------------------------------------------------------
const STATUS_STYLE: Record<string, { bg: string; text: string }> = {
  "Emerging":      { bg: "bg-emerald-100", text: "text-emerald-700" },
  "Developing":    { bg: "bg-amber-100",   text: "text-amber-700"   },
  "Needs Support": { bg: "bg-rose-100",    text: "text-rose-700"    },
  "Minimal":       { bg: "bg-emerald-100", text: "text-emerald-700" },
  "Occasional":    { bg: "bg-amber-100",   text: "text-amber-700"   },
  "Frequent":      { bg: "bg-rose-100",    text: "text-rose-700"    },
  "Stable":        { bg: "bg-emerald-100", text: "text-emerald-700" },
};

const getStatusStyle = (s: string) =>
  STATUS_STYLE[s] ?? { bg: "bg-slate-100", text: "text-slate-600" };

// Score 0–1 where HIGHER = more concern (backend convention)
// Both bar fill AND number are inverted: higher = more strength = better
const scoreToBarWidth  = (score: number) => `${Math.round((1 - score) * 100)}%`;
const scoreToStrength  = (score: number) => `${Math.round((1 - score) * 100)}%`;

// Bar color driven by domain status (not overall direction)
const STATUS_BAR_COLOR: Record<string, string> = {
  "Emerging":      "bg-emerald-500",
  "Developing":    "bg-amber-400",
  "Needs Support": "bg-rose-500",
  "Minimal":       "bg-emerald-500",
  "Occasional":    "bg-amber-400",
  "Frequent":      "bg-rose-500",
  "Stable":        "bg-emerald-500",
};
const getBarColor = (status: string) => STATUS_BAR_COLOR[status] ?? "bg-slate-400";

// ---------------------------------------------------------------------------
// Domains config
// ---------------------------------------------------------------------------
const DOMAINS = [
  {
    key:         "social_communication" as keyof DomainScores,
    statusKey:   "social_communication" as keyof DomainStatuses,
    label:       "Social Communication",
    icon:        Users,
    description: "Response to name, joint attention, imitation, eye contact",
  },
  {
    key:         "language_pragmatics" as keyof DomainScores,
    statusKey:   "language_pragmatics" as keyof DomainStatuses,
    label:       "Language & Communication",
    icon:        MessageSquare,
    description: "Speech, response timing, turn-taking, prosody",
  },
  {
    key:         "rrb" as keyof DomainScores,
    statusKey:   "rrb" as keyof DomainStatuses,
    label:       "Repetitive Behaviours",
    icon:        Repeat,
    description: "Repetitive motion, restricted play patterns",
  },
  {
    key:         "sensory_regulation" as keyof DomainScores,
    statusKey:   "sensory_regulation" as keyof DomainStatuses,
    label:       "Sensory & Regulation",
    icon:        Brain,
    description: "Distress, emotion variance, transitions",
  },
];

// ---------------------------------------------------------------------------
// Sanitize garbled unicode that may exist in older DB records
// ---------------------------------------------------------------------------
const fixEncoding = (s: string) => s.replace(/Ã¢â€°Â¥/g, "≥").replace(/Ã¢â‚¬â„¢/g, "'");

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function AutismResults() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate       = useNavigate();

  const [result,         setResult]         = useState<AutismResult | null>(null);
  const [childName,      setChildName]      = useState<string>("");
  const [loading,        setLoading]        = useState(true);
  const [expandedDomain, setExpandedDomain] = useState<string | null>(null);

  useEffect(() => {
    if (sessionId) fetchResults(sessionId);
  }, [sessionId]);

  const fetchResults = async (id: string) => {
    try {
      const res     = await api.get(`/api/autism-screening/sessions/${id}/results`);
      const payload = (res as any)?.data ?? res;
      setResult(payload);
      // Fetch child name separately
      if (payload?.child_id) {
        try {
          const childRes = await api.get(`/api/children/${payload.child_id}`);
          const child    = (childRes as any)?.data ?? childRes;
          const name     = child?.student_name ?? child?.name ?? child?.full_name ?? child?.first_name ?? "";
          setChildName(name);
        } catch { /* non-fatal */ }
      }
    } catch {
      toast.error("Failed to load results");
    } finally {
      setLoading(false);
    }
  };

  // ── Loading ──
  if (loading) {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Screening Results" showBack />
        <div className="flex-1 flex flex-col items-center justify-center p-8 gap-4">
          <Loader className="w-14 h-14 text-primary" />
          <p className="text-muted-foreground">Loading results…</p>
        </div>
      </div>
    );
  }

  // ── Still processing ──
  if (!result || result.status !== "completed") {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Screening Results" showBack />
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center gap-4">
          <Loader className="w-14 h-14 text-primary" />
          <h2 className="text-lg font-bold">Still Analysing…</h2>
          <p className="text-muted-foreground text-sm">
            This usually takes 2–5 minutes. You can leave this screen and come back.
          </p>
          <Button variant="outline" onClick={() => fetchResults(sessionId!)}>
            Refresh
          </Button>
        </div>
      </div>
    );
  }

  const direction = result.overall_direction ?? "Stable";
  const dirConfig = DIRECTION_CONFIG[direction] ?? DIRECTION_CONFIG["Stable"];
  const DirIcon   = dirConfig.icon;

  // ── Render ──
  return (
    <div className="min-h-screen bg-background flex flex-col pb-24">
      <PageHeader title="Screening Results" showBack />

      <div className="flex-1 p-4 space-y-4">

        {/* ── Overall direction banner ── */}
        <Card className={`border-2 ${dirConfig.border} ${dirConfig.bg}`}>
          <CardContent className="p-5">
            <div className="flex items-center gap-3 mb-3">
              <div className={`w-10 h-10 rounded-full ${dirConfig.badgeBg} flex items-center justify-center shrink-0`}>
                <DirIcon className={`w-5 h-5 ${dirConfig.badgeText}`} />
              </div>
              <div>
                <span className={`text-xs font-bold uppercase tracking-widest ${dirConfig.badgeText}`}>
                  Overall
                </span>
                <p className={`text-lg font-bold ${dirConfig.badgeText}`}>
                  {direction}
                </p>
              </div>
            </div>
            <p className="text-sm text-muted-foreground leading-relaxed">
              {dirConfig.summary}
            </p>

            {/* Screening date */}
            {result.screening_date && (
              <p className="text-xs text-muted-foreground mt-3">
                Screened on {new Date(result.screening_date).toLocaleDateString("en-IN", {
                  day: "numeric", month: "long", year: "numeric",
                })}
              </p>
            )}

            {/* Low confidence note */}
            {result.uncertainty >= 0.50 && (
              <div className="mt-3 flex items-start gap-2 bg-white/60 rounded-lg p-3">
                <Info className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />
                <p className="text-xs text-amber-700">
                  Video quality or session length may have affected accuracy.
                  Consider re-screening for a more reliable assessment.
                </p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* ── Strengths (if any) ── */}
        {result.strengths && result.strengths.length > 0 && (
          <Card>
            <CardContent className="p-4">
              <div className="flex items-center gap-2 mb-3">
                <Star className="w-4 h-4 text-amber-500" />
                <h3 className="font-semibold text-sm">Strengths Observed</h3>
              </div>
              <div className="space-y-1.5">
                {result.strengths.map((s, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 mt-2 shrink-0" />
                    <p className="text-sm text-foreground leading-snug">{s}</p>
                  </div>
                ))}
              </div>
            </CardContent>
          </Card>
        )}

        {/* ── Domain scores ── */}
        <div>
          <h2 className="text-base font-semibold mb-3 px-1">Developmental Domains</h2>
          <div className="space-y-3">
            {DOMAINS.map(({ key, statusKey, label, icon: Icon, description }) => {
              const score     = result.domain_scores?.[key] ?? 0;
              const status    = result.domain_statuses?.[statusKey] ?? "—";
              const evidence  = result.evidence?.[key] ?? [];
              const isExpanded = expandedDomain === key;
              const statusStyle = getStatusStyle(status);

              return (
                <Card key={key}>
                  <CardContent className="p-4">
                    {/* Header row */}
                    <button
                      className="w-full flex items-center gap-3 text-left"
                      onClick={() => setExpandedDomain(isExpanded ? null : key)}
                    >
                      <div className="w-9 h-9 rounded-full bg-muted flex items-center justify-center shrink-0">
                        <Icon className="w-4 h-4 text-primary" />
                      </div>

                      <div className="flex-1 min-w-0">
                        <p className="font-semibold text-sm">{label}</p>
                        <p className="text-xs text-muted-foreground truncate">{description}</p>
                      </div>

                      <div className="flex items-center gap-2 shrink-0">
                        <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${statusStyle.bg} ${statusStyle.text}`}>
                          {status}
                        </span>
                        {isExpanded
                          ? <ChevronUp className="w-4 h-4 text-muted-foreground" />
                          : <ChevronDown className="w-4 h-4 text-muted-foreground" />
                        }
                      </div>
                    </button>

                    {/* Support bar + score */}
                    <div className="mt-3 flex items-center gap-2">
                      <div className="flex-1 h-2 bg-muted rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full transition-all duration-700 ${getBarColor(status)}`}
                          style={{ width: scoreToBarWidth(score) }}
                        />
                      </div>
                      <div className="flex flex-col items-end shrink-0">
                        <span className="text-xs font-bold text-foreground">{scoreToStrength(score)}</span>
                        <span className="text-[10px] text-muted-foreground leading-none">strength</span>
                      </div>
                    </div>

                    {/* Expanded evidence */}
                    {isExpanded && evidence.length > 0 && (
                      <div className="mt-3 pt-3 border-t space-y-1.5">
                        <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">
                          What was observed
                        </p>
                        {evidence.map((e, i) => (
                          <div key={i} className="flex items-start gap-2">
                            <div className="w-1.5 h-1.5 rounded-full bg-primary mt-1.5 shrink-0" />
                            <p className="text-sm text-foreground leading-snug">{fixEncoding(e)}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </CardContent>
                </Card>
              );
            })}
          </div>
        </div>

        {/* ── Next steps ── */}
        {result.next_steps && (
          <Card>
            <CardContent className="p-4">
              <h3 className="font-semibold text-sm mb-2">Suggested Next Steps</h3>
              <p className="text-sm text-muted-foreground leading-relaxed">
                {result.next_steps}
              </p>
            </CardContent>
          </Card>
        )}

        {/* ── Next screening date ── */}
        {result.next_screening_date && (
          <div className="flex items-center gap-2 px-1 text-xs text-muted-foreground">
            <Calendar className="w-3.5 h-3.5" />
            <span>Next recommended screening: {new Date(result.next_screening_date).toLocaleDateString("en-IN", {
              day: "numeric", month: "long", year: "numeric",
            })}</span>
          </div>
        )}

        {/* ── Disclaimer ── */}
        <div className="flex items-start gap-2 bg-muted/60 rounded-xl px-4 py-3">
          <Info className="w-4 h-4 text-muted-foreground shrink-0 mt-0.5" />
          <p className="text-xs text-muted-foreground leading-relaxed">
            This is a <strong>screening tool</strong> — not a diagnosis.
            Results support early identification and activity planning.
            A qualified clinician must make any formal assessment.
          </p>
        </div>

        {/* ── Action buttons ── */}
        <div className="space-y-3 pt-2">
          <Button
            className="w-full h-12 font-semibold"
            onClick={() => navigate(`/autism-activity-plan/${sessionId}`)}
          >
            <Calendar className="w-4 h-4 mr-2" />
            View Activity Plan
            <ArrowRight className="w-4 h-4 ml-2" />
          </Button>

          <Button
            variant="outline"
            className="w-full h-12"
            onClick={() => navigate(`/autism-report/${sessionId}`)}
          >
            <FileText className="w-4 h-4 mr-2" />
            Parent Report
          </Button>

          <Button
            variant="outline"
            className="w-full h-12"
            onClick={() => navigate(`/autism-screening-report/${sessionId}`)}
          >
            <FileText className="w-4 h-4 mr-2" />
            Teacher Report
          </Button>

          <Button
            variant="outline"
            className="w-full h-12"
            onClick={() => navigate("/children")}
          >
            Back to Children
          </Button>
        </div>

      </div>
    </div>
  );
}