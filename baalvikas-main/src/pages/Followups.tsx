import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { EmptyState } from "@/components/ui/empty-state";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { Card, CardContent } from "@/components/ui/card";
import {
  ClipboardList, Clock, AlertCircle, CheckCircle,
  Brain, TrendingUp, Minus, ChevronRight,
} from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import api from "@/services/api";

interface FollowUpItem {
  session_id: string;
  child_id: string;
  child_name: string;
  overall_direction: string;
  session_number: number;
  screened_at: string;
  next_screening_date: string | null;
  status: "pending" | "overdue" | "upcoming";
}

const DIRECTION_CONFIG: Record<string, { bg: string; text: string; label: string }> = {
  "Progressing":     { bg: "bg-emerald-100", text: "text-emerald-700", label: "Progressing" },
  "Stable":          { bg: "bg-sky-100",     text: "text-sky-700",     label: "Stable" },
  "Needs Attention": { bg: "bg-amber-100",   text: "text-amber-700",   label: "Needs Attention" },
};

function deriveStatus(nextDate: string | null, direction: string): "pending" | "overdue" | "upcoming" {
  if (!nextDate) {
    // No next date set — derive from direction
    return direction === "Needs Attention" ? "pending" : "upcoming";
  }
  const due = new Date(nextDate);
  const now = new Date();
  if (due < now) return "overdue";
  return "pending";
}

export default function Followups() {
  const navigate = useNavigate();
  const [allItems, setAllItems] = useState<FollowUpItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [activeTab, setActiveTab] = useState<"pending" | "overdue" | "all">("pending");

  useEffect(() => {
    loadFollowUps();
  }, []);

  const loadFollowUps = async () => {
    try {
      setLoading(true);
      const children = await ChildrenService.getChildren();

      const results = await Promise.all(
        children.map(async (child) => {
          try {
            const res = await api.get(`/api/autism-screening/children/${child.id}/growth`);
            const payload = (res as any)?.data ?? res;
            const timeline: any[] = payload?.timeline ?? [];
            if (timeline.length === 0) return [];

            // Only the latest session per child is actionable for follow-up
            const latest = timeline[timeline.length - 1];
            const status = deriveStatus(latest.next_screening_date ?? null, latest.overall_direction);
            return [{
              session_id:          latest.session_id,
              child_id:            child.id,
              child_name:          child.name,
              overall_direction:   latest.overall_direction,
              session_number:      latest.session_number,
              screened_at:         latest.created_at,
              next_screening_date: latest.next_screening_date ?? null,
              status,
            }] as FollowUpItem[];
          } catch {
            return [];
          }
        })
      );

      setAllItems(results.flat());
    } catch (error: any) {
      console.error("Failed to load follow-ups:", error);
      toast.error("Failed to load follow-ups");
    } finally {
      setLoading(false);
    }
  };

  const filtered = allItems.filter((item) => {
    if (activeTab === "all") return true;
    return item.status === activeTab;
  });

  const getStatusBadge = (status: string) => {
    switch (status) {
      case "overdue":
        return { bg: "bg-rose-100", text: "text-rose-700", icon: AlertCircle, label: "Overdue" };
      case "pending":
        return { bg: "bg-amber-100", text: "text-amber-700", icon: Clock, label: "Pending" };
      default:
        return { bg: "bg-emerald-100", text: "text-emerald-700", icon: CheckCircle, label: "Upcoming" };
    }
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading follow-ups...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Follow-ups" />

      <div className="px-4 mt-4">
        <Tabs value={activeTab} onValueChange={(v) => setActiveTab(v as any)}>
          <TabsList className="w-full grid grid-cols-3">
            <TabsTrigger value="pending">
              Pending {allItems.filter(i => i.status === "pending").length > 0 && (
                <span className="ml-1.5 bg-amber-500 text-white text-xs rounded-full w-5 h-5 flex items-center justify-center">
                  {allItems.filter(i => i.status === "pending").length}
                </span>
              )}
            </TabsTrigger>
            <TabsTrigger value="overdue">
              Overdue {allItems.filter(i => i.status === "overdue").length > 0 && (
                <span className="ml-1.5 bg-rose-500 text-white text-xs rounded-full w-5 h-5 flex items-center justify-center">
                  {allItems.filter(i => i.status === "overdue").length}
                </span>
              )}
            </TabsTrigger>
            <TabsTrigger value="all">All</TabsTrigger>
          </TabsList>

          <TabsContent value={activeTab} className="mt-4">
            {filtered.length === 0 ? (
              <EmptyState
                icon={ClipboardList}
                title="No follow-ups"
                description={
                  activeTab === "pending" ? "No pending follow-ups" :
                  activeTab === "overdue" ? "No overdue follow-ups" :
                  "No follow-ups yet"
                }
              />
            ) : (
              <div className="space-y-3">
                {filtered.map((item) => {
                  const dirCfg = DIRECTION_CONFIG[item.overall_direction] ?? DIRECTION_CONFIG["Stable"];
                  const statusBadge = getStatusBadge(item.status);
                  const StatusIcon = statusBadge.icon;

                  return (
                    <Card
                      key={item.session_id}
                      className="cursor-pointer hover:border-primary transition-colors"
                      onClick={() => navigate(`/autism-results/${item.session_id}`)}
                    >
                      <CardContent className="p-4">
                        <div className="flex items-start gap-3">
                          <div className={`w-10 h-10 rounded-full flex items-center justify-center shrink-0 ${dirCfg.bg}`}>
                            <Brain className={`w-5 h-5 ${dirCfg.text}`} />
                          </div>
                          <div className="flex-1 min-w-0">
                            <div className="flex items-center justify-between mb-1">
                              <p className="font-semibold truncate">{item.child_name}</p>
                              <div className="flex items-center gap-1.5 shrink-0 ml-2">
                                <span className={`text-xs font-semibold px-2 py-0.5 rounded-full flex items-center gap-1 ${statusBadge.bg} ${statusBadge.text}`}>
                                  <StatusIcon className="w-3 h-3" />
                                  {statusBadge.label}
                                </span>
                                <ChevronRight className="w-4 h-4 text-muted-foreground" />
                              </div>
                            </div>
                            <p className="text-xs text-muted-foreground">
                              Session {item.session_number} • Screened{" "}
                              {new Date(item.screened_at).toLocaleDateString("en-IN", {
                                day: "numeric", month: "short", year: "numeric",
                              })}
                            </p>
                            <div className="flex items-center gap-2 mt-2">
                              <span className={`text-xs font-medium px-2 py-0.5 rounded-full ${dirCfg.bg} ${dirCfg.text}`}>
                                {dirCfg.label}
                              </span>
                              {item.next_screening_date && (
                                <span className="text-xs text-muted-foreground">
                                  Next screening:{" "}
                                  {new Date(item.next_screening_date).toLocaleDateString("en-IN", {
                                    day: "numeric", month: "short",
                                  })}
                                </span>
                              )}
                            </div>
                          </div>
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            )}
          </TabsContent>
        </Tabs>
      </div>

      <BottomNav />
    </div>
  );
}