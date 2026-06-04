import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Loader } from "@/components/ui/loader";
import {
  ChevronDown,
  ChevronUp,
  Clock,
  Package,
  Lightbulb,
  Calendar,
  CheckCircle,
  Circle,
  Users,
  Repeat,
  Brain,
  MessageSquare,
  ArrowRight,
  TrendingUp,
  Minus,
  AlertCircle,
  ClipboardCheck,
  Info,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
interface Activity {
  id:        string;
  title:     string;
  goal:      string;
  steps:     string[];
  duration:  string;
  materials: string[];
  tip:       string;
}

interface WeekActivity {
  domain:   string;
  activity: Activity;
}

interface Week {
  week:       number;
  focus:      string;
  activities: WeekActivity[];
}

interface FollowupTask {
  task:        string;
  instruction: string;
  record:      string;
}

interface FollowupEntry {
  week:         number;
  check_date:   string;
  tasks:        FollowupTask[];
  notes_prompt: string;
}

interface ActivityPlan {
  overall_direction:   string;
  age_months:          number;
  age_band:            string;
  plan_duration_weeks: number;
  focus_domains:       string[];
  domain_statuses:     Record<string, string>;
  weekly_plan:         Week[];
  followup_schedule:   FollowupEntry[];
  teacher_notes:       string;
  is_followup_plan:    boolean;
  total_activities:    number;
  generated_date:      string;
}

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------
const DOMAIN_LABELS: Record<string, string> = {
  social_communication: "Social Communication",
  language_pragmatics:  "Language & Pragmatics",
  rrb:                  "Repetitive Behaviours",
  sensory_regulation:   "Sensory & Regulation",
};

const DOMAIN_ICONS: Record<string, any> = {
  social_communication: Users,
  language_pragmatics:  MessageSquare,
  rrb:                  Repeat,
  sensory_regulation:   Brain,
};

const DOMAIN_COLORS: Record<string, string> = {
  social_communication: "bg-blue-100 text-blue-700",
  language_pragmatics:  "bg-purple-100 text-purple-700",
  rrb:                  "bg-orange-100 text-orange-700",
  sensory_regulation:   "bg-teal-100 text-teal-700",
};

const DIRECTION_CONFIG = {
  "Progressing": {
    icon:    TrendingUp,
    bg:      "bg-emerald-100",
    text:    "text-emerald-700",
    border:  "border-emerald-200",
  },
  "Stable": {
    icon:    Minus,
    bg:      "bg-sky-100",
    text:    "text-sky-700",
    border:  "border-sky-200",
  },
  "Needs Attention": {
    icon:    AlertCircle,
    bg:      "bg-amber-100",
    text:    "text-amber-700",
    border:  "border-amber-200",
  },
};

const getDirectionConfig = (d: string) =>
  DIRECTION_CONFIG[d as keyof typeof DIRECTION_CONFIG] ?? DIRECTION_CONFIG["Stable"];

const formatDate = (iso?: string) => {
  if (!iso) return "Pending";
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) return "Pending";
  return dt.toLocaleDateString("en-IN", { day: "numeric", month: "short" });
};

const asArray = (value: any): any[] => (Array.isArray(value) ? value : []);

const deriveAgeBand = (ageMonths: number) => {
  if (ageMonths < 24) return "infant";
  if (ageMonths < 48) return "toddler";
  if (ageMonths < 84) return "preschool";
  return "school";
};

const normalizeActivity = (raw: any, fallbackId: string): Activity => ({
  id:        String(raw?.id ?? fallbackId),
  title:     String(raw?.title ?? "Activity"),
  goal:      String(raw?.goal ?? ""),
  steps:     asArray(raw?.steps).map((s) => String(s)),
  duration:  String(raw?.duration ?? "5-10 min"),
  materials: asArray(raw?.materials).map((m) => String(m)),
  // "tip" in old plans, "parent_note" in new Gemini plans
  tip:       String(raw?.tip ?? raw?.parent_note ?? ""),
});

