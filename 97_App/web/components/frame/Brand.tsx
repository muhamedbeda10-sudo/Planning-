"use client";

import { AskLink } from "@/components/AskLink";
import { Logo, type LogoPart } from "hadi-ui";
import { BASE } from "@/lib/api";

// ATC's logo, alive (hadi-ui Logo): calm as a rule, and at work while a plan is being built. It goes home.

const both = (shape: (fill: string) => LogoPart["draw"]) => ({ draw: shape("#1a8150"), dark: shape("#fff") });
/** public/brand/atc-mark.svg, in its three letters */
const MARK: LogoPart[] = [
  { ...both((f) => <polygon fill={f} points="222.6 7.9 0 619.7 186.7 619.7 312.4 265.2 391.2 475 261.3 477.8 261.3 619.7 629 619.7 405.1 7.9 222.6 7.9" />), to: [-0.5, 0] },
  { ...both((f) => <path fill={f} d="M492.2,7.9l48.4,139.9h163.1c13.8,9.8,16.6,22.3,16.6,22.3v449.7h172.8V184.1c-5.6-29.3,19.3-30.8,19.3-30.8h87.1V7.8h-507.4l.1.1Z" />), to: [0, -0.5] },
  { ...both((f) => <path fill={f} d="M1134.4,0s-62.2,8.4-60.1,74.9c2.1,66.6,0,494.5,0,494.5,0,0,6.3,50.3,54,50.3h365l53.9-142.6-246.8,2.1s-53.9-14.7-53.9-52.4l2-241.3s12.4-35.7,62.2-37.8l176.3,2.1L1547.1,0h-412.7,0Z" />), to: [0.5, 0] },
];

export const Mark = ({ works }: { works: boolean }) => (
  <AskLink href="/" className="home-link" aria-label="ATC: home"><Logo name="" parts={MARK} box="0 0 1547.2 619.8" size={26} moves={works ? "works" : "lives"} /></AskLink>
);
export const Brand = ({ works }: { works: boolean }) => (
  <AskLink href="/" className="home-link" aria-label="ATC: home"><Logo name="" src={`${BASE}/brand/atc-logo-horizontal.svg`} darkSrc={`${BASE}/brand/atc-logo-horizontal-white.svg`} size={18} moves={works ? "works" : "lives"} /></AskLink>
);
