"use client";

import { Fragment, useEffect, useState } from "react";
import { Info, Monitor, Moon, Palette, Server, Sun } from "lucide-react";
import { api, BASE } from "@/lib/api";
import { useApi } from "@/lib/useApi";
import { setTheme } from "@/components/ThemeToggle";
import { Badge } from "@/components/Badge";
import { Ltr, PageTitle, SectionCard, Seg } from "@/components/primitives";

const WEB_VERSION = "2.0.0";
type Theme = "light" | "dark" | "system";

export default function Settings() {
  const ping = useApi("ping", api.ping);
  const db = useApi("db", api.dbStatus);
  const [theme, setT] = useState<Theme>("system");
  const [origin, setOrigin] = useState("");
  useEffect(() => {
    let t: Theme = "system";
    try { const s = localStorage.getItem("theme"); if (s === "light" || s === "dark") t = s; } catch { /* storage blocked */ }
    // eslint-disable-next-line react-hooks/set-state-in-effect -- browser-only values, read once after mount
    setT(t);
    setOrigin(window.location.origin + BASE);
  }, []);
  const pick = (t: Theme) => { setT(t); setTheme(t); };

  const rows: [string, React.ReactNode][] = [
    ["App (server)", ping.error ? <Badge tone="danger">Not running</Badge> : ping.data ? <><Badge tone="success">Running</Badge> <Ltr className="ms-2">{ping.data.app} v{ping.data.version}</Ltr></> : "…"],
    ["Web UI", <Ltr key="w">web v{WEB_VERSION} · Next.js 16 · React 19</Ltr>],
    ["Page address", <Ltr key="o">{origin}</Ltr>],
    ["API", <Ltr key="a">{origin}/api</Ltr>],
    ["Database", db.data ? <Ltr>{db.data.path}</Ltr> : db.error ? <span className="text-muted">{db.error}</span> : "…"],
  ];

  return (
    <div className="page space-y-3 sm:space-y-4 max-w-4xl">
      <PageTitle title="Settings" sub="Appearance and app information" />
      <SectionCard icon={Palette} tone={4} title="Appearance" description="Light, dark or same as Windows">
        <Seg<Theme> value={theme} onChange={pick} label="Mode" options={[
          { value: "light", label: "Light", icon: Sun }, { value: "dark", label: "Dark", icon: Moon }, { value: "system", label: "System", icon: Monitor },
        ]} />
      </SectionCard>
      <SectionCard icon={Server} tone={2} title="App">
        <dl className="grid grid-cols-[minmax(8rem,auto)_1fr] gap-x-6 gap-y-2.5 text-sm">
          {rows.map(([k, v]) => (<Fragment key={k}><dt className="text-muted font-semibold">{k}</dt><dd className="min-w-0 break-all">{v}</dd></Fragment>))}
        </dl>
      </SectionCard>
      <SectionCard icon={Info} tone={1} title="About">
        <ul className="text-sm space-y-1.5 list-disc ps-5 leading-relaxed">
          <li>Plans are built only from the library and the rules; nothing is typed into a plan by hand.</li>
          <li>The CSVs are the data; Excel files are only views of them.</li>
          <li>No plan is delivered until the release check (<Ltr>release_check2.py</Ltr>) passes all 8 items.</li>
          <li>The app runs on this PC only (<Ltr>127.0.0.1</Ltr>) and does not talk to the internet.</li>
        </ul>
      </SectionCard>
    </div>
  );
}
