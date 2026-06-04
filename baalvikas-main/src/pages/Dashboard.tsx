import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { BottomNav } from "@/components/layout/BottomNav";
import { StatCard } from "@/components/domain/StatCard";
import { Button } from "@/components/ui/button";
import { Users, Video, AlertTriangle, CheckCircle, ClipboardList, ChevronRight, Bell, Brain, TrendingUp, Minus, AlertCircle } from "lucide-react";
import { ChildrenService, FollowUpService } from "@/services";
import { getWorkerName } from "@/lib/auth";
import { toast } from "sonner";
import api from "@/services/api";
import type { Child } from "@/types/frontend.types";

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

export default function Dashboard() {
  const navigate = useNavigate();
  
  const [loading, setLoading] = useState(true);
  const [stats, setStats] = useState({
    totalChildren: 0,
    screenedThisMonth: 0,
    needsAttentionCount: 0,
    followUpsDue: 0,
  });
  const [recentSessions, setRecentSessions] = useState<AutismSession[]>([]);

  useEffect(() => {
    loadDashboardData();
  }, []);

  const loadDashboardData = async () => {
    try {
      setLoading(true);

      const [children, followUpStats] = await Promise.all([
        ChildrenService.getChildren(),
        FollowUpService.getFollowUpStats(),
      ]);

      // Fetch autism growth for all children in parallel
      const growthResults = await Promise.all(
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

      const allSessions: AutismSession[] = growthResults
        .flat()
        .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime());

      // Stats derived from autism sessions
      const now = new Date();
      const screenedThisMonth = allSessions.filter((s) => {
        const d = new Date(s.created_at);
        return d.getMonth() === now.getMonth() && d.getFullYear() === now.getFullYear();
      // deduplicate by child — only count unique children screened this month
      }).reduce((acc: Set<string>, s) => { acc.add(s.child_id); return acc; }, new Set<string>()).size;

      const needsAttentionCount = allSessions.filter(
        (s) => s.overall_direction === "Needs Attention"
      ).reduce((acc: Set<string>, s) => { acc.add(s.child_id); return acc; }, new Set<string>()).size;

      setStats({
        totalChildren: children.length,
        screenedThisMonth,
        needsAttentionCount,
        followUpsDue: followUpStats.pending,
      });

      setRecentSessions(allSessions.slice(0, 3));
    } catch (error: any) {
      console.error("Failed to load dashboard:", error);
      toast.error("Failed to load dashboard data");
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading dashboard...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      {/* Header */}
      <header className="bg-primary text-primary-foreground px-4 pt-6 pb-8">
        <div className="flex items-center justify-between mb-4">
          <div>
            <p className="text-primary-foreground/70 text-sm">Welcome back,</p>
            <h1 className="text-xl font-bold">{getWorkerName() || "Worker"}</h1>
          </div>
          <button 
            onClick={() => navigate("/notifications")} 
            className="w-10 h-10 rounded-full bg-primary-foreground/20 flex items-center justify-center relative"
          >
            <Bell className="w-5 h-5" />
          </button>
        </div>
        <p className="text-primary-foreground/80 text-sm">Developmental Screening Programme</p>
      </header>

      {/* Quick Action */}
      <div className="px-4 -mt-4 my-[10px]">
        <Button 
          onClick={() => navigate("/screening/new", { state: { step: "register" } })} 
          variant="action" 
          fullWidth 
          className="shadow-lg gap-3"
        >
          <Video className="w-6 h-6" />
          Start New Screening
        </Button>
      </div>

      {/* Stats Grid */}
      <div className="px-4 mt-6">
        <h2 className="text-lg font-semibold text-foreground mb-3">Overview</h2>
        <div className="grid grid-cols-2 gap-3 stagger-children">
          <StatCard 
            icon={Users} 
            label="Total Children" 
            value={stats.totalChildren} 
            variant="primary" 
            onClick={() => navigate("/children")} 
          />
          <StatCard 
            icon={CheckCircle} 
            label="Screened This Month" 
            value={stats.screenedThisMonth} 
            variant="success" 
          />
          <StatCard 
            icon={AlertTriangle} 
            label="Needs Attention" 
            value={stats.needsAttentionCount} 
            variant="danger" 
            onClick={() => navigate("/children", { state: { filter: "high_risk" } })} 
          />
          <StatCard 
            icon={ClipboardList} 
            label="Follow-ups Due" 
            value={stats.followUpsDue} 
            variant="warning" 
            onClick={() => navigate("/followups")} 
          />
        </div>
      </div>

      {/* Recent Screenings */}
      <div className="px-4 mt-6">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-lg font-semibold text-foreground">
            Recent Screenings
          </h2>
          <button 
            onClick={() => navigate("/history")} 
            className="text-sm text-primary font-medium flex items-center gap-1"
          >
            View All <ChevronRight className="w-4 h-4" />
          </button>
        </div>
        {recentSessions.length === 0 ? (
          <p className="text-sm text-muted-foreground">No screenings yet. Start one above!</p>
        ) : (
          <div className="space-y-3">
            {recentSessions.map((session) => {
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

      <BottomNav />
    </div>
  );
}