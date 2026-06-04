import { useEffect, useState } from "react";
import { useParams, useNavigate } from "react-router-dom";
import { Loader } from "@/components/ui/loader";
import { ArrowLeft, Printer } from "lucide-react";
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
  rrb:                  string[];
  sensory_regulation:   string[];
  language_pragmatics:  string[];
}
interface AutismResult {
  session_id:        string;
  status:            string;
  child_id:          string;
  age_months:        number;
  screening_date:    string;
  overall_direction: "Progressing" | "Stable" | "Needs Attention";
  overall_score:     number;
  domain_scores:     DomainScores;
  domain_statuses:   DomainStatuses;
  evidence:          Evidence;
  next_steps:        string;
  strengths:         string[];
  uncertainty:       number;
}
interface ChildInfo {
  student_name?: string;
  name?:         string;
  full_name?:    string;
  first_name?:   string;
  age_months?:   number;
}

// ---------------------------------------------------------------------------
// Config
// ---------------------------------------------------------------------------
const DOMAIN_ORDER: { key: keyof DomainScores; statusKey: keyof DomainStatuses; label: string; desc: string }[] = [
  { key: "social_communication", statusKey: "social_communication", label: "Social Communication",    desc: "Response to name, joint attention, imitation, eye contact" },
  { key: "language_pragmatics",  statusKey: "language_pragmatics",  label: "Language & Communication", desc: "Speech output, response timing, turn-taking, prosody"      },
  { key: "rrb",                  statusKey: "rrb",                  label: "Repetitive Behaviours",   desc: "Repetitive motion, restricted play patterns"               },
  { key: "sensory_regulation",   statusKey: "sensory_regulation",   label: "Sensory & Regulation",    desc: "Distress, emotion variance, transitions"                   },
];

const WHY_EXPLAIN: Record<string, string> = {
  social_communication: "This score reflects how the child responded to their name, followed joint attention cues, made eye contact, and imitated gestures like clapping or waving. These are early social milestones that indicate how a child connects with people around them.",
  language_pragmatics:  "This score is based on how much the child spoke during the session, how quickly they responded to speech prompts, whether they engaged in back-and-forth conversation (turn-taking), and the expressiveness of their speech (prosody). Language is assessed both in quantity and quality.",
  rrb:                  "This score measures how much time the child spent in repetitive or rhythmic movements (e.g. hand flapping, rocking, head oscillation). Brief repetitive play is normal; sustained or high-frequency patterns across the session are flagged.",
  sensory_regulation:   "This score reflects the child's emotional stability across the session — including any distress spikes, flat affect (lack of expression), and how the child handled a task transition. Good regulation means the child stayed calm and engaged throughout.",
};

const STATUS_COLOR: Record<string, { badge: string; bar: string; dot: string }> = {
  "Emerging":      { badge: "bg-emerald-100 text-emerald-700", bar: "bg-emerald-500", dot: "bg-emerald-500" },
  "Developing":    { badge: "bg-amber-100 text-amber-700",     bar: "bg-amber-400",   dot: "bg-amber-400"   },
  "Needs Support": { badge: "bg-rose-100 text-rose-700",       bar: "bg-rose-500",    dot: "bg-rose-500"    },
  "Minimal":       { badge: "bg-emerald-100 text-emerald-700", bar: "bg-emerald-500", dot: "bg-emerald-500" },
  "Occasional":    { badge: "bg-amber-100 text-amber-700",     bar: "bg-amber-400",   dot: "bg-amber-400"   },
  "Frequent":      { badge: "bg-rose-100 text-rose-700",       bar: "bg-rose-500",    dot: "bg-rose-500"    },
  "Stable":        { badge: "bg-emerald-100 text-emerald-700", bar: "bg-emerald-500", dot: "bg-emerald-500" },
};
const getStatus = (s: string) => STATUS_COLOR[s] ?? { badge: "bg-slate-100 text-slate-600", bar: "bg-slate-400", dot: "bg-slate-400" };

const DIR_STYLE: Record<string, { border: string; bg: string; text: string }> = {
  "Progressing":    { border: "border-emerald-300", bg: "bg-emerald-50", text: "text-emerald-700" },
  "Stable":         { border: "border-sky-300",     bg: "bg-sky-50",     text: "text-sky-700"     },
  "Needs Attention":{ border: "border-amber-300",   bg: "bg-amber-50",   text: "text-amber-700"   },
};

const ageLabel = (m: number) => {
  const y = Math.floor(m / 12), r = m % 12;
  return y > 0 ? `${y} yr${y > 1 ? "s" : ""}${r > 0 ? ` ${r} mo` : ""}` : `${m} months`;
};

