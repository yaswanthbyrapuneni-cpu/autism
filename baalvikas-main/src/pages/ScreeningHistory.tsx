import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { EmptyState } from "@/components/ui/empty-state";
import { ClipboardList, Brain, TrendingUp, Minus, AlertCircle, ChevronRight } from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import api from "@/services/api";

interface AutismSession {
  session_id: string;
  session_number: number;
  created_at: string;
  overall_direction: string;
  child_id: string;
  child_name: string;
}

const DIRECTION_CONFIG: Record<string, { icon: any; bg: string; text: string; label: string }> = {
  "Progressing":     { icon: TrendingUp,  bg: "bg-emerald-100", text: "text-emerald-700", label: "Progressing" },
  "Stable":          { icon: Minus,       bg: "bg-sky-100",     text: "text-sky-700",     label: "Stable" },
  "Needs Attention": { icon: AlertCircle, bg: "bg-amber-100",   text: "text-amber-700",   label: "Needs Attention" },
};

export default function ScreeningHistory() {
  const navigate = useNavigate();
  const [loading, setLoading] = useState(true);
  const [sessions, setSessions] = useState<AutismSession[]>([]);

  useEffect(() => {
    loadHistory();
  }, []);

  const loadHistory = async () => {
    try {
      setLoading(true);
      // Load all children, then fetch autism growth for each in parallel
      const children = await ChildrenService.getChildren();
      const results = await Promise.all(
        children.map(async (child) => {
          try {
            const res = await api.get(`/api/autism-screening/children/${child.id}/growth`);
            const payload = (res as any)?.data ?? res;
            const timeline: any[] = payload?.timeline ?? [];
            return timeline.map((s: any) => ({
              ...s,
              child_id: child.id,
              child_name: child.name,
            }));
          } catch {
            return [];
          }
        })
      );
      // Flatten and sort newest first
      const allSessions: AutismSession[] = results
        .flat()
        .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());
      setSessions(allSessions);
    } catch (error: any) {
      console.error("Failed to load screening history:", error);
      toast.error("Failed to load screening history");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading screening history...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Screening History" showBack />

      <div className="px-4 mt-4 space-y-6">
        <div>
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-lg font-semibold text-foreground">
              Recent Screenings
            </h2>
            <span className="text-sm text-muted-foreground">{sessions.length} total</span>
          </div>
          {sessions.length === 0 ? (
            <EmptyState
              icon={ClipboardList}
              title="No screening history"
              description="No screenings found. Start a screening from the Children section."
            />
          ) : (
            <div className="space-y-3">
              {sessions.map((session) => {
                const cfg = DIRECTION_CONFIG[session.overall_direction] ?? DIRECTION_CONFIG["Stable"];
                const DirIcon = cfg.icon;
                return (
                  <div
                    key={session.session_id}
                    onClick={() => navigate(`/autism-results/${session.session_id}`)}
                    className="bg-white rounded-xl border border-border p-4 flex items-center gap-4 cursor-pointer hover:border-primary transition-colors"
                  >
                    <div className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 ${cfg.bg}`}>
                      <Brain className={`w-5 h-5 ${cfg.text}`} />
                    </div>
                    <div className="flex-1 min-w-0">
                      <p className="font-semibold text-sm truncate">{session.child_name}</p>
                      <p className="text-xs text-muted-foreground mt-0.5">
                        Session {session.session_number} •{" "}
                        {new Date(session.created_at).toLocaleDateString("en-IN", {
                          day: "numeric", month: "short", year: "numeric",
                        })}
                      </p>
                    </div>
                    <div className="flex items-center gap-2 shrink-0">
                      <span className={`text-xs font-semibold px-2 py-1 rounded-full ${cfg.bg} ${cfg.text}`}>
                        {cfg.label}
                      </span>
                      <ChevronRight className="w-4 h-4 text-muted-foreground" />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>

      <BottomNav />
    </div>
  );
}