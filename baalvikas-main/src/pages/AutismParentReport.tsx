import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Loader } from "@/components/ui/loader";
import { Button } from "@/components/ui/button";
import {
  Printer, ArrowLeft, CheckCircle2, AlertCircle,
  Minus, Heart, Star, BookOpen, Calendar, Phone,
  TrendingUp, ChevronRight,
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
  language_pragmatics:  string;
  rrb:                  string;
  sensory_regulation:   string;
}
interface Evidence {
  social_communication: string[];
  language_pragmatics:  string[];
  rrb:                  string[];
  sensory_regulation:   string[];
}
interface AutismResult {
  session_id:          string;
  status:              string;
  child_id:            string;
  age_months:          number;
  screening_date:      string;
  overall_direction:   string;
  overall_score:       number;
  domain_scores:       DomainScores;
  domain_statuses:     DomainStatuses;
  evidence:            Evidence;
  next_steps:          string;
  strengths:           string[];
  uncertainty:         number;
  next_screening_date: string;
}
interface Activity {
  id:        string;
  title:     string;
  goal:      string;
  steps:     string[];
  duration:  string;
  materials: string[];
  tip:       string;
}
interface WeekActivity { domain: string; activity: Activity; }
interface Week { week: number; focus: string; activities: WeekActivity[]; }
interface ActivityPlan {
  overall_direction:   string;
  age_months:          number;
  plan_duration_weeks: number;
  focus_domains:       string[];
  domain_statuses:     Record<string, string>;
  weekly_plan:         Week[];
  teacher_notes:       string;
  total_activities:    number;
  generated_date:      string;
}
interface ChildInfo {
  name:         string;
  age_months:   number;
  gender:       string;
  parent_name:  string;
  parent_phone: string;
}

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------
const toStrength = (s: number) => Math.round((1 - s) * 100);
const fixEncoding = (s: string) => (s || "").replace(/Ã¢â€°Â¥/g, "≥").replace(/Ã¢â‚¬â„¢/g, "'");

const ageLabel = (m: number) => {
  const y = Math.floor(m / 12);
  const mo = m % 12;
  if (y === 0) return `${mo} months`;
  if (mo === 0) return `${y} year${y > 1 ? "s" : ""}`;
  return `${y} year${y > 1 ? "s" : ""} ${mo} month${mo > 1 ? "s" : ""}`;
};

// Plain-language domain explanations for parents
const DOMAIN_PARENT: Record<string, {
  title: string;
  what:  string;
  goodMeans: string;
  needsMeans: string;
}> = {
  social_communication: {
    title: "Social Communication",
    what:  "This looks at how your child connects with others — do they respond when you call their name, look at you when you speak, point at things they want, and copy simple actions.",
    goodMeans:  "Your child is showing good social awareness and is connecting with people around them in age-appropriate ways.",
    needsMeans: "Your child needs more opportunities to practise connecting with people. This does not mean they cannot learn — with the right activities, most children improve steadily.",
  },
  language_pragmatics: {
    title: "Language & Communication",
    what:  "This looks at how your child communicates — speaking, making sounds, responding to conversation, taking turns in talking, and understanding what others say.",
    goodMeans:  "Your child is communicating well for their age, whether through words, sounds, or gestures.",
    needsMeans: "Your child may benefit from more talking, singing, and turn-taking games at home. Early language support makes a big difference.",
  },
  rrb: {
    title: "Repetitive Behaviours",
    what:  "This looks at whether your child repeats the same movements or actions frequently (like rocking, hand-flapping, or lining up objects). Some repetition is completely normal — this only matters if it is very frequent or interferes with daily life.",
    goodMeans:  "No concerning level of repetitive behaviour was observed. Your child's play appears varied and flexible.",
    needsMeans: "Some repetitive patterns were noted. These can be gently redirected through engaging play and structured activities.",
  },
  sensory_regulation: {
    title: "Sensory & Emotional Regulation",
    what:  "This looks at how your child handles transitions (moving from one activity to another), unexpected sounds or touch, and big emotions — how quickly they settle after getting upset.",
    goodMeans:  "Your child handles changes and sensory experiences well for their age.",
    needsMeans: "Your child may find transitions or sensory experiences overwhelming. Simple routines and preparation before changes can help a great deal.",
  },
};

