"use client";

import { useSyncExternalStore } from "react";
import { Monitor, Moon, Newspaper, Scaling, Sun } from "lucide-react";
import { Button, Facts, PageHead, Section, Segmented, Status, type Theme } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useFrame } from "@/components/frame/actions";
import { Code } from "@/components/pages/bits";
import { api, BASE } from "@/lib/api";
import { useSizes } from "@/lib/sizes";
import { setTheme, useThemeChoice } from "@/lib/theme";
import { useApi } from "@/lib/useApi";

const WEB_VERSION = "2.0.0";
const TEXT = { usual: "Usual text", large: "Large text", larger: "Largest text" };
const never = () => () => {};

export default function Settings() {
  const ping = useApi("ping", api.ping);
  const theme = useThemeChoice(), sizes = useSizes(), { news, sizes: size } = useFrame();
  const origin = useSyncExternalStore(never, () => window.location.origin + BASE, () => "");
  return (
    <Page>
      <PageHead title="Settings" sub="How the planner looks on this browser, and which version it is" />
      <Section title="Appearance" note="Kept in this browser">
        <div className="hd-stack">
          <div className="hd-row">
            <Segmented label="Light or dark" value={theme} onChange={(v) => setTheme(v as Theme)} options={[
              { value: "light", label: "Light", icon: <Sun /> }, { value: "dark", label: "Dark", icon: <Moon /> }, { value: "system", label: "As the computer", icon: <Monitor /> },
            ]} />
          </div>
          <div className="hd-row">
            <Button icon={<Scaling />} onClick={size}>Size of text and rows</Button>
            <span className="hd-muted">{TEXT[sizes.text]}, {sizes.density === "compact" ? "rows close together" : "more room between the rows"}</span>
          </div>
        </div>
      </Section>
      <Section title="Version" end={<Button icon={<Newspaper />} onClick={news}>What is new</Button>}>
        <Facts items={[
          { label: "Server", value: ping.error ? <Status tone="danger">Does not answer</Status> : ping.data ? <span className="hd-row"><Status tone="success">Running</Status><Code>{ping.data.app} v{ping.data.version}</Code></span> : "…" },
          { label: "Screens", value: <Code>web v{WEB_VERSION} · Next.js 16 · React 19</Code> },
          { label: "Page address", value: <span className="pg-address"><Code>{origin}</Code></span> },
          { label: "API", value: <span className="pg-address"><Code>{origin}/api</Code></span> },
        ]} />
      </Section>
      <Section title="About">
        <ul className="pg-list">
          <li>Plans are built only from the library and the rules; nothing is typed into a plan by hand.</li>
          <li>The CSVs are the data; Excel files are only views of them.</li>
          <li>No plan is delivered until its release check (<Code>release_check2.py</Code>) passes every item.</li>
          <li>The planner keeps its own data on its server. The demand comes in by Excel, and nothing is read from or sent to Production Control.</li>
        </ul>
      </Section>
    </Page>
  );
}
