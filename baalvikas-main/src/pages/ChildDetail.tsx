import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import {
  Video, User, Calendar, MapPin, Phone, Brain,
  TrendingUp, Minus, AlertCircle, ChevronRight,
  Users, MessageSquare, Repeat, Star,
} from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import api from "@/services/api";
import type { Child } from "@/types/frontend.types";

// ---------------------------------------------------------------------------
// Autism growth types
// ---------------------------------------------------------------------------
interface GrowthSession {
  session_id:                  string;
  session_number:              number;
  created_at:                  string;
  overall_direction:           "Progressing" | "Stable" | "Needs Attention";
  social_communication_status: string;
  language_pragmatics_status:  string;
  rrb_status:                  string;
  sensory_regulation_status:   string;
  social_communication_score:  number;
  language_pragmatics_score:   number;
  rrb_score:                   number;
  sensory_regulation_score:    number;
  // deltas from previous session (null on first session)
  social_delta:                number | null;
  language_delta:              number | null;
  rrb_delta:                   number | null;
  sensory_delta:               number | null;
}

// ---------------------------------------------------------------------------
// Direction config
// ---------------------------------------------------------------------------
const DIRECTION_CONFIG = {
  "Progressing": {
    icon:      TrendingUp,
    bg:        "bg-emerald-100",
    text:      "text-emerald-700",
    border:    "border-emerald-200",
    label:     "Progressing",
  },
  "Stable": {
    icon:      Minus,
    bg:        "bg-sky-100",
    text:      "text-sky-700",
    border:    "border-sky-200",
    label:     "Stable",
  },
  "Needs Attention": {
    icon:      AlertCircle,
    bg:        "bg-amber-100",
    text:      "text-amber-700",
    border:    "border-amber-200",
    label:     "Needs Attention",
  },
};

const getDirectionConfig = (d: string) =>
  DIRECTION_CONFIG[d as keyof typeof DIRECTION_CONFIG] ?? DIRECTION_CONFIG["Stable"];

// ---------------------------------------------------------------------------
// Status pill colours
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

// Delta arrow: negative delta = improvement (score went down)
const DeltaArrow = ({ delta }: { delta: number | null }) => {
  if (delta === null || Math.abs(delta) < 0.04) return null;
  const improved = delta < 0;
  return (
    <span className={`text-xs font-bold ${improved ? "text-emerald-600" : "text-rose-500"}`}>
      {improved ? "↑" : "↓"}
    </span>
  );
};

