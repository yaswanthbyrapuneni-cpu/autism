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
  Star,
  TrendingUp,
  Minus,
  AlertCircle,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";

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
  rrb:                  string;
  sensory_regulation:   string;
  language_pragmatics:  string;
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
  uncertainty:         number;
  strengths:           string[];
  is_nonverbal:        boolean;
  age_band:            string;
  next_screening_date: string;
  activity_plan:       any;
}

// ---------------------------------------------------------------------------
// Config — growth direction replaces risk tier
// ---------------------------------------------------------------------------
const DIRECTION_CONFIG = {
  "Progressing": {
    color:       "text-emerald-700",
    bg:          "bg-emerald-50",
    border:      "border-emerald-200",
    badgeBg:     "bg-emerald-100",
    badgeText:   "text-emerald-800",
    icon:        TrendingUp,
    summary:     "This child is making good progress. Keep up the current activities — they are working.",
  },
  "Stable": {
    color:       "text-sky-700",
    bg:          "bg-sky-50",
    border:      "border-sky-200",
    badgeBg:     "bg-sky-100",
    badgeText:   "text-sky-800",
    icon:        Minus,
    summary:     "Development is steady. Continue the activity plan and look for small improvements week by week.",
  },
  "Needs Attention": {
    color:       "text-amber-700",
    bg:          "bg-amber-50",
    border:      "border-amber-200",
    badgeBg:     "bg-amber-100",
    badgeText:   "text-amber-800",
    icon:        AlertCircle,
    summary:     "Some areas need more focused support. Prioritise the activities this period and do them consistently.",
  },
};

// Domain status label → colour
const STATUS_STYLE: Record<string, { bg: string; text: string; bar: string }> = {
  // Social + Language statuses
  "Emerging":      { bg: "bg-emerald-100", text: "text-emerald-700", bar: "bg-emerald-500" },
  "Developing":    { bg: "bg-amber-100",   text: "text-amber-700",   bar: "bg-amber-400"  },
  "Needs Support": { bg: "bg-rose-100",    text: "text-rose-700",    bar: "bg-rose-500"   },
  // RRB statuses
  "Minimal":       { bg: "bg-emerald-100", text: "text-emerald-700", bar: "bg-emerald-500" },
  "Occasional":    { bg: "bg-amber-100",   text: "text-amber-700",   bar: "bg-amber-400"  },
  "Frequent":      { bg: "bg-rose-100",    text: "text-rose-700",    bar: "bg-rose-500"   },
  // Sensory statuses
  "Stable":        { bg: "bg-emerald-100", text: "text-emerald-700", bar: "bg-emerald-500" },
};

const getStatusStyle = (status: string) =>
  STATUS_STYLE[status] ?? { bg: "bg-slate-100", text: "text-slate-600", bar: "bg-slate-400" };

