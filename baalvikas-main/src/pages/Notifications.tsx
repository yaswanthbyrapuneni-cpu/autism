import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { EmptyState } from "@/components/ui/empty-state";
import { Card, CardContent } from "@/components/ui/card";
import { Bell, AlertCircle, CheckCircle, Clock, Brain } from "lucide-react";
import { ChildrenService } from "@/services";
import api from "@/services/api";

interface Notification {
  id: string;
  type: "alert" | "success" | "info";
  title: string;
  message: string;
  time: string;
  session_id?: string;
  child_id?: string;
}

function timeAgo(dateStr: string): string {
  const diff = Date.now() - new Date(dateStr).getTime();
  const mins = Math.floor(diff / 60000);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.floor(mins / 60);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.floor(hrs / 24);
  return `${days}d ago`;
}

export default function Notifications() {
  const navigate = useNavigate();
  const [notifications, setNotifications] = useState<Notification[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    loadNotifications();
  }, []);

  const loadNotifications = async () => {
    try {
      const children = await ChildrenService.getChildren();
      const results = await Promise.all(
        children.map(async (child) => {
          try {
            const res = await api.get(`/api/autism-screening/children/${child.id}/growth`);
            const payload = (res as any)?.data ?? res;
            const timeline: any[] = payload?.timeline ?? [];
            return timeline.map((s: any) => ({ ...s, child_id: child.id, child_name: child.name }));
          } catch { return []; }
        })
      );

      const allSessions = results.flat().sort(
        (a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
      );

      const notifs: Notification[] = [];

      allSessions.forEach((s) => {
        // Needs Attention alert
        if (s.overall_direction === "Needs Attention") {
          notifs.push({
            id: `alert-${s.session_id}`,
            type: "alert",
            title: "Needs Attention",
            message: `${s.child_name} needs focused support — review their activity plan`,
            time: timeAgo(s.created_at),
            session_id: s.session_id,
            child_id: s.child_id,
          });
        }

        // Screening completed
        notifs.push({
          id: `done-${s.session_id}`,
          type: "success",
          title: "Screening Completed",
          message: `${s.child_name}'s Session ${s.session_number} is ready — ${s.overall_direction}`,
          time: timeAgo(s.created_at),
          session_id: s.session_id,
          child_id: s.child_id,
        });

        // Overdue follow-up
        if (s.next_screening_date && new Date(s.next_screening_date) < new Date()) {
          notifs.push({
            id: `overdue-${s.session_id}`,
            type: "info",
            title: "Follow-up Due",
            message: `${s.child_name}'s next screening was due on ${new Date(s.next_screening_date).toLocaleDateString("en-IN", { day: "numeric", month: "short" })}`,
            time: timeAgo(s.next_screening_date),
            child_id: s.child_id,
          });
        }
      });

      setNotifications(notifs);
    } catch (e) {
      console.error("Failed to load notifications", e);
    } finally {
      setLoading(false);
    }
  };

  const getIcon = (type: string) => {
    switch (type) {
      case "alert":   return <AlertCircle className="w-5 h-5 text-amber-500 shrink-0" />;
      case "success": return <CheckCircle className="w-5 h-5 text-emerald-500 shrink-0" />;
      default:        return <Clock className="w-5 h-5 text-sky-500 shrink-0" />;
    }
  };

  const handleTap = (n: Notification) => {
    if (n.session_id) navigate(`/autism-results/${n.session_id}`);
    else if (n.child_id) navigate(`/children/${n.child_id}`);
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="w-10 h-10 border-4 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader title="Notifications" showBack />

      <div className="px-4 mt-4">
        {notifications.length === 0 ? (
          <EmptyState icon={Bell} title="No notifications" description="You're all caught up!" />
        ) : (
          <div className="space-y-3">
            {notifications.map((n) => (
              <Card
                key={n.id}
                className="cursor-pointer hover:border-primary transition-colors"
                onClick={() => handleTap(n)}
              >
                <CardContent className="p-4">
                  <div className="flex items-start gap-3">
                    {getIcon(n.type)}
                    <div className="flex-1">
                      <div className="flex items-start justify-between mb-0.5">
                        <h3 className="font-semibold text-sm">{n.title}</h3>
                        <span className="text-xs text-muted-foreground ml-2 shrink-0">{n.time}</span>
                      </div>
                      <p className="text-sm text-muted-foreground">{n.message}</p>
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        )}
      </div>

      <BottomNav />
    </div>
  );
}