const OVERALL_PARENT: Record<string, { headline: string; body: string; color: string; bg: string; border: string }> = {
  "Progressing": {
    headline: "Your child is doing well and making good progress.",
    body: "The screening shows your child is developing positively across most areas. Keep up the activities you are doing at home and at school — they are working. Continue the activity plan to maintain this momentum.",
    color: "text-emerald-800", bg: "bg-emerald-50", border: "border-emerald-200",
  },
  "Stable": {
    headline: "Your child's development is steady and on track.",
    body: "The screening shows your child is developing at a consistent pace. There is no cause for immediate concern. The activity plan below is designed to gently support continued growth in the areas that need a little more practice.",
    color: "text-sky-800", bg: "bg-sky-50", border: "border-sky-200",
  },
  "Needs Attention": {
    headline: "Some areas need extra support — and that is perfectly okay.",
    body: "The screening has identified areas where your child would benefit from more structured support. This is not a diagnosis. Many children need extra time and practice in certain areas, and with the right activities done consistently at home and school, most improve significantly. The activity plan below gives you clear, practical steps to follow.",
    color: "text-amber-800", bg: "bg-amber-50", border: "border-amber-200",
  },
};

const getStatusColor = (status: string) => {
  if (["Emerging", "Minimal", "Stable"].includes(status)) return { dot: "bg-emerald-500", text: "text-emerald-700", bg: "bg-emerald-50", border: "border-emerald-200" };
  if (["Developing", "Occasional"].includes(status))        return { dot: "bg-amber-500",   text: "text-amber-700",   bg: "bg-amber-50",   border: "border-amber-200"   };
  return                                                            { dot: "bg-rose-500",    text: "text-rose-700",    bg: "bg-rose-50",    border: "border-rose-200"    };
};

const DOMAIN_ORDER: (keyof DomainScores)[] = [
  "social_communication", "language_pragmatics", "rrb", "sensory_regulation"
];

