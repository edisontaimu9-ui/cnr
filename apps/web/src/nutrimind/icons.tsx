import type { ComponentChildren } from "preact";

const Line = ({ size = 16, children }: { size?: number; children: ComponentChildren }) => (
  <svg width={size} height={size} viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{children}</svg>
);
export const Send = () => <Line size={18}><path d="M3 10h13M11 4.5 16.5 10 11 15.5" /></Line>;
export const Stop = () => <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><rect x="3" y="3" width="10" height="10" rx="2" fill="currentColor" /></svg>;
export const Scan = () => <Line size={20}><path d="M3 6.5V4.8A1.8 1.8 0 0 1 4.8 3h1.7M13.5 3h1.7A1.8 1.8 0 0 1 17 4.8v1.7M17 13.5v1.7a1.8 1.8 0 0 1-1.8 1.8h-1.7M6.5 17H4.8A1.8 1.8 0 0 1 3 15.2v-1.7M6.5 7v6M9 7v6M11 7v6M13.5 7v6" /></Line>;
export const Photos = () => <Line size={20}><rect x="3" y="4" width="14" height="12" rx="2" /><circle cx="7.5" cy="8.5" r="1.3" /><path d="M3.5 14l4-3.6 3 2.6 2.5-2.2 3.5 3.2" /></Line>;
export const History = () => <Line><circle cx="10" cy="10" r="7.2" /><path d="M10 5.8V10l2.8 1.8" /></Line>;
export const Branch = () => <Line><circle cx="5" cy="4.5" r="2" /><circle cx="5" cy="15.5" r="2" /><circle cx="15" cy="7.5" r="2" /><path d="M5 6.5v7M15 9.5c0 2.8-3 3-6.2 3.5-1.5.2-3.8.5-3.8 1.1" /></Line>;
export const Again = () => <Line><path d="M16.5 10a6.5 6.5 0 1 1-2-4.6M16.8 2.8V6h-3.2" /></Line>;
export const Edit = () => <Line><path d="M3 17l.8-3.8L13.5 3.8a1.75 1.75 0 0 1 2.5 2.5L6.9 15.5 3 17zM12 5.3 14.8 8" /></Line>;
export const Thumb = ({ down = false }: { down?: boolean }) => <Line><g transform={down ? "rotate(180 10 10)" : undefined}><path d="M6.3 9v7.2H3.5V9h2.8zm0 0 2.9-5.7c1.2 0 2.1 1 1.9 2.2L10.5 7.5H15c1.1 0 1.9 1 1.6 2l-1.1 5.2a1.8 1.8 0 0 1-1.8 1.5H6.3" /></g></Line>;