// ---------------------------------------------------------------------------
// Domain config
// ---------------------------------------------------------------------------
const DOMAINS = [
  {
    key:         "social_communication" as keyof DomainScores,
    label:       "Social Communication",
    icon:        Users,
    description: "Response to name, joint attention, imitation, eye contact",
  },
  {
    key:         "language_pragmatics" as keyof DomainScores,
    label:       "Language & Pragmatics",
    icon:        MessageSquare,
    description: "Speech output, turn-taking, prosody, response quality",
  },
  {
    key:         "rrb" as keyof DomainScores,
    label:       "Repetitive Behaviours",
    icon:        Repeat,
    description: "Repetitive motion, hand flapping, restricted play",
  },
  {
    key:         "sensory_regulation" as keyof DomainScores,
    label:       "Sensory & Regulation",
    icon:        Brain,
    description: "Distress events, affect, emotion variance, transitions",
  },
];

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function AutismResults() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate       = useNavigate();

  const [result,          setResult]          = useState<AutismResult | null>(null);
  const [loading,         setLoading]         = useState(true);
  const [expandedDomain,  setExpandedDomain]  = useState<string | null>(null);

  useEffect(() => {
    if (sessionId) fetchResults(sessionId);
  }, [sessionId]);

  const fetchResults = async (id: string) => {
    try {
      const res = await api.get(`/api/autism-screening/sessions/${id}/results`);
      setResult(res.data);
    } catch {
      toast.error("Failed to load results");
    } finally {
      setLoading(false);
    }
  };

  // ---- Loading ----
  if (loading) {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Screening Results" showBack />
        <div className="flex-1 flex flex-col items-center justify-center p-8 gap-4">
          <Loader className="w-14 h-14 text-primary" />
          <p className="text-muted-foreground text-sm">Loading results…</p>
        </div>
      </div>
    );
  }

  // ---- Still processing ----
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

  const direction       = result.overall_direction ?? "Stable";
  const directionConfig = DIRECTION_CONFIG[direction] ?? DIRECTION_CONFIG["Stable"];
  const DirectionIcon   = directionConfig.icon;

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------
  return (
    <div className="min-h-screen bg-background flex flex-col pb-24">
      <PageHeader title="Screening Results" showBack />

      <div className="flex-1 p-4 space-y-4">

        {/* ── Overall direction banner ── */}
        <Card className={`border-2 ${directionConfig.border} ${directionConfig.bg}`}>
          <CardContent className="p-5">
            <div className="flex items-center gap-3 mb-3">
              <div className={`w-10 h-10 rounded-full ${directionConfig.badgeBg} flex items-center justify-center shrink-0`}>
                <DirectionIcon className={`w-5 h-5 ${directionConfig.color}`} />
              </div>
              <div>
                <span className={`inline-block text-xs font-bold uppercase tracking-wider px-2.5 py-1 rounded-full ${directionConfig.badgeBg} ${directionConfig.badgeText}`}>
                  {direction}
                </span>
                {result.age_band && (
                  <p className="text-xs text-muted-foreground mt-0.5">
                    Age group: {result.age_band}
                  </p>
                )}
              </div>
            </div>

            <p className={`text-sm font-medium leading-relaxed ${directionConfig.color}`}>
              {directionConfig.summary}
            </p>

            {/* Next screening date */}
            {result.next_screening_date && (
              <div className="mt-3 flex items-center gap-2 bg-white/60 rounded-lg px-3 py-2">
                <Calendar className="w-4 h-4 text-muted-foreground shrink-0" />
                <p className="text-xs text-muted-foreground">
                  Next screening recommended:{" "}
                  <strong className="text-foreground">
                    {new Date(result.next_screening_date).toLocaleDateString("en-IN", {
                      day: "numeric", month: "long", year: "numeric",
                    })}
                  </strong>
                </p>
              </div>
            )}

            {/* Non-verbal note */}
            {result.is_nonverbal && (
              <div className="mt-2 flex items-start gap-2 bg-white/60 rounded-lg px-3 py-2">
                <Info className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
                <p className="text-xs text-sky-700">
                  This child communicated non-verbally during this session. Language activities have been adjusted accordingly.
                </p>
              </div>
            )}

            {/* Low confidence warning */}
            {result.uncertainty >= 0.50 && (
              <div className="mt-2 flex items-start gap-2 bg-white/60 rounded-lg px-3 py-2">
                <Info className="w-4 h-4 text-yellow-600 shrink-0 mt-0.5" />
                <p className="text-xs text-yellow-700">
                  Low confidence result — video quality or session length may have affected accuracy.
                  Consider re-screening for a more reliable picture.
                </p>
              </div>
            )}
          </CardContent>
        </Card>

        {/* ── Strengths ── */}
        {result.strengths && result.strengths.length > 0 && (
          <Card className="border border-emerald-200 bg-emerald-50">
            <CardContent className="p-4">
              <div className="flex items-center gap-2 mb-2">
                <Star className="w-4 h-4 text-emerald-600" />
                <h3 className="text-sm font-semibold text-emerald-800">Where This Child Shines</h3>
              </div>
              <div className="space-y-1">
                {result.strengths.map((s, i) => (
                  <div key={i} className="flex items-start gap-2">
                    <div className="w-1.5 h-1.5 rounded-full bg-emerald-500 mt-2 shrink-0" />
                    <p className="text-sm text-emerald-700 leading-snug">{s}</p>
                  </div>
                ))}
              </div>
              <p className="text-xs text-emerald-600 mt-2">
                Build all activities starting from these strengths.
              </p>
            </CardContent>
          </Card>
        )}

        {/* ── Disclaimer ── */}
        <div className="flex items-start gap-2 bg-muted/60 rounded-xl px-4 py-3">
          <Info className="w-4 h-4 text-muted-foreground shrink-0 mt-0.5" />
          <p className="text-xs text-muted-foreground leading-relaxed">
            This is a <strong>screening and support tool</strong> — not a diagnosis.
            Results guide activity planning and early support.
            A qualified clinician must make any formal assessment.
          </p>
        </div>

        {/* ── Domain status cards ── */}
        <div>
          <h2 className="text-base font-semibold mb-3 px-1">Development Areas</h2>
          <div className="space-y-3">
            {DOMAINS.map(({ key, label, icon: Icon, description }) => {
              const score      = result.domain_scores?.[key] ?? 0;
              const status     = result.domain_statuses?.[key] ?? "—";
              const style      = getStatusStyle(status);
              const evidence   = result.evidence?.[key] ?? [];
              const isExpanded = expandedDomain === key;
              const barWidth   = Math.round(score * 100);

              return (
                <Card key={key} className="overflow-hidden">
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
                        {/* Status label pill — replaces risk badge */}
                        <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${style.bg} ${style.text}`}>
                          {status}
                        </span>
                        {isExpanded
                          ? <ChevronUp   className="w-4 h-4 text-muted-foreground" />
                          : <ChevronDown className="w-4 h-4 text-muted-foreground" />}
                      </div>
                    </button>

                    {/* Progress bar — shows relative score but without "concern %" label */}
                    <div className="mt-3 h-1.5 bg-muted rounded-full overflow-hidden">
                      <div
                        className={`h-full rounded-full transition-all duration-700 ${style.bar}`}
                        style={{ width: `${barWidth}%` }}
                      />
                    </div>

                    {/* Expanded evidence */}
                    {isExpanded && (
                      <div className="mt-3 pt-3 border-t space-y-1.5">
                        {evidence.length > 0 ? (
                          <>
                            <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-2">
                              What was observed
                            </p>
                            {evidence.map((e, i) => (
                              <div key={i} className="flex items-start gap-2">
                                <div className="w-1.5 h-1.5 rounded-full bg-primary mt-1.5 shrink-0" />
                                <p className="text-sm text-foreground leading-snug">{e}</p>
                              </div>
                            ))}
                          </>
                        ) : (
                          <p className="text-sm text-muted-foreground">
                            No specific observations recorded for this area.
                          </p>
                        )}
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
              <h3 className="font-semibold text-sm mb-2">What to Do Next</h3>
              <p className="text-sm text-muted-foreground leading-relaxed">
                {result.next_steps}
              </p>
            </CardContent>
          </Card>
        )}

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
            onClick={() => navigate("/children")}
          >
            Back to Children
          </Button>
        </div>

      </div>
    </div>
  );
}