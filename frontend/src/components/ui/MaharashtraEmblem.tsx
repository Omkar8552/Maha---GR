import React from "react";

interface EmblemProps {
  size?: number;
  className?: string;
}

export const MaharashtraEmblem: React.FC<EmblemProps> = ({ size = 48, className = "" }) => {
  return (
    <div
      style={{ width: size, height: size }}
      className={`relative rounded-full flex items-center justify-center p-0.5 shadow-md bg-gradient-to-b from-amber-300 via-amber-500 to-amber-600 border border-amber-200/60 select-none ${className}`}
    >
      {/* Outer concentric decorative ring */}
      <div className="w-full h-full rounded-full border border-amber-600/40 flex items-center justify-center bg-gradient-to-tr from-amber-500 to-yellow-400">
        <svg
          viewBox="0 0 100 100"
          className="w-[85%] h-[85%] text-amber-950 fill-current drop-shadow-xs"
        >
          {/* Outer Sun Rays / Lotus Petals ring */}
          <circle cx="50" cy="50" r="46" fill="none" stroke="#78350f" strokeWidth="2" strokeDasharray="3 2" opacity="0.6" />
          <circle cx="50" cy="50" r="41" fill="none" stroke="#78350f" strokeWidth="1.5" />
          
          {/* Inner Seal / Deepa (Lamp of knowledge / Rajmudra symbol) */}
          {/* Base pedestal */}
          <path
            d="M 28 72 L 72 72 L 66 66 L 34 66 Z"
            fill="#78350f"
          />
          <path
            d="M 32 66 L 68 66 L 62 56 L 38 56 Z"
            fill="#92400e"
          />
          {/* Lamp Vessel */}
          <path
            d="M 24 54 Q 50 62 76 54 Q 72 48 50 50 Q 28 48 24 54 Z"
            fill="#78350f"
          />
          {/* Central Sacred Flame (Deepstambh / Jyoti) */}
          <path
            d="M 50 20 C 44 32, 40 38, 44 48 C 46 51, 54 51, 56 48 C 60 38, 56 32, 50 20 Z"
            fill="#fef08a"
            stroke="#78350f"
            strokeWidth="1.5"
          />
          {/* Inner Flame Core */}
          <path
            d="M 50 26 C 47 34, 45 38, 47 44 C 48 46, 52 46, 53 44 C 55 38, 53 34, 50 26 Z"
            fill="#ea580c"
          />
          {/* Aura rays */}
          <line x1="50" y1="12" x2="50" y2="17" stroke="#78350f" strokeWidth="2" strokeLinecap="round" />
          <line x1="38" y1="18" x2="42" y2="22" stroke="#78350f" strokeWidth="1.5" strokeLinecap="round" />
          <line x1="62" y1="18" x2="58" y2="22" stroke="#78350f" strokeWidth="1.5" strokeLinecap="round" />
          <line x1="30" y1="28" x2="35" y2="30" stroke="#78350f" strokeWidth="1.5" strokeLinecap="round" />
          <line x1="70" y1="28" x2="65" y2="30" stroke="#78350f" strokeWidth="1.5" strokeLinecap="round" />
        </svg>
      </div>
    </div>
  );
};