// ---------------------------------------------------------------------------
// Print styles injected into head
// ---------------------------------------------------------------------------
const PRINT_STYLE = `
  @media print {
    body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .no-print { display: none !important; }
    .page-break { page-break-before: always; }
    * { font-family: 'Segoe UI', system-ui, sans-serif !important; }
  }
`;

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function AutismParentReport() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate      = useNavigate();

  const [result,  setResult]  = useState<AutismResult | null>(null);
  const [plan,    setPlan]    = useState<ActivityPlan | null>(null);
  const [child,   setChild]   = useState<ChildInfo | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Inject print styles
    const style = document.createElement("style");
    style.innerHTML = PRINT_STYLE;
    document.head.appendChild(style);
    return () => { document.head.removeChild(style); };
  }, []);

  useEffect(() => {
    if (sessionId) fetchAll(sessionId);
  }, [sessionId]);

  const fetchAll = async (id: string) => {
    try {
      const [resResult, resPlan] = await Promise.all([
        api.get(`/api/autism-screening/sessions/${id}/results`),
        api.get(`/api/autism-screening/sessions/${id}/activity-plan`).catch(() => null),
      ]);

      const resultData: AutismResult = (resResult as any)?.data ?? resResult;
      setResult(resultData);
      if (resPlan) setPlan((resPlan as any)?.data ?? resPlan);

      // Fetch child info if we have child_id
      if (resultData?.child_id) {
        try {
          const childRes = await api.get(`/api/children/${resultData.child_id}`);
          const childData = (childRes as any)?.data ?? childRes;
          setChild(childData?.child ?? childData);
        } catch { /* child info is optional */ }
      }
    } catch {
      toast.error("Failed to load report data");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-white">
        <div className="text-center space-y-3">
          <Loader className="w-10 h-10 text-blue-600 mx-auto" />
          <p className="text-sm text-slate-500">Preparing report…</p>
        </div>
      </div>
    );
  }

  if (!result) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-white p-6">
        <div className="text-center space-y-3">
          <p className="text-slate-600">Could not load report.</p>
          <Button variant="outline" onClick={() => navigate(-1)}>Go Back</Button>
        </div>
      </div>
    );
  }

  const direction   = result.overall_direction ?? "Stable";
  const overallCfg  = OVERALL_PARENT[direction] ?? OVERALL_PARENT["Stable"];
  const screenDate  = result.screening_date
    ? new Date(result.screening_date).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" })
    : "—";
  const nextDate    = result.next_screening_date
    ? new Date(result.next_screening_date).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" })
    : null;

  const childName   = child?.name ?? "Your Child";
  const parentName  = child?.parent_name ?? "Parent / Guardian";
  const ageStr      = ageLabel(result.age_months ?? child?.age_months ?? 0);

  // Pick 2 activities per week from the plan for the parent summary
  const homeActivities = plan?.weekly_plan?.flatMap(w =>
    w.activities.slice(0, 2).map(a => ({ week: w.week, ...a }))
  ) ?? [];

  return (
    <div className="bg-white min-h-screen">

      {/* ── Toolbar (no-print) ── */}
      <div className="no-print sticky top-0 z-10 bg-white border-b border-slate-200 px-4 py-3 flex items-center justify-between shadow-sm">
        <button onClick={() => navigate(-1)} className="flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900">
          <ArrowLeft className="w-4 h-4" />
          Back
        </button>
        <p className="text-sm font-semibold text-slate-700">Parent Report</p>
        <button
          onClick={() => window.print()}
          className="flex items-center gap-1.5 text-sm font-semibold text-blue-600 hover:text-blue-800"
        >
          <Printer className="w-4 h-4" />
          Print / Save PDF
        </button>
      </div>

      {/* ══════════════════════════════════════════
          REPORT BODY
      ══════════════════════════════════════════ */}
      <div className="max-w-2xl mx-auto px-6 py-8 space-y-8">

        {/* ── Header ── */}
        <div className="border-b-2 border-slate-900 pb-5">
          <div className="flex items-start justify-between">
            <div>
              <h1 className="text-2xl font-bold text-slate-900 leading-tight">
                Developmental Screening Report
              </h1>
              <p className="text-sm text-slate-500 mt-1">Baal Vikas — Early Development Programme</p>
            </div>
            <div className="text-right text-xs text-slate-400 space-y-0.5">
              <p>{screenDate}</p>
              <p className="font-mono text-[10px]">REF: {sessionId?.slice(0, 8).toUpperCase()}</p>
            </div>
          </div>

          {/* Child / Parent info */}
          <div className="mt-4 grid grid-cols-2 gap-4">
            <div className="bg-slate-50 rounded-xl p-3 space-y-1">
              <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Child</p>
              <p className="text-base font-bold text-slate-900">{childName}</p>
              <p className="text-xs text-slate-500">Age: {ageStr}</p>
            </div>
            <div className="bg-slate-50 rounded-xl p-3 space-y-1">
              <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Parent / Guardian</p>
              <p className="text-base font-bold text-slate-900">{parentName}</p>
              <p className="text-xs text-slate-500">Screened on: {screenDate}</p>
            </div>
          </div>
        </div>

        {/* ── What is this report ── */}
        <section>
          <h2 className="text-base font-bold text-slate-800 mb-2 flex items-center gap-2">
            <BookOpen className="w-4 h-4 text-blue-500" />
            What is this report?
          </h2>
          <p className="text-sm text-slate-600 leading-relaxed">
            This report is a summary of a structured developmental screening carried out with <strong>{childName}</strong>.
            During the screening, a short video of your child was analysed to understand how they are developing in four
            key areas that matter for early childhood development.
          </p>
          <p className="text-sm text-slate-600 leading-relaxed mt-2">
            <strong>This is not a diagnosis.</strong> It is a supportive tool to help teachers and parents work together
            to give your child the best possible start. A qualified clinician must be consulted before any clinical decisions are made.
          </p>
        </section>

        {/* ── Overall Summary ── */}
        <section>
          <h2 className="text-base font-bold text-slate-800 mb-3 flex items-center gap-2">
            <Heart className="w-4 h-4 text-rose-400" />
            Overall Summary
          </h2>
          <div className={`rounded-2xl border-2 ${overallCfg.border} ${overallCfg.bg} p-5`}>
            <p className={`text-base font-bold ${overallCfg.color} mb-2`}>{overallCfg.headline}</p>
            <p className={`text-sm leading-relaxed ${overallCfg.color} opacity-90`}>{overallCfg.body}</p>

            {/* Overall direction badge */}
            <div className="mt-4 flex items-center gap-2">
              {direction === "Progressing" && <TrendingUp className="w-4 h-4 text-emerald-600" />}
              {direction === "Stable"      && <Minus      className="w-4 h-4 text-sky-600"     />}
              {direction === "Needs Attention" && <AlertCircle className="w-4 h-4 text-amber-600" />}
              <span className={`text-xs font-bold ${overallCfg.color}`}>
                Overall Assessment: {direction}
              </span>
            </div>
          </div>
        </section>

        {/* ── Strengths ── */}
        {result.strengths && result.strengths.length > 0 && (
          <section>
            <h2 className="text-base font-bold text-slate-800 mb-3 flex items-center gap-2">
              <Star className="w-4 h-4 text-amber-400" />
              What {childName} is doing well
            </h2>
            <div className="bg-amber-50 border border-amber-200 rounded-2xl p-4 space-y-2">
              {result.strengths.map((s, i) => (
                <div key={i} className="flex items-start gap-2.5">
                  <CheckCircle2 className="w-4 h-4 text-amber-500 shrink-0 mt-0.5" />
                  <p className="text-sm text-amber-900 leading-snug">{fixEncoding(s)}</p>
                </div>
              ))}
            </div>
          </section>
        )}

        {/* ── Domain Details ── */}
        <section>
          <h2 className="text-base font-bold text-slate-800 mb-1 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-blue-500" />
            Detailed Findings — Four Developmental Areas
          </h2>
          <p className="text-xs text-slate-500 mb-4">
            Each area was assessed separately. Below is a plain-language explanation of what was observed.
          </p>

          <div className="space-y-4">
            {DOMAIN_ORDER.map((domainKey) => {
              const score    = result.domain_scores?.[domainKey] ?? 0;
              const status   = result.domain_statuses?.[domainKey] ?? "—";
              const evidence = result.evidence?.[domainKey] ?? [];
              const strength = toStrength(score);
              const info     = DOMAIN_PARENT[domainKey];
              const col      = getStatusColor(status);
              const isGood   = ["Emerging", "Minimal", "Stable"].includes(status);

              return (
                <div key={domainKey} className={`rounded-2xl border ${col.border} ${col.bg} overflow-hidden`}>
                  {/* Domain header */}
                  <div className="px-4 pt-4 pb-3">
                    <div className="flex items-center justify-between mb-1">
                      <p className="text-sm font-bold text-slate-800">{info.title}</p>
                      <span className={`text-xs font-bold px-2.5 py-1 rounded-full bg-white border ${col.border} ${col.text}`}>
                        {status}
                      </span>
                    </div>

                    {/* Strength bar */}
                    <div className="flex items-center gap-2 mt-2 mb-3">
                      <div className="flex-1 h-2 bg-white/60 rounded-full overflow-hidden">
                        <div
                          className={`h-full rounded-full ${isGood ? "bg-emerald-500" : status === "Developing" || status === "Occasional" ? "bg-amber-400" : "bg-rose-500"}`}
                          style={{ width: `${strength}%` }}
                        />
                      </div>
                      <span className={`text-xs font-bold w-10 text-right ${col.text}`}>{strength}%</span>
                    </div>

                    {/* Plain language */}
                    <p className="text-xs text-slate-600 leading-relaxed mb-2">
                      <span className="font-semibold">What this means: </span>{info.what}
                    </p>
                    <p className={`text-xs leading-relaxed font-medium ${col.text}`}>
                      {isGood ? `✓ ${info.goodMeans}` : `→ ${info.needsMeans}`}
                    </p>
                  </div>

                  {/* What was observed */}
                  {evidence.length > 0 && (
                    <div className="border-t border-white/50 px-4 py-3 bg-white/40">
                      <p className="text-[10px] font-bold uppercase tracking-widest text-slate-500 mb-2">
                        What was observed during screening
                      </p>
                      <div className="space-y-1.5">
                        {evidence.map((e, i) => (
                          <div key={i} className="flex items-start gap-2">
                            <div className={`w-1.5 h-1.5 rounded-full ${col.dot} mt-1.5 shrink-0`} />
                            <p className="text-xs text-slate-700 leading-snug">{fixEncoding(e)}</p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* ── Page break for print ── */}
        <div className="page-break" />

        {/* ── Activity Plan for Parents ── */}
        {plan && homeActivities.length > 0 && (
          <section>
            <h2 className="text-base font-bold text-slate-800 mb-1 flex items-center gap-2">
              <Calendar className="w-4 h-4 text-purple-500" />
              Activities to Do at Home
            </h2>
            <p className="text-xs text-slate-500 mb-4">
              These activities are designed to support {childName}'s development in a fun, natural way.
              Each takes just 5–15 minutes and needs only simple household items.
              <strong> Consistency matters more than duration</strong> — doing 5 minutes every day is better than 30 minutes once a week.
            </p>

            {plan.weekly_plan.map((week) => (
              <div key={week.week} className="mb-6">
                <div className="flex items-center gap-2 mb-3">
                  <div className="w-6 h-6 rounded-full bg-purple-100 flex items-center justify-center">
                    <span className="text-xs font-bold text-purple-700">{week.week}</span>
                  </div>
                  <p className="text-sm font-bold text-slate-700">Week {week.week} — {week.focus}</p>
                </div>

                <div className="space-y-3 pl-2">
                  {week.activities.map(({ domain, activity }) => (
                    <div key={activity.id} className="border border-slate-200 rounded-xl overflow-hidden">
                      {/* Activity header */}
                      <div className="bg-slate-50 px-4 py-2.5 flex items-center justify-between">
                        <p className="text-sm font-bold text-slate-800">{activity.title}</p>
                        <div className="flex items-center gap-2">
                          <span className="text-[10px] text-slate-400">{activity.duration}</span>
                        </div>
                      </div>

                      <div className="px-4 py-3 space-y-2.5">
                        {/* Goal */}
                        <p className="text-xs text-slate-600">
                          <span className="font-semibold text-slate-700">Goal: </span>{activity.goal}
                        </p>

                        {/* Materials */}
                        {activity.materials?.length > 0 && (
                          <p className="text-xs text-slate-600">
                            <span className="font-semibold text-slate-700">You will need: </span>
                            {activity.materials.join(", ")}
                          </p>
                        )}

                        {/* Steps */}
                        {activity.steps?.length > 0 && (
                          <div>
                            <p className="text-[10px] font-bold uppercase tracking-wide text-slate-400 mb-1.5">How to do it</p>
                            <div className="space-y-1.5">
                              {activity.steps.map((step, i) => (
                                <div key={i} className="flex items-start gap-2">
                                  <span className="text-[10px] font-bold text-purple-600 w-4 shrink-0 mt-0.5">{i + 1}.</span>
                                  <p className="text-xs text-slate-700 leading-snug">{step}</p>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {/* Tip */}
                        {activity.tip && (
                          <div className="bg-amber-50 border border-amber-100 rounded-lg px-3 py-2">
                            <p className="text-xs text-amber-800">
                              <span className="font-bold">💡 Tip: </span>{activity.tip}
                            </p>
                          </div>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </section>
        )}

        {/* ── Things to watch at home ── */}
        {plan?.teacher_notes && (
          <section>
            <h2 className="text-base font-bold text-slate-800 mb-3 flex items-center gap-2">
              <BookOpen className="w-4 h-4 text-indigo-500" />
              What to watch for at home
            </h2>
            <div className="bg-indigo-50 border border-indigo-200 rounded-2xl p-4">
              <p className="text-sm text-indigo-900 leading-relaxed">{plan.teacher_notes}</p>
            </div>
          </section>
        )}

        {/* ── Next steps ── */}
        {result.next_steps && (
          <section>
            <h2 className="text-base font-bold text-slate-800 mb-3 flex items-center gap-2">
              <ChevronRight className="w-4 h-4 text-green-500" />
              Recommended Next Steps
            </h2>
            <div className="bg-green-50 border border-green-200 rounded-2xl p-4">
              <p className="text-sm text-green-900 leading-relaxed">{result.next_steps}</p>
            </div>
          </section>
        )}

        {/* ── Next screening ── */}
        {nextDate && (
          <section>
            <div className="flex items-center gap-3 bg-blue-50 border border-blue-200 rounded-2xl px-4 py-3">
              <Calendar className="w-5 h-5 text-blue-600 shrink-0" />
              <div>
                <p className="text-sm font-bold text-blue-800">Next Recommended Screening</p>
                <p className="text-xs text-blue-600">{nextDate}</p>
              </div>
            </div>
          </section>
        )}

        {/* ── Contact / questions ── */}
        <section>
          <h2 className="text-base font-bold text-slate-800 mb-3 flex items-center gap-2">
            <Phone className="w-4 h-4 text-slate-500" />
            Questions?
          </h2>
          <div className="border border-slate-200 rounded-2xl p-4 space-y-2">
            <p className="text-sm text-slate-600 leading-relaxed">
              If you have any questions about this report or your child's activities, please speak to your child's teacher at the school.
              They have the full details of the screening and can explain anything in this report.
            </p>
            <p className="text-sm text-slate-600 leading-relaxed">
              If you are concerned about your child's development, ask the school to refer you to a developmental paediatrician
              or speech-language therapist for a full clinical assessment.
            </p>
          </div>
        </section>

        {/* ── Disclaimer ── */}
        <section>
          <div className="bg-slate-50 border border-slate-200 rounded-2xl px-4 py-3 space-y-1">
            <p className="text-[10px] font-bold uppercase tracking-widest text-slate-400">Important Notice</p>
            <p className="text-xs text-slate-500 leading-relaxed">
              This report is generated by the Baal Vikas AI screening system and is intended for informational and educational
              purposes only. It is <strong>not a medical diagnosis</strong>. The screening uses video analysis to identify
              developmental patterns — it is a support tool, not a substitute for professional clinical evaluation.
              All clinical decisions must be made by a qualified professional.
            </p>
            <p className="text-xs text-slate-400 mt-1">
              Report generated: {new Date().toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" })} ·
              Session: {sessionId?.slice(0, 8).toUpperCase()}
            </p>
          </div>
        </section>

        {/* Bottom spacer for print */}
        <div className="h-8" />
      </div>
    </div>
  );
}