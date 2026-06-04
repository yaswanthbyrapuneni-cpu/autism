import { useEffect, useMemo, useState } from "react";
import { useNavigate, useLocation } from "react-router-dom";
import { PageHeader } from "@/components/layout/PageHeader";
import { BottomNav } from "@/components/layout/BottomNav";
import { ChildCard } from "@/components/domain/ChildCard";
import { EmptyState } from "@/components/ui/empty-state";
import { Input } from "@/components/ui/input";
import { Button } from "@/components/ui/button";
import { Search, Users, Plus } from "lucide-react";
import { ChildrenService } from "@/services";
import { toast } from "sonner";
import api from "@/services/api";
import type { Child } from "@/types/frontend.types";

type FilterKey = "all" | "screened" | "not_screened" | "high_risk";

export default function ChildrenList() {
  const navigate = useNavigate();
  const location = useLocation();
  const [children, setChildren] = useState<Child[]>([]);
  const [loading, setLoading] = useState(true);
  const [searchQuery, setSearchQuery] = useState("");
  const [activeFilter, setActiveFilter] = useState<FilterKey>(
    (location.state as any)?.filter ?? "all"
  );
  // Map of child_id → latest autism direction
  const [directionMap, setDirectionMap] = useState<Record<string, string>>({});

  useEffect(() => {
    loadChildren();
  }, []);

  const loadChildren = async () => {
    try {
      setLoading(true);
      const data = await ChildrenService.getChildrenWithLastScreening();
      setChildren(data);

      // Fetch latest autism direction for each child in background
      const entries = await Promise.all(
        data.map(async (child) => {
          try {
            const res = await api.get(`/api/autism-screening/children/${child.id}/growth`);
            const payload = (res as any)?.data ?? res;
            const timeline: any[] = payload?.timeline ?? [];
            if (timeline.length === 0) return null;
            const latest = timeline[timeline.length - 1];
            return [child.id, latest.overall_direction] as [string, string];
          } catch {
            return null;
          }
        })
      );
      const map: Record<string, string> = {};
      entries.forEach((e) => { if (e) map[e[0]] = e[1]; });
      setDirectionMap(map);
    } catch (error: any) {
      console.error("Failed to load children:", error);
      toast.error("Failed to load children");
    } finally {
      setLoading(false);
    }
  };

  const filteredChildren = useMemo(() => {
    const query = searchQuery.trim().toLowerCase();
    let result = children;

    if (activeFilter === "screened") {
      result = result.filter((child) => directionMap[child.id]);
    } else if (activeFilter === "not_screened") {
      result = result.filter((child) => !directionMap[child.id]);
    } else if (activeFilter === "high_risk") {
      result = result.filter((child) => directionMap[child.id] === "Needs Attention");
    }

    if (!query) return result;
    return result.filter((child) => child.name.toLowerCase().includes(query));
  }, [children, searchQuery, activeFilter, directionMap]);

  if (loading) {
    return (
      <div className="min-h-screen bg-background flex items-center justify-center">
        <div className="text-center">
          <div className="w-16 h-16 border-4 border-primary border-t-transparent rounded-full animate-spin mx-auto mb-4" />
          <p className="text-muted-foreground">Loading children...</p>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-background pb-24">
      <PageHeader
        title="Children"
        subtitle={`${children.length} registered`}
      />

      <div className="px-4 mt-4">
        <div className="relative">
          <Search className="absolute left-4 top-1/2 -translate-y-1/2 w-5 h-5 text-muted-foreground" />
          <Input
            type="text"
            placeholder="Search by name..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="pl-12 h-12"
          />
        </div>
      </div>

      <div className="px-4 mt-3">
        <Button
          onClick={() => navigate("/screening/new", { state: { step: "register" } })}
          className="w-full h-12 gap-2"
        >
          <Plus className="w-5 h-5" />
          New Screening
        </Button>
      </div>

      <div className="px-4 mt-3">
        <div className="flex flex-wrap gap-2">
          {[
            { key: "all", label: "All" },
            { key: "screened", label: "Screened" },
            { key: "not_screened", label: "Not Screened" },
            { key: "high_risk", label: "Needs Attention" },
          ].map((filter) => (
            <button
              key={filter.key}
              onClick={() => setActiveFilter(filter.key as FilterKey)}
              className={[
                "px-4 py-2 rounded-full text-sm font-medium transition-colors",
                activeFilter === filter.key
                  ? "bg-primary text-primary-foreground"
                  : "bg-muted text-muted-foreground hover:bg-muted/80",
              ].join(" ")}
            >
              {filter.label}
            </button>
          ))}
        </div>
      </div>

      <div className="px-4 mt-6">
        {filteredChildren.length === 0 ? (
          <EmptyState
            icon={Users}
            title="No children found"
            description={
              searchQuery
                ? "Try a different search term"
                : "No children registered yet"
            }
          />
        ) : (
          <div className="space-y-3">
            {filteredChildren.map((child) => (
              <ChildCard
                key={child.id}
                id={child.id}
                name={child.name}
                age={child.age}
                gender={child.gender}
                lastScreening={child.lastScreening}
                riskLevel={child.riskLevel}
                score={child.lastScore}
                direction={directionMap[child.id]}
                onClick={() => navigate(`/children/${child.id}`)}
              />
            ))}
          </div>
        )}
      </div>

      <BottomNav />
    </div>
  );
}