const normalizeWeekActivity = (raw: any, idx: number): WeekActivity => {
  const domain = String(raw?.domain ?? raw?.activity?.domain ?? "social_communication");
  const activityRaw = raw?.activity ?? raw;
  return {
    domain,
    activity: normalizeActivity(activityRaw, `activity_${idx + 1}`),
  };
};

const normalizeWeeklyPlan = (rawPlan: any): Week[] => {
  const weeksRaw = Array.isArray(rawPlan)
    ? rawPlan
    : Array.isArray(rawPlan?.weekly_plan)
    ? rawPlan.weekly_plan
    : Array.isArray(rawPlan?.activities)
    ? rawPlan.activities
    : [];

  if (weeksRaw.length === 0) return [];

  const looksLikeWeekObjects = weeksRaw.every(
    (w: any) => w && typeof w === "object" && ("week" in w || "activities" in w)
  );

  if (!looksLikeWeekObjects) {
    return [
      {
        week: 1,
        focus: "",
        activities: weeksRaw.map((a: any, i: number) => normalizeWeekActivity(a, i)),
      },
    ];
  }

  return weeksRaw.map((w: any, wIdx: number) => ({
    // old plans use "week", new Gemini plans use "week_number"
    week: Number(w?.week ?? w?.week_number ?? wIdx + 1),
    // old plans use "focus", new Gemini plans use "theme"
    focus: typeof w?.focus === "string" ? w.focus : (typeof w?.theme === "string" ? w.theme : ""),
    activities: asArray(w?.activities).map((a: any, aIdx: number) =>
      normalizeWeekActivity(a, aIdx)
    ),
  }));
};

const normalizeFollowup = (rawFollowup: any): FollowupEntry[] => {
  return asArray(rawFollowup).map((entry: any, idx: number) => {
    const week = Number(entry?.week ?? idx + 1);
    const tasks =
      asArray(entry?.tasks).length > 0
        ? asArray(entry.tasks).map((t: any) => ({
            task: String(t?.task ?? "Check-in"),
            instruction: String(t?.instruction ?? ""),
            record: String(t?.record ?? ""),
          }))
        : asArray(entry?.check_items).map((q: any, qIdx: number) => ({
            task: `Check ${qIdx + 1}`,
            instruction: String(q),
            record: "Observe and record",
          }));

    return {
      week,
      check_date:
        typeof entry?.check_date === "string"
          ? entry.check_date
          : new Date(Date.now() + week * 7 * 24 * 60 * 60 * 1000).toISOString(),
      tasks,
      notes_prompt: String(
        entry?.notes_prompt ?? "Record observations for the next screening."
      ),
    };
  });
};

const normalizeActivityPlan = (payload: any): ActivityPlan | null => {
  const weeklyPlan = normalizeWeeklyPlan(payload?.activity_plan);
  if (weeklyPlan.length === 0) return null;

  const ageMonths = Number(payload?.age_months ?? 0);
  const inferredFocusDomains = Array.from(
    new Set(weeklyPlan.flatMap((w) => w.activities.map((a) => a.domain)))
  );
  const totalActivities = weeklyPlan.reduce((sum, w) => sum + w.activities.length, 0);

  return {
    overall_direction:   String(payload?.overall_direction ?? "Stable"),
    age_months:          ageMonths,
    age_band:            String(payload?.age_band ?? deriveAgeBand(ageMonths)),
    plan_duration_weeks: Number(payload?.plan_duration_weeks ?? weeklyPlan.length),
    focus_domains:       asArray(payload?.focus_domains).length > 0
      ? asArray(payload.focus_domains).map((d) => String(d))
      : inferredFocusDomains,
    domain_statuses:
      payload?.domain_statuses && typeof payload.domain_statuses === "object"
        ? payload.domain_statuses
        : {},
    weekly_plan:       weeklyPlan,
    followup_schedule: normalizeFollowup(payload?.followup_schedule),
    teacher_notes:     String(payload?.teacher_notes ?? ""),
    is_followup_plan:  Boolean(payload?.is_followup_plan),
    total_activities:  Number(payload?.total_activities ?? totalActivities),
    generated_date:    String(payload?.generated_date ?? new Date().toISOString()),
  };
};