// Domain summary row for a single session
const DomainRow = ({
  icon: Icon,
  label,
  status,
  delta,
}: {
  icon: any;
  label: string;
  status: string;
  delta: number | null;
}) => {
  const style = getStatusStyle(status);
  return (
    <div className="flex items-center gap-2">
      <Icon className="w-3.5 h-3.5 text-muted-foreground shrink-0" />
      <span className="text-xs text-muted-foreground w-20 shrink-0 truncate">{label}</span>
      <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${style.bg} ${style.text}`}>
        {status || "—"}
      </span>
      <DeltaArrow delta={delta} />
    </div>
  );
};

// ---------------------------------------------------------------------------
// Main Component
// ---------------------------------------------------------------------------
export default function ChildDetail() {
  const { id }    = useParams();
  const navigate  = useNavigate();

  const [child,           setChild]           = useState<Child | null>(null);
  const [screeningHistory, setScreeningHistory] = useState<ScreeningResult[]>([]);
  const [growthTimeline,  setGrowthTimeline]  = useState<GrowthSession[]>([]);
  const [loading,         setLoading]         = useState(true);
  const [growthLoading,   setGrowthLoading]   = useState(false);

  useEffect(() => {
    loadChildDetails();
  }, [id]);

  const loadChildDetails = async () => {
    if (!id) return;
    try {
      setLoading(true);
      const { child, history } = await ChildrenService.getChildWithHistory(id);
      setChild(child);
      setScreeningHistory(history);
      // Fetch autism growth timeline separately
      loadGrowthTimeline(child.id);
    } catch {
      toast.error("Failed to load child details");
    } finally {
      setLoading(false);
    }
  };

  const loadGrowthTimeline = async (childId: string) => {
    try {
      setGrowthLoading(true);
      const res = await api.get(`/api/autism-screening/children/${childId}/growth`);
      const payload = (res as any)?.data ?? res;
      setGrowthTimeline(payload?.timeline ?? []);
    } catch {
      // Growth timeline is optional — don't block the page if it fails
      setGrowthTimeline([]);
    } finally {
      setGrowthLoading(false);
    }
  };

  const latestGrowth    = growthTimeline[growthTimeline.length - 1] ?? null;

  // ---- Loading state ----
  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading child details...</p>
        </div>
      </div>
    );
  }

  if (!child) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center p-6">
        <div className="text-center">
          <h2 className="text-xl font-semibold mb-2">Child not found</h2>
          <Button onClick={() => navigate("/children")}>Back to Children</Button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Child Details" showBack />

      <div className="px-4 mt-4 space-y-4">

        {/* ── Child info ── */}
        <Card>
          <CardContent className="p-6">
            <div className="flex items-start gap-4 mb-4">
              <div className="w-16 h-16 bg-primary/10 rounded-full flex items-center justify-center">
                <User className="w-8 h-8 text-primary" />
              </div>
              <div className="flex-1">
                <h2 className="text-xl font-bold">{child.name}</h2>
                <p className="text-muted-foreground">
                  {child.age} · {child.gender === "M" ? "Male" : "Female"}
                </p>
              </div>
            </div>
            <div className="space-y-3">
              <div className="flex items-center gap-3 text-sm">
                <User className="w-4 h-4 text-muted-foreground" />
                <span>Parent: {child.parentName}</span>
              </div>
              <div className="flex items-center gap-3 text-sm">
                <Phone className="w-4 h-4 text-muted-foreground" />
                <span>{child.parentPhone}</span>
              </div>
              <div className="flex items-center gap-3 text-sm">
                <MapPin className="w-4 h-4 text-muted-foreground" />
                <span>{child.address}</span>
              </div>
            </div>
          </CardContent>
        </Card>

        {/* ── Action buttons ── */}
        <div className="space-y-2">
          <Button
            onClick={() => {
              sessionStorage.setItem("screeningChildId", child.id);
              sessionStorage.setItem("screeningChildName", child.name);
              sessionStorage.setItem("screeningChildAge", String(child.ageMonths));
              navigate("/autism-screening");
            }}
            fullWidth
            size="lg"
            variant="action"
          >
            <Video className="w-5 h-5 mr-2" />
            Start Screening
          </Button>

          {growthTimeline.length >= 2 && (
            <Button
              variant="outline"
              className="w-full h-11"
              onClick={() => navigate(`/autism-compare/${child.id}`)}
            >
              <TrendingUp className="w-4 h-4 mr-2" />
              Compare Screenings
            </Button>
          )}
        </div>

        {/* ── Autism growth snapshot (latest session) ── */}
        {growthLoading && (
          <Card>
            <CardContent className="p-5 flex items-center gap-3">
              <div className="w-5 h-5 border-2 border-primary border-t-transparent rounded-full animate-spin" />
              <p className="text-sm text-muted-foreground">Loading development profile…</p>
            </CardContent>
          </Card>
        )}

        {!growthLoading && latestGrowth && (() => {
          const cfg = getDirectionConfig(latestGrowth.overall_direction);
          const DirIcon = cfg.icon;
          return (
            <Card className={`border ${cfg.border}`}>
              <CardContent className="p-5">
                <div className="flex items-center justify-between mb-3">
                  <div className="flex items-center gap-2">
                    <Brain className="w-4 h-4 text-primary" />
                    <h3 className="font-semibold text-sm">Autism Development Profile</h3>
                  </div>
                  <span className="text-xs text-muted-foreground">
                    Session {latestGrowth.session_number}
                  </span>
                </div>

                {/* Direction badge */}
                <div className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-full ${cfg.bg} mb-3`}>
                  <DirIcon className={`w-3.5 h-3.5 ${cfg.text}`} />
                  <span className={`text-xs font-bold ${cfg.text}`}>{cfg.label}</span>
                </div>

                {/* Domain statuses */}
                <div className="space-y-2">
                  <DomainRow
                    icon={Users}
                    label="Social"
                    status={latestGrowth.social_communication_status}
                    delta={latestGrowth.social_delta}
                  />
                  <DomainRow
                    icon={MessageSquare}
                    label="Language"
                    status={latestGrowth.language_pragmatics_status}
                    delta={latestGrowth.language_delta}
                  />
                  <DomainRow
                    icon={Repeat}
                    label="Behaviour"
                    status={latestGrowth.rrb_status}
                    delta={latestGrowth.rrb_delta}
                  />
                  <DomainRow
                    icon={Brain}
                    label="Sensory"
                    status={latestGrowth.sensory_regulation_status}
                    delta={latestGrowth.sensory_delta}
                  />
                </div>

                <p className="text-xs text-muted-foreground mt-3">
                  {new Date(latestGrowth.created_at).toLocaleDateString("en-IN", {
                    day: "numeric", month: "long", year: "numeric",
                  })}
                </p>

                <button
                  onClick={() => navigate(`/autism-results/${latestGrowth.session_id}`)}
                  className="mt-3 flex items-center gap-1 text-xs font-semibold text-primary hover:text-primary/80"
                >
                  View full results
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </CardContent>
            </Card>
          );
        })()}

        {/* ── Autism growth timeline (all sessions) ── */}
        {!growthLoading && growthTimeline.length > 1 && (
          <Card>
            <CardContent className="p-5">
              <div className="flex items-center gap-2 mb-4">
                <Star className="w-4 h-4 text-primary" />
                <h3 className="font-semibold text-sm">Growth Timeline</h3>
                <span className="text-xs text-muted-foreground ml-auto">
                  {growthTimeline.length} sessions
                </span>
              </div>

              <div className="relative">
                {/* Vertical line */}
                <div className="absolute left-3 top-2 bottom-2 w-0.5 bg-border" />

                <div className="space-y-4 pl-8">
                  {[...growthTimeline].reverse().map((session) => {
                    const cfg     = getDirectionConfig(session.overall_direction);
                    const DirIcon = cfg.icon;
                    return (
                      <div
                        key={session.session_id}
                        className="relative cursor-pointer group"
                        onClick={() => navigate(`/autism-results/${session.session_id}`)}
                      >
                        {/* Timeline dot */}
                        <div className={`absolute -left-8 top-1 w-6 h-6 rounded-full flex items-center justify-center ${cfg.bg} border-2 border-background shadow-sm`}>
                          <DirIcon className={`w-3 h-3 ${cfg.text}`} />
                        </div>

                        <div className="bg-muted/50 group-hover:bg-muted rounded-xl p-3 transition-colors">
                          <div className="flex items-center justify-between mb-2">
                            <div className="flex items-center gap-2">
                              <span className="text-xs font-bold text-muted-foreground">
                                Session {session.session_number}
                              </span>
                              <span className={`text-xs font-semibold px-2 py-0.5 rounded-full ${cfg.bg} ${cfg.text}`}>
                                {cfg.label}
                              </span>
                            </div>
                            <div className="flex items-center gap-1">
                              <span className="text-xs text-muted-foreground">
                                {new Date(session.created_at).toLocaleDateString("en-IN", {
                                  day: "numeric", month: "short",
                                })}
                              </span>
                              <ChevronRight className="w-3.5 h-3.5 text-muted-foreground" />
                            </div>
                          </div>

                          {/* Domain pills row */}
                          <div className="flex flex-wrap gap-1.5">
                            {[
                              { label: "Social", status: session.social_communication_status, delta: session.social_delta },
                              { label: "Language", status: session.language_pragmatics_status, delta: session.language_delta },
                              { label: "Behaviour", status: session.rrb_status, delta: session.rrb_delta },
                              { label: "Sensory", status: session.sensory_regulation_status, delta: session.sensory_delta },
                            ].map(({ label, status, delta }) => {
                              const s = getStatusStyle(status);
                              return (
                                <div key={label} className="flex items-center gap-0.5">
                                  <span className={`text-xs px-2 py-0.5 rounded-full ${s.bg} ${s.text} font-medium`}>
                                    {label}
                                  </span>
                                  <DeltaArrow delta={delta} />
                                </div>
                              );
                            })}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            </CardContent>
          </Card>
        )}

        {/* ── No autism screenings yet ── */}
        {!growthLoading && growthTimeline.length === 0 && (
          <Card className="border-dashed">
            <CardContent className="p-5 text-center">
              <Brain className="w-8 h-8 text-muted-foreground mx-auto mb-2" />
              <p className="text-sm font-medium text-muted-foreground">No autism screenings yet</p>
              <p className="text-xs text-muted-foreground mt-1">
                Run the first autism screening to start tracking this child's development.
              </p>
            </CardContent>
          </Card>
        )}

      </div>
      <BottomNav />
    </div>
  );
}