/** Ícones desenhados no mesmo traço: 22 px, 2 px, pontas e juntas redondas — amigável, não técnico. */
import type { SVGProps } from "react";

type P = SVGProps<SVGSVGElement> & { size?: number };

function Svg({ size = 22, children, ...rest }: P) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {children}
    </svg>
  );
}

export const IconToday = (p: P) => (
  <Svg {...p}>
    <rect x="3" y="5" width="18" height="16" rx="4" />
    <path d="M3 10h18M8 3v4M16 3v4" />
  </Svg>
);
export const IconPlan = (p: P) => (
  <Svg {...p}>
    <rect x="3" y="4" width="18" height="17" rx="4" />
    <path d="M8 10h8M8 15h5" />
  </Svg>
);
export const IconFoods = (p: P) => (
  <Svg {...p}>
    <path d="M4 20h16" />
    <path d="M6 20v-6a6 6 0 0 1 12 0v6" />
    <path d="M12 8V4" />
  </Svg>
);
export const IconTraining = (p: P) => (
  <Svg {...p}>
    <path d="M3 12h2M19 12h2" />
    <rect x="5" y="8" width="3" height="8" rx="1.2" />
    <rect x="16" y="8" width="3" height="8" rx="1.2" />
    <path d="M8 12h8" />
  </Svg>
);
export const IconBody = (p: P) => (
  <Svg {...p}>
    <circle cx="12" cy="6" r="3" />
    <path d="M6 21v-5a6 6 0 0 1 12 0v5" />
  </Svg>
);
export const IconPlus = (p: P) => (
  <Svg {...p}>
    <path d="M12 5v14M5 12h14" />
  </Svg>
);
export const IconPlusCircle = (p: P) => (
  <Svg {...p}>
    <circle cx="12" cy="12" r="9" />
    <path d="M12 8.5v7M8.5 12h7" />
  </Svg>
);
export const IconMinus = (p: P) => (
  <Svg {...p}>
    <path d="M5 12h14" />
  </Svg>
);
export const IconCheck = (p: P) => (
  <Svg {...p}>
    <path d="M5 12.5l4.5 4.5L19 7" />
  </Svg>
);
export const IconClose = (p: P) => (
  <Svg {...p}>
    <path d="M6 6l12 12M18 6L6 18" />
  </Svg>
);
export const IconSearch = (p: P) => (
  <Svg {...p}>
    <circle cx="11" cy="11" r="6" />
    <path d="M15.5 15.5L20 20" />
  </Svg>
);
export const IconWater = (p: P) => (
  <Svg {...p}>
    <path d="M12 3s6 6.6 6 10.2a6 6 0 0 1-12 0C6 9.6 12 3 12 3z" />
  </Svg>
);
export const IconBell = (p: P) => (
  <Svg {...p}>
    <path d="M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9z" />
    <path d="M10 21h4" />
  </Svg>
);
export const IconChevronLeft = (p: P) => (
  <Svg {...p}>
    <path d="M14 6l-6 6 6 6" />
  </Svg>
);
export const IconChevronRight = (p: P) => (
  <Svg {...p}>
    <path d="M10 6l6 6-6 6" />
  </Svg>
);
export const IconUndo = (p: P) => (
  <Svg {...p}>
    <path d="M8 7H4V3" />
    <path d="M4 7a8 8 0 1 1 2 9" />
  </Svg>
);
export const IconCamera = (p: P) => (
  <Svg {...p}>
    <path d="M3 8.5A2.5 2.5 0 0 1 5.5 6h1.7l1.3-2h6l1.3 2h1.7A2.5 2.5 0 0 1 21 8.5v9A2.5 2.5 0 0 1 18.5 20h-13A2.5 2.5 0 0 1 3 17.5z" />
    <circle cx="12" cy="13" r="3.5" />
  </Svg>
);
export const IconBarcode = (p: P) => (
  <Svg {...p}>
    <path d="M4 6v12M8 6v12M12 6v12M16 6v12M20 6v12" />
  </Svg>
);
export const IconMic = (p: P) => (
  <Svg {...p}>
    <rect x="9" y="3" width="6" height="11" rx="3" />
    <path d="M5 11a7 7 0 0 0 14 0M12 18v3" />
  </Svg>
);
export const IconMore = (p: P) => (
  <Svg {...p}>
    <circle cx="12" cy="5" r="1.3" fill="currentColor" />
    <circle cx="12" cy="12" r="1.3" fill="currentColor" />
    <circle cx="12" cy="19" r="1.3" fill="currentColor" />
  </Svg>
);
export const IconSpark = (p: P) => (
  <Svg {...p}>
    <path d="M12 4l1.9 4.6L18.5 10l-4.6 1.9L12 16.5l-1.9-4.6L5.5 10l4.6-1.4z" />
  </Svg>
);
