"use client";

export function QualityRing({
  value,
  size = 132,
  label = "quality",
}: {
  value: number;
  size?: number;
  label?: string;
}) {
  const stroke = size >= 100 ? 9 : size >= 64 ? 6 : 4;
  const radius = (size - stroke) / 2;
  const circumference = 2 * Math.PI * radius;
  const pct = Math.max(0, Math.min(100, value));
  const color = pct >= 85 ? "#2F7F5F" : pct >= 60 ? "#A2721A" : "#B2443C";
  const offset = circumference - (circumference * pct) / 100;
  const numberSize = size >= 100 ? 26 : size >= 64 ? 17 : 13;

  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} className="-rotate-90">
        <circle cx={size / 2} cy={size / 2} r={radius} fill="none" stroke="#E7E9ED" strokeWidth={stroke} />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={radius}
          fill="none"
          stroke={color}
          strokeWidth={stroke}
          strokeLinecap="round"
          strokeDasharray={`${circumference} ${circumference}`}
          strokeDashoffset={offset}
          style={{ transition: "stroke-dashoffset 900ms cubic-bezier(0.16,1,0.3,1)" }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <span className="font-mono font-semibold leading-none text-mist" style={{ fontSize: numberSize }}>
          {Math.round(pct)}
        </span>
        {label ? (
          <span className="mt-1 text-[9px] font-semibold uppercase tracking-[0.16em] text-muted">{label}</span>
        ) : null}
      </div>
    </div>
  );
}