// ---------------------------------------------------------------------------
// ActivityCard — expandable activity with optional confirmation checkbox
// ---------------------------------------------------------------------------
function ActivityCard({
  domain,
  activity,
  confirmMode,
  confirmed,
  onToggle,
}: {
  domain:      string;
  activity:    Activity;
  confirmMode: boolean;
  confirmed:   boolean;
  onToggle:    (id: string) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const DomainIcon  = DOMAIN_ICONS[domain] ?? Users;
  const domainColor = DOMAIN_COLORS[domain] ?? "bg-gray-100 text-gray-700";

  return (
    <Card className={confirmed && confirmMode ? "border-emerald-300 bg-emerald-50/30" : ""}>
      <CardContent className="p-4">

        {/* Confirmation checkbox row — only shows in confirm mode */}
        {confirmMode && (
          <button
            type="button"
            className="w-full flex items-center gap-3 mb-3 pb-3 border-b cursor-pointer"
            onClick={(event) => {
              event.preventDefault();
              event.stopPropagation();
              onToggle(activity.id);
            }}
          >
            {confirmed
              ? <CheckCircle className="w-5 h-5 text-emerald-600 shrink-0 pointer-events-none" />
              : <Circle className="w-5 h-5 text-muted-foreground shrink-0 pointer-events-none" />}
            <span className={`text-sm font-medium ${confirmed ? "text-emerald-700" : "text-muted-foreground"}`}>
              {confirmed ? "Completed this activity" : "Mark as completed"}
            </span>
          </button>
        )}

        {/* Header */}
        <button
          className="w-full text-left"
          onClick={() => setExpanded(!expanded)}
        >
          <div className="flex items-start gap-3">
            <div className={`w-8 h-8 rounded-full flex items-center justify-center shrink-0 ${domainColor}`}>
              <DomainIcon className="w-4 h-4" />
            </div>
            <div className="flex-1 min-w-0">
              <p className="font-semibold text-sm leading-tight">{activity.title}</p>
              <p className="text-xs text-muted-foreground mt-0.5">{activity.goal}</p>
              <div className="flex items-center gap-3 mt-1.5">
                <span className="flex items-center gap-1 text-xs text-muted-foreground">
                  <Clock className="w-3 h-3" />
                  {activity.duration}
                </span>
                <span className={`text-xs px-2 py-0.5 rounded-full font-medium ${domainColor}`}>
                  {DOMAIN_LABELS[domain] ?? domain}
                </span>
              </div>
            </div>
            {expanded
              ? <ChevronUp   className="w-4 h-4 text-muted-foreground shrink-0 mt-1" />
              : <ChevronDown className="w-4 h-4 text-muted-foreground shrink-0 mt-1" />}
          </div>
        </button>

        {/* Expanded content */}
        {expanded && (
          <div className="mt-4 pt-4 border-t space-y-4">
            {/* Steps */}
            <div>
              <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-2">
                How to do it
              </p>
              <ol className="space-y-2">
                {activity.steps.map((step, i) => (
                  <li key={i} className="flex items-start gap-2">
                    <span className="w-5 h-5 rounded-full bg-primary text-primary-foreground text-xs flex items-center justify-center shrink-0 font-bold mt-0.5">
                      {i + 1}
                    </span>
                    <p className="text-sm leading-snug">{step}</p>
                  </li>
                ))}
              </ol>
            </div>

            {/* Materials */}
            {activity.materials.length > 0 && (
              <div className="flex items-start gap-2">
                <Package className="w-4 h-4 text-muted-foreground shrink-0 mt-0.5" />
                <div>
                  <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-1">
                    Materials
                  </p>
                  <p className="text-sm">{activity.materials.join(", ")}</p>
                </div>
              </div>
            )}

            {/* Tip */}
            <div className="bg-yellow-50 border border-yellow-200 rounded-xl p-3 flex items-start gap-2">
              <Lightbulb className="w-4 h-4 text-yellow-600 shrink-0 mt-0.5" />
              <div>
                <p className="text-xs font-semibold text-yellow-700 mb-0.5">Tip</p>
                <p className="text-sm text-yellow-800 leading-snug">{activity.tip}</p>
              </div>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Main page
// ---------------------------------------------------------------------------
export default function AutismActivityPlan() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate       = useNavigate();

  const [plan,          setPlan]          = useState<ActivityPlan | null>(null);
  const [loading,       setLoading]       = useState(true);
  const [activeWeek,    setActiveWeek]    = useState(1);
  const [showFollowup,  setShowFollowup]  = useState(false);

  // Teacher confirmation state
  const [confirmMode,   setConfirmMode]   = useState(false);
  const [confirmedIds,  setConfirmedIds]  = useState<Set<string>>(new Set());
  const [submitting,    setSubmitting]    = useState(false);
  const [submitted,     setSubmitted]     = useState(false);

  useEffect(() => {
    if (sessionId) fetchPlan(sessionId);
  }, [sessionId]);

  const fetchPlan = async (id: string) => {
    try {
      const res = await api.get(`/api/autism-screening/sessions/${id}/results`);
      const payload = (res as any)?.data ?? res;
      const normalized = normalizeActivityPlan(payload);
      if (normalized) {
        setPlan(normalized);
      } else {
        toast.error("Activity plan not available yet");
      }
    } catch {
      toast.error("Failed to load activity plan");
    } finally {
      setLoading(false);
    }
  };

  const toggleConfirmed = (activityId: string) => {
    setConfirmedIds((prev) => {
      const next = new Set(prev);
      if (next.has(activityId)) next.delete(activityId);
      else next.add(activityId);
      return next;
    });
  };

  const submitConfirmations = async () => {
    if (!sessionId) return;
    if (confirmedIds.size === 0) {
      toast.error("Please mark at least one activity as completed");
      return;
    }

    try {
      setSubmitting(true);
      await api.post(`/api/autism-screening/sessions/${sessionId}/followup`, {
        week:                 activeWeek,
        activities_completed: Array.from(confirmedIds),
        task_responses:       {},
        notes:                `Teacher confirmation for week ${activeWeek}`,
      });
      setSubmitted(true);
      setConfirmMode(false);
      toast.success(`Saved — ${confirmedIds.size} activities confirmed`);
    } catch {
      toast.error("Failed to save confirmations. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  // ---- Loading ----
  if (loading) {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Activity Plan" showBack />
        <div className="flex-1 flex items-center justify-center">
          <Loader className="w-12 h-12 text-primary" />
        </div>
      </div>
    );
  }

  if (!plan) {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Activity Plan" showBack />
        <div className="flex-1 flex flex-col items-center justify-center p-8 text-center gap-4">
          <p className="text-muted-foreground">No activity plan found.</p>
          <Button variant="outline" onClick={() => navigate(-1)}>Go Back</Button>
        </div>
      </div>
    );
  }

  const currentWeek = plan.weekly_plan.find((w) => w.week === activeWeek);
  const allActivityIds = plan.weekly_plan.flatMap((w) =>
    w.activities.map((a) => a.activity.id)
  );
  const direction = plan.overall_direction ?? "Stable";
  const dirCfg    = getDirectionConfig(direction);
  const DirIcon   = dirCfg.icon;

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------
  return (
    <div className="min-h-screen bg-background flex flex-col pb-24">
      <PageHeader title="Activity Plan" showBack />

      <div className="flex-1 p-4 space-y-4">

        {/* ── Plan summary banner ── */}
        <Card className={`border ${dirCfg.border}`}>
          <CardContent className="p-4">
            <div className="flex items-center justify-between mb-3">
              <div>
                <p className="font-semibold">
                  {plan.plan_duration_weeks}-Week Plan
                </p>
                <p className="text-sm text-muted-foreground">
                  {plan.total_activities} activities · {plan.age_band}
                  {plan.is_followup_plan && (
                    <span className="ml-2 text-xs px-2 py-0.5 rounded-full bg-sky-100 text-sky-700 font-medium">
                      Follows up on previous plan
                    </span>
                  )}
                </p>
              </div>
              {/* Direction badge replaces RiskBadge */}
              <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full ${dirCfg.bg}`}>
                <DirIcon className={`w-3.5 h-3.5 ${dirCfg.text}`} />
                <span className={`text-xs font-bold ${dirCfg.text}`}>{direction}</span>
              </div>
            </div>

            {/* Focus domains */}
            <div className="flex flex-wrap gap-2">
              {(plan.focus_domains ?? []).map((d) => {
                const DomainIcon = DOMAIN_ICONS[d] ?? Users;
                const color = DOMAIN_COLORS[d] ?? "bg-gray-100 text-gray-700";
                return (
                  <span key={d} className={`flex items-center gap-1 text-xs px-2.5 py-1 rounded-full font-medium ${color}`}>
                    <DomainIcon className="w-3 h-3" />
                    {DOMAIN_LABELS[d]}
                  </span>
                );
              })}
            </div>
          </CardContent>
        </Card>

        {/* ── Teacher notes ── */}
        {plan.teacher_notes && (
          <div className="flex items-start gap-2 bg-sky-50 border border-sky-200 rounded-xl px-4 py-3">
            <Info className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
            <p className="text-sm text-sky-800 leading-relaxed">{plan.teacher_notes}</p>
          </div>
        )}

        {/* ── Week selector tabs ── */}
        <div className="flex gap-2 overflow-x-auto pb-1 scrollbar-hide">
          {plan.weekly_plan.map((w) => (
            <button
              key={w.week}
              onClick={() => { setActiveWeek(w.week); setConfirmMode(false); }}
              className={`flex-shrink-0 px-4 py-2 rounded-full text-sm font-semibold transition-colors ${
                activeWeek === w.week
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground hover:bg-muted/80"
              }`}
            >
              Week {w.week}
            </button>
          ))}
        </div>

        {/* ── Week focus ── */}
        {currentWeek && (
          <>
            <div className="bg-muted/60 rounded-xl px-4 py-3">
              <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide mb-0.5">
                Week {currentWeek.week} Focus
              </p>
              <p className="text-sm text-foreground leading-snug">{currentWeek.focus}</p>
            </div>

            {/* ── Activities ── */}
            <div className="space-y-3">
              {currentWeek.activities.length === 0 ? (
                <p className="text-sm text-muted-foreground text-center py-4">
                  No activities for this week.
                </p>
              ) : (
                currentWeek.activities.map(({ domain, activity }) => (
                  <ActivityCard
                    key={activity.id}
                    domain={domain}
                    activity={activity}
                    confirmMode={confirmMode}
                    confirmed={confirmedIds.has(activity.id)}
                    onToggle={toggleConfirmed}
                  />
                ))
              )}
            </div>

            {/* ── Teacher confirmation section ── */}
            <Card className="border-2 border-dashed border-primary/30">
              <CardContent className="p-4">
                <div className="flex items-center gap-2 mb-2">
                  <ClipboardCheck className="w-5 h-5 text-primary" />
                  <h3 className="font-semibold text-sm">Before the Next Screening</h3>
                </div>

                {submitted ? (
                  <div className="flex items-center gap-2 py-2">
                    <CheckCircle className="w-5 h-5 text-emerald-600" />
                    <p className="text-sm text-emerald-700 font-medium">
                      Confirmations saved — {confirmedIds.size} activities marked as done.
                    </p>
                  </div>
                ) : confirmMode ? (
                  <>
                    <p className="text-sm text-muted-foreground mb-4 leading-relaxed">
                      Tick each activity you completed this week. This helps the system suggest better activities next time.
                    </p>

                    {/* Quick select buttons */}
                    <div className="flex gap-2 mb-4">
                      <button
                        className="text-xs text-primary font-semibold underline"
                        onClick={() =>
                          setConfirmedIds(new Set(currentWeek.activities.map((a) => a.activity.id)))
                        }
                      >
                        Select all
                      </button>
                      <span className="text-muted-foreground text-xs">·</span>
                      <button
                        className="text-xs text-muted-foreground underline"
                        onClick={() => setConfirmedIds(new Set())}
                      >
                        Clear all
                      </button>
                    </div>

                    {/* Progress count */}
                    <p className="text-xs text-muted-foreground mb-3">
                      {confirmedIds.size} of {currentWeek.activities.length} activities marked
                    </p>

                    <div className="flex gap-2">
                      <Button
                        className="flex-1 h-10"
                        onClick={submitConfirmations}
                        disabled={submitting}
                      >
                        {submitting ? "Saving…" : "Save Confirmations"}
                      </Button>
                      <Button
                        variant="outline"
                        className="h-10 px-4"
                        onClick={() => { setConfirmMode(false); setConfirmedIds(new Set()); }}
                      >
                        Cancel
                      </Button>
                    </div>
                  </>
                ) : (
                  <>
                    <p className="text-sm text-muted-foreground mb-3 leading-relaxed">
                      When you have finished this week's activities, record which ones you completed.
                      This information will be used to personalise the next activity plan.
                    </p>
                    <Button
                      variant="outline"
                      className="w-full h-10"
                      onClick={() => setConfirmMode(true)}
                    >
                      <ClipboardCheck className="w-4 h-4 mr-2" />
                      Record Completed Activities
                    </Button>
                  </>
                )}
              </CardContent>
            </Card>
          </>
        )}

        {/* ── Followup schedule ── */}
        <div>
          <button
            className="w-full flex items-center justify-between py-3 px-1"
            onClick={() => setShowFollowup(!showFollowup)}
          >
            <div className="flex items-center gap-2">
              <Calendar className="w-5 h-5 text-primary" />
              <p className="font-semibold">Follow-Up Schedule</p>
            </div>
            {showFollowup
              ? <ChevronUp   className="w-4 h-4 text-muted-foreground" />
              : <ChevronDown className="w-4 h-4 text-muted-foreground" />}
          </button>

          {showFollowup && (
            <div className="space-y-3">
              {plan.followup_schedule.map((entry) => (
                <Card key={entry.week}>
                  <CardContent className="p-4">
                    <div className="flex items-center justify-between mb-3">
                      <p className="font-semibold text-sm">Week {entry.week} Check-In</p>
                      <span className="text-xs text-muted-foreground bg-muted px-2 py-1 rounded-full">
                        {formatDate(entry.check_date)}
                      </span>
                    </div>

                    <div className="space-y-2">
                      {entry.tasks.map((task, i) => (
                        <div key={i} className="bg-muted/50 rounded-lg p-3">
                          <p className="text-xs font-semibold mb-1">{task.task}</p>
                          <p className="text-xs text-muted-foreground leading-snug mb-2">
                            {task.instruction}
                          </p>
                          <div className="flex items-center gap-1.5">
                            <CheckCircle className="w-3 h-3 text-primary" />
                            <p className="text-xs text-primary font-medium">{task.record}</p>
                          </div>
                        </div>
                      ))}
                    </div>

                    <p className="text-xs text-muted-foreground mt-3 italic">
                      {entry.notes_prompt}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>

        {/* ── Bottom actions ── */}
        <div className="space-y-3 pt-2">
          <Button
            variant="outline"
            className="w-full h-12"
            onClick={() => navigate(`/autism-results/${sessionId}`)}
          >
            View Screening Results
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