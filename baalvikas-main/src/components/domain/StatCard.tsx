import { cn } from "@/lib/utils";
import { LucideIcon } from "lucide-react";
interface StatCardProps {
  icon: LucideIcon;
  label: string;
  value: string | number;
  trend?: {
    value: number;
    isPositive: boolean;
  };
  variant?: "default" | "primary" | "success" | "warning" | "danger";
  onClick?: () => void;
  className?: string;
}
const variantConfig = {
  default: {
    bg: "bg-card",
    iconBg: "bg-muted",
    iconColor: "text-muted-foreground"
  },
  primary: {
    bg: "bg-card",
    iconBg: "bg-blue-100",
    iconColor: "text-blue-600"
  },
  success: {
    bg: "bg-card",
    iconBg: "bg-green-100",
    iconColor: "text-green-600"
  },
  warning: {
    bg: "bg-card",
    iconBg: "bg-yellow-100",
    iconColor: "text-yellow-700"
  },
  danger: {
    bg: "bg-card",
    iconBg: "bg-red-100",
    iconColor: "text-red-600"
  }
};
export function StatCard({
  icon: Icon,
  label,
  value,
  trend,
  variant = "default",
  onClick,
  className
}: StatCardProps) {
  const config = variantConfig[variant];
  const Component = onClick ? "button" : "div";
  return <Component onClick={onClick} className={cn("rounded-xl p-4 shadow-card transition-all duration-200", config.bg, onClick && "hover:shadow-card-hover active:scale-[0.98] cursor-pointer", onClick && "focus:outline-none focus:ring-2 focus:ring-primary/50 focus:ring-offset-2", className)}>
      <div className="flex items-start gap-3">
        <div className={cn("w-11 h-11 rounded-full flex items-center justify-center shrink-0", config.iconBg)}>
          <Icon className={cn("w-5 h-5", config.iconColor)} />
        </div>
        <div className="flex-1 min-w-0">
          <p className="text-sm text-muted-foreground font-medium truncate text-justify">{label}</p>
          <div className="flex items-baseline gap-2 mt-0.5">
            <span className="text-2xl font-bold text-foreground">{value}</span>
            {trend && <span className={cn("text-sm font-medium", trend.isPositive ? "text-success" : "text-danger")}>
                {trend.isPositive ? "+" : ""}{trend.value}%
              </span>}
          </div>
        </div>
      </div>
    </Component>;
}
