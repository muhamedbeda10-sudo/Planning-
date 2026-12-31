"use client";

import { Monitor, Moon, Newspaper, Scaling, Sun } from "lucide-react";
import { Button, PageBar, PageHead, Segmented, Status, type Theme } from "hadi-ui";
import { Page } from "hadi-ui/templates";
import { useFrame } from "@/components/frame/actions";
import { Part } from "@/components/pages/PartSign";
import { api } from "@/lib/api";
import { useSizes } from "@/lib/sizes";
import { setTheme, useThemeChoice } from "@/lib/theme";
import { useApi } from "@/lib/useApi";

const TEXT = { usual: "Usual text", large: "Large text", larger: "Largest text" };

export default function Settings() {
  const ping = useApi("ping", api.ping);
  const theme = useThemeChoice(), sizes = useSizes(), { news, sizes: size } = useFrame();
  return (
    <Page>
      <PageHead title="Settings" />
      <PageBar label="Settings: what is new" actions={<Button icon={<Newspaper />} onClick={news}>What is new</Button>} />
      <div className="pg-two">
      <Part sign="cover" title="Appearance" note="Kept in this browser">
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
      </Part>
      <Part sign="laser" hue={1} title="Version" note="The planner on the server">
        <span className="hd-row">{ping.error ? <Status tone="danger">The planner does not answer</Status> : ping.data ? <Status tone="success">The planner is running, version {ping.data.version}</Status> : "…"}</span>
      </Part>
      </div>
    </Page>
  );
}