// ---------------------------------------------------------------------------
// Print styles
// ---------------------------------------------------------------------------
const PRINT_STYLE = `
  @media print {
    body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
    .no-print { display: none !important; }
    .page-break { page-break-before: always; }
  }
`;

// ---------------------------------------------------------------------------
// Component
// ---------------------------------------------------------------------------
export default function AutismScreeningReport() {
  const { sessionId } = useParams<{ sessionId: string }>();
  const navigate      = useNavigate();

  const [result,  setResult]  = useState<AutismResult | null>(null);
  const [child,   setChild]   = useState<ChildInfo | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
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
      const res        = await api.get(`/api/autism-screening/sessions/${id}/results`);
      const resultData = (res as any)?.data ?? res;
      setResult(resultData);
      if (resultData?.child_id) {
        try {
          const childRes  = await api.get(`/api/children/${resultData.child_id}`);
          const childData = (childRes as any)?.data ?? childRes;
          setChild(childData?.child ?? childData);
        } catch { /* optional */ }
      }
    } catch {
      toast.error("Failed to load report");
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
      <div className="min-h-screen flex items-center justify-center bg-white p-6 text-center">
        <div>
          <p className="text-slate-600 mb-4">Report not available.</p>
          <button onClick={() => navigate(-1)} className="text-sm text-blue-600 underline">Go back</button>
        </div>
      </div>
    );
  }

  const direction = result.overall_direction ?? "Stable";
  const dirStyle  = DIR_STYLE[direction] ?? DIR_STYLE["Stable"];
  const childName = child?.student_name ?? child?.name ?? child?.full_name ?? child?.first_name ?? "";
  const age       = child?.age_months ?? result.age_months ?? 0;
  const screenDate = result.screening_date
    ? new Date(result.screening_date).toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" })
    : "—";

  return (
    <div className="bg-white min-h-screen">

      {/* ── Toolbar (hidden on print) ── */}
      <div className="no-print sticky top-0 z-10 bg-white border-b border-slate-200 px-4 py-3 flex items-center justify-between shadow-sm">
        <button
          onClick={() => navigate(-1)}
          className="flex items-center gap-1.5 text-sm text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="w-4 h-4" />
          Back
        </button>
        <p className="text-sm font-semibold text-slate-700">Screening Report</p>
        <button
          onClick={() => window.print()}
          className="flex items-center gap-1.5 text-sm font-semibold text-blue-600 hover:text-blue-800"
        >
          <Printer className="w-4 h-4" />
          Print / Save PDF
        </button>
      </div>

      {/* ── Report body ── */}
      <div className="max-w-2xl mx-auto px-6 py-8 space-y-6">

        {/* Header */}
        <div className="border-b-2 border-slate-800 pb-5">
          <div className="flex items-start justify-between">
            <div>
              <h1 className="text-2xl font-bold text-slate-900">Developmental Screening Report</h1>
              <p className="text-sm text-slate-500 mt-1">Baal Vikas — Early Development Programme</p>
            </div>
            <div className="text-right text-xs text-slate-400 space-y-0.5 mt-1">
              <div>Screened: <span className="font-semibold text-slate-600">{screenDate}</span></div>
              <div className="font-mono">{result.session_id?.slice(0, 16)}…</div>
            </div>
          </div>

          {/* Child info */}
          {(childName || age > 0) && (
            <div className="mt-4 flex gap-6 text-sm">
              {childName && (
                <div>
                  <span className="text-slate-400 text-xs uppercase tracking-wide">Child</span>
                  <p className="font-semibold text-slate-800 mt-0.5">{childName}</p>
                </div>
              )}
              {age > 0 && (
                <div>
                  <span className="text-slate-400 text-xs uppercase tracking-wide">Age</span>
                  <p className="font-semibold text-slate-800 mt-0.5">{ageLabel(age)}</p>
                </div>
              )}
            </div>
          )}
        </div>

        {/* About this report */}
        <div className="bg-blue-50 border border-blue-200 rounded-xl p-4">
          <p className="text-xs font-bold text-blue-700 uppercase tracking-wide mb-2">About This Report</p>
          <p className="text-sm text-blue-800 leading-relaxed">
            This report summarises the child's developmental screening across four clinical domains.
            Each score is based on AI analysis of a structured 7-task video session.{" "}
            <strong>This is a screening tool — not a diagnosis.</strong>{" "}
            Results support early identification and activity planning.
            A qualified clinician must make any formal assessment.
            The <strong>Strength %</strong> shown for each domain is the inverse of concern —
            100% means no concern detected.
          </p>
        </div>

        {/* Overall */}
        <div className={`rounded-xl border-2 p-5 ${dirStyle.border} ${dirStyle.bg}`}>
          <p className={`text-xs font-bold uppercase tracking-widest ${dirStyle.text}`}>Overall Development</p>
          <p className={`text-2xl font-extrabold mt-1 ${dirStyle.text}`}>{direction}</p>
          {result.next_steps && (
            <p className="text-sm text-slate-600 mt-3 leading-relaxed">{result.next_steps}</p>
          )}
        </div>

        {/* Strengths */}
        {(result.strengths ?? []).length > 0 && (
          <div>
            <p className="text-xs font-bold uppercase tracking-wide text-amber-700 mb-2">⭐ Strengths Observed</p>
            <ul className="space-y-1.5">
              {result.strengths.map((s, i) => (
                <li key={i} className="flex items-start gap-2 text-sm text-slate-700">
                  <div className="w-1.5 h-1.5 rounded-full bg-amber-400 mt-1.5 shrink-0" />
                  {s}
                </li>
              ))}
            </ul>
          </div>
        )}

        {/* Domain scores heading */}
        <div className="border-b border-slate-200 pb-2">
          <h2 className="text-base font-bold text-slate-800">Developmental Domain Scores</h2>
        </div>

        {/* How to read */}
        <div className="bg-slate-50 rounded-lg px-4 py-3 text-xs text-slate-500 leading-relaxed">
          <strong>How to read these scores:</strong> Each domain is scored 0–100% strength.
          A higher % means stronger development in that area (less concern).
          Below each score you will find an explanation of <em>what was measured</em> and{" "}
          <em>what was observed</em> during the session.
        </div>

        {/* Domain sections */}
        {DOMAIN_ORDER.map(({ key, statusKey, label, desc }) => {
          const score    = result.domain_scores?.[key]    ?? 0;
          const status   = result.domain_statuses?.[statusKey] ?? "—";
          const evidence = (result.evidence?.[key] ?? [])
            .filter(e => !e.startsWith("model=") && !e.startsWith("concern_probability") && !e.startsWith("predicted_label"));
          const strength = Math.round((1 - score) * 100);
          const st       = getStatus(status);

          return (
            <div key={key} className="border border-slate-200 rounded-xl p-5 space-y-3">

              {/* Domain header */}
              <div className="flex items-start justify-between gap-3">
                <div>
                  <p className="font-bold text-slate-800">{label}</p>
                  <p className="text-xs text-slate-400 mt-0.5">{desc}</p>
                </div>
                <span className={`shrink-0 text-xs font-semibold px-3 py-1 rounded-full ${st.badge}`}>
                  {status}
                </span>
              </div>

              {/* Strength bar */}
              <div className="flex items-center gap-3">
                <div className="flex-1 h-2.5 bg-slate-100 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full ${st.bar}`}
                    style={{ width: `${strength}%` }}
                  />
                </div>
                <span className="text-sm font-bold text-slate-800 w-10 text-right">{strength}%</span>
                <span className="text-xs text-slate-400">strength</span>
              </div>

              {/* Why this score */}
              <div className="bg-slate-50 rounded-lg p-4 space-y-3">
                <div>
                  <p className="text-xs font-bold text-slate-500 uppercase tracking-wide mb-1">Why this score?</p>
                  <p className="text-sm text-slate-600 leading-relaxed">{WHY_EXPLAIN[key] ?? ""}</p>
                </div>

                <div>
                  <p className="text-xs font-bold text-slate-500 uppercase tracking-wide mb-1">What was observed</p>
                  {evidence.length > 0 ? (
                    <ul className="space-y-1.5">
                      {evidence.map((e, i) => (
                        <li key={i} className="flex items-start gap-2 text-sm text-slate-700">
                          <div className={`w-1.5 h-1.5 rounded-full ${st.dot} mt-1.5 shrink-0`} />
                          {e}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-sm text-slate-400 italic">No specific concerns flagged in this domain.</p>
                  )}
                </div>
              </div>

            </div>
          );
        })}

        {/* Low confidence note */}
        {result.uncertainty >= 0.5 && (
          <div className="bg-amber-50 border border-amber-200 rounded-lg px-4 py-3 text-sm text-amber-700">
            ⚠️ Video quality or session length may have affected accuracy. Consider re-screening for a more reliable assessment.
          </div>
        )}

        {/* Disclaimer */}
        <div className="border-t border-slate-200 pt-4 text-xs text-slate-400 leading-relaxed">
          <strong>Disclaimer:</strong> Baal Vikas is an AI-assisted developmental screening system.
          Results are intended to support teachers and caregivers in early identification — they are
          not a clinical diagnosis. Please consult a qualified developmental paediatrician,
          speech-language pathologist, or psychologist for formal evaluation.
          Report generated on {new Date().toLocaleDateString("en-IN", { day: "numeric", month: "long", year: "numeric" })}.
        </div>

      </div>
    </div>
  );
}