import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { Card, CardContent } from "@/components/ui/card";
import { Button } from "@/components/ui/button";
import { Loader } from "@/components/ui/loader";
import { RiskBadge } from "@/components/domain/RiskBadge";
import {
  CheckCircle,
  Clock,
  ChevronRight,
  AlertCircle,
  CalendarCheck,
  MessageSquare,
  ThumbsUp,
  ThumbsDown,
  Minus,
} from "lucide-react";
import { toast } from "sonner";
import api from "@/services/api";

// ---------------------------------------------------------------------------
// Types
// ---------------------------------------------------------------------------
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

type TaskObservation = "better" | "same" | "harder" | "";

interface WeekResponse {
  week:           number;
  task_responses: Record<string, TaskObservation>;  // task name → observation
  notes:          string;
  completed:      boolean;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
const formatDate = (iso: string) =>
  new Date(iso).toLocaleDateString("en-IN", {
    weekday: "short", day: "numeric", month: "short",
  });

const isOverdue = (iso: string) => new Date(iso) < new Date();

const tierLevel = (tier: string): "low" | "medium" | "high" =>
  (tier?.toLowerCase() ?? "low") as "low" | "medium" | "high";

// ---------------------------------------------------------------------------
// Observation button — Better / Same / Harder
// ---------------------------------------------------------------------------
function ObservationButton({
  value,
  selected,
  onClick,
}: {
  value:    TaskObservation;
  selected: boolean;
  onClick:  () => void;
}) {
  const config = {
    better: {
      label: "Better",
      icon:  ThumbsUp,
      active: "bg-green-500 text-white border-green-500",
      idle:   "border-green-200 text-green-700 hover:bg-green-50",
    },
    same: {
      label: "Same",
      icon:  Minus,
      active: "bg-yellow-400 text-white border-yellow-400",
      idle:   "border-yellow-200 text-yellow-700 hover:bg-yellow-50",
    },
    harder: {
      label: "Harder",
      icon:  ThumbsDown,
      active: "bg-red-500 text-white border-red-500",
      idle:   "border-red-200 text-red-700 hover:bg-red-50",
    },
    "": { label: "", icon: Minus, active: "", idle: "" },
  }[value];

  if (!config.label) return null;

  const Icon = config.icon;

  return (
    <button
      onClick={onClick}
      className={`flex flex-col items-center gap-1 px-3 py-2 rounded-xl border-2 text-xs font-semibold transition-colors min-w-[64px] ${
        selected ? config.active : config.idle
      }`}
    >
      <Icon className="w-4 h-4" />
      {config.label}
    </button>
  );
}

// ---------------------------------------------------------------------------
// Single followup week card
// ---------------------------------------------------------------------------
function FollowupWeekCard({
  entry,
  response,
  onUpdateResponse,
  onSubmit,
  submitting,
}: {
  entry:            FollowupEntry;
  response:         WeekResponse;
  onUpdateResponse: (week: number, taskName: string, obs: TaskObservation) => void;
  onSubmit:         (week: number, notes: string) => void;
  submitting:       boolean;
}) {
  const [notes, setNotes] = useState(response.notes || "");
  const overdue           = isOverdue(entry.check_date);
  const allAnswered       = entry.tasks.every(
    (t) => response.task_responses[t.task]
  );

  return (
    <Card className={response.completed ? "opacity-60" : ""}>
      <CardContent className="p-4 space-y-4">

        {/* Week header */}
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            {response.completed ? (
              <CheckCircle className="w-5 h-5 text-green-500" />
            ) : overdue ? (
              <AlertCircle className="w-5 h-5 text-red-400" />
            ) : (
              <Clock className="w-5 h-5 text-yellow-500" />
            )}
            <div>
              <p className="font-semibold text-sm">Week {entry.week} Check-In</p>
              <p className="text-xs text-muted-foreground">{formatDate(entry.check_date)}</p>
            </div>
          </div>
          <span
            className={`text-xs font-semibold px-2 py-1 rounded-full ${
              response.completed
                ? "bg-green-100 text-green-700"
                : overdue
                ? "bg-red-100 text-red-700"
                : "bg-yellow-100 text-yellow-700"
            }`}
          >
            {response.completed ? "Done" : overdue ? "Overdue" : "Due"}
          </span>
        </div>

        {/* Tasks — only show if not completed */}
        {!response.completed && (
          <>
            <div className="space-y-4">
              {entry.tasks.map((task) => {
                const obs = response.task_responses[task.task] || "";
                return (
                  <div key={task.task} className="bg-muted/50 rounded-xl p-3 space-y-2">
                    <p className="text-xs font-semibold">{task.task}</p>
                    <p className="text-xs text-muted-foreground leading-snug">
                      {task.instruction}
                    </p>
                    <p className="text-xs text-primary font-medium">
                      Record: {task.record}
                    </p>

                    {/* Observation buttons */}
                    <div className="flex gap-2 pt-1">
                      <p className="text-xs text-muted-foreground self-center mr-1">
                        Compared to last time:
                      </p>
                      {(["better", "same", "harder"] as TaskObservation[]).map((v) => (
                        <ObservationButton
                          key={v}
                          value={v}
                          selected={obs === v}
                          onClick={() => onUpdateResponse(entry.week, task.task, v)}
                        />
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Notes */}
            <div>
              <p className="text-xs font-semibold text-muted-foreground mb-2">
                {entry.notes_prompt}
              </p>
              <textarea
                className="w-full text-sm border rounded-xl px-3 py-2 resize-none bg-background focus:outline-none focus:ring-2 focus:ring-primary"
                rows={3}
                placeholder="Add any notes about this week's activities..."
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
              />
            </div>

            {/* Submit */}
            <Button
              className="w-full h-11 font-semibold"
              disabled={!allAnswered || submitting}
              onClick={() => onSubmit(entry.week, notes)}
            >
              {submitting ? (
                <Loader className="w-4 h-4 mr-2" />
              ) : (
                <CalendarCheck className="w-4 h-4 mr-2" />
              )}
              {allAnswered ? "Submit Check-In" : "Answer all observations to submit"}
            </Button>
          </>
        )}

        {/* Completed summary */}
        {response.completed && (
          <div className="flex items-center gap-2 text-green-700 text-sm">
            <CheckCircle className="w-4 h-4" />
            Check-in submitted
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ---------------------------------------------------------------------------
// Main Page
// ---------------------------------------------------------------------------
export default function AutismFollowup() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate       = useNavigate();

  const [loading,    setLoading]    = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [plan,       setPlan]       = useState<any>(null);
  const [riskTier,   setRiskTier]   = useState("LOW");
  const [responses,  setResponses]  = useState<Record<number, WeekResponse>>({});

  useEffect(() => {
    if (sessionId) fetchData(sessionId);
  }, [sessionId]);

  const fetchData = async (id: string) => {
    try {
      const res  = await api.get(`/api/autism-screening/sessions/${id}/results`);
      const data = (res as any)?.data ?? res;

      setRiskTier(data.risk_tier ?? "LOW");
      setPlan(data.activity_plan);

      // Initialise response state for each followup week
      const schedule: FollowupEntry[] = data.activity_plan?.followup_schedule ?? [];
      const initial: Record<number, WeekResponse> = {};
      schedule.forEach((entry) => {
        initial[entry.week] = {
          week:           entry.week,
          task_responses: {},
          notes:          "",
          completed:      false,
        };
      });
      setResponses(initial);
    } catch {
      toast.error("Failed to load followup schedule");
    } finally {
      setLoading(false);
    }
  };

  const handleUpdateResponse = (
    week: number,
    taskName: string,
    obs: TaskObservation
  ) => {
    setResponses((prev) => ({
      ...prev,
      [week]: {
        ...prev[week],
        task_responses: {
          ...prev[week]?.task_responses,
          [taskName]: obs,
        },
      },
    }));
  };

  const handleSubmit = async (week: number, notes: string) => {
    if (!sessionId) return;

    try {
      setSubmitting(true);

      const response = responses[week];
      await api.post(`/api/autism-screening/sessions/${sessionId}/followup`, {
        week,
        task_responses: response.task_responses,
        notes,
      });

      // Mark week as completed locally
      setResponses((prev) => ({
        ...prev,
        [week]: { ...prev[week], notes, completed: true },
      }));

      toast.success(`Week ${week} check-in submitted!`);
    } catch (err: any) {
      toast.error("Failed to submit check-in. Please try again.");
    } finally {
      setSubmitting(false);
    }
  };

  // ---------------------------------------------------------------------------
  // Loading
  // ---------------------------------------------------------------------------
  if (loading) {
    return (
      <div className="min-h-screen bg-background flex flex-col">
        <PageHeader title="Follow-Up" showBack />
        <div className="flex-1 flex items-center justify-center">
          <Loader className="w-12 h-12 text-primary" />
        </div>
      </div>
    );
  }

  const schedule: FollowupEntry[] = plan?.followup_schedule ?? [];
  const completedCount = Object.values(responses).filter((r) => r.completed).length;

  // ---------------------------------------------------------------------------
  // Render
  // ---------------------------------------------------------------------------
  return (
    <div className="min-h-screen bg-background flex flex-col pb-24">
      <PageHeader title="Follow-Up Check-Ins" showBack />

      <div className="flex-1 p-4 space-y-4">

        {/* ── Summary header ── */}
        <Card>
          <CardContent className="p-4 flex items-center justify-between">
            <div>
              <p className="font-semibold">
                {completedCount} of {schedule.length} check-ins done
              </p>
              <p className="text-sm text-muted-foreground mt-0.5">
                Complete each weekly observation
              </p>
            </div>
            <RiskBadge level={tierLevel(riskTier)} size="sm" />
          </CardContent>
        </Card>

        {/* ── Progress bar ── */}
        {schedule.length > 0 && (
          <div className="h-2 bg-muted rounded-full overflow-hidden">
            <div
              className="h-full bg-primary rounded-full transition-all duration-500"
              style={{ width: `${(completedCount / schedule.length) * 100}%` }}
            />
          </div>
        )}

        {/* ── Guidance note ── */}
        <div className="flex items-start gap-2 bg-muted/60 rounded-xl px-4 py-3">
          <MessageSquare className="w-4 h-4 text-muted-foreground shrink-0 mt-0.5" />
          <p className="text-xs text-muted-foreground leading-relaxed">
            Each check-in takes 5–10 minutes. Observe the child doing one of this week's
            activities, then record what you saw. Be honest — this helps track real progress.
          </p>
        </div>

        {/* ── Week cards ── */}
        {schedule.length === 0 ? (
          <div className="text-center py-10 text-muted-foreground text-sm">
            No follow-up schedule found.
          </div>
        ) : (
          <div className="space-y-4">
            {schedule.map((entry) => (
              <FollowupWeekCard
                key={entry.week}
                entry={entry}
                response={responses[entry.week] ?? {
                  week: entry.week,
                  task_responses: {},
                  notes: "",
                  completed: false,
                }}
                onUpdateResponse={handleUpdateResponse}
                onSubmit={handleSubmit}
                submitting={submitting}
              />
            ))}
          </div>
        )}

        {/* ── All done ── */}
        {completedCount === schedule.length && schedule.length > 0 && (
          <Card className="border-green-200 bg-green-50">
            <CardContent className="p-5 text-center space-y-3">
              <CheckCircle className="w-12 h-12 text-green-500 mx-auto" />
              <p className="font-bold text-green-800">All Check-Ins Complete!</p>
              <p className="text-sm text-green-700">
                Great work tracking {plan?.plan_duration_weeks} weeks of activities.
                Consider a fresh screening to measure progress.
              </p>
              <Button
                className="w-full"
                onClick={() => navigate(`/autism-results/${sessionId}`)}
              >
                View Original Results
                <ChevronRight className="w-4 h-4 ml-1" />
              </Button>
            </CardContent>
          </Card>
        )}

        {/* ── Bottom nav ── */}
        <div className="space-y-3 pt-2">
          <Button
            variant="outline"
            className="w-full h-12"
            onClick={() => navigate(`/autism-activity-plan/${sessionId}`)}
          >
            View Activity Plan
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
