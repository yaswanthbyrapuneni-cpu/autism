import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Loader } from "@/components/ui/loader";
import {
  TrendingUp, TrendingDown, Minus, Users, MessageSquare,
  Repeat, Brain, ChevronRight, ArrowRight, CheckCircle2,
  AlertCircle, Info,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface GrowthSession {
  session_id:                   string;
  session_number:               number;
  created_at:                   string;
  overall_direction:            "Progressing" | "Stable" | "Needs Attention";
  social_communication_status:  string;
  language_pragmatics_status:   string;
  rrb_status:                   string;
  sensory_regulation_status:    string;
  social_communication_score:   number;
  language_pragmatics_score:    number;
  rrb_score:                    number;
  sensory_regulation_score:     number;
  social_delta:                 number | null;
  language_delta:               number | null;
  rrb_delta:                    number | null;
  sensory_delta:                number | null;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
// Backend: higher score = more concern. Display as strength (inverted).
const toStrength = (score: number | null | undefined): number => {
  if (score === null || score === undefined) return 0;
  return Math.round((1 - score) * 100);
};

const strengthLabel = (pct: number) => {
  if (pct >= 70) return { label: "Strong",        bg: "bg-emerald-100", text: "text-emerald-700", bar: "bg-emerald-500" };
  if (pct >= 40) return { label: "Developing",    bg: "bg-amber-100",   text: "text-amber-700",   bar: "bg-amber-400"  };
  return             { label: "Needs Support",  bg: "bg-rose-100",    text: "text-rose-700",    bar: "bg-rose-500"   };
};

const DIRECTION_CONFIG = {
  "Progressing":    { icon: TrendingUp,  bg: "bg-emerald-100", text: "text-emerald-700", border: "border-emerald-200" },
  "Stable":         { icon: Minus,       bg: "bg-sky-100",     text: "text-sky-700",     border: "border-sky-200"     },
  "Needs Attention":{ icon: AlertCircle, bg: "bg-amber-100",   text: "text-amber-700",   border: "border-amber-200"   },
};
const getDirConfig = (d: string) =>
  DIRECTION_CONFIG[d as keyof typeof DIRECTION_CONFIG] ?? DIRECTION_CONFIG["Stable"];

const DOMAINS = [
  { key: "social_communication" as const, scoreKey: "social_communication_score" as const, statusKey: "social_communication_status" as const, label: "Social Communication", icon: Users        },
  { key: "language_pragmatics"  as const, scoreKey: "language_pragmatics_score"  as const, statusKey: "language_pragmatics_status"  as const, label: "Language & Communication", icon: MessageSquare },
  { key: "rrb"                  as const, scoreKey: "rrb_score"                  as const, statusKey: "rrb_status"                  as const, label: "Repetitive Behaviours", icon: Repeat       },
  { key: "sensory_regulation"   as const, scoreKey: "sensory_regulation_score"   as const, statusKey: "sensory_regulation_status"   as const, label: "Sensory & Regulation",   icon: Brain        },
];

// Delta between two raw concern scores → strength change (positive = improvement)
const computeDelta = (older: number, newer: number) => Math.round((older - newer) * 100);

// ---------------------------------------------------------------------------
// Sub-components
// ---------------------------------------------------------------------------
const SessionPicker = ({
  sessions,
  selected,
  onSelect,
  label,
  disabledId,
}: {
  sessions: GrowthSession[];
  selected: GrowthSession | null;
  onSelect: (s: GrowthSession) => void;
  label: string;
  disabledId?: string;
}) => (
  <div className="space-y-1.5">
    <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide px-1">{label}</p>
    <div className="space-y-1.5">
      {sessions.map((s) => {
        const cfg       = getDirConfig(s.overall_direction);
        const DirIcon   = cfg.icon;
        const isSelected = selected?.session_id === s.session_id;
        const isDisabled = disabledId === s.session_id;
        return (
          <button
            key={s.session_id}
            disabled={isDisabled}
            onClick={() => onSelect(s)}
            className={`w-full text-left px-3 py-2.5 rounded-xl border transition-all ${
              isSelected
                ? `${cfg.border} border-2 ${cfg.bg}`
                : isDisabled
                ? "border-border bg-muted/40 opacity-40 cursor-not-allowed"
                : "border-border bg-card hover:bg-muted/50"
            }`}
          >
            <div className="flex items-center gap-2">
              <div className={`w-6 h-6 rounded-full flex items-center justify-center ${cfg.bg} shrink-0`}>
                <DirIcon className={`w-3 h-3 ${cfg.text}`} />
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-xs font-semibold">Session {s.session_number}</p>
                <p className="text-[10px] text-muted-foreground">
                  {new Date(s.created_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}
                </p>
              </div>
              <span className={`text-[10px] font-bold px-2 py-0.5 rounded-full ${cfg.bg} ${cfg.text}`}>
                {s.overall_direction}
              </span>
            </div>
          </button>
        );
      })}
    </div>
  </div>
);

// Single domain comparison row
const DomainCompareRow = ({
  icon: Icon,
  label,
  olderScore,
  newerScore,
}: {
  icon: any;
  label: string;
  olderScore: number;
  newerScore: number;
}) => {
  const olderStrength = toStrength(olderScore);
  const newerStrength = toStrength(newerScore);
  const delta         = computeDelta(olderScore, newerScore); // positive = improvement
  const olderStyle    = strengthLabel(olderStrength);
  const newerStyle    = strengthLabel(newerStrength);

  const DeltaIcon = delta > 3 ? TrendingUp : delta < -3 ? TrendingDown : Minus;
  const deltaColor = delta > 3 ? "text-emerald-600" : delta < -3 ? "text-rose-500" : "text-slate-400";
  const deltaText  = delta > 3 ? `+${delta}` : delta < -3 ? `${delta}` : "—";

  return (
    <div className="bg-muted/40 rounded-xl p-4">
      {/* Label */}
      <div className="flex items-center gap-2 mb-3">
        <div className="w-7 h-7 rounded-full bg-background flex items-center justify-center shadow-sm">
          <Icon className="w-3.5 h-3.5 text-primary" />
        </div>
        <span className="text-sm font-semibold">{label}</span>
        {/* Delta */}
        <div className={`ml-auto flex items-center gap-1 ${deltaColor}`}>
          <DeltaIcon className="w-3.5 h-3.5" />
          <span className="text-xs font-bold">{deltaText}</span>
        </div>
      </div>

      {/* Side by side bars */}
      <div className="grid grid-cols-2 gap-3">
        {/* Older */}
        <div>
          <div className="flex justify-between items-center mb-1">
            <span className="text-[10px] text-muted-foreground">Before</span>
            <span className="text-xs font-bold">{olderStrength}%</span>
          </div>
          <div className="h-2 bg-background rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-700 ${olderStyle.bar}`}
              style={{ width: `${olderStrength}%` }}
            />
          </div>
          <span className={`mt-1 inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${olderStyle.bg} ${olderStyle.text}`}>
            {olderStyle.label}
          </span>
        </div>

        {/* Newer */}
        <div>
          <div className="flex justify-between items-center mb-1">
            <span className="text-[10px] text-muted-foreground">After</span>
            <span className="text-xs font-bold">{newerStrength}%</span>
          </div>
          <div className="h-2 bg-background rounded-full overflow-hidden">
            <div
              className={`h-full rounded-full transition-all duration-700 ${newerStyle.bar}`}
              style={{ width: `${newerStrength}%` }}
            />
          </div>
          <span className={`mt-1 inline-block text-[10px] font-semibold px-1.5 py-0.5 rounded-full ${newerStyle.bg} ${newerStyle.text}`}>
            {newerStyle.label}
          </span>
        </div>
      </div>
    </div>
  );
};

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------
export default function AutismComparison() {
  const { childId }  = useParams<{ childId: string }>();
  const navigate     = useNavigate();

  const [timeline, setTimeline]   = useState<GrowthSession[]>([]);
  const [loading,  setLoading]    = useState(true);
  const [sessionA, setSessionA]   = useState<GrowthSession | null>(null); // older
  const [sessionB, setSessionB]   = useState<GrowthSession | null>(null); // newer
  const [step,     setStep]       = useState<"pick" | "compare">("pick");

  useEffect(() => {
    if (childId) fetchTimeline(childId);
  }, [childId]);

  const fetchTimeline = async (id: string) => {
    try {
      const res     = await api.get(`/api/autism-screening/children/${id}/growth`);
      const payload = (res as any)?.data ?? res;
      const sessions: GrowthSession[] = payload?.timeline ?? [];
      setTimeline(sessions);
      // Auto-select last two if available
      if (sessions.length >= 2) {
        setSessionA(sessions[sessions.length - 2]);
        setSessionB(sessions[sessions.length - 1]);
      }
    } catch {
      toast.error("Failed to load screening history");
    } finally {
      setLoading(false);
    }
  };

  // ── Summary sentence generation ──
  const getSummary = (a: GrowthSession, b: GrowthSession): { improved: string[]; declined: string[]; stable: string[] } => {
    const result = { improved: [] as string[], declined: [] as string[], stable: [] as string[] };
    DOMAINS.forEach(({ label, scoreKey }) => {
      const delta = computeDelta(a[scoreKey], b[scoreKey]);
      if (delta > 5)       result.improved.push(label);
      else if (delta < -5) result.declined.push(label);
      else                 result.stable.push(label);
    });
    return result;
  };

  // ── Loading ──
  if (loading) {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Compare Screenings" showBack />
        <div className="flex-1 flex items-center justify-center">
          <Loader className="w-10 h-10 text-primary" />
        </div>
      </div>
    );
  }

  // ── Not enough screenings ──
  if (timeline.length < 2) {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Compare Screenings" showBack />
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center gap-4">
          <div className="w-16 h-16 rounded-full bg-muted flex items-center justify-center">
            <Info className="w-7 h-7 text-muted-foreground" />
          </div>
          <h2 className="text-base font-semibold">Not enough screenings yet</h2>
          <p className="text-sm text-muted-foreground max-w-xs leading-relaxed">
            At least 2 completed screenings are needed to compare progress. Run another screening to unlock this.
          </p>
          <Button onClick={() => navigate(-1)} variant="outline" className="mt-2">Go Back</Button>
        </div>
      </div>
    );
  }

  // ── Pick step ──
  if (step === "pick") {
    return (
      <div className="min-h-screen bg-background flex flex-col pb-10">
        <PageHeader title="Compare Screenings" showBack />
        <div className="flex-1 p-4 space-y-5">

          <div className="bg-primary/5 border border-primary/20 rounded-xl px-4 py-3">
            <p className="text-sm text-primary font-medium">
              Select two screenings to compare progress across all developmental domains.
            </p>
          </div>

          <div className="grid grid-cols-2 gap-4">
            <SessionPicker
              sessions={timeline}
              selected={sessionA}
              onSelect={setSessionA}
              label="Earlier"
              disabledId={sessionB?.session_id}
            />
            <SessionPicker
              sessions={timeline}
              selected={sessionB}
              onSelect={setSessionB}
              label="Later"
              disabledId={sessionA?.session_id}
            />
          </div>

          <Button
            className="w-full h-12 font-semibold"
            disabled={!sessionA || !sessionB}
            onClick={() => {
              // Ensure A is always the older one
              if (sessionA && sessionB) {
                if (sessionA.session_number > sessionB.session_number) {
                  setSessionA(sessionB);
                  setSessionB(sessionA);
                }
              }
              setStep("compare");
            }}
          >
            Compare
            <ArrowRight className="w-4 h-4 ml-2" />
          </Button>

        </div>
      </div>
    );
  }

  // ── Compare step ──
  if (!sessionA || !sessionB) return null;
  const summary = getSummary(sessionA, sessionB);

  const overallDelta = DOMAINS.reduce((acc, { scoreKey }) =>
    acc + computeDelta(sessionA[scoreKey], sessionB[scoreKey]), 0) / DOMAINS.length;

  const overallImproved = overallDelta > 3;
  const overallDeclined = overallDelta < -3;

  return (
    <div className="min-h-screen bg-background flex flex-col pb-24">
      <PageHeader title="Progress Comparison" showBack onBack={() => setStep("pick")} />

      <div className="flex-1 p-4 space-y-4">

        {/* ── Session header ── */}
        <div className="grid grid-cols-2 gap-3">
          {[sessionA, sessionB].map((s, i) => {
            const cfg     = getDirConfig(s.overall_direction);
            const DirIcon = cfg.icon;
            return (
              <Card key={s.session_id} className={`border ${cfg.border}`}>
                <CardContent className="p-3">
                  <p className="text-[10px] font-bold text-muted-foreground uppercase tracking-wide mb-1">
                    {i === 0 ? "Earlier" : "Later"}
                  </p>
                  <p className="text-sm font-bold">Session {s.session_number}</p>
                  <p className="text-[10px] text-muted-foreground mb-2">
                    {new Date(s.created_at).toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" })}
                  </p>
                  <div className={`inline-flex items-center gap-1 px-2 py-1 rounded-full ${cfg.bg}`}>
                    <DirIcon className={`w-3 h-3 ${cfg.text}`} />
                    <span className={`text-[10px] font-bold ${cfg.text}`}>{s.overall_direction}</span>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>

        {/* ── Overall verdict ── */}
        <Card className={`border-2 ${
          overallImproved ? "border-emerald-200 bg-emerald-50"
          : overallDeclined ? "border-rose-200 bg-rose-50"
          : "border-sky-200 bg-sky-50"
        }`}>
          <CardContent className="p-4">
            <div className="flex items-center gap-3">
              <div className={`w-10 h-10 rounded-full flex items-center justify-center ${
                overallImproved ? "bg-emerald-100" : overallDeclined ? "bg-rose-100" : "bg-sky-100"
              }`}>
                {overallImproved
                  ? <TrendingUp  className="w-5 h-5 text-emerald-600" />
                  : overallDeclined
                  ? <TrendingDown className="w-5 h-5 text-rose-500" />
                  : <Minus       className="w-5 h-5 text-sky-600"    />
                }
              </div>
              <div>
                <p className={`text-sm font-bold ${
                  overallImproved ? "text-emerald-800" : overallDeclined ? "text-rose-700" : "text-sky-800"
                }`}>
                  {overallImproved
                    ? "Overall Improvement"
                    : overallDeclined
                    ? "Overall Decline"
                    : "Holding Steady"}
                </p>
                <p className="text-xs text-muted-foreground mt-0.5">
                  {summary.improved.length > 0 && `${summary.improved.length} domain${summary.improved.length > 1 ? "s" : ""} improved. `}
                  {summary.declined.length > 0 && `${summary.declined.length} domain${summary.declined.length > 1 ? "s" : ""} need attention. `}
                  {summary.stable.length > 0 && `${summary.stable.length} domain${summary.stable.length > 1 ? "s" : ""} stable.`}
                </p>
              </div>
            </div>

            {/* Improved / Declined chips */}
            {summary.improved.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-1.5">
                {summary.improved.map(l => (
                  <div key={l} className="flex items-center gap-1 bg-emerald-100 px-2 py-0.5 rounded-full">
                    <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                    <span className="text-[10px] font-semibold text-emerald-700">{l}</span>
                  </div>
                ))}
              </div>
            )}
            {summary.declined.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1.5">
                {summary.declined.map(l => (
                  <div key={l} className="flex items-center gap-1 bg-rose-100 px-2 py-0.5 rounded-full">
                    <AlertCircle className="w-3 h-3 text-rose-500" />
                    <span className="text-[10px] font-semibold text-rose-700">{l}</span>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* ── Domain-by-domain comparison ── */}
        <div>
          <h2 className="text-sm font-semibold px-1 mb-3">Domain Breakdown</h2>
          <div className="space-y-3">
            {DOMAINS.map(({ label, scoreKey, icon }) => (
              <DomainCompareRow
                key={scoreKey}
                icon={icon}
                label={label}
                olderScore={sessionA[scoreKey]}
                newerScore={sessionB[scoreKey]}
              />
            ))}
          </div>
        </div>

        {/* ── Action buttons ── */}
        <div className="space-y-2 pt-2">
          <Button
            variant="outline"
            className="w-full h-11"
            onClick={() => navigate(`/autism-results/${sessionB.session_id}`)}
          >
            View Latest Full Results
            <ChevronRight className="w-4 h-4 ml-1" />
          </Button>
          <Button
            variant="outline"
            className="w-full h-11"
            onClick={() => setStep("pick")}
          >
            Change Selection
          </Button>
        </div>

      </div>
    </div>
  );
}