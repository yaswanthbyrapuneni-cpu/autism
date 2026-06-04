import { cn } from "@/lib/utils";
import { ChevronRight } from "lucide-react";
import { RiskBadge } from "./RiskBadge";

const DIRECTION_STYLE: Record<string, { bg: string; text: string }> = {
  "Progressing":     { bg: "bg-emerald-100", text: "text-emerald-700" },
  "Stable":          { bg: "bg-sky-100",     text: "text-sky-700"     },
  "Needs Attention": { bg: "bg-amber-100",   text: "text-amber-700"   },
};

interface ChildCardProps {
  id: string;
  name: string;
  age: string;
  gender: "M" | "F";
  lastScreening?: string;
  riskLevel?: "low" | "medium" | "high";
  score?: number;
  direction?: string;   // autism overall_direction
  onClick?: () => void;
  className?: string;
}

export function ChildCard({
  name,
  age,
  gender,
  lastScreening,
  riskLevel,
  score,
  direction,
  onClick,
  className,
}: ChildCardProps) {
  const genderLabel = gender === "M" ? "Male" : "Female";
  const genderColor = gender === "M" ? "bg-primary/10 text-primary" : "bg-pink-100 text-pink-700";
  const dirStyle = direction ? (DIRECTION_STYLE[direction] ?? { bg: "bg-slate-100", text: "text-slate-600" }) : null;

  return (
    <button
      onClick={onClick}
      className={cn(
        "w-full bg-card rounded-xl p-4 shadow-card hover:shadow-card-hover transition-all duration-200",
        "flex items-center gap-4 text-left group active:scale-[0.99]",
        "focus:outline-none focus:ring-2 focus:ring-primary/50 focus:ring-offset-2",
        className
      )}
    >
      {/* Avatar */}
      <div className={cn("w-14 h-14 rounded-full flex items-center justify-center text-xl font-bold shrink-0", genderColor)}>
        {name.charAt(0).toUpperCase()}
      </div>

      {/* Info */}
      <div className="flex-1 min-w-0">
        <h3 className="font-semibold text-lg text-foreground truncate">{name}</h3>
        <div className="flex items-center gap-2 text-sm text-muted-foreground mt-0.5">
          <span>{age}</span>
          <span>•</span>
          <span>{genderLabel}</span>
        </div>
        {lastScreening && (
          <p className="text-xs text-muted-foreground mt-1">Last: {lastScreening}</p>
        )}
      </div>

      {/* Right side */}
      <div className="flex items-center gap-3 shrink-0">
        {/* Autism direction badge — shown when available */}
        {dirStyle && direction ? (
          <span className={`text-xs font-semibold px-2.5 py-1 rounded-full ${dirStyle.bg} ${dirStyle.text}`}>
            {direction}
          </span>
        ) : score !== undefined ? (
          <div className="text-right">
            <div className="text-2xl font-bold text-foreground">{score}</div>
            <div className="text-xs text-muted-foreground">Score</div>
          </div>
        ) : riskLevel ? (
          <RiskBadge level={riskLevel} size="sm" showIcon={false} />
        ) : null}
        <ChevronRight className="w-5 h-5 text-muted-foreground group-hover:text-foreground transition-colors" />
      </div>
    </button>
  );
}