import { cn } from "@/lib/utils";
import { AlertTriangle, CheckCircle, AlertCircle } from "lucide-react";

type RiskLevel = "low" | "medium" | "high";

interface RiskBadgeProps {
  level: RiskLevel;
  showIcon?: boolean;
  size?: "sm" | "md" | "lg";
  className?: string;
}

const riskConfig = {
  low: {
    bg: "bg-green-100",
    text: "text-green-700",
    border: "border-green-200",
    label: "Low Risk",
    icon: CheckCircle,
  },
  medium: {
    bg: "bg-yellow-100",
    text: "text-yellow-700",
    border: "border-yellow-200",
    label: "Medium Risk",
    icon: AlertCircle,
  },
  high: {
    bg: "bg-red-100",
    text: "text-red-700",
    border: "border-red-200",
    label: "High Risk",
    icon: AlertTriangle,
  },
};

const sizeConfig = {
  sm: "px-2 py-0.5 text-xs gap-1",
  md: "px-3 py-1 text-sm gap-1.5",
  lg: "px-4 py-1.5 text-base gap-2",
};

const iconSizeConfig = {
  sm: "w-3 h-3",
  md: "w-4 h-4",
  lg: "w-5 h-5",
};

export function RiskBadge({
  level,
  showIcon = true,
  size = "md",
  className,
}: RiskBadgeProps) {
  const config = riskConfig[level];
  const Icon = config.icon;

  return (
    <span
      className={cn(
        "inline-flex items-center font-semibold rounded-full border",
        config.bg,
        config.text,
        config.border,
        sizeConfig[size],
        className
      )}
    >
      {showIcon && <Icon className={iconSizeConfig[size]} />}
      {config.label}
    </span>
  );
}
