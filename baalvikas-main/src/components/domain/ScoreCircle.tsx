import { cn } from "@/lib/utils";

interface ScoreCircleProps {
  score: number;
  maxScore?: number;
  size?: "sm" | "md" | "lg";
  showLabel?: boolean;
  label?: string;
  riskLevel?: "low" | "medium" | "high";
  className?: string;
}

// Actual hsl values — can't use Tailwind classes on SVG fill/stroke
const getColor = (percentage: number) => {
  if (percentage >= 80) return { stroke: "hsl(142,76%,36%)", fill: "hsl(142,76%,36%)" };   // success green
  if (percentage >= 60) return { stroke: "hsl(160,60%,38%)", fill: "hsl(160,60%,38%)" };   // score-good teal
  if (percentage >= 40) return { stroke: "hsl(38,92%,50%)",  fill: "hsl(38,92%,50%)" };    // warning amber
  return           { stroke: "hsl(0,84%,60%)",  fill: "hsl(0,84%,60%)" };    // danger red
};

const getRiskColor = (riskLevel: "low" | "medium" | "high") => {
  if (riskLevel === "high") return { stroke: "hsl(0,84%,60%)", fill: "hsl(0,84%,60%)" };
  if (riskLevel === "medium") return { stroke: "hsl(38,92%,50%)", fill: "hsl(38,92%,50%)" };
  return { stroke: "hsl(142,76%,36%)", fill: "hsl(142,76%,36%)" };
};

export function ScoreCircle({
  score,
  maxScore = 100,
  size = "md",
  showLabel = true,
  label,
  riskLevel,
  className,
}: ScoreCircleProps) {
  const percentage = Math.min(100, Math.max(0, (score / maxScore) * 100));

  const sizeConfig = {
    sm: { width: 64,  strokeWidth: 6,  fontSize: 16 },
    md: { width: 96,  strokeWidth: 8,  fontSize: 22 },
    lg: { width: 128, strokeWidth: 10, fontSize: 30 },
  };

  const config = sizeConfig[size];
  const radius = (config.width - config.strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference - (percentage / 100) * circumference;
  const color = riskLevel ? getRiskColor(riskLevel) : getColor(percentage);
  const cx = config.width / 2;
  const cy = config.width / 2;

  return (
    <div className={cn("flex flex-col items-center gap-1", className)}>
      <svg width={config.width} height={config.width} viewBox={`0 0 ${config.width} ${config.width}`}>
        {/* Background track — always visible light gray ring */}
        <circle
          cx={cx}
          cy={cy}
          r={radius}
          fill="none"
          stroke="#e5e7eb"
          strokeWidth={config.strokeWidth}
        />
        {/* Progress arc — rotated via SVG g transform, NOT CSS */}
        <g transform={`rotate(-90, ${cx}, ${cy})`}>
          <circle
            cx={cx}
            cy={cy}
            r={radius}
            fill="none"
            stroke={color.stroke}
            strokeWidth={config.strokeWidth}
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffset}
            strokeLinecap="round"
            className="transition-all duration-700"
          />
        </g>
        {/* Score number — inside SVG, no rotation, no stacking issues */}
        <text
          x={cx}
          y={cy}
          textAnchor="middle"
          dominantBaseline="central"
          fill={color.fill}
          fontSize={config.fontSize}
          fontWeight="700"
          fontFamily="Inter, sans-serif"
        >
          {Math.round(score)}
        </text>
      </svg>
      {showLabel && label && (
        <span className="text-muted-foreground font-medium text-sm">
          {label}
        </span>
      )}
    </div>
  );
}
