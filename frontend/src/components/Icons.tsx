import React from "react";

interface IconProps {
  className?: string;
}

const baseProps = (className?: string) => ({
  width: 18,
  height: 18,
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
  "aria-hidden": true,
  className,
});

export const IconMic: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <rect x="9" y="2" width="6" height="12" rx="3" />
    <path d="M5 10a7 7 0 0 0 14 0" />
    <line x1="12" y1="17" x2="12" y2="22" />
    <line x1="8" y1="22" x2="16" y2="22" />
  </svg>
);

export const IconStop: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <rect x="6" y="6" width="12" height="12" rx="2" fill="currentColor" stroke="none" />
  </svg>
);

export const IconSpeaker: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5" />
    <path d="M15.54 8.46a5 5 0 0 1 0 7.07" />
    <path d="M19.07 4.93a10 10 0 0 1 0 14.14" />
  </svg>
);

export const IconReplay: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <path d="M3 12a9 9 0 1 0 3-6.7L3 8" />
    <polyline points="3 3 3 8 8 8" />
  </svg>
);

export const IconUndo: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <polyline points="9 14 4 9 9 4" />
    <path d="M20 20v-7a4 4 0 0 0-4-4H4" />
  </svg>
);

export const IconTrash: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <polyline points="3 6 5 6 21 6" />
    <path d="M19 6l-1 14H6L5 6" />
    <path d="M10 11v6" />
    <path d="M14 11v6" />
    <path d="M9 6V4h6v2" />
  </svg>
);

export const IconWarning: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0Z" />
    <line x1="12" y1="9" x2="12" y2="13" />
    <line x1="12" y1="17" x2="12.01" y2="17" />
  </svg>
);

export const IconCheck: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <polyline points="20 6 9 17 4 12" />
  </svg>
);

export const IconCameraOff: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <line x1="2" y1="2" x2="22" y2="22" />
    <path d="M10.66 6H14l2 2h3a2 2 0 0 1 2 2v5.34" />
    <path d="M15 15a3 3 0 0 1-4.24-4.24" />
    <path d="M21 18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V9a2 2 0 0 1 2-2h1.34" />
  </svg>
);

export const IconUpload: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
    <polyline points="17 8 12 3 7 8" />
    <line x1="12" y1="3" x2="12" y2="15" />
  </svg>
);

export const IconExpand: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <polyline points="15 3 21 3 21 9" />
    <polyline points="9 21 3 21 3 15" />
    <line x1="21" y1="3" x2="14" y2="10" />
    <line x1="3" y1="21" x2="10" y2="14" />
  </svg>
);

export const IconShield: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
  </svg>
);

export const IconSpinner: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)} className={className ? `spin ${className}` : "spin"}>
    <path d="M21 12a9 9 0 1 1-6.219-8.56" />
  </svg>
);

export const IconInfo: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <circle cx="12" cy="12" r="10" />
    <line x1="12" y1="16" x2="12" y2="12" />
    <line x1="12" y1="8" x2="12.01" y2="8" />
  </svg>
);

export const IconSliders: React.FC<IconProps> = ({ className }) => (
  <svg {...baseProps(className)}>
    <line x1="4" y1="6" x2="20" y2="6" />
    <line x1="4" y1="12" x2="20" y2="12" />
    <line x1="4" y1="18" x2="20" y2="18" />
    <circle cx="8" cy="6" r="2" fill="var(--surface)" />
    <circle cx="16" cy="12" r="2" fill="var(--surface)" />
    <circle cx="10" cy="18" r="2" fill="var(--surface)" />
  </svg>
